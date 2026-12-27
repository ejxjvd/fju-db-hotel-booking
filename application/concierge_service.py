"""AI Concierge Use Case：整合雙層護欄、彈性解析、房型知識注入與 Layer 3 驗證。"""  # 模組說明：AI 智慧訂房管家的完整協調流程
from datetime import timedelta  # 匯入時間差類別，依解析出的晚數重算退房日
from decimal import Decimal  # 匯入高精度小數，精準處理預算金額換算
import re  # 匯入正規表達式，用於自然語言條件抽取
import unicodedata  # 匯入 Unicode 正規化工具（全形轉半形）

import openai  # 匯入 OpenAI 相容 SDK（用以捕捉 Groq API 限流／逾時等例外）

from domain.policies import HotelDomainGuardrailSpec  # 匯入 Layer 1 領域護欄（0-Token 攔截離題與注入）
from domain.value_objects import DomainError, OffTopicQueryError, StayPeriod  # 匯入錯誤例外與住宿區間值物件
from infrastructure.llm_concierge_acl import provider_label  # 匯入供應商名稱轉換函式（如 Groq API）

DIGITS = "零一二三四五六七八九"  # 中文數字字元對照表（索引即數值 0–9）
UNITS = {"十": 10, "百": 100, "千": 1000, "萬": 10000}  # 中文進位單位乘數對照表

# 語意同義詞表（供無 LLM 時之本機備援排序，強化「高透光」「窗戶」「安靜」等口語匹配）
SEMANTIC_GROUPS = {  # 主題名稱 -> 對應的口語同義詞集合（用於無 AI 時的規則備援排序）
    "採光": ("採光", "透光", "高透光", "陽光", "明亮", "通透", "日照", "自然光", "窗"),  # 採光相關詞彙群
    "窗戶": ("窗戶", "窗邊", "落地窗", "對外窗", "大窗", "景觀窗", "透光"),  # 窗戶／景觀窗相關詞彙群
    "安靜": ("安靜", "靜巷", "隔音", "氣密", "安穩", "不吵"),  # 隔音與靜謐相關詞彙群
    "工作": ("工作", "辦公", "遠端", "書桌", "開會", "wifi", "wi-fi", "網路", "插座", "出差"),  # 商務與遠端辦公詞彙群
    "景觀": ("景觀", "夜景", "視野", "露台", "陽台", "高樓", "城市"),  # 高樓景觀與露台詞彙群
    "浴缸": ("浴缸", "泡澡"),  # 浴缸泡澡詞彙群
    "家庭": ("家庭", "親子", "小孩", "餐桌", "寬敞", "客廳", "四人"),  # 多人與親子空間詞彙群
}  # 結束同義詞表定義


def _chinese_number(match):  # Regex 回呼函式：將中文數字（如「兩」、「七千」、「一萬五」）轉為阿拉伯數字字串
    total = section = digit = 0  # total 累加萬以上、section 累加千百十、digit 暫存當前個位數字
    for char in match[0].replace("兩", "二"):  # 統一將口語「兩」換成「二」再逐字掃描
        if char in "0123456789":  # 若遇到混合寫法中的阿拉伯數字（如「1萬5」）
            digit = digit * 10 + int(char)  # 累積多位阿拉伯數字
        elif char in DIGITS:  # 若為中文數字「零」到「九」
            digit = digit * 10 + DIGITS.index(char)  # 取得對應數值
        elif char == "萬":  # 若遇到「萬」單位
            total += (section + digit or 1) * 10000  # 將前面區段乘一萬加進總計（若寫「萬」預設為 1 萬）
            section = digit = 0  # 歸零區段與暫存數字準備處理萬以下
        else:  # 處理「十」、「百」、「千」
            section += (digit or 1) * UNITS[char]  # 例如「十」省略「一」時視為 1*10
            digit = 0  # 單位結算後清空 digit
    return str(total + section + digit)  # 加總後轉回字串替換原句


def _normalize_default_guests(raw_value) -> int:  # 驗證並正規化表單上的預設入住人數欄位
    if raw_value is None or str(raw_value).strip() == "":  # 若未填寫預設人數
        return 2  # 預設採用最常見的雙人入住
    val = str(raw_value).strip()  # 去除前後空白
    if not re.fullmatch(r"[1-9][0-9]?", val) or int(val) > 20:  # 限制為 1–20 的正整數
        raise DomainError("入住人數須為 1 至 20 之正整數。")  # 超出範圍時退回並提示
    return int(val)  # 回傳驗證後的整數人數


def parse_concierge_needs(text: str, default_nights: int, default_guests: int = 2) -> dict:  # 用確定性 Regex 解析人數、晚數、預算與偏好主題（0 Token 不讓 LLM 猜硬條件）
    sanitized = HotelDomainGuardrailSpec.validate_and_sanitize(text)  # 先通過 Layer 1 護欄：攔截離題、注入與 PII，並清掉控制字元
    s = unicodedata.normalize("NFKC", sanitized).lower()  # 全形轉半形並統一小寫方便 Regex 比對
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"\s+", "", s))  # 去除空白與金額千分位逗號（如「7,000」變「7000」）

    def scaled(match):  # 內部函式：換算含「千／萬」的混合數字（如「1.5萬」或「1萬5千」）
        raw = match[0]  # 取出匹配到的完整字串
        if "." in raw:  # 若包含小數點（如「1.5萬」、「3.5千」）
            if not re.fullmatch(r"[0-9]+\.[0-9]+[千萬]", raw):  # 只允許小數接「千」或「萬」的明確格式
                raise DomainError("請使用明確的預算金額，例如 3500 元。")  # 拒絕模糊小數金額
            return format((Decimal(raw[:-1]) * UNITS[raw[-1]]).normalize(), "f")  # 用 Decimal 精準換算並去除多餘尾零
        if re.search(r"[百千萬][1-9]$", raw):  # 攔截容易誤解的口語簡寫（例如「1萬5」未寫「千」）
            raise DomainError("請使用完整金額，例如 15000 元或 1萬5千元。")  # 請旅客輸入完整單位避免算錯預算
        return _chinese_number(match)  # 一般混合寫法交由中文數字換算器處理

    if re.search(r"每人|每位|人均|每晚每人", s):  # 飯店以「每間房」計價，偵測人均說法避免誤解
        raise DomainError("請改填整間房的每晚預算或整段住宿的總預算。")  # 明確請旅客改填整間房預算
    s = re.sub(r"[0-9]+(?:\.[0-9]+)?[千萬](?:[0-9]+[千百十]?)*", scaled, s)  # 先換算「1.5萬／3千5」等混合金額
    s = re.sub(r"[零一二兩三四五六七八九十百千萬]+(?=個?[人位晚夜名天大小]|元|塊|以下|以內|內|[,。！!、]|$)", _chinese_number, s)  # 再把「兩人／兩晚／七千元」的中文數字轉為阿拉伯數字

    def family(match):  # 內部函式：合併「2大1小」這類寫法為總人數
        adults, children = map(int, match.groups())  # 取出大人與小孩人數
        if not adults:  # 若大人數為 0 屬異常輸入
            raise DomainError("請填寫入住總人數。")  # 退回請旅客確認
        return f"{adults + children}人"  # 加總後統一轉成「N人」格式

    s = re.sub(r"(\d+)個?大(?:人)?(?:加|和|與|、|,|\+)?(\d+)個?小(?:孩|朋友|童)?", family, s)  # 轉換「2大1小」或「2大人和1小孩」
    s = re.sub(r"(\d+)個?大人", r"\1人", s)  # 轉換「2個大人」為「2人」
    s = re.sub(r"(\d+)個?夜", r"\1晚", s)  # 統一將「夜」轉為「晚」
    trip = re.search(r"(\d+)天(\d+)晚", s)  # 檢查是否有「3天2晚」這類行程寫法
    if trip:  # 若有出現天與晚
        if int(trip[1]) != int(trip[2]) + 1:  # 驗證住宿常識：天數必須等於晚數加 1
            raise DomainError("請確認住宿天數和晚數是否一致。")  # 例如「3天5晚」立即退回提醒
        s = s.replace(trip[0], trip[2] + "晚")  # 統一替換成「N晚」以便後續解析
    s = re.sub(r"(?<![住\d])1晚(?=預算|房價|\d)", "每晚", s)  # 將「1晚預算 3000」正規化為「每晚預算 3000」（排除「住1晚」）

    people = re.findall(r"(\d+)個?(?:人|位|名)", s)  # 抓取文字中提到的所有「N人／位／名」
    if re.search(r"[-.]\d+個?(?:人|位|名)", s) or len(people) > 1:  # 阻擋負數、小數人數或前後矛盾的多個人數
        raise DomainError("入住人數格式不明，請確認只有一個正整數人數。")  # 格式不明時直接要求澄清
    if people:  # 若文字裡有明確寫人數
        guests = int(people[0])  # 以文字中的人數為主
    elif re.search("獨旅|獨自|單人", s):  # 否則嘗試從語意推斷 1 人
        guests = 1  # 設定為 1 位房客
    elif re.search("雙人|情侶", s):  # 嘗試從語意推斷 2 人
        guests = 2  # 設定為 2 位房客
    elif re.search("三人", s):  # 嘗試從語意推斷 3 人
        guests = 3  # 設定為 3 位房客
    elif re.search("四人|家庭|親子", s):  # 嘗試從語意推斷 4 人
        guests = 4  # 設定為 4 位房客
    else:  # 若文字完全沒提人數
        guests = _normalize_default_guests(default_guests)  # 退回使用表單上的預設入住人數

    nights_mentioned = [int(n) for n in re.findall(r"(\d+)個?晚", s)]  # 找出文字裡提到的所有「N晚」
    if len(set(nights_mentioned)) > 1:  # 若出現不同晚數（例如先寫「2晚」又寫「3晚」）
        raise DomainError("需求中的住宿晚數不一致，請確認晚數。")  # 退回請旅客確認避免誤訂
    resolved_nights = nights_mentioned[0] if nights_mentioned else default_nights  # 有講晚數就以文字為主，否則沿用表單日期計算的晚數
    if not 1 <= resolved_nights <= 30:  # 限制單筆查詢晚數介於 1–30 晚
        raise DomainError("住宿晚數須為 1 至 30 晚。")  # 超出範圍時提示錯誤

    budgets: dict[str, Decimal | None] = {"nightly_budget": None, "total_budget": None}  # 初始化每晚預算與總預算兩個槽位
    labels = r"每晚|一晚|1晚|每夜|每房每晚|每日|每晚房價|總預算|總共|合計|總價|總額|整趟|全部|共計|共"  # 用來分辨數字屬於「每晚」還是「總預算」的前置詞
    work = re.sub(r"\d+個?(?:人|位|名)", "", s)  # 先移除「2人」避免數字 2 被誤判成預算 2 元
    work = re.sub(r"\d+個?晚", "", work)  # 先移除「2晚」避免數字 2 被誤判成預算 2 元
    work = work.replace("nt$", "").replace("台幣", "").replace("新臺幣", "")  # 清掉幣別符號簡化後續掃描
    prev = 0  # 記錄上一個數字結尾位置，以便讀取目前數字前方的描述詞
    for match in re.finditer(r"[0-9]+(?:\.[0-9]+)?", work):  # 逐一掃描句子中剩下的數字
        if work[match.end():].startswith(("星", "顆星", "分")):  # 若數字後面緊接「星／分」（目前僅支援排序不支援門檻）
            raise DomainError("目前可用「評價好」排序，尚不支援指定最低星等。")  # 給予明確提示
        prefix = work[prev:match.start()]  # 擷取上一個數字到這個數字之間的前置文字
        if re.search(r"[-.十百千萬]$", prefix) or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", match[0]):  # 排除負數、怪異小數與過大數字
            raise DomainError("請使用完整金額，例如「每晚 3000 元」或「總預算 6000 元」。")  # 退回請填明確金額
        kinds = re.findall(labels, prefix)  # 在前置文字裡尋找最後出現的預算關鍵詞
        if kinds:  # 若有找到明確標籤（如「每晚」或「總預算」）
            k = "nightly_budget" if kinds[-1].startswith(("每", "一", "1")) else "total_budget"  # 依最後一個關鍵詞判斷歸入每晚或總額
        elif re.search(r"總|共|整趟|全部|合計", prefix):  # 若無完整標籤但含「總／共」字眼
            k = "total_budget"  # 歸入整趟總預算
        else:  # 都沒明講時
            k = "nightly_budget"  # 預設視為每晚預算上限
        if budgets[k] is not None:  # 同一種預算類別不允許填兩個不同金額
            raise DomainError("每晚預算和總預算各限一個金額。")  # 避免衝突金額造成查詢歧義
        budgets[k] = Decimal(match[0])  # 用 Decimal 保存精確預算金額
        prev = match.end()  # 推進掃描游標

    matched_topics = [  # 比對句子命中了哪些同義詞主題（供摘要標籤與本機備援排序使用）
        topic for topic, words in SEMANTIC_GROUPS.items()  # 走訪所有 7 個偏好主題群
        if any(w in s for w in words)  # 只要命中群內任一同義詞即標記該主題
    ]  # 結束 matched_topics 推導
    prefs = list(matched_topics)  # 複製一份作為前端顯示用的偏好標籤清單
    if re.search("便宜|省錢|低價|平價|划算|經濟", s):  # 偵測價格敏感偏好
        prefs.append("便宜")  # 加入「便宜」標籤
    if re.search("好評|評價|評分|高分|口碑", s):  # 偵測評價偏好
        prefs.append("高評分")  # 加入「高評分」標籤

    return {  # 回傳結構化解析結果給推薦流程使用
        "sanitized_query": sanitized,  # 已通過 Layer 1 清理的旅客原句
        "guests": guests,  # 最終入住人數
        "resolved_nights": resolved_nights,  # 最終住宿晚數
        "preferences": prefs,  # 所有偏好標籤（含便宜、高評分）
        "matched_topics": matched_topics,  # 對應同義詞表的主題清單
        **budgets,  # 展開 nightly_budget 與 total_budget 兩個欄位
    }  # 結束回傳字典


def local_semantic_rank(rows: list[dict], params: dict, strict_budget_matched: bool) -> list[dict]:  # 本機備援語意排序器（當 Groq 逾時、限流或房況剛變動時接手）
    topics = params.get("matched_topics") or []  # 取出命中的偏好主題
    prefs = params.get("preferences") or []  # 取出完整偏好標籤（檢查有無「高評分」、「便宜」）

    def haystack(row: dict) -> str:  # 將房型所有可比對文字欄拼成單一小寫字串
        return " ".join(  # 以空白連接各個房型介紹欄位
            str(row.get(k) or "")  # 將欄位值安全轉字串（None 變空字串）
            for k in ("type_name", "description", "window_view", "lighting_note", "detailed_intro", "amenity_names")  # 涵蓋名稱、窗景、採光與正規化設施
        ).lower()  # 統一轉小寫以利比對

    def score(row: dict):  # 計算單一房型的排序鍵（Python 由小排到大，故加負號表示高分優先）
        text = haystack(row)  # 取得該房型的完整描述文字
        raw_q = (params.get("sanitized_query") or "").lower()  # 取得旅客清理後的原始需求文字
        exact_boost = 0  # 精準特色詞命中加權分
        for kw in ("高透光", "落地窗", "270", "露台", "景觀浴缸", "雙層氣密", "隔音", "書桌", "餐桌", "客廳"):  # 飯店最具辨識度的精準設施／窗景關鍵字
            if kw in raw_q and kw in text:  # 旅客有指名該特色且該房型確實擁有時
                exact_boost += 4  # 給予較高加權確保排在最前
        topic_hits = 0  # 主題同義詞命中次數
        for topic in topics:  # 走訪旅客提問命中的主題
            words = SEMANTIC_GROUPS.get(topic, ())  # 取出該主題對應的所有同義詞
            topic_hits += sum(1 for w in words if w in text)  # 統計房型介紹出現幾個同義詞
        rating = float(row.get("average_rating") or 0)  # 取出平均星等（無評價視為 0）
        return (-(exact_boost + topic_hits), -rating if "高評分" in prefs else 0, float(row["base_price"]), -rating)  # 依序比：語意命中 → 高評分偏好 → 房價由低到高 → 星等高優先

    results = []  # 存放整理後最多前 3 名推薦房型
    for row in sorted(rows, key=score)[:3]:  # 依分數排序後只取前 3 種房型顯示
        text = haystack(row)  # 取出房型文字以組合白話推薦理由
        hit_labels = [t for t in topics if any(w in text for w in SEMANTIC_GROUPS.get(t, ()))]  # 找出此房型實際命中的偏好主題
        if hit_labels:  # 若有命中主題（如「採光、窗戶」）
            why = f"此房型在「{'、'.join(hit_labels)}」表現突出：{row.get('lighting_note') or row.get('window_view') or row.get('description')}"  # 直接引用資料庫內真實採光／窗景說明（零幻覺）
        elif not strict_budget_matched:  # 若預算內原本沒房、改推薦替代房型時
            why = "雖高於原訂預算，但為所選日期目前有空房且最接近預算的實惠選擇。"  # 誠實說明為超預算的替代選擇
        elif "便宜" in prefs:  # 若旅客偏好低價實惠
            why = "符合入住條件，且每晚房價在可選房型中相當實惠。"  # 說明價格優勢
        else:  # 一般情況
            why = f"符合入住人數與日期，{row.get('window_view') or row.get('description') or ''}"  # 使用資料庫原本的窗景或簡介
        results.append(dict(row, reason=why[:120]))  # 複製房型資料並附加截斷至 120 字的理由
    return results  # 回傳前 3 筆備援推薦清單


def _budget_prefix(params: dict, rows: list[dict]) -> str:  # 預算不足改推替代房型時，組出清楚的提示前綴
    min_price = min(int(r["base_price"]) for r in rows) if rows else 0  # 找出目前可訂替代空房中的最低每晚房價
    if params.get("nightly_budget") is not None:  # 若旅客設的是每晚預算
        return f"您設定的預算（每晚 NT$ {int(params['nightly_budget']):,}）低於目前最平價空房（NT$ {min_price:,}／晚）；"  # 說明每晚預算不足
    if params.get("total_budget") is not None:  # 若旅客設的是整趟總預算
        return f"您設定的預算（總預算 NT$ {int(params['total_budget']):,}）低於目前最平價空房（NT$ {min_price:,}／晚）；"  # 說明總預算不足
    return ""  # 沒設預算時不加前綴


class ConciergeService:  # AI 訂房管家應用層服務（整合 Layer 1 護欄、DB 雙查快照、Groq ACL 與本機容錯）
    def __init__(self, catalog_repo, rate_limiter, llm_adapter=None, *, llm_mode: str = "semantic"):  # 建構子：注入房型 DB、限流器與可選 LLM 轉接器
        self.catalog = catalog_repo  # 資料庫查詢 Repository（呼叫 fn_get_available_rooms）
        self.rate_limiter = rate_limiter  # 全站 LLM 滑動視窗限流器（保護免費 API 額度）
        self.llm = llm_adapter  # Groq/OpenAI 防腐層轉接器（未設金鑰時為 None）
        self.llm_mode = llm_mode  # 模式設定（預設 semantic 啟用真實 LLM 語意推薦）

    def recommend(self, payload: dict) -> dict:  # 主使用案例：接收自然語言需求並回傳同步資料庫的推薦房型
        if not isinstance(payload, dict):  # 確認前端送來的是合法 JSON 物件
            raise DomainError("請提供住宿需求及日期。")  # 非物件時直接回傳 HTTP 400
        text = payload.get("text", "")  # 取出旅客輸入的文字需求
        # 先跑 Layer 1（不耗限流配額、0 LLM Token）
        HotelDomainGuardrailSpec.validate_and_sanitize(text)  # 第一道護欄：數學題／注入／個資直接在進 LLM 前 0-Token 秒擋

        default_guests = _normalize_default_guests(payload.get("guests"))  # 驗證表單上的預設入住人數
        base_period = StayPeriod.parse(payload.get("check_in", ""), payload.get("check_out", ""))  # 驗證表單上的入住與退房日期
        needs = parse_concierge_needs(text, base_period.nights, default_guests=default_guests)  # 用 Regex 抽取最終人數、晚數、預算與偏好主題

        resolved_period = StayPeriod(  # 依文字中最終解析的晚數重新組裝住宿半開區間
            check_in=base_period.check_in,  # 維持原本選定的入住日
            check_out=base_period.check_in + timedelta(days=needs["resolved_nights"]),  # 退房日＝入住日＋解析出的晚數
        )  # 結束 StayPeriod 建立
        params = {  # 統一整理本次查詢與回傳前端顯示用的條件字典
            **needs,  # 展開 Regex 解析出的人數、預算與偏好
            "nights": resolved_period.nights,  # 實際計算晚數
            "check_in": resolved_period.check_in.isoformat(),  # ISO 格式入住日字串
            "check_out": resolved_period.check_out.isoformat(),  # ISO 格式退房日字串
        }  # 結束 params 字典

        strict_rows = self.catalog.search_available_room_types(  # 【第一次查 DB】呼叫 fn_get_available_rooms，嚴格依人數與預算排除已訂／維修房
            resolved_period,  # 住宿日期區間
            params["guests"],  # 入住人數
            params["nightly_budget"],  # 每晚預算上限（或 None）
            params["total_budget"],  # 兩晚總預算上限（或 None）
        )  # 結束第一次空房查詢
        strict_budget_matched = True  # 標記是否嚴格符合旅客預算
        rows = strict_rows  # 預設使用嚴格符合預算的空房清單
        if not rows:  # 若預算太低導致嚴格查詢 0 筆結果
            alt_rows = self.catalog.search_available_alternatives(resolved_period, params["guests"])  # 放寬預算改查該日期仍可訂的替代空房
            if alt_rows:  # 若有找到替代空房
                rows = alt_rows  # 改以替代房型作為候選清單
                strict_budget_matched = False  # 標記為未符合原預算（前端與 AI 都會明確告知）

        base_url = getattr(self.llm, "base_url", "https://api.groq.com/openai/v1") if self.llm else "https://api.groq.com/openai/v1"  # 取得目前設定的 API 網址
        provider = provider_label(base_url)  # 轉成易讀供應商標籤（如 "Groq API"）
        prefix = "" if strict_budget_matched else _budget_prefix(params, rows)  # 超預算時加上友善提醒前綴
        mode = "為您精選的理想房型"  # 預設標題（若成功走 Groq 會改寫為「AI 智慧推薦（Groq API）」）
        note = f"{prefix}已依據您的住宿偏好與即時空房為您挑選合適房型。"  # 預設說明訊息
        results = None  # 尚待填入最終推薦清單

        if rows and self.llm is not None and self.llm_mode == "semantic":  # 有空房、有設定金鑰且啟用語意模式時才呼叫 LLM
            if not self.rate_limiter.allow("global_llm"):  # 檢查全站每分鐘 25 次限流（保護 Groq 免費層額度）
                note = f"{prefix}目前查詢較為踴躍，已先為您依條件挑選最合適的即時空房。"  # 限流時不報 429，改優雅降級走本機排序
            else:  # 通過限流檢查，準備呼叫 Groq API
                original_snapshot = [(r["type_id"], int(r["base_price"]), int(r["available_count"])) for r in rows]  # 記下呼叫 AI 前的房型、房價與空房數快照（供回應後比對）
                try:  # 包裝外部 API 呼叫與複查邏輯，任何異常都可安全降級
                    picks, summary, used_model = self.llm.rank_and_explain(  # 呼叫 ACL 防腐層：將候選房型 JSON 交給 Groq 比較並執行 Layer 3 驗證
                        sanitized_query=needs["sanitized_query"],  # 傳入已清理的旅客需求文字
                        rooms=rows,  # 只給真實有空房的候選名單（AI 無權碰 DB）
                        params=params,  # 傳入人數、晚數與預算參數
                        strict_budget_matched=strict_budget_matched,  # 告知 AI 是否處於替代房型模式
                    )  # 結束 LLM 呼叫（通常耗時 1–3 秒）
                    # Layer 3：回應後二次查詢 DB 核對價格與房況是否異動
                    refreshed = (  # 【第二次查 DB】檢查等 AI 回覆的這 1–3 秒內房況或牌價是否剛被改動
                        self.catalog.search_available_room_types(  # 若原本是嚴格預算查詢，重跑相同嚴格查詢
                            resolved_period, params["guests"], params["nightly_budget"], params["total_budget"]  # 使用相同查詢條件
                        )  # 結束重查
                        if strict_budget_matched  # 依原本模式決定重查哪個函式
                        else self.catalog.search_available_alternatives(resolved_period, params["guests"])  # 否則重跑替代房型查詢
                    )  # 取得最新空房清單 refreshed
                    refreshed_snapshot = [(r["type_id"], int(r["base_price"]), int(r["available_count"])) for r in refreshed]  # 產生最新快照進行逐項比對
                    if refreshed_snapshot != original_snapshot:  # 若等待 AI 期間有人訂走最後一間房或剛調價
                        rows = refreshed  # 以最新查到的空房清單覆蓋舊清單
                        raise ValueError("房況已變更")  # 中止採用舊 AI 結果，跳到下方以最新清單走本機重排

                    row_map = {r["type_id"]: r for r in refreshed}  # 建立房型編號對應最新資料庫資料的字典
                    fallback_map = {  # 事先準備本機安全文案，當某則 AI 理由未過 Layer 3 驗證時無縫遞補
                        r["type_id"]: r["reason"]  # 以房型編號對應安全理由
                        for r in local_semantic_rank(refreshed, params, strict_budget_matched)  # 呼叫本機語意排序產出真實 DB 說明
                    }  # 結束 fallback_map
                    results = []  # 組裝最終通過所有檢查的推薦房型清單
                    for p in picks:  # 依 AI 排出的順序逐一取出推薦項目
                        item = dict(row_map[p["type_id"]])  # 房價、空房數等所有欄位一律取自最新 DB（絕不信 AI）
                        item["reason"] = p["reason"] or fallback_map.get(p["type_id"]) or (item.get("lighting_note") or item.get("description") or "")  # 優先用通過 Layer 3 驗證的 AI 理由，否則退回 DB 原文
                        results.append(item)  # 加入推薦結果列表
                    mode = f"AI 智慧推薦（{provider}）"  # 確認成功走真實 LLM，將前端標題標示為 Groq API
                    if strict_budget_matched:  # 若符合預算
                        note = summary or "已為您比對即時空房與房型特色，房價與可訂間數皆與飯店系統同步。"  # 顯示 AI 總結（或預設同步說明）
                    else:  # 若為替代房型模式
                        note = f"{prefix}{summary or '以下為您挑選目前最接近預算的即時空房：'}"  # 加上預算不足提醒前綴
                except OffTopicQueryError:  # 若 Layer 2（LLM 本身）判定為離題問題
                    raise  # 不降級，直接往外拋出回 HTTP 400 紅色拒答
                except openai.RateLimitError:  # 若外部 Groq API 回傳 429 限流
                    note = f"{prefix}目前諮詢人數較多，已先依您的條件精選合適的即時空房。"  # 記錄友善訊息，後續自動落入本機備援排序
                except (openai.APITimeoutError, openai.APIConnectionError):  # 若外部 API 逾時（>16s）或網路斷線
                    note = f"{prefix}智慧管家暫時忙碌中，已先依您的條件精選合適的即時空房。"  # 記錄友善訊息並降級本機排序
                except openai.OpenAIError:  # 其他 OpenAI 相容 API 異常
                    note = f"{prefix}智慧管家暫時忙碌中，已先依您的條件精選合適的即時空房。"  # 降級本機排序不讓網頁 500 當機
                except (ValueError, KeyError, TypeError, AttributeError):  # 若房況快照剛變動、JSON 格式不合法或驗證失敗
                    note = f"{prefix}房況剛剛更新，已重新為您核對並挑選最新可訂房型。"  # 提示已重新核對並降級用最新清單重排
        elif not rows:  # 若放寬預算後全館依然沒有任何空房
            note = "所選日期目前全館已無空房，建議調整入住日期。"  # 提醒旅客改選其他日期

        if results is None:  # 只要未走成功 Groq 路徑（無金鑰、限流、逾時或快照異動）
            results = local_semantic_rank(rows, params, strict_budget_matched)  # 一律由本機語意排序接手，保證服務高可用

        return {  # 回傳給前端 /api/recommend 的統一 JSON 結構
            "mode": mode,  # 顯示模式標題（「AI 智慧推薦（Groq API）」或「為您精選的理想房型」）
            "message": note,  # 給旅客看的總結或提示訊息
            "provider": provider,  # AI 供應商名稱
            "rooms": results,  # 最終推薦房型清單（含最新房價、可訂數與理由）
            "conditions": {  # 回傳後端實際解析出來的條件供前端摘要列呈現核對
                "guests": params["guests"],  # 解析後人數
                "nights": params["nights"],  # 解析後晚數
                "check_in": params["check_in"],  # 實際查詢入住日
                "check_out": params["check_out"],  # 實際查詢退房日
                "nightly_budget": float(params["nightly_budget"]) if params["nightly_budget"] is not None else None,  # 每晚預算上限
                "total_budget": float(params["total_budget"]) if params["total_budget"] is not None else None,  # 總預算上限
                "preferences": params["preferences"],  # 命中的偏好標籤
                "strict_budget_matched": strict_budget_matched,  # 是否嚴格符合原預算
            },  # 結束 conditions 字典
        }  # 結束回傳字典

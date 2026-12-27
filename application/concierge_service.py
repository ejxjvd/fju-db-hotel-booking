"""AI Concierge Use Case：整合雙層護欄、彈性解析、房型知識注入與 Layer 3 驗證。"""
# 從 datetime 匯入這裡要使用的功能：timedelta。
from datetime import timedelta
# 從 decimal 匯入這裡要使用的功能：Decimal。
from decimal import Decimal
# 載入 re 模組。
import re
# 載入 unicodedata 模組。
import unicodedata

# 載入 openai 模組。
import openai

# 從 domain.policies 匯入這裡要使用的功能：HotelDomainGuardrailSpec。
from domain.policies import HotelDomainGuardrailSpec
# 從 domain.value_objects 匯入這裡要使用的功能：DomainError, OffTopicQueryError, StayPeriod。
from domain.value_objects import DomainError, OffTopicQueryError, StayPeriod
# 從 infrastructure.llm_concierge_acl 匯入這裡要使用的功能：provider_label。
from infrastructure.llm_concierge_acl import provider_label

# 定義中文數字對照，讓自然語言中的人數和天數可以轉成數值。
DIGITS = "零一二三四五六七八九"
# 設定 UNITS：{"十": 10, "百": 100, "千": 1000, "萬": 10000}。
UNITS = {"十": 10, "百": 100, "千": 1000, "萬": 10000}

# 語意同義詞表（供無 LLM 時之本機備援排序，強化「高透光」「窗戶」「安靜」等口語匹配）
# 將常見房間需求整理成固定的關鍵詞群組。
SEMANTIC_GROUPS = {
    "採光": ("採光", "透光", "高透光", "陽光", "明亮", "通透", "日照", "自然光", "窗"),
    "窗戶": ("窗戶", "窗邊", "落地窗", "對外窗", "大窗", "景觀窗", "透光"),
    "安靜": ("安靜", "靜巷", "隔音", "氣密", "安穩", "不吵"),
    "工作": ("工作", "辦公", "遠端", "書桌", "開會", "wifi", "wi-fi", "網路", "插座", "出差"),
    "景觀": ("景觀", "夜景", "視野", "露台", "陽台", "高樓", "城市"),
    "浴缸": ("浴缸", "泡澡"),
    "家庭": ("家庭", "親子", "小孩", "餐桌", "寬敞", "客廳", "四人"),
}


# 把中文數字轉換成程式可比較的整數。
def _chinese_number(match):
    total = section = digit = 0
    # 逐一處理迴圈中的項目：char in match[0].replace("兩", "二")。
    for char in match[0].replace("兩", "二"):
        # 檢查條件是否成立：char in "0123456789"。
        if char in "0123456789":
            # 設定 digit：digit * 10 + int(char)。
            digit = digit * 10 + int(char)
        # 前一個條件不成立時，繼續檢查：char in DIGITS。
        elif char in DIGITS:
            # 設定 digit：digit * 10 + DIGITS.index(char)。
            digit = digit * 10 + DIGITS.index(char)
        # 前一個條件不成立時，繼續檢查：char == "萬"。
        elif char == "萬":
            # 更新 total 的累計值或組合值：(section + digit or 1) * 10000。
            total += (section + digit or 1) * 10000
            section = digit = 0
        # 前面條件不成立時，執行這個分支。
        else:
            # 更新 section 的累計值或組合值：(digit or 1) * UNITS[char]。
            section += (digit or 1) * UNITS[char]
            # 設定 digit：0。
            digit = 0
    # 將結果回傳給呼叫端：str(total + section + digit)。
    return str(total + section + digit)


# 未明確指定人數時，使用預設的兩人需求。
def _normalize_default_guests(raw_value) -> int:
    # 檢查條件是否成立：raw_value is None or str(raw_value).strip() == ""。
    if raw_value is None or str(raw_value).strip() == "":
        return 2
    # 設定 輸入值：str(raw_value).strip()。
    val = str(raw_value).strip()
    # 檢查條件是否成立：not re.fullmatch(r"[1-9][0-9]?", val) or int(val) > 20。
    if not re.fullmatch(r"[1-9][0-9]?", val) or int(val) > 20:
        # 拋出例外，中止目前流程：DomainError("入住人數須為 1 至 20 之正整數。")。
        raise DomainError("入住人數須為 1 至 20 之正整數。")
    # 將結果回傳給呼叫端：int(val)。
    return int(val)


# 先清理使用者輸入，再分析其中的需求。
def parse_concierge_needs(text: str, default_nights: int, default_guests: int = 2) -> dict:
    sanitized = HotelDomainGuardrailSpec.validate_and_sanitize(text)
    s = unicodedata.normalize("NFKC", sanitized).lower()
    # 處理千分位等格式，避免把預算拆成多個數字。
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"\s+", "", s))

    # 依千、萬等單位換算完整金額。
    def scaled(match):
        # 設定 raw：match[0]。
        raw = match[0]
        # 檢查條件是否成立："." in raw。
        if "." in raw:
            # 檢查條件是否成立：not re.fullmatch(r"[0-9]+\.[0-9]+[千萬]", raw)。
            if not re.fullmatch(r"[0-9]+\.[0-9]+[千萬]", raw):
                # 拋出例外，中止目前流程：DomainError("請使用明確的預算金額，例如 3500 元。")。
                raise DomainError("請使用明確的預算金額，例如 3500 元。")
            return format((Decimal(raw[:-1]) * UNITS[raw[-1]]).normalize(), "f")
        # 檢查條件是否成立：re.search(r"[百千萬][1-9]$", raw)。
        if re.search(r"[百千萬][1-9]$", raw):
            # 拋出例外，中止目前流程：DomainError("請使用完整金額，例如 15000 元或 1萬5千元。")。
            raise DomainError("請使用完整金額，例如 15000 元或 1萬5千元。")
        # 將結果回傳給呼叫端：_chinese_number(match)。
        return _chinese_number(match)

    # 區分每人價格和整體預算，避免錯把兩者當成同一概念。
    if re.search(r"每人|每位|人均|每晚每人", s):
        # 拋出例外，中止目前流程：DomainError("請改填整間房的每晚預算或整段住宿的總預算。")。
        raise DomainError("請改填整間房的每晚預算或整段住宿的總預算。")
    # 用正規表示式處理 目前資料。
    s = re.sub(r"[0-9]+(?:\.[0-9]+)?[千萬](?:[0-9]+[千百十]?)*", scaled, s)
    # 用正規表示式處理 目前資料。
    s = re.sub(r"[零一二兩三四五六七八九十百千萬]+(?=個?[人位晚夜名天大小]|元|塊|以下|以內|內|[,。！!、]|$)", _chinese_number, s)

    # 解析家庭或同行人數等中文描述。
    def family(match):
        # 設定 adults, children：map(int, match.groups())。
        adults, children = map(int, match.groups())
        # 檢查條件是否成立：not adults。
        if not adults:
            # 拋出例外，中止目前流程：DomainError("請填寫入住總人數。")。
            raise DomainError("請填寫入住總人數。")
        return f"{adults + children}人"

    # 透過正規表示式找出多種常見的人數、天數與金額寫法。
    s = re.sub(r"(\d+)個?大(?:人)?(?:加|和|與|、|,|\+)?(\d+)個?小(?:孩|朋友|童)?", family, s)
    # 用正規表示式處理 目前資料。
    s = re.sub(r"(\d+)個?大人", r"\1人", s)
    # 用正規表示式處理 目前資料。
    s = re.sub(r"(\d+)個?夜", r"\1晚", s)
    # 先確認天數與晚數合理，避免不合法的住宿區間。
    trip = re.search(r"(\d+)天(\d+)晚", s)
    # 檢查條件是否成立：trip。
    if trip:
        # 檢查條件是否成立：int(trip[1]) != int(trip[2]) + 1。
        if int(trip[1]) != int(trip[2]) + 1:
            # 拋出例外，中止目前流程：DomainError("請確認住宿天數和晚數是否一致。")。
            raise DomainError("請確認住宿天數和晚數是否一致。")
        # 設定 目前資料：s.replace(trip[0], trip[2] + "晚")。
        s = s.replace(trip[0], trip[2] + "晚")
    # 用正規表示式處理 目前資料。
    s = re.sub(r"(?<![住\d])1晚(?=預算|房價|\d)", "每晚", s)

    # 從文字提取入住人數。
    people = re.findall(r"(\d+)個?(?:人|位|名)", s)
    # 檢查條件是否成立：re.search(r"[-.]\d+個?(?:人|位|名)", s) or len(people) > 1。
    if re.search(r"[-.]\d+個?(?:人|位|名)", s) or len(people) > 1:
        # 拋出例外，中止目前流程：DomainError("入住人數格式不明，請確認只有一個正整數人數。")。
        raise DomainError("入住人數格式不明，請確認只有一個正整數人數。")
    # 檢查條件是否成立：people。
    if people:
        # 設定 入住人數：int(people[0])。
        guests = int(people[0])
    # 前一個條件不成立時，繼續檢查：re.search("獨旅|獨自|單人", s)。
    elif re.search("獨旅|獨自|單人", s):
        # 設定 入住人數：1。
        guests = 1
    # 前一個條件不成立時，繼續檢查：re.search("雙人|情侶", s)。
    elif re.search("雙人|情侶", s):
        # 設定 入住人數：2。
        guests = 2
    # 前一個條件不成立時，繼續檢查：re.search("三人", s)。
    elif re.search("三人", s):
        # 設定 入住人數：3。
        guests = 3
    # 前一個條件不成立時，繼續檢查：re.search("四人|家庭|親子", s)。
    elif re.search("四人|家庭|親子", s):
        # 設定 入住人數：4。
        guests = 4
    # 前面條件不成立時，執行這個分支。
    else:
        # 設定 入住人數：_normalize_default_guests(default_guests)。
        guests = _normalize_default_guests(default_guests)

    # 先找住宿晚數，後面可用來換算每晚預算。
    nights_mentioned = [int(n) for n in re.findall(r"(\d+)個?晚", s)]
    # 檢查條件是否成立：len(set(nights_mentioned)) > 1。
    if len(set(nights_mentioned)) > 1:
        # 拋出例外，中止目前流程：DomainError("需求中的住宿晚數不一致，請確認晚數。")。
        raise DomainError("需求中的住宿晚數不一致，請確認晚數。")
    # 設定 resolved_nights：nights_mentioned[0] if nights_mentioned else default_nights。
    resolved_nights = nights_mentioned[0] if nights_mentioned else default_nights
    # 檢查條件是否成立：not 1 <= resolved_nights <= 30。
    if not 1 <= resolved_nights <= 30:
        # 拋出例外，中止目前流程：DomainError("住宿晚數須為 1 至 30 晚。")。
        raise DomainError("住宿晚數須為 1 至 30 晚。")

    # 記下已解析的預算資訊。
    budgets: dict[str, Decimal | None] = {"nightly_budget": None, "total_budget": None}
    # 設定 labels：r"每晚|一晚|1晚|每夜|每房每晚|每日|每晚房價|總預算|總共|合計|總價|總額|整趟|全部|共計|共"。
    labels = r"每晚|一晚|1晚|每夜|每房每晚|每日|每晚房價|總預算|總共|合計|總價|總額|整趟|全部|共計|共"
    # 先排除已認出的天數和人數，避免將它們誤認成預算。
    work = re.sub(r"\d+個?(?:人|位|名)", "", s)
    # 用正規表示式處理 work。
    work = re.sub(r"\d+個?晚", "", work)
    # 設定 work：work.replace("nt$", "").replace("台幣", "").replace("新臺幣", "")。
    work = work.replace("nt$", "").replace("台幣", "").replace("新臺幣", "")
    # 設定 prev：0。
    prev = 0
    # 逐一處理迴圈中的項目：match in re.finditer(r"[0-9]+(?:\.[0-9]+)?", work)。
    for match in re.finditer(r"[0-9]+(?:\.[0-9]+)?", work):
        # 排除星級等不是預算的數值。
        if work[match.end():].startswith(("星", "顆星", "分")):
            # 拋出例外，中止目前流程：DomainError("目前可用「評價好」排序，尚不支援指定最低星等。")。
            raise DomainError("目前可用「評價好」排序，尚不支援指定最低星等。")
        prefix = work[prev:match.start()]
        # 檢查條件是否成立：re.search(r"[-.十百千萬]$", prefix) or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", …。
        if re.search(r"[-.十百千萬]$", prefix) or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", match[0]):
            # 拋出例外，中止目前流程：DomainError("請使用完整金額，例如「每晚 3000 元」或「總預算 6000 元」。")。
            raise DomainError("請使用完整金額，例如「每晚 3000 元」或「總預算 6000 元」。")
        # 檢查金額附近的文字，判斷這個數字代表什麼。
        kinds = re.findall(labels, prefix)
        # 檢查條件是否成立：kinds。
        if kinds:
            # 設定 k："nightly_budget" if kinds[-1].startswith(("每", "一", "1")) else "total_budget"。
            k = "nightly_budget" if kinds[-1].startswith(("每", "一", "1")) else "total_budget"
        # 前一個條件不成立時，繼續檢查：re.search(r"總|共|整趟|全部|合計", prefix)。
        elif re.search(r"總|共|整趟|全部|合計", prefix):
            # 設定 k："total_budget"。
            k = "total_budget"
        # 前面條件不成立時，執行這個分支。
        else:
            # 設定 k："nightly_budget"。
            k = "nightly_budget"
        # 避免同一筆金額被重複計算。
        if budgets[k] is not None:
            # 拋出例外，中止目前流程：DomainError("每晚預算和總預算各限一個金額。")。
            raise DomainError("每晚預算和總預算各限一個金額。")
        # 將 budgets[k] 轉成 Decimal 金額或精確數值。
        budgets[k] = Decimal(match[0])
        # 設定 prev：match.end()。
        prev = match.end()

    # 從已定義的關鍵詞群組找出房間偏好，例如景觀或設備。
    matched_topics = [
        # 提供這一步所需的參數、值或運算式：topic for topic, words in SEMANTIC_GROUPS.items()。
        topic for topic, words in SEMANTIC_GROUPS.items()
        # 檢查條件是否成立：any(w in s for w in words)。
        if any(w in s for w in words)
    ]
    # 設定 prefs：結果清單。
    prefs = list(matched_topics)
    # 保留辨識出的需求給後續排序使用。
    if re.search("便宜|省錢|低價|平價|划算|經濟", s):
        # 將這筆資料加入清單：prefs.append("便宜")。
        prefs.append("便宜")
    # 檢查條件是否成立：re.search("好評|評價|評分|高分|口碑", s)。
    if re.search("好評|評價|評分|高分|口碑", s):
        # 將這筆資料加入清單：prefs.append("高評分")。
        prefs.append("高評分")

    # 回傳結構化的搜尋條件，而不是直接用文字查 SQL。
    return {
        "sanitized_query": sanitized,
        "guests": guests,
        "resolved_nights": resolved_nights,
        "preferences": prefs,
        "matched_topics": matched_topics,
        **budgets,
    }


# 沒有 AI 服務時，使用資料庫內容和關鍵詞做本地排序。
def local_semantic_rank(rows: list[dict], params: dict, strict_budget_matched: bool) -> list[dict]:
    topics = params.get("matched_topics") or []
    prefs = params.get("preferences") or []

    # 合併房型的實際文字資料，作為比對依據。
    def haystack(row: dict) -> str:
        # 將結果回傳給呼叫端：" ".join(。
        return " ".join(
            # 呼叫 str，執行這一步操作。
            str(row.get(k) or "")
            # 逐一處理迴圈中的項目：k in ("type_name", "description", "window_view", "lighting_note", "detailed_intro", "…。
            for k in ("type_name", "description", "window_view", "lighting_note", "detailed_intro", "amenity_names")
        # 提供這一步所需的參數、值或運算式：).lower()。
        ).lower()

    # 直接命中使用者關鍵詞時給較高權重。
    def score(row: dict):
        # 設定 文字內容：haystack(row)。
        text = haystack(row)
        # 設定 raw_q：(params.get("sanitized_query") or "").lower()。
        raw_q = (params.get("sanitized_query") or "").lower()
        # 設定 exact_boost：0。
        exact_boost = 0
        # 逐一處理迴圈中的項目：kw in ("高透光", "落地窗", "270", "露台", "景觀浴缸", "雙層氣密", "隔音", "書桌", "餐桌", "客廳")。
        for kw in ("高透光", "落地窗", "270", "露台", "景觀浴缸", "雙層氣密", "隔音", "書桌", "餐桌", "客廳"):
            # 檢查條件是否成立：kw in raw_q and kw in text。
            if kw in raw_q and kw in text:
                # 更新 exact_boost 的累計值或組合值：4。
                exact_boost += 4
        # 設定 topic_hits：0。
        topic_hits = 0
        # 有相關類別的描述也能得到排序分數。
        for topic in topics:
            # 設定 words：SEMANTIC_GROUPS.get(topic, ())。
            words = SEMANTIC_GROUPS.get(topic, ())
            # 更新 topic_hits 的累計值或組合值
            topic_hits += sum(1 for w in words if w in text)
        # 設定 星級評分：float(row.get("average_rating") or 0)。
        rating = float(row.get("average_rating") or 0)
        # 依分數排序，讓較符合需求的房型排前面。
        return (-(exact_boost + topic_hits), -rating if "高評分" in prefs else 0, float(row["base_price"]), -rating)

    # 設定 results：[]。
    results = []
    # 只保留前幾個建議，不把所有房型都塞給使用者。
    for row in sorted(rows, key=score)[:3]:
        # 設定 文字內容：haystack(row)。
        text = haystack(row)
        # 設定 hit_labels：[t for t in topics if any(w in text for w in SEMANTIC_GROUPS.get(t, ()))]。
        hit_labels = [t for t in topics if any(w in text for w in SEMANTIC_GROUPS.get(t, ()))]
        # 推薦理由根據找到的房型描述整理，不憑空補設備。
        if hit_labels:
            why = f"此房型在「{'、'.join(hit_labels)}」表現突出：{row.get('lighting_note') or row.get('window_view') or row.get('description')}"
        # 前一個條件不成立時，繼續檢查：not strict_budget_matched。
        elif not strict_budget_matched:
            # 設定 why："雖高於原訂預算，但為所選日期目前有空房且最接近預算的實惠選擇。"。
            why = "雖高於原訂預算，但為所選日期目前有空房且最接近預算的實惠選擇。"
        # 前一個條件不成立時，繼續檢查："便宜" in prefs。
        elif "便宜" in prefs:
            # 設定 why："符合入住條件，且每晚房價在可選房型中相當實惠。"。
            why = "符合入住條件，且每晚房價在可選房型中相當實惠。"
        # 前面條件不成立時，執行這個分支。
        else:
            why = f"符合入住人數與日期，{row.get('window_view') or row.get('description') or ''}"
        # 將這筆資料加入清單：results.append(dict(row, reason=why[:120]))。
        results.append(dict(row, reason=why[:120]))
    # 將結果回傳給呼叫端：results。
    return results


# 定義 _budget_prefix 函式，供其他地方呼叫。
def _budget_prefix(params: dict, rows: list[dict]) -> str:
    # 設定 min_price：min(int(r["base_price"]) for r in rows) if rows else 0。
    min_price = min(int(r["base_price"]) for r in rows) if rows else 0
    # 檢查條件是否成立：params.get("nightly_budget") is not None。
    if params.get("nightly_budget") is not None:
        return f"您設定的預算（每晚 NT$ {int(params['nightly_budget']):,}）低於目前最平價空房（NT$ {min_price:,}／晚）；"
    # 檢查條件是否成立：params.get("total_budget") is not None。
    if params.get("total_budget") is not None:
        return f"您設定的預算（總預算 NT$ {int(params['total_budget']):,}）低於目前最平價空房（NT$ {min_price:,}／晚）；"
    # 將結果回傳給呼叫端：""。
    return ""


# 把查房、自然語言解析、模型與本地備援集中在同一個 Service。
class ConciergeService:
    # 定義 __init__ 函式，供其他地方呼叫。
    def __init__(self, catalog_repo, rate_limiter, llm_adapter=None, *, llm_mode: str = "semantic"):
        # 設定房型查詢物件。
        self.catalog = catalog_repo
        # 設定 rate_limiter。
        self.rate_limiter = rate_limiter
        # 設定 llm_adapter。
        self.llm = llm_adapter
        # 設定 llm_mode。
        self.llm_mode = llm_mode

    # 開始處理一筆 AI 推薦請求。
    def recommend(self, payload: dict) -> dict:
        # 檢查條件是否成立：not isinstance(payload, dict)。
        if not isinstance(payload, dict):
            # 拋出例外，中止目前流程：DomainError("請提供住宿需求及日期。")。
            raise DomainError("請提供住宿需求及日期。")
        # 設定 文字內容：payload.get("text", "")。
        text = payload.get("text", "")
        # 先跑 Layer 1（不耗限流配額、0 LLM Token）
        # 呼叫 HotelDomainGuardrailSpec.validate_and_sanitize，執行這一步操作。
        HotelDomainGuardrailSpec.validate_and_sanitize(text)

        # 若前端沒有提供完整限制，使用解析後的預設值。
        default_guests = _normalize_default_guests(payload.get("guests"))
        # 設定 base_period：StayPeriod.parse(payload.get("check_in", ""), payload.get("check_out", ""))。
        base_period = StayPeriod.parse(payload.get("check_in", ""), payload.get("check_out", ""))
        # 設定 needs：parse_concierge_needs(text, base_period.nights, default_guests=default_guests)。
        needs = parse_concierge_needs(text, base_period.nights, default_guests=default_guests)

        # 統一實際採用的住宿日期，讓推薦與訂房查詢一致。
        resolved_period = StayPeriod(
            # 設定 入住日：base_period.check_in。
            check_in=base_period.check_in,
            # 設定 退房日：base_period.check_in + timedelta(days=needs["resolved_nights"])。
            check_out=base_period.check_in + timedelta(days=needs["resolved_nights"]),
        )
        # 設定 查詢參數：{。
        params = {
            # 提供這一步所需的參數、值或運算式：**needs,。
            **needs,
            "nights": resolved_period.nights,
            "check_in": resolved_period.check_in.isoformat(),
            "check_out": resolved_period.check_out.isoformat(),
        }

        # 先在資料庫套用硬性條件（日期、人數、預算），再進行語意排序。
        strict_rows = self.catalog.search_available_room_types(
            # 提供 resolved_period 這項匯入名稱、參數或資料值。
            resolved_period,
            params["guests"],
            params["nightly_budget"],
            params["total_budget"],
        )
        # 設定 strict_budget_matched：True。
        strict_budget_matched = True
        # 設定 查詢資料列：strict_rows。
        rows = strict_rows
        # 完全沒有符合條件的房型時才考慮放寬條件。
        if not rows:
            # 設定 alt_rows：self.catalog.search_available_alternatives(resolved_period, params["guests"])。
            alt_rows = self.catalog.search_available_alternatives(resolved_period, params["guests"])
            # 檢查條件是否成立：alt_rows。
            if alt_rows:
                # 設定 查詢資料列：alt_rows。
                rows = alt_rows
                # 設定 strict_budget_matched：False。
                strict_budget_matched = False

        # 設定外部模型 API 的網址。
        base_url = getattr(self.llm, "base_url", "https://api.groq.com/openai/v1") if self.llm else "https://api.groq.com/openai/v1"
        # 設定 provider：provider_label(base_url)。
        provider = provider_label(base_url)
        # 設定 prefix："" if strict_budget_matched else _budget_prefix(params, rows)。
        prefix = "" if strict_budget_matched else _budget_prefix(params, rows)
        # 設定 目前模式："為您精選的理想房型"。
        mode = "為您精選的理想房型"
        note = f"{prefix}已依據您的住宿偏好與即時空房為您挑選合適房型。"
        # 設定 results：None。
        results = None

        # 只有查得到候選房型且模型可用，才呼叫外部 AI。
        if rows and self.llm is not None and self.llm_mode == "semantic":
            # 檢查條件是否成立：not self.rate_limiter.allow("global_llm")。
            if not self.rate_limiter.allow("global_llm"):
                note = f"{prefix}目前查詢較為踴躍，已先為您依條件挑選最合適的即時空房。"
            # 前面條件不成立時，執行這個分支。
            else:
                # 記錄候選資料快照，後面重新查房時可以比對。
                original_snapshot = [(r["type_id"], int(r["base_price"]), int(r["available_count"])) for r in rows]
                # 嘗試執行這段可能發生錯誤的操作。
                try:
                    # 模型接收的是整理過的真實房型資料，不會直接操作資料庫。
                    picks, summary, used_model = self.llm.rank_and_explain(
                        # 設定 needs["sanitized_query"]。
                        sanitized_query=needs["sanitized_query"],
                        # 設定查詢資料列。
                        rooms=rows,
                        # 設定查詢參數。
                        params=params,
                        # 設定 strict_budget_matched。
                        strict_budget_matched=strict_budget_matched,
                    )
                    # Layer 3：回應後二次查詢 DB 核對價格與房況是否異動
                    # 模型回覆後再向資料庫查一次，避免推薦已失去空房的房型。
                    refreshed = (
                        # 呼叫 self.catalog.search_available_room_types，執行這一步操作。
                        self.catalog.search_available_room_types(
                            # 提供這一步所需的參數、值或運算式：resolved_period, params["guests"], params["nightly_budget"], params["total_budget"]。
                            resolved_period, params["guests"], params["nightly_budget"], params["total_budget"]
                        )
                        # 檢查條件是否成立：strict_budget_matched。
                        if strict_budget_matched
                        # 提供這一步所需的參數、值或運算式：else self.catalog.search_available_alternatives(resolved_period, params["guests"])。
                        else self.catalog.search_available_alternatives(resolved_period, params["guests"])
                    )
                    # 確認重新查詢後的候選資料是否仍可用。
                    refreshed_snapshot = [(r["type_id"], int(r["base_price"]), int(r["available_count"])) for r in refreshed]
                    # 檢查條件是否成立：refreshed_snapshot != original_snapshot。
                    if refreshed_snapshot != original_snapshot:
                        # 設定 查詢資料列：refreshed。
                        rows = refreshed
                        # 拋出例外，中止目前流程：ValueError("房況已變更")。
                        raise ValueError("房況已變更")

                    # 只接受資料庫內實際存在的候選房型 ID。
                    row_map = {r["type_id"]: r for r in refreshed}
                    # 設定 fallback_map：{。
                    fallback_map = {
                        # 提供這一步所需的參數、值或運算式：r["type_id"]: r["reason"]。
                        r["type_id"]: r["reason"]
                        # 逐一處理迴圈中的項目：r in local_semantic_rank(refreshed, params, strict_budget_matched)。
                        for r in local_semantic_rank(refreshed, params, strict_budget_matched)
                    }
                    # 把通過檢查的推薦原因整理成前端需要的格式。
                    results = []
                    # 逐一處理迴圈中的項目：p in picks。
                    for p in picks:
                        item = dict(row_map[p["type_id"]])
                        item["reason"] = p["reason"] or fallback_map.get(p["type_id"]) or (item.get("lighting_note") or item.get("description") or "")
                        results.append(item)
                    mode = f"AI 智慧推薦（{provider}）"
                    # 檢查條件是否成立：strict_budget_matched。
                    if strict_budget_matched:
                        # 設定 note：summary or "已為您比對即時空房與房型特色，房價與可訂間數皆與飯店系統同步。"。
                        note = summary or "已為您比對即時空房與房型特色，房價與可訂間數皆與飯店系統同步。"
                    # 前面條件不成立時，執行這個分支。
                    else:
                        note = f"{prefix}{summary or '以下為您挑選目前最接近預算的即時空房：'}"
                # 模型失敗不能讓整個頁面失效，改走本地備援。
                except OffTopicQueryError:
                    # 提供這一步所需的參數、值或運算式：raise。
                    raise
                # 遇到指定例外時執行錯誤處理：openai.RateLimitError。
                except openai.RateLimitError:
                    note = f"{prefix}目前諮詢人數較多，已先依您的條件精選合適的即時空房。"
                # 遇到指定例外時執行錯誤處理：(openai.APITimeoutError, openai.APIConnectionError)。
                except (openai.APITimeoutError, openai.APIConnectionError):
                    note = f"{prefix}智慧管家暫時忙碌中，已先依您的條件精選合適的即時空房。"
                # 遇到指定例外時執行錯誤處理：openai.OpenAIError。
                except openai.OpenAIError:
                    note = f"{prefix}智慧管家暫時忙碌中，已先依您的條件精選合適的即時空房。"
                # 遇到指定例外時執行錯誤處理：(ValueError, KeyError, TypeError, AttributeError)。
                except (ValueError, KeyError, TypeError, AttributeError):
                    note = f"{prefix}房況剛剛更新，已重新為您核對並挑選最新可訂房型。"
        # 前一個條件不成立時，繼續檢查：not rows。
        elif not rows:
            # 設定 note："所選日期目前全館已無空房，建議調整入住日期。"。
            note = "所選日期目前全館已無空房，建議調整入住日期。"

        # 使用本地排序產生推薦結果。
        if results is None:
            # 設定 results：local_semantic_rank(rows, params, strict_budget_matched)。
            results = local_semantic_rank(rows, params, strict_budget_matched)

        # 將推薦內容與實際採用的條件一起回傳前端。
        return {
            # 目前模式。
            "mode": mode,
            # 提示訊息。
            "message": note,
            # provider。
            "provider": provider,
            # 房間清單。
            "rooms": results,
            #  conditions。
            "conditions": {
                # 入住人數。
                "guests": params["guests"],
                # 住宿晚數。
                "nights": params["nights"],
                # 入住日。
                "check_in": params["check_in"],
                # 退房日。
                "check_out": params["check_out"],
                # 每晚預算上限。
                "nightly_budget": float(params["nightly_budget"]) if params["nightly_budget"] is not None else None,
                # 總預算。
                "total_budget": float(params["total_budget"]) if params["total_budget"] is not None else None,
                # 使用者偏好。
                "preferences": params["preferences"],
                # strict_budget_matched。
                "strict_budget_matched": strict_budget_matched,
            },
        }

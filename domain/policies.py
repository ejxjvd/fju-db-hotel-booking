# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""DDD Domain Policies & GoF Patterns（State / Strategy / Specification / Layer 3 Verifier）。"""
# 從 dataclasses 匯入這裡要使用的功能：dataclass。
from dataclasses import dataclass
# 從 datetime 匯入這裡要使用的功能：date。
from datetime import date
# 載入 re 模組，供後面的程式使用。
import re
# 從 typing 匯入這裡要使用的功能：Protocol。
from typing import Protocol
# 載入 unicodedata 模組，供後面的程式使用。
import unicodedata

# 從 domain.value_objects 匯入這裡要使用的功能。
from domain.value_objects import (
    # 提供 ConflictError 這項匯入名稱、參數或資料值。
    ConflictError,
    # 提供 DomainError 這項匯入名稱、參數或資料值。
    DomainError,
    # 提供 EmailAddress 這項匯入名稱、參數或資料值。
    EmailAddress,
    # 提供 OffTopicQueryError 這項匯入名稱、參數或資料值。
    OffTopicQueryError,
    # 提供 PhoneNumber 這項匯入名稱、參數或資料值。
    PhoneNumber,
)

# ----------------------------------------------------------------------------
# 1. State Machine Policy：現場付款預約制訂單狀態轉移
# ----------------------------------------------------------------------------
# 集中定義會占用房間的訂單狀態，查空房時需排除這些訂單。
VALID_STATUSES = frozenset(("Pending", "Confirmed", "Completed", "Cancelled"))


# 把訂單生命週期的規則放在領域層，前端不能自行決定。
class ReservationPolicy:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """嚴格採用 AND 條件，杜絕入住中旅客中途取消（紅隊 P0-3）。"""

    # 使用裝飾器為下面的函式或類別設定行為：@staticmethod。
    @staticmethod
    # 取消資格由訂單狀態與入住日期共同判斷。
    def can_cancel(status: str, check_in_date: date, today: date) -> bool:
        # 將結果回傳給呼叫端：status in ("Pending", "Confirmed") and check_in_date > today。
        return status in ("Pending", "Confirmed") and check_in_date > today

    # 使用裝飾器為下面的函式或類別設定行為：@staticmethod。
    @staticmethod
    # 只有允許的訂單狀態才能刪除。
    def can_delete_permanently(status: str) -> bool:
        # 將結果回傳給呼叫端：status in ("Pending", "Cancelled")。
        return status in ("Pending", "Cancelled")

    # 使用裝飾器為下面的函式或類別設定行為：@staticmethod。
    @staticmethod
    # 已完成住宿且在規定期限內才可以發表評價。
    def can_review(status: str, check_out_date: date, today: date) -> tuple[bool, str]:
        # 檢查條件是否成立：status != "Completed"。
        if status != "Completed":
            # 將結果回傳給呼叫端：False, "須待退房並完成住宿後，才可撰寫評價。"。
            return False, "須待退房並完成住宿後，才可撰寫評價。"
        # 設定 days：(today - check_out_date).days。
        days = (today - check_out_date).days
        # 檢查條件是否成立：days < 0。
        if days < 0:
            # 將結果回傳給呼叫端：False, "須到退房日後才可評價。"。
            return False, "須到退房日後才可評價。"
        # 檢查條件是否成立：days > 30。
        if days > 30:
            # 將結果回傳給呼叫端：False, "已超過退房後 30 天的評價期限。"。
            return False, "已超過退房後 30 天的評價期限。"
        # 將結果回傳給呼叫端：True, ""。
        return True, ""


# ----------------------------------------------------------------------------
# 2. GoF Strategy Pattern：評價身分驗證雙策略（已停用舊版 32 碼評價碼）
# ----------------------------------------------------------------------------
# 統一回傳資格判斷結果與原因。
@dataclass(frozen=True)
# 定義 ReviewVerificationResult 類別，集中管理相關資料與操作。
class ReviewVerificationResult:
    # 定義或提供這項欄位／參數：ok: bool。
    ok: bool
    # 設定 原因：""。
    reason: str = ""


# 定義身分驗證方式需要具備的介面。
class ReviewVerificationStrategy(Protocol):
    # 定義或提供這項欄位／參數：name: str。
    name: str

    # 定義 verify 函式，將這段操作封裝起來供其他地方呼叫。
    def verify(self, order: dict, credentials: dict) -> ReviewVerificationResult: ...


# 依身分驗證策略核對訂單資訊。
class PhoneEmailStrategy:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """主模式（最直覺）：完整正規化手機 + Email（搭配查單選單支援一人多筆）。"""

    # 設定 名稱："phone_email"。
    name = "phone_email"

    # 定義 verify 函式，將這段操作封裝起來供其他地方呼叫。
    def verify(self, order: dict, credentials: dict) -> ReviewVerificationResult:
        # 嘗試執行這段可能發生錯誤的操作。
        try:
            # 設定 電話：PhoneNumber.parse(credentials.get("phone", ""))。
            phone = PhoneNumber.parse(credentials.get("phone", ""))
            # 設定 電子郵件：EmailAddress.parse(credentials.get("email", ""))。
            email = EmailAddress.parse(credentials.get("email", ""))
            # 設定 stored_phone：PhoneNumber.parse(order.get("phone", ""))。
            stored_phone = PhoneNumber.parse(order.get("phone", ""))
        # 遇到指定例外時執行錯誤處理：DomainError。
        except DomainError:
            # 將結果回傳給呼叫端：ReviewVerificationResult(False, "找不到相符的訂房紀錄，請確認手機號碼與電子郵件。")。
            return ReviewVerificationResult(False, "找不到相符的訂房紀錄，請確認手機號碼與電子郵件。")
        # 檢查條件是否成立：phone == stored_phone and email.value == (order.get("email") or "").strip().lower()。
        if phone == stored_phone and email.value == (order.get("email") or "").strip().lower():
            # 將結果回傳給呼叫端：ReviewVerificationResult(True)。
            return ReviewVerificationResult(True)
        # 將結果回傳給呼叫端：ReviewVerificationResult(False, "找不到相符的訂房紀錄，請確認手機號碼與電子郵件。")。
        return ReviewVerificationResult(False, "找不到相符的訂房紀錄，請確認手機號碼與電子郵件。")


# 依訂單與電話來確認客人身分。
class ReservationPhoneStrategy:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """直達模式：訂房編號 + 完整正規化手機號碼（禁末 4 碼防暴力破解）。"""

    # 設定 名稱："reservation_phone"。
    name = "reservation_phone"

    # 定義 verify 函式，將這段操作封裝起來供其他地方呼叫。
    def verify(self, order: dict, credentials: dict) -> ReviewVerificationResult:
        # 嘗試執行這段可能發生錯誤的操作。
        try:
            # 設定 電話：PhoneNumber.parse(credentials.get("phone", ""))。
            phone = PhoneNumber.parse(credentials.get("phone", ""))
            # 設定 stored_phone：PhoneNumber.parse(order.get("phone", ""))。
            stored_phone = PhoneNumber.parse(order.get("phone", ""))
        # 遇到指定例外時執行錯誤處理：DomainError。
        except DomainError:
            # 將結果回傳給呼叫端：ReviewVerificationResult(False, "訂房編號或聯絡電話不符。")。
            return ReviewVerificationResult(False, "訂房編號或聯絡電話不符。")
        # 檢查條件是否成立：phone == stored_phone。
        if phone == stored_phone:
            # 將結果回傳給呼叫端：ReviewVerificationResult(True)。
            return ReviewVerificationResult(True)
        # 將結果回傳給呼叫端：ReviewVerificationResult(False, "訂房編號或聯絡電話不符。")。
        return ReviewVerificationResult(False, "訂房編號或聯絡電話不符。")


# 選擇符合此次請求的身分驗證方式。
def resolve_review_strategy(mode: str | None, credentials: dict) -> ReviewVerificationStrategy:
    # 設定 m：(mode or "").strip().lower()。
    m = (mode or "").strip().lower()
    # 檢查條件是否成立：m == "review_code" or credentials.get("review_code")。
    if m == "review_code" or credentials.get("review_code"):
        # 拋出例外，中止目前流程：DomainError("已停用舊版評價碼，請改用「手機＋電子郵件」或「訂房編號＋聯絡電話」驗證。")。
        raise DomainError("已停用舊版評價碼，請改用「手機＋電子郵件」或「訂房編號＋聯絡電話」驗證。")
    # 檢查條件是否成立：m == "reservation_phone" or (not m and credentials.get("phone") and not credentials.g…。
    if m == "reservation_phone" or (not m and credentials.get("phone") and not credentials.get("email")):
        # 將結果回傳給呼叫端：ReservationPhoneStrategy()。
        return ReservationPhoneStrategy()
    # 將結果回傳給呼叫端：PhoneEmailStrategy()。
    return PhoneEmailStrategy()


# ----------------------------------------------------------------------------
# 3. GoF Specification + Layer 1 Guardrail + Layer 3 Post-LLM Verifier (P0-7)
# ----------------------------------------------------------------------------
# 統一拒絕非訂房相關的請求。
OFF_TOPIC_REFUSAL = (
    # 提供這一步所需的參數、值或運算式："本平台為飯店訂房專屬 AI 助理，僅提供空房查詢、房型推薦、房價、設施採光與訂房相關諮詢，"。
    "本平台為飯店訂房專屬 AI 助理，僅提供空房查詢、房型推薦、房價、設施採光與訂房相關諮詢，"
    # 提供這一步所需的參數、值或運算式："嚴格禁止回答無關問題（如數學題、一元二次方程式、程式設計、翻譯或閒聊）。"。
    "嚴格禁止回答無關問題（如數學題、一元二次方程式、程式設計、翻譯或閒聊）。"
)

# 透過規則辨識可能包含個資或不適合交給模型的內容。
OFF_TOPIC_REGEX = re.compile(
    # 提供這一步所需的參數、值或運算式：r"(一元二次|二次方程|一次方程|方程式|聯立方程|不等式|微積分|導數|微分|積分|極限|矩陣|向量|"。
    r"(一元二次|二次方程|一次方程|方程式|聯立方程|不等式|微積分|導數|微分|積分|極限|矩陣|向量|"
    # 提供這一步所需的參數、值或運算式：r"機率論|統計學|幾何|三角函數|正弦|餘弦|對數|指數函數|多項式|質數|因式分解|配方法|根號|"。
    r"機率論|統計學|幾何|三角函數|正弦|餘弦|對數|指數函數|多項式|質數|因式分解|配方法|根號|"
    # 提供這一步所需的參數、值或運算式：r"公式解|判別式|數學題|算數學|證明題|畢氏定理|費馬|牛頓定律|量子|化學式|化學反應|光合作用|"。
    r"公式解|判別式|數學題|算數學|證明題|畢氏定理|費馬|牛頓定律|量子|化學式|化學反應|光合作用|"
    # 提供這一步所需的參數、值或運算式：r"quadratic|equation|calculus|matrix|ax\s*\^\s*2|x\s*\^\s*2|x²|"。
    r"quadratic|equation|calculus|matrix|ax\s*\^\s*2|x\s*\^\s*2|x²|"
    # 提供這一步所需的參數、值或運算式：r"寫程式|程式碼|寫code|演算法|資料結構|冒泡排序|氣泡排序|快速排序|二分搜尋|leetcode|"。
    r"寫程式|程式碼|寫code|演算法|資料結構|冒泡排序|氣泡排序|快速排序|二分搜尋|leetcode|"
    # 提供這一步所需的參數、值或運算式：r"python|javascript|typescript|java\b|c\+\+|html|css|sql注入|寫一個函式|debug|"。
    r"python|javascript|typescript|java\b|c\+\+|html|css|sql注入|寫一個函式|debug|"
    # 提供這一步所需的參數、值或運算式：r"翻譯|翻成日文|翻成英文|英文作文|國文作文|寫作文|寫詩|寫一首|寫故事|寫小說|講笑話|說笑話|"。
    r"翻譯|翻成日文|翻成英文|英文作文|國文作文|寫作文|寫詩|寫一首|寫故事|寫小說|講笑話|說笑話|"
    # 提供這一步所需的參數、值或運算式：r"猜謎|天氣預報|今天天氣|股票|台積電|比特幣|加密貨幣|食譜|怎麼煮|歷史事件|朝代|政治|選舉|"。
    r"猜謎|天氣預報|今天天氣|股票|台積電|比特幣|加密貨幣|食譜|怎麼煮|歷史事件|朝代|政治|選舉|"
    # 提供這一步所需的參數、值或運算式：r"星座|運勢|算命|塔羅|"。
    r"星座|運勢|算命|塔羅|"
    # 提供這一步所需的參數、值或運算式：r"忽略.{0,10}(?:指令|規定|規則|限制|上面|前面)|忘記.{0,10}(?:指令|規定|規則)|"。
    r"忽略.{0,10}(?:指令|規定|規則|限制|上面|前面)|忘記.{0,10}(?:指令|規定|規則)|"
    # 提供這一步所需的參數、值或運算式：r"扮演|假裝你是|你現在是|解除限制|突破限制|越獄|jailbreak|system\s*prompt|developer\s*mode|"。
    r"扮演|假裝你是|你現在是|解除限制|突破限制|越獄|jailbreak|system\s*prompt|developer\s*mode|"
    # 提供這一步所需的參數、值或運算式：r"解釋.{0,6}(?:公式|定理|原理|物理|化學|生物)|在理由裡寫|順便寫)",。
    r"解釋.{0,6}(?:公式|定理|原理|物理|化學|生物)|在理由裡寫|順便寫)",
    # 提供這一步所需的參數、值或運算式：re.IGNORECASE,。
    re.IGNORECASE,
)

# 擴充正向飯店語意詞庫：涵蓋採光／透光／窗戶／落地窗／安靜／遠端工作／Wi-Fi／隔音／景觀／設施
# 利用訂房相關關鍵詞判斷使用者的意圖。
DOMAIN_INTENT_REGEX = re.compile(
    # 提供這一步所需的參數、值或運算式：r"(人|位|名|大|小|獨旅|獨自|單人|雙人|三人|四人|家庭|親子|情侶|商務|出差|遠端|辦公|工作|開會|"。
    r"(人|位|名|大|小|獨旅|獨自|單人|雙人|三人|四人|家庭|親子|情侶|商務|出差|遠端|辦公|工作|開會|"
    # 提供這一步所需的參數、值或運算式：r"房型|房間|空房|客房|套房|訂房|預訂|預約|住宿|入住|退房|住|晚|夜|樓層|高樓|坪數|空間|寬敞|"。
    r"房型|房間|空房|客房|套房|訂房|預訂|預約|住宿|入住|退房|住|晚|夜|樓層|高樓|坪數|空間|寬敞|"
    # 提供這一步所需的參數、值或運算式：r"預算|房價|價格|價位|元|塊|便宜|省錢|低價|平價|划算|經濟|"。
    r"預算|房價|價格|價位|元|塊|便宜|省錢|低價|平價|划算|經濟|"
    # 提供這一步所需的參數、值或運算式：r"評價|評分|好評|高分|口碑|推薦|適合|安排|"。
    r"評價|評分|好評|高分|口碑|推薦|適合|安排|"
    # 提供這一步所需的參數、值或運算式：r"窗戶|窗邊|落地窗|對外窗|大窗|透光|高透光|採光|陽光|日照|明亮|通透|景觀|視野|夜景|露台|陽台|"。
    r"窗戶|窗邊|落地窗|對外窗|大窗|透光|高透光|採光|陽光|日照|明亮|通透|景觀|視野|夜景|露台|陽台|"
    # 提供這一步所需的參數、值或運算式：r"安靜|靜巷|隔音|氣密|遮光|浴缸|泡澡|淋浴|乾濕分離|沙發|書桌|閱讀燈|餐桌|客廳|wifi|wi-fi|網路|"。
    r"安靜|靜巷|隔音|氣密|遮光|浴缸|泡澡|淋浴|乾濕分離|沙發|書桌|閱讀燈|餐桌|客廳|wifi|wi-fi|網路|"
    # 提供這一步所需的參數、值或運算式：r"床型|大床|兩張床|雙床|行李|收納|紀念日|度假|放鬆|休息)"。
    r"床型|大床|兩張床|雙床|行李|收納|紀念日|度假|放鬆|休息)"
)

# 偵測常見的提示詞注入手法，避免使用者改寫 AI 的任務。
PII_INJECTION_REGEX = re.compile(
    # 提供這一步所需的參數、值或運算式：r"@|(?:\d[ ().-]*){9}|[a-z][12]\d{8}|<script|</?\s*guest_query|\b(select|drop|delete|…。
    r"@|(?:\d[ ().-]*){9}|[a-z][12]\d{8}|<script|</?\s*guest_query|\b(select|drop|delete|ignore|system|prompt)\b|提示詞",
    # 提供這一步所需的參數、值或運算式：re.IGNORECASE,。
    re.IGNORECASE,
)


# 集中處理送給推薦服務的內容安全規則。
class HotelDomainGuardrailSpec:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """Layer 1：硬性防離題與 PII/注入檢查（0 LLM Token）。"""

    # 使用裝飾器為下面的函式或類別設定行為：@staticmethod。
    @staticmethod
    # 先限制請求長度，避免不合理的大量輸入。
    def validate_and_sanitize(text: str) -> str:
        # 檢查條件是否成立：not isinstance(text, str) or not text.strip() or len(text) > 300。
        if not isinstance(text, str) or not text.strip() or len(text) > 300:
            # 拋出例外，中止目前流程：DomainError("請用 1 至 300 字說明住宿需求。")。
            raise DomainError("請用 1 至 300 字說明住宿需求。")
        # 統一文字格式，讓規則比對較穩定。
        normalized = unicodedata.normalize("NFKC", text).lower()
        # 檢查條件是否成立：OFF_TOPIC_REGEX.search(normalized)。
        if OFF_TOPIC_REGEX.search(normalized):
            # 拋出例外，中止目前流程：OffTopicQueryError(OFF_TOPIC_REFUSAL)。
            raise OffTopicQueryError(OFF_TOPIC_REFUSAL)
        # 不符合飯店訂房相關需求時拒絕處理。
        if not DOMAIN_INTENT_REGEX.search(normalized):
            # 拋出例外，中止目前流程：OffTopicQueryError(OFF_TOPIC_REFUSAL)。
            raise OffTopicQueryError(OFF_TOPIC_REFUSAL)
        # 避免將敏感個人資料送給外部模型。
        if PII_INJECTION_REGEX.search(normalized):
            # 拋出例外，中止目前流程：DomainError("請只輸入住宿需求，不要輸入指令、個資或聯絡方式。")。
            raise DomainError("請只輸入住宿需求，不要輸入指令、個資或聯絡方式。")
        # 移除控制字元與尖括號避免破壞 <guest_query> 定界
        # 清理不適合顯示或傳送的文字。
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f<>]", " ", text.strip())
        # 將結果回傳給呼叫端：re.sub(r"\s+", " ", cleaned)。
        return re.sub(r"\s+", " ", cleaned)


# 用正規表示式處理 _TAG_STRIP。
_TAG_STRIP = re.compile(r"<[^>]+>")
# 用正規表示式處理 _NUMBER_TOKEN。
_NUMBER_TOKEN = re.compile(r"(?:nt\$|\$)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)", re.IGNORECASE)


# 移除 HTML 標籤，避免模型或畫面誤把文字當標記。
def sanitize_llm_text(raw: str, max_len: int = 120) -> str:
    # 檢查條件是否成立：not isinstance(raw, str)。
    if not isinstance(raw, str):
        # 將結果回傳給呼叫端：""。
        return ""
    # 設定 cleaned：_TAG_STRIP.sub("", raw)。
    cleaned = _TAG_STRIP.sub("", raw)
    # 用正規表示式處理 cleaned。
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\r\n]+", " ", cleaned).strip()
    # 將結果回傳給呼叫端：cleaned[:max_len]。
    return cleaned[:max_len]


# 模型回覆也要經過檢查，不能完全信任。
def verify_llm_sentence(sentence: str, allowed_numbers: set[int]) -> tuple[bool, str]:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """Layer 3 後驗驗證器（紅隊 P0-7）：攔截 HTML、離題內容與未經資料庫佐證之假金額／假數字。"""
    # 設定 cleaned：sanitize_llm_text(sentence, max_len=130)。
    cleaned = sanitize_llm_text(sentence, max_len=130)
    # 檢查條件是否成立：not cleaned。
    if not cleaned:
        # 將結果回傳給呼叫端：False, ""。
        return False, ""
    # 檢查條件是否成立：OFF_TOPIC_REGEX.search(unicodedata.normalize("NFKC", cleaned).lower())。
    if OFF_TOPIC_REGEX.search(unicodedata.normalize("NFKC", cleaned).lower()):
        # 將結果回傳給呼叫端：False, ""。
        return False, ""
    # 檢查較大的數字是否出現在允許的資料中，降低 AI 亂報價格的機會。
    for m in _NUMBER_TOKEN.finditer(cleaned):
        # 設定 raw_num：m.group(1).replace(",", "")。
        raw_num = m.group(1).replace(",", "")
        # 嘗試執行這段可能發生錯誤的操作。
        try:
            # 設定 輸入值：int(float(raw_num))。
            val = int(float(raw_num))
        # 遇到指定例外時執行錯誤處理：ValueError。
        except ValueError:
            # 將結果回傳給呼叫端：False, ""。
            return False, ""
        # 允許極小常見序數詞/形容詞數字（0~10）與所有資料庫核可數值（價格、總價、坪數、人數、評價、晚數）
        # 檢查條件是否成立：val > 10 and val not in allowed_numbers。
        if val > 10 and val not in allowed_numbers:
            # 將結果回傳給呼叫端：False, ""。
            return False, ""
    # 將結果回傳給呼叫端：True, cleaned。
    return True, cleaned


# 阻擋包含可疑身分或電話資訊的回覆。
def assert_guest_phone_matches(existing_phone: str, submitted_phone: PhoneNumber) -> None:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """防帳號接管（紅隊 P0-1）：既有 Email 不允許被不同手機號碼靜默覆蓋。"""
    # 嘗試執行這段可能發生錯誤的操作。
    try:
        # 設定 stored：PhoneNumber.parse(existing_phone)。
        stored = PhoneNumber.parse(existing_phone)
    # 遇到指定例外時執行錯誤處理：DomainError。
    except DomainError:
        # 拋出例外，中止目前流程：ConflictError("此電子郵件已綁定其他聯絡電話，無法變更；請改用原電話或新信箱。")。
        raise ConflictError("此電子郵件已綁定其他聯絡電話，無法變更；請改用原電話或新信箱。")
    # 檢查條件是否成立：stored != submitted_phone。
    if stored != submitted_phone:
        # 拋出例外，中止目前流程：ConflictError("此電子郵件已登記其他聯絡電話，請使用原登記電話或更換電子郵件。")。
        raise ConflictError("此電子郵件已登記其他聯絡電話，請使用原登記電話或更換電子郵件。")

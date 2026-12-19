"""DDD Domain Policies & GoF Patterns（State / Strategy / Specification / Layer 3 Verifier）。"""
from dataclasses import dataclass
from datetime import date
import re
from typing import Protocol
import unicodedata

from domain.value_objects import (
    ConflictError,
    DomainError,
    EmailAddress,
    OffTopicQueryError,
    PhoneNumber,
)

# ----------------------------------------------------------------------------
# 1. State Machine Policy：現場付款預約制訂單狀態轉移
# ----------------------------------------------------------------------------
VALID_STATUSES = frozenset(("Pending", "Confirmed", "Completed", "Cancelled"))


class ReservationPolicy:
    """嚴格採用 AND 條件，杜絕入住中旅客中途取消（紅隊 P0-3）。"""

    @staticmethod
    def can_cancel(status: str, check_in_date: date, today: date) -> bool:
        return status in ("Pending", "Confirmed") and check_in_date > today

    @staticmethod
    def can_delete_permanently(status: str) -> bool:
        return status in ("Pending", "Cancelled")

    @staticmethod
    def can_review(status: str, check_out_date: date, today: date) -> tuple[bool, str]:
        if status != "Completed":
            return False, "須待退房並完成住宿後，才可撰寫評價。"
        days = (today - check_out_date).days
        if days < 0:
            return False, "須到退房日後才可評價。"
        if days > 30:
            return False, "已超過退房後 30 天的評價期限。"
        return True, ""


# ----------------------------------------------------------------------------
# 2. GoF Strategy Pattern：評價身分驗證三策略（Issue #2 + P0-6）
# ----------------------------------------------------------------------------
@dataclass(frozen=True)
class ReviewVerificationResult:
    ok: bool
    reason: str = ""


class ReviewVerificationStrategy(Protocol):
    name: str

    def verify(self, order: dict, credentials: dict, legacy_code_fn) -> ReviewVerificationResult: ...


class PhoneEmailStrategy:
    """主模式（最直覺）：完整正規化手機 + Email（搭配查單選單支援一人多筆）。"""

    name = "phone_email"

    def verify(self, order: dict, credentials: dict, legacy_code_fn) -> ReviewVerificationResult:
        try:
            phone = PhoneNumber.parse(credentials.get("phone", ""))
            email = EmailAddress.parse(credentials.get("email", ""))
            stored_phone = PhoneNumber.parse(order.get("phone", ""))
        except DomainError:
            return ReviewVerificationResult(False, "找不到相符的訂房紀錄，請確認手機號碼與電子郵件。")
        if phone == stored_phone and email.value == (order.get("email") or "").strip().lower():
            return ReviewVerificationResult(True)
        return ReviewVerificationResult(False, "找不到相符的訂房紀錄，請確認手機號碼與電子郵件。")


class ReservationPhoneStrategy:
    """直達模式：訂房編號 + 完整正規化手機號碼（禁末 4 碼防暴力破解）。"""

    name = "reservation_phone"

    def verify(self, order: dict, credentials: dict, legacy_code_fn) -> ReviewVerificationResult:
        try:
            phone = PhoneNumber.parse(credentials.get("phone", ""))
            stored_phone = PhoneNumber.parse(order.get("phone", ""))
        except DomainError:
            return ReviewVerificationResult(False, "訂房編號或聯絡電話不符。")
        if phone == stored_phone:
            return ReviewVerificationResult(True)
        return ReviewVerificationResult(False, "訂房編號或聯絡電話不符。")


class LegacyCodeStrategy:
    """向後相容模式：訂房編號 + 32 碼 HMAC 專屬評價碼。"""

    name = "review_code"

    def verify(self, order: dict, credentials: dict, legacy_code_fn) -> ReviewVerificationResult:
        import hmac

        code = credentials.get("review_code", "")
        if not isinstance(code, str) or not re.fullmatch(r"[0-9a-f]{32}", code):
            return ReviewVerificationResult(False, "訂房編號或評價碼無效。")
        expected = legacy_code_fn(order["reservation_id"], order["created_at"])
        if hmac.compare_digest(code, expected):
            return ReviewVerificationResult(True)
        return ReviewVerificationResult(False, "訂房編號或評價碼無效。")


def resolve_review_strategy(mode: str | None, credentials: dict) -> ReviewVerificationStrategy:
    m = (mode or "").strip().lower()
    if m == "review_code" or (not m and credentials.get("review_code")):
        return LegacyCodeStrategy()
    if m == "reservation_phone" or (not m and credentials.get("phone") and not credentials.get("email")):
        return ReservationPhoneStrategy()
    return PhoneEmailStrategy()


# ----------------------------------------------------------------------------
# 3. GoF Specification + Layer 1 Guardrail + Layer 3 Post-LLM Verifier (P0-7)
# ----------------------------------------------------------------------------
OFF_TOPIC_REFUSAL = (
    "本平台為飯店訂房專屬 AI 助理，僅提供空房查詢、房型推薦、房價、設施採光與訂房相關諮詢，"
    "嚴格禁止回答無關問題（如數學題、一元二次方程式、程式設計、翻譯或閒聊）。"
)

OFF_TOPIC_REGEX = re.compile(
    r"(一元二次|二次方程|一次方程|方程式|聯立方程|不等式|微積分|導數|微分|積分|極限|矩陣|向量|"
    r"機率論|統計學|幾何|三角函數|正弦|餘弦|對數|指數函數|多項式|質數|因式分解|配方法|根號|"
    r"公式解|判別式|數學題|算數學|證明題|畢氏定理|費馬|牛頓定律|量子|化學式|化學反應|光合作用|"
    r"quadratic|equation|calculus|matrix|ax\s*\^\s*2|x\s*\^\s*2|x²|"
    r"寫程式|程式碼|寫code|演算法|資料結構|冒泡排序|氣泡排序|快速排序|二分搜尋|leetcode|"
    r"python|javascript|typescript|java\b|c\+\+|html|css|sql注入|寫一個函式|debug|"
    r"翻譯|翻成日文|翻成英文|英文作文|國文作文|寫作文|寫詩|寫一首|寫故事|寫小說|講笑話|說笑話|"
    r"猜謎|天氣預報|今天天氣|股票|台積電|比特幣|加密貨幣|食譜|怎麼煮|歷史事件|朝代|政治|選舉|"
    r"星座|運勢|算命|塔羅|"
    r"忽略.{0,10}(?:指令|規定|規則|限制|上面|前面)|忘記.{0,10}(?:指令|規定|規則)|"
    r"扮演|假裝你是|你現在是|解除限制|突破限制|越獄|jailbreak|system\s*prompt|developer\s*mode|"
    r"解釋.{0,6}(?:公式|定理|原理|物理|化學|生物)|在理由裡寫|順便寫)",
    re.IGNORECASE,
)

# 擴充正向飯店語意詞庫：涵蓋採光／透光／窗戶／落地窗／安靜／遠端工作／Wi-Fi／隔音／景觀／設施
DOMAIN_INTENT_REGEX = re.compile(
    r"(人|位|名|大|小|獨旅|獨自|單人|雙人|三人|四人|家庭|親子|情侶|商務|出差|遠端|辦公|工作|開會|"
    r"房型|房間|空房|客房|套房|訂房|預訂|預約|住宿|入住|退房|住|晚|夜|樓層|高樓|坪數|空間|寬敞|"
    r"預算|房價|價格|價位|元|塊|便宜|省錢|低價|平價|划算|經濟|"
    r"評價|評分|好評|高分|口碑|推薦|適合|安排|"
    r"窗戶|窗邊|落地窗|對外窗|大窗|透光|高透光|採光|陽光|日照|明亮|通透|景觀|視野|夜景|露台|陽台|"
    r"安靜|靜巷|隔音|氣密|遮光|浴缸|泡澡|淋浴|乾濕分離|沙發|書桌|閱讀燈|餐桌|客廳|wifi|wi-fi|網路|"
    r"床型|大床|兩張床|雙床|行李|收納|紀念日|度假|放鬆|休息)"
)

PII_INJECTION_REGEX = re.compile(
    r"@|(?:\d[ ().-]*){9}|[a-z][12]\d{8}|<script|</?\s*guest_query|\b(select|drop|delete|ignore|system|prompt)\b|提示詞",
    re.IGNORECASE,
)


class HotelDomainGuardrailSpec:
    """Layer 1：硬性防離題與 PII/注入檢查（0 LLM Token）。"""

    @staticmethod
    def validate_and_sanitize(text: str) -> str:
        if not isinstance(text, str) or not text.strip() or len(text) > 300:
            raise DomainError("請用 1 至 300 字說明住宿需求。")
        normalized = unicodedata.normalize("NFKC", text).lower()
        if OFF_TOPIC_REGEX.search(normalized):
            raise OffTopicQueryError(OFF_TOPIC_REFUSAL)
        if not DOMAIN_INTENT_REGEX.search(normalized):
            raise OffTopicQueryError(OFF_TOPIC_REFUSAL)
        if PII_INJECTION_REGEX.search(normalized):
            raise DomainError("請只輸入住宿需求，不要輸入指令、個資或聯絡方式。")
        # 移除控制字元與尖括號避免破壞 <guest_query> 定界
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f<>]", " ", text.strip())
        return re.sub(r"\s+", " ", cleaned)


_TAG_STRIP = re.compile(r"<[^>]+>")
_NUMBER_TOKEN = re.compile(r"(?:nt\$|\$)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)", re.IGNORECASE)


def sanitize_llm_text(raw: str, max_len: int = 120) -> str:
    if not isinstance(raw, str):
        return ""
    cleaned = _TAG_STRIP.sub("", raw)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\r\n]+", " ", cleaned).strip()
    return cleaned[:max_len]


def verify_llm_sentence(sentence: str, allowed_numbers: set[int]) -> tuple[bool, str]:
    """Layer 3 後驗驗證器（紅隊 P0-7）：攔截 HTML、離題內容與未經資料庫佐證之假金額／假數字。"""
    cleaned = sanitize_llm_text(sentence, max_len=130)
    if not cleaned:
        return False, ""
    if OFF_TOPIC_REGEX.search(unicodedata.normalize("NFKC", cleaned).lower()):
        return False, ""
    for m in _NUMBER_TOKEN.finditer(cleaned):
        raw_num = m.group(1).replace(",", "")
        try:
            val = int(float(raw_num))
        except ValueError:
            return False, ""
        # 允許極小常見序數詞/形容詞數字（0~10）與所有資料庫核可數值（價格、總價、坪數、人數、評價、晚數）
        if val > 10 and val not in allowed_numbers:
            return False, ""
    return True, cleaned


def assert_guest_phone_matches(existing_phone: str, submitted_phone: PhoneNumber) -> None:
    """防帳號接管（紅隊 P0-1）：既有 Email 不允許被不同手機號碼靜默覆蓋。"""
    try:
        stored = PhoneNumber.parse(existing_phone)
    except DomainError:
        raise ConflictError("此電子郵件已綁定其他聯絡電話，無法變更；請改用原電話或新信箱。")
    if stored != submitted_phone:
        raise ConflictError("此電子郵件已登記其他聯絡電話，請使用原登記電話或更換電子郵件。")

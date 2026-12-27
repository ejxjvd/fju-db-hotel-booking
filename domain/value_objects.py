# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""DDD Value Objects（IDDD Ch. 6）：不可變、自驗證、無副作用。"""
# 從 dataclasses 匯入這裡要使用的功能：dataclass。
from dataclasses import dataclass
# 從 datetime 匯入這裡要使用的功能：date, datetime。
from datetime import date, datetime
# 從 decimal 匯入這裡要使用的功能：Decimal。
from decimal import Decimal
# 載入 re 模組，供後面的程式使用。
import re
# 載入 unicodedata 模組，供後面的程式使用。
import unicodedata
# 從 zoneinfo 匯入這裡要使用的功能：ZoneInfo。
from zoneinfo import ZoneInfo

# 日期相關判斷統一使用台灣時區。
TAIPEI = ZoneInfo("Asia/Taipei")


# 將輸入不合法等錯誤定義成領域例外，方便 API 統一處理。
class DomainError(ValueError):
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """領域不變量或業務規則違反之基底例外。"""

    # 定義 __init__ 函式，將這段操作封裝起來供其他地方呼叫。
    def __init__(self, message: str, http_status: int = 400):
        # 呼叫 super，執行這一步操作。
        super().__init__(message)
        # 設定 self.http_status：http_status。
        self.http_status = http_status


# 衝突例外可用於房間已被其他訂單占用的情況。
class ConflictError(DomainError):
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """狀態衝突、併發搶房或防帳號接管拒絕（HTTP 409）。"""

    # 定義 __init__ 函式，將這段操作封裝起來供其他地方呼叫。
    def __init__(self, message: str, payload: dict | None = None):
        # 呼叫 super，執行這一步操作。
        super().__init__(message, http_status=409)
        # 設定 self.payload：payload or {}。
        self.payload = payload or {}


# 定義 OffTopicQueryError 類別，集中管理相關資料與操作。
class OffTopicQueryError(DomainError):
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """AI 領域護欄硬性攔截非飯店訂房主題（HTTP 400）。"""


# 取得系統採用的今天日期。
def taipei_today() -> date:
    # 將結果回傳給呼叫端：datetime.now(TAIPEI).date()。
    return datetime.now(TAIPEI).date()


# 住宿區間封裝成一個不可任意修改的物件。
@dataclass(frozen=True)
# 定義 StayPeriod 類別，集中管理相關資料與操作。
class StayPeriod:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """半開區間 [check_in, check_out) 住宿期間值物件。"""

    # 定義或提供這項欄位／參數：check_in: date。
    check_in: date
    # 定義或提供這項欄位／參數：check_out: date。
    check_out: date

    # 入住日與退房日必須符合先後順序。
    def __post_init__(self) -> None:
        # 檢查條件是否成立：self.check_out <= self.check_in。
        if self.check_out <= self.check_in:
            # 拋出例外，中止目前流程：DomainError("退房日期必須晚於入住日期。")。
            raise DomainError("退房日期必須晚於入住日期。")

    # 使用裝飾器為下面的函式或類別設定行為：@classmethod。
    @classmethod
    # 解析前端傳來的日期格式。
    def parse(cls, check_in_raw: str, check_out_raw: str, *, allow_past: bool = False) -> "StayPeriod":
        # 嘗試執行這段可能發生錯誤的操作。
        try:
            # 檢查條件是否成立：not all(。
            if not all(
                # 呼叫 isinstance，執行這一步操作。
                isinstance(d, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d.strip())
                # 逐一處理迴圈中的項目：d in (check_in_raw, check_out_raw)。
                for d in (check_in_raw, check_out_raw)
            ):
                # 拋出例外，中止目前流程：ValueError。
                raise ValueError
            # 設定 入住日：date.fromisoformat(check_in_raw.strip())。
            arrival = date.fromisoformat(check_in_raw.strip())
            # 設定 退房日：date.fromisoformat(check_out_raw.strip())。
            departure = date.fromisoformat(check_out_raw.strip())
        # 遇到指定例外時執行錯誤處理：ValueError as exc。
        except ValueError as exc:
            # 拋出例外，中止目前流程：DomainError("請提供有效的入住及退房日期（YYYY-MM-DD）。") from exc。
            raise DomainError("請提供有效的入住及退房日期（YYYY-MM-DD）。") from exc
        # 依操作需求檢查是否允許過去日期。
        if not allow_past and arrival < taipei_today():
            # 拋出例外，中止目前流程：DomainError("入住日期不可早於今天。")。
            raise DomainError("入住日期不可早於今天。")
        # 將結果回傳給呼叫端：cls(check_in=arrival, check_out=departure)。
        return cls(check_in=arrival, check_out=departure)

    # 使用裝飾器為下面的函式或類別設定行為：@property。
    @property
    # 住宿晚數是退房日期減去入住日期。
    def nights(self) -> int:
        # 將結果回傳給呼叫端：(self.check_out - self.check_in).days。
        return (self.check_out - self.check_in).days

    # 兩個區間有重疊才算衝突，退房當天可接下一筆訂單。
    def overlaps(self, other: "StayPeriod") -> bool:
        # 將結果回傳給呼叫端：self.check_in < other.check_out and self.check_out > other.check_in。
        return self.check_in < other.check_out and self.check_out > other.check_in


# 姓名集中驗證，避免各個 API 使用不同的格式規則。
@dataclass(frozen=True)
# 定義 GuestName 類別，集中管理相關資料與操作。
class GuestName:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """不可變姓名值物件（僅限中英文／各國文字，禁止數字與符號）。"""

    # 定義或提供這項欄位／參數：value: str。
    value: str

    # 使用裝飾器為下面的函式或類別設定行為：@classmethod。
    @classmethod
    # 先整理空白與文字格式。
    def parse(cls, raw: str, label: str = "姓名") -> "GuestName":
        # 檢查條件是否成立：not isinstance(raw, str)。
        if not isinstance(raw, str):
            raise DomainError(f"請填寫真實有效的{label}（僅限中英文姓名，不可包含數字或符號）。")
        # 用正規表示式處理 文字內容。
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", raw).strip())
        # 檢查條件是否成立：not (1 <= len(text) <= 40)。
        if not (1 <= len(text) <= 40):
            raise DomainError(f"請填寫真實有效的{label}（1 至 40 字，僅限中英文姓名）。")
        # 姓名只接受規則允許的文字與分隔符號。
        allowed_seps = {" ", "-", "'", "·", "•"}
        # 檢查條件是否成立：not all(ch.isalpha() or ch in allowed_seps for ch in text)。
        if not all(ch.isalpha() or ch in allowed_seps for ch in text):
            raise DomainError(f"請填寫真實有效的{label}（僅限中英文姓名，不可包含數字或符號）。")
        # 檢查條件是否成立：not (text[0].isalpha() and text[-1].isalpha())。
        if not (text[0].isalpha() and text[-1].isalpha()):
            raise DomainError(f"請填寫真實有效的{label}（僅限中英文姓名，不可包含數字或符號）。")
        # 將結果回傳給呼叫端：cls(value=text)。
        return cls(value=text)


# 電話封裝為統一格式，方便進行身分核對。
@dataclass(frozen=True)
# 定義 PhoneNumber 類別，集中管理相關資料與操作。
class PhoneNumber:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """正規化電話號碼值物件（NFKC 全形轉半形、去分隔符、+8869 轉 09、7–15 碼）。"""

    # 定義或提供這項欄位／參數：raw: str。
    raw: str
    # 定義或提供這項欄位／參數：normalized: str。
    normalized: str

    # 使用裝飾器為下面的函式或類別設定行為：@classmethod。
    @classmethod
    # 解析並驗證收到的電話。
    def parse(cls, value: str) -> "PhoneNumber":
        # 檢查條件是否成立：not isinstance(value, str) or not value.strip()。
        if not isinstance(value, str) or not value.strip():
            # 拋出例外，中止目前流程：DomainError("請輸入有效的聯絡電話。")。
            raise DomainError("請輸入有效的聯絡電話。")
        # 先將全形等字元正規化。
        text = unicodedata.normalize("NFKC", value).strip()
        # 檢查條件是否成立：not re.fullmatch(r"\+?[0-9() \-\.]+", text)。
        if not re.fullmatch(r"\+?[0-9() \-\.]+", text):
            # 拋出例外，中止目前流程：DomainError("請輸入有效的聯絡電話（僅限數字與符號）。")。
            raise DomainError("請輸入有效的聯絡電話（僅限數字與符號）。")
        # 用正規表示式處理 digits。
        digits = re.sub(r"\D", "", text)
        # 處理允許的電話前綴。
        if digits.startswith("8869") and len(digits) == 12:
            # 設定 digits："0" + digits[3:]。
            digits = "0" + digits[3:]
        # 檢查條件是否成立：not 7 <= len(digits) <= 15。
        if not 7 <= len(digits) <= 15:
            # 拋出例外，中止目前流程：DomainError("請輸入有效的聯絡電話（7 至 15 位數字）。")。
            raise DomainError("請輸入有效的聯絡電話（7 至 15 位數字）。")
        # 將結果回傳給呼叫端：cls(raw=text, normalized=digits)。
        return cls(raw=text, normalized=digits)

    # 比較正規化後的電話是否相同。
    def __eq__(self, other: object) -> bool:
        # 檢查條件是否成立：isinstance(other, PhoneNumber)。
        if isinstance(other, PhoneNumber):
            # 將結果回傳給呼叫端：self.normalized == other.normalized。
            return self.normalized == other.normalized
        # 將結果回傳給呼叫端：NotImplemented。
        return NotImplemented


# Email 也使用獨立物件做格式檢查。
@dataclass(frozen=True)
# 定義 EmailAddress 類別，集中管理相關資料與操作。
class EmailAddress:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """正規化電子郵件值物件（統一小寫）。"""

    # 定義或提供這項欄位／參數：value: str。
    value: str

    # 使用裝飾器為下面的函式或類別設定行為：@classmethod。
    @classmethod
    # 清理 Email 字串，再檢查格式。
    def parse(cls, raw: str) -> "EmailAddress":
        # 檢查條件是否成立：not isinstance(raw, str)。
        if not isinstance(raw, str):
            # 拋出例外，中止目前流程：DomainError("請輸入有效的電子郵件。")。
            raise DomainError("請輸入有效的電子郵件。")
        # 設定 cleaned：raw.strip().lower()。
        cleaned = raw.strip().lower()
        # 檢查條件是否成立：not 3 <= len(cleaned) <= 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned…。
        if not 3 <= len(cleaned) <= 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned):
            # 拋出例外，中止目前流程：DomainError("請輸入有效的電子郵件。")。
            raise DomainError("請輸入有效的電子郵件。")
        # 將結果回傳給呼叫端：cls(value=cleaned)。
        return cls(value=cleaned)


# 金額驗證集中處理，不讓負數等不合法值進入訂房。
@dataclass(frozen=True)
# 定義 Money 類別，集中管理相關資料與操作。
class Money:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """不可變金額值物件（禁止負數與 NaN）。"""

    # 定義或提供這項欄位／參數：amount: Decimal。
    amount: Decimal

    # 定義 __post_init__ 函式，將這段操作封裝起來供其他地方呼叫。
    def __post_init__(self) -> None:
        # 檢查條件是否成立：self.amount.is_nan() or self.amount < Decimal("0")。
        if self.amount.is_nan() or self.amount < Decimal("0"):
            # 拋出例外，中止目前流程：DomainError("金額不可為負數或無效值。")。
            raise DomainError("金額不可為負數或無效值。")
        # 檢查條件是否成立：self.amount >= Decimal("10000000000")。
        if self.amount >= Decimal("10000000000"):
            # 拋出例外，中止目前流程：DomainError("金額超出可接受的範圍。")。
            raise DomainError("金額超出可接受的範圍。")

    # 使用裝飾器為下面的函式或類別設定行為：@classmethod。
    @classmethod
    # 用 Decimal 保存金額。
    def twd(cls, value: Decimal | int | str) -> "Money":
        # 將結果回傳給呼叫端：cls(Decimal(str(value)))。
        return cls(Decimal(str(value)))


# 樓層封裝為可驗證的值，方便顯示房況。
@dataclass(frozen=True)
# 定義 RoomFloor 類別，集中管理相關資料與操作。
class RoomFloor:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """由房號推導樓層（如 '401' -> '4F'）。"""

    # 定義或提供這項欄位／參數：label: str。
    label: str

    # 使用裝飾器為下面的函式或類別設定行為：@classmethod。
    @classmethod
    # 定義 from_room_number 函式，將這段操作封裝起來供其他地方呼叫。
    def from_room_number(cls, room_number: str) -> "RoomFloor":
        # 用正規表示式處理 m。
        m = re.match(r"^([1-9][0-9]*)", (room_number or "").strip())
        # 檢查條件是否成立：not m。
        if not m:
            # 將結果回傳給呼叫端：cls(label="—")。
            return cls(label="—")
        # 設定 digits：m.group(1)。
        digits = m.group(1)
        # 設定 floor_num：digits[:-2] if len(digits) >= 3 else digits[0]。
        floor_num = digits[:-2] if len(digits) >= 3 else digits[0]
        return cls(label=f"{floor_num}F")

"""DDD Value Objects（IDDD Ch. 6）：不可變、自驗證、無副作用。"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import re
import unicodedata
from zoneinfo import ZoneInfo

TAIPEI = ZoneInfo("Asia/Taipei")


class DomainError(ValueError):
    """領域不變量或業務規則違反之基底例外。"""

    def __init__(self, message: str, http_status: int = 400):
        super().__init__(message)
        self.http_status = http_status


class ConflictError(DomainError):
    """狀態衝突、併發搶房或防帳號接管拒絕（HTTP 409）。"""

    def __init__(self, message: str, payload: dict | None = None):
        super().__init__(message, http_status=409)
        self.payload = payload or {}


class OffTopicQueryError(DomainError):
    """AI 領域護欄硬性攔截非飯店訂房主題（HTTP 400）。"""


def taipei_today() -> date:
    return datetime.now(TAIPEI).date()


@dataclass(frozen=True)
class StayPeriod:
    """半開區間 [check_in, check_out) 住宿期間值物件。"""

    check_in: date
    check_out: date

    def __post_init__(self) -> None:
        if self.check_out <= self.check_in:
            raise DomainError("退房日期必須晚於入住日期。")

    @classmethod
    def parse(cls, check_in_raw: str, check_out_raw: str, *, allow_past: bool = False) -> "StayPeriod":
        try:
            if not all(
                isinstance(d, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", d.strip())
                for d in (check_in_raw, check_out_raw)
            ):
                raise ValueError
            arrival = date.fromisoformat(check_in_raw.strip())
            departure = date.fromisoformat(check_out_raw.strip())
        except ValueError as exc:
            raise DomainError("請提供有效的入住及退房日期（YYYY-MM-DD）。") from exc
        if not allow_past and arrival < taipei_today():
            raise DomainError("入住日期不可早於今天。")
        return cls(check_in=arrival, check_out=departure)

    @property
    def nights(self) -> int:
        return (self.check_out - self.check_in).days

    def overlaps(self, other: "StayPeriod") -> bool:
        return self.check_in < other.check_out and self.check_out > other.check_in


@dataclass(frozen=True)
class GuestName:
    """不可變姓名值物件（僅限中英文／各國文字，禁止數字與符號）。"""

    value: str

    @classmethod
    def parse(cls, raw: str, label: str = "姓名") -> "GuestName":
        if not isinstance(raw, str):
            raise DomainError(f"請填寫真實有效的{label}（僅限中英文姓名，不可包含數字或符號）。")
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", raw).strip())
        if not (1 <= len(text) <= 40):
            raise DomainError(f"請填寫真實有效的{label}（1 至 40 字，僅限中英文姓名）。")
        allowed_seps = {" ", "-", "'", "·", "•"}
        if not all(ch.isalpha() or ch in allowed_seps for ch in text):
            raise DomainError(f"請填寫真實有效的{label}（僅限中英文姓名，不可包含數字或符號）。")
        if not (text[0].isalpha() and text[-1].isalpha()):
            raise DomainError(f"請填寫真實有效的{label}（僅限中英文姓名，不可包含數字或符號）。")
        return cls(value=text)


@dataclass(frozen=True)
class PhoneNumber:
    """正規化電話號碼值物件（NFKC 全形轉半形、去分隔符、+8869 轉 09、7–15 碼）。"""

    raw: str
    normalized: str

    @classmethod
    def parse(cls, value: str) -> "PhoneNumber":
        if not isinstance(value, str) or not value.strip():
            raise DomainError("請輸入有效的聯絡電話。")
        text = unicodedata.normalize("NFKC", value).strip()
        if not re.fullmatch(r"\+?[0-9() \-\.]+", text):
            raise DomainError("請輸入有效的聯絡電話（僅限數字與符號）。")
        digits = re.sub(r"\D", "", text)
        if digits.startswith("8869") and len(digits) == 12:
            digits = "0" + digits[3:]
        if not 7 <= len(digits) <= 15:
            raise DomainError("請輸入有效的聯絡電話（7 至 15 位數字）。")
        return cls(raw=text, normalized=digits)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PhoneNumber):
            return self.normalized == other.normalized
        return NotImplemented


@dataclass(frozen=True)
class EmailAddress:
    """正規化電子郵件值物件（統一小寫）。"""

    value: str

    @classmethod
    def parse(cls, raw: str) -> "EmailAddress":
        if not isinstance(raw, str):
            raise DomainError("請輸入有效的電子郵件。")
        cleaned = raw.strip().lower()
        if not 3 <= len(cleaned) <= 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned):
            raise DomainError("請輸入有效的電子郵件。")
        return cls(value=cleaned)


@dataclass(frozen=True)
class Money:
    """不可變金額值物件（禁止負數與 NaN）。"""

    amount: Decimal

    def __post_init__(self) -> None:
        if self.amount.is_nan() or self.amount < Decimal("0"):
            raise DomainError("金額不可為負數或無效值。")
        if self.amount >= Decimal("10000000000"):
            raise DomainError("金額超出可接受的範圍。")

    @classmethod
    def twd(cls, value: Decimal | int | str) -> "Money":
        return cls(Decimal(str(value)))


@dataclass(frozen=True)
class RoomFloor:
    """由房號推導樓層（如 '401' -> '4F'）。"""

    label: str

    @classmethod
    def from_room_number(cls, room_number: str) -> "RoomFloor":
        m = re.match(r"^([1-9][0-9]*)", (room_number or "").strip())
        if not m:
            return cls(label="—")
        digits = m.group(1)
        floor_num = digits[:-2] if len(digits) >= 3 else digits[0]
        return cls(label=f"{floor_num}F")

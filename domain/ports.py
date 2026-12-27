# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""DDD Ports（IDDD Ch. 4 Hexagonal Architecture）：以 typing.Protocol 定義抽象介面。"""
# 從 datetime 匯入這裡要使用的功能：date。
from datetime import date
# 從 decimal 匯入這裡要使用的功能：Decimal。
from decimal import Decimal
# 從 typing 匯入這裡要使用的功能：Protocol。
from typing import Protocol

# 從 domain.value_objects 匯入這裡要使用的功能：EmailAddress, PhoneNumber, StayPeriod。
from domain.value_objects import EmailAddress, PhoneNumber, StayPeriod


# 定義限流服務介面，業務層不需要知道實作細節。
class RateLimiterPort(Protocol):
    # 定義 allow 函式，將這段操作封裝起來供其他地方呼叫。
    def allow(self, key: str) -> bool: ...


# 房型和房況查詢所需的資料來源介面。
class RoomCatalogPort(Protocol):
    # 定義 list_room_types_detail 函式，將這段操作封裝起來供其他地方呼叫。
    def list_room_types_detail(self) -> list[dict]: ...
    # 定義 get_room_type_detail 函式，將這段操作封裝起來供其他地方呼叫。
    def get_room_type_detail(self, type_id: int) -> dict | None: ...
    # 定義 search_available_room_types 函式，將這段操作封裝起來供其他地方呼叫。
    def search_available_room_types(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 定義或提供這項欄位／參數：period: StayPeriod,。
        period: StayPeriod,
        # 定義或提供這項欄位／參數：guests: int,。
        guests: int,
        # 設定 每晚預算上限：None。
        nightly_budget: Decimal | None = None,
        # 設定 總預算：None。
        total_budget: Decimal | None = None,
    # 提供這一步所需的參數、值或運算式：) -> list[dict]: ...。
    ) -> list[dict]: ...
    # 定義 list_available_rooms_for_type 函式，將這段操作封裝起來供其他地方呼叫。
    def list_available_rooms_for_type(self, type_id: int, period: StayPeriod) -> list[dict]: ...
    # 定義 get_room_rack 函式，將這段操作封裝起來供其他地方呼叫。
    def get_room_rack(self, period: StayPeriod) -> dict: ...


# 訂房資料的讀寫介面，可把 SQL 實作替換成測試用物件。
class ReservationRepoPort(Protocol):
    # 定義 create_reservation 函式，將這段操作封裝起來供其他地方呼叫。
    def create_reservation(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 提供這一步所需的參數、值或運算式：*,。
        *,
        # 定義或提供這項欄位／參數：type_id: int,。
        type_id: int,
        # 定義或提供這項欄位／參數：period: StayPeriod,。
        period: StayPeriod,
        # 定義或提供這項欄位／參數：guests: int,。
        guests: int,
        # 定義或提供這項欄位／參數：guest_info: dict,。
        guest_info: dict,
        # 設定 preferred_room_id：None。
        preferred_room_id: int | None = None,
    # 提供這一步所需的參數、值或運算式：) -> dict: ...。
    ) -> dict: ...
    # 定義 lookup_guest_bookings 函式，將這段操作封裝起來供其他地方呼叫。
    def lookup_guest_bookings(self, phone: PhoneNumber, email: EmailAddress | None, reservation_id: int | None) -> list[dict]: ...
    # 定義 cancel_reservation 函式，將這段操作封裝起來供其他地方呼叫。
    def cancel_reservation(self, reservation_id: int, phone: PhoneNumber | None = None, email: EmailAddress | None = None, session_authorized: bool = False) -> dict: ...
    # 定義 delete_reservation 函式，將這段操作封裝起來供其他地方呼叫。
    def delete_reservation(self, reservation_id: int, phone: PhoneNumber | None = None, email: EmailAddress | None = None, session_authorized: bool = False) -> dict: ...


# 評價資料來源介面。
class ReviewRepoPort(Protocol):
    # 定義 summary 函式，將這段操作封裝起來供其他地方呼叫。
    def summary(self) -> dict: ...
    # 定義 list_public 函式，將這段操作封裝起來供其他地方呼叫。
    def list_public(self, type_id: int | None = None) -> list[dict]: ...
    # 定義 lookup_reviewable 函式，將這段操作封裝起來供其他地方呼叫。
    def lookup_reviewable(self, phone: PhoneNumber, email: EmailAddress) -> list[dict]: ...
    # 定義 submit_review 函式，將這段操作封裝起來供其他地方呼叫。
    def submit_review(self, *, reservation_id: int | None, rating: int, comment: str, strategy, credentials: dict, legacy_code_fn) -> dict: ...


# AI 推薦介面，讓 Service 不必直接依賴某家模型 SDK。
class ConciergeLLMPort(Protocol):
    # 定義 rank_and_explain 函式，將這段操作封裝起來供其他地方呼叫。
    def rank_and_explain(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 提供這一步所需的參數、值或運算式：*,。
        *,
        # 定義或提供這項欄位／參數：sanitized_query: str,。
        sanitized_query: str,
        # 定義或提供這項欄位／參數：rooms: list[dict],。
        rooms: list[dict],
        # 定義或提供這項欄位／參數：params: dict,。
        params: dict,
        # 定義或提供這項欄位／參數：strict_budget_matched: bool,。
        strict_budget_matched: bool,
    # 提供這一步所需的參數、值或運算式：) -> tuple[list[dict], str, str]:。
    ) -> tuple[list[dict], str, str]:
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """回傳 (picks, summary, model_used)。"""
        ...

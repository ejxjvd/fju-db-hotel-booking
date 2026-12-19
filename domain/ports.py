"""DDD Ports（IDDD Ch. 4 Hexagonal Architecture）：以 typing.Protocol 定義抽象介面。"""
from datetime import date
from decimal import Decimal
from typing import Protocol

from domain.value_objects import EmailAddress, PhoneNumber, StayPeriod


class RateLimiterPort(Protocol):
    def allow(self, key: str) -> bool: ...


class RoomCatalogPort(Protocol):
    def list_room_types_detail(self) -> list[dict]: ...
    def get_room_type_detail(self, type_id: int) -> dict | None: ...
    def search_available_room_types(
        self,
        period: StayPeriod,
        guests: int,
        nightly_budget: Decimal | None = None,
        total_budget: Decimal | None = None,
    ) -> list[dict]: ...
    def list_available_rooms_for_type(self, type_id: int, period: StayPeriod) -> list[dict]: ...
    def get_room_rack(self, period: StayPeriod) -> dict: ...


class ReservationRepoPort(Protocol):
    def create_reservation(
        self,
        *,
        type_id: int,
        period: StayPeriod,
        guests: int,
        guest_info: dict,
        preferred_room_id: int | None = None,
    ) -> dict: ...
    def lookup_guest_bookings(self, phone: PhoneNumber, email: EmailAddress | None, reservation_id: int | None) -> list[dict]: ...
    def cancel_reservation(self, reservation_id: int, phone: PhoneNumber | None = None, email: EmailAddress | None = None, session_authorized: bool = False) -> dict: ...
    def delete_reservation(self, reservation_id: int, phone: PhoneNumber | None = None, email: EmailAddress | None = None, session_authorized: bool = False) -> dict: ...


class ReviewRepoPort(Protocol):
    def summary(self) -> dict: ...
    def list_public(self, type_id: int | None = None) -> list[dict]: ...
    def lookup_reviewable(self, phone: PhoneNumber, email: EmailAddress) -> list[dict]: ...
    def submit_review(self, *, reservation_id: int | None, rating: int, comment: str, strategy, credentials: dict, legacy_code_fn) -> dict: ...


class ConciergeLLMPort(Protocol):
    def rank_and_explain(
        self,
        *,
        sanitized_query: str,
        rooms: list[dict],
        params: dict,
        strict_budget_matched: bool,
    ) -> tuple[list[dict], str, str]:
        """回傳 (picks, summary, model_used)。"""
        ...

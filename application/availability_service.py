"""Availability & Room Catalog Query Service（CQRS 唯讀端，零商業營收）。"""
from datetime import timedelta

from domain.value_objects import DomainError, StayPeriod, taipei_today


class AvailabilityService:
    def __init__(self, catalog_repo):
        self.catalog = catalog_repo

    def list_room_types(self) -> list[dict]:
        return self.catalog.list_room_types_detail()

    def get_room_detail(self, type_id: int) -> dict | None:
        return self.catalog.get_room_type_detail(type_id)

    def get_rack_for_dates(self, check_in_raw: str | None, check_out_raw: str | None) -> dict:
        today = taipei_today()
        ci = (check_in_raw or "").strip()
        co = (check_out_raw or "").strip()
        if not ci and not co:
            period = StayPeriod(check_in=today, check_out=today + timedelta(days=1))
        elif bool(ci) != bool(co):
            raise DomainError("請同時提供入住日期與退房日期。")
        else:
            period = StayPeriod.parse(ci, co, allow_past=True)
            if period.nights > 31:
                raise DomainError("房態檢視區間最多 31 晚。")
        return self.catalog.get_room_rack(period)

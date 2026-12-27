"""Availability & Room Catalog Query Service（CQRS 唯讀端，零商業營收）。"""
# 從 datetime 匯入這裡要使用的功能：timedelta。
from datetime import timedelta

# 從 domain.value_objects 匯入這裡要使用的功能：DomainError, StayPeriod, taipei_today。
from domain.value_objects import DomainError, StayPeriod, taipei_today


# 房況 Service 將日期規則與資料庫查詢分開。
class AvailabilityService:
    # 定義 __init__ 函式，供其他地方呼叫。
    def __init__(self, catalog_repo):
        # 設定 self.catalog：房型查詢物件。
        self.catalog = catalog_repo

    # 定義 list_room_types 函式，供其他地方呼叫。
    def list_room_types(self) -> list[dict]:
        return self.catalog.list_room_types_detail()

    # 檢查日期組合，不直接使用前端傳來的值。
    def get_room_detail(self, type_id: int) -> dict | None:
        return self.catalog.get_room_type_detail(type_id)

    # 定義 get_rack_for_dates 函式，供其他地方呼叫。
    def get_rack_for_dates(self, check_in_raw: str | None, check_out_raw: str | None) -> dict:
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 設定入房 ci
        ci = (check_in_raw or "").strip()
        # 設定離房 co
        co = (check_out_raw or "").strip()
        # 未指定日期時使用今天作為預設查詢日期。
        if not ci and not co:
            # 設定 period
            period = StayPeriod(check_in=today, check_out=today + timedelta(days=1))
        # 只提供其中一個日期是不完整的，直接回報錯誤。
        elif bool(ci) != bool(co):
            # 拋出例外，中止目前流程：DomainError("請同時提供入住日期與退房日期。")。
            raise DomainError("請同時提供入住日期與退房日期。")
        # 前面條件不成立時，執行這個分支。
        else:
            # 限制查詢範圍，避免一次產生過大量房況資料。
            period = StayPeriod.parse(ci, co, allow_past=True)
            # 檢查條件是否成立：period.nights > 31。
            if period.nights > 31:
                # 拋出例外，中止目前流程：DomainError("房態檢視區間最多 31 晚。")。
                raise DomainError("房態檢視區間最多 31 晚。")
        # 日期檢查完後才交給 Repository 計算實際房態。
        return self.catalog.get_room_rack(period)

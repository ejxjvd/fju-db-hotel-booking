"""Booking Use Cases（下單預覽房號／樓層、確認訂房、自助查單、入住前取消、刪除已取消紀錄）。"""
# 從 decimal 匯入這裡要使用的功能：Decimal。
from decimal import Decimal
# 載入 re 模組。
import re

# 從 domain.value_objects 匯入這裡要使用的功能。
from domain.value_objects import (
    ConflictError,
    DomainError,
    EmailAddress,
    GuestName,
    PhoneNumber,
    RoomFloor,
    StayPeriod,
)


# 將輸入轉為正整數，避免無效的 ID 或人數。
def parse_positive_int(raw, label: str) -> int:
    # 設定 文字內容
    text = str(raw if raw is not None else "").strip()
    # 檢查條件是否成立
    if not re.fullmatch(r"[1-9][0-9]{0,8}", text):
        raise DomainError(f"{label}須為正整數。")
    # 將結果回傳給呼叫端：int(text)。
    return int(text)


# 訂房邏輯集中在 Service，讓 API 和資料庫操作各自負責一件事。
class BookingService:
    # 定義 __init__ 函式，供其他地方呼叫。
    def __init__(self, catalog_repo, reservation_repo):
        # 設定房型查詢物件。
        self.catalog = catalog_repo
        # 設定訂單資料操作物件。
        self.reservations = reservation_repo

    # 先驗證日期和房型等輸入，再建立預覽資訊。
    def prepare_booking_page(self, type_id_raw, check_in_raw, check_out_raw, guests_raw, room_id_raw=None) -> dict:
        # 設定房型 ID。
        type_id = parse_positive_int(type_id_raw, "房型編號")
        # 設定入住人數。
        guests = parse_positive_int(guests_raw, "入住人數")
        period = StayPeriod.parse(check_in_raw or "", check_out_raw or "")

        # 人數不能超過房型可容納的人數。
        room_type = self.catalog.get_room_type_detail(type_id)
        # 檢查條件是否成立
        if not room_type or guests > room_type["capacity"]:
            # 拋出例外，中止目前流程：DomainError("房型不存在或入住人數超過房型容量。")。
            raise DomainError("房型不存在或入住人數超過房型容量。")

        # 取得目前查得到的空房，但這還不是正式鎖定。
        available_rooms = self.catalog.list_available_rooms_for_type(type_id, period)
        # 檢查條件是否成立：not available_rooms。
        if not available_rooms:
            # 拋出例外，中止目前流程：ConflictError("此房型在所選日期已無空房，請重新查詢其他日期或房型。")。
            raise ConflictError("此房型在所選日期已無空房，請重新查詢其他日期或房型。")

        # 如果有指定房間，確認它仍在空房清單內。
        selected = available_rooms[0]
        # 檢查條件是否成立：room_id_raw not in (None, "")。
        if room_id_raw not in (None, ""):
            # 設定 pref_id
            pref_id = parse_positive_int(room_id_raw, "房號編號")
            # 設定 matched
            matched = next((r for r in available_rooms if r["room_id"] == pref_id), None)
            # 檢查條件是否成立：not matched。
            if not matched:
                # 拋出例外，中止目前流程：ConflictError(。
                raise ConflictError(
                    # 提供這一步所需的參數、值或運算式："您點選的房間目前已非空房或不屬於此房型，請改選下列其他同房型空房。",。
                    "您點選的房間目前已非空房或不屬於此房型，請改選下列其他同房型空房。",
                    # 設定 送出資料：{"available_alternatives": available_rooms}。
                    payload={"available_alternatives": available_rooms},
                )
            # 設定 selected：matched。
            selected = matched

        # 使用 Decimal 計算價格，避免浮點數造成金額誤差。
        total_price = Decimal(room_type["base_price"]) * period.nights
        # 將結果回傳給呼叫端：{。
        return {
            # 在回傳／設定資料中放入 stay。
            "stay": {
                # 房型 ID。
                "type_id": type_id,
                # 入住日。
                "arrival": period.check_in.isoformat(),
                # 退房日。
                "departure": period.check_out.isoformat(),
                # 入住人數。
                "guests": guests,
                # 住宿晚數。
                "nights": period.nights,
                # 房間 ID。
                "room_id": selected["room_id"],
                # 房號。
                "room_number": selected["room_number"],
                # 樓層。
                "floor": selected["floor"],
            },
            # 在回傳／設定資料中放入 房間。
            "room": {
                # 房型名稱。
                "type_name": room_type["type_name"],
                # 每晚房價。
                "base_price": room_type["base_price"],
                # 可容納人數。
                "capacity": room_type["capacity"],
                # 房間面積（平方公尺）。
                "area_sqm": room_type["area_sqm"],
                # 床型配置。
                "bed_config": room_type["bed_config"],
                # 窗戶與景觀。
                "window_view": room_type["window_view"],
                # 採光說明。
                "lighting_note": room_type["lighting_note"],
                # 住宿總金額。
                "total_price": total_price,
            },
            # 在回傳／設定資料中放入 available_rooms。
            "available_rooms": available_rooms,
        }

    # 正式送單時重新驗證。
    def create_booking(self, payload: dict) -> dict:
        # 設定 房型 ID。
        type_id = parse_positive_int(payload.get("type_id"), "房型編號")
        # 設定 入住人數。
        guests = parse_positive_int(payload.get("guests"), "入住人數")
        # 設定 period。
        period = StayPeriod.parse(payload.get("check_in", ""), payload.get("check_out", ""))

        # 房間 ID 可以指定，也可以由後端自動分配。
        pref_raw = payload.get("room_id")
        # 設定 preferred_room_id。
        preferred_room_id = parse_positive_int(pref_raw, "房號編號") if pref_raw not in (None, "") else None

        # 使用領域物件處理姓名、電話與 Email 格式。
        last_name = GuestName.parse(payload.get("last_name", ""), "姓氏").value
        # 設定 名字：GuestName.parse(payload.get("first_name", ""), "名字").value。
        first_name = GuestName.parse(payload.get("first_name", ""), "名字").value

        # 設定 guest_info：{。
        guest_info = {
            # 姓氏。
            "last_name": last_name,
            # 名字。
            "first_name": first_name,
            # 電子郵件。
            "email": EmailAddress.parse(payload.get("email", "")),
            # 電話。
            "phone": PhoneNumber.parse(payload.get("phone", "")),
        }
        # 真正寫入資料庫由 Repository 的交易完成。
        return self.reservations.create_reservation(
            # 房型 ID。
            type_id=type_id,
            # period。
            period=period,
            # 入住人數。
            guests=guests,
            # guest_info。
            guest_info=guest_info,
            # preferred_room_id。
            preferred_room_id=preferred_room_id,
        )

    # 查訂單時需要身分資訊，不能只知道訂單編號。
    def lookup_bookings(self, payload: dict) -> list[dict]:
        # 設定電話。
        phone = PhoneNumber.parse(payload.get("phone", ""))
        # 設定 resv_raw。
        resv_raw = str(payload.get("reservation_id") or "").strip()
        # 設定 email_raw。
        email_raw = str(payload.get("email") or "").strip()
        # 可依訂單 ID 或 Email 查詢，並搭配電話核對。
        if resv_raw:
            # 設定 訂單 ID。
            rid = parse_positive_int(resv_raw, "訂房編號")
            return self.reservations.lookup_guest_bookings(phone=phone, email=None, reservation_id=rid)
        # 檢查條件是否成立：not email_raw。
        if not email_raw:
            # 拋出例外，中止目前流程：DomainError("請提供電子郵件或訂房編號，搭配完整聯絡電話查詢。")。
            raise DomainError("請提供電子郵件或訂房編號，搭配完整聯絡電話查詢。")
        # 設定 電子郵件。
        email = EmailAddress.parse(email_raw)
        return self.reservations.lookup_guest_bookings(phone=phone, email=email, reservation_id=None)

    # 取消前仍要確認使用者有權操作此訂單。
    def cancel_booking(self, reservation_id: int, payload: dict, *, session_authorized: bool = False) -> dict:
        # 檢查條件是否成立：session_authorized。
        if session_authorized:
            # 將結果回傳給呼叫端：self.reservations.cancel_reservation(reservation_id, session_authorized=True)。
            return self.reservations.cancel_reservation(reservation_id, session_authorized=True)
        # 設定電話。
        phone = PhoneNumber.parse(payload.get("phone", ""))
        # 設定 email_raw。
        email_raw = str(payload.get("email") or "").strip()
        # 設定電子郵件。
        email = EmailAddress.parse(email_raw) if email_raw else None
        return self.reservations.cancel_reservation(reservation_id, phone=phone, email=email, session_authorized=False)

    # 刪除也走相同的身分檢查，不直接從前端刪資料。
    def delete_booking(self, reservation_id: int, payload: dict, *, session_authorized: bool = False) -> dict:
        # 檢查條件是否成立：session_authorized。
        if session_authorized:
            return self.reservations.delete_reservation(reservation_id, session_authorized=True)
        # 設定電話。
        phone = PhoneNumber.parse(payload.get("phone", ""))
        # 設定 email_raw。
        email_raw = str(payload.get("email") or "").strip()
        # 設定電子郵件。
        email = EmailAddress.parse(email_raw) if email_raw else None
        return self.reservations.delete_reservation(reservation_id, phone=phone, email=email, session_authorized=False)

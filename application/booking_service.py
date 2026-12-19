"""Booking Use Cases（下單預覽房號／樓層、確認訂房、自助查單、入住前取消、刪除已取消紀錄）。"""
from decimal import Decimal
import re

from domain.value_objects import (
    ConflictError,
    DomainError,
    EmailAddress,
    PhoneNumber,
    RoomFloor,
    StayPeriod,
)


def parse_positive_int(raw, label: str) -> int:
    text = str(raw if raw is not None else "").strip()
    if not re.fullmatch(r"[1-9][0-9]{0,8}", text):
        raise DomainError(f"{label}須為正整數。")
    return int(text)


class BookingService:
    def __init__(self, catalog_repo, reservation_repo):
        self.catalog = catalog_repo
        self.reservations = reservation_repo

    def prepare_booking_page(self, type_id_raw, check_in_raw, check_out_raw, guests_raw, room_id_raw=None) -> dict:
        type_id = parse_positive_int(type_id_raw, "房型編號")
        guests = parse_positive_int(guests_raw, "入住人數")
        period = StayPeriod.parse(check_in_raw or "", check_out_raw or "")

        room_type = self.catalog.get_room_type_detail(type_id)
        if not room_type or guests > room_type["capacity"]:
            raise DomainError("房型不存在或入住人數超過房型容量。")

        available_rooms = self.catalog.list_available_rooms_for_type(type_id, period)
        if not available_rooms:
            raise ConflictError("此房型在所選日期已無空房，請重新查詢其他日期或房型。")

        selected = available_rooms[0]
        if room_id_raw not in (None, ""):
            pref_id = parse_positive_int(room_id_raw, "房號編號")
            matched = next((r for r in available_rooms if r["room_id"] == pref_id), None)
            if not matched:
                raise ConflictError(
                    "您點選的房間目前已非空房或不屬於此房型，請改選下列其他同房型空房。",
                    payload={"available_alternatives": available_rooms},
                )
            selected = matched

        total_price = Decimal(room_type["base_price"]) * period.nights
        return {
            "stay": {
                "type_id": type_id,
                "arrival": period.check_in.isoformat(),
                "departure": period.check_out.isoformat(),
                "guests": guests,
                "nights": period.nights,
                "room_id": selected["room_id"],
                "room_number": selected["room_number"],
                "floor": selected["floor"],
            },
            "room": {
                "type_name": room_type["type_name"],
                "base_price": room_type["base_price"],
                "capacity": room_type["capacity"],
                "area_sqm": room_type["area_sqm"],
                "bed_config": room_type["bed_config"],
                "window_view": room_type["window_view"],
                "lighting_note": room_type["lighting_note"],
                "total_price": total_price,
            },
            "available_rooms": available_rooms,
        }

    def create_booking(self, payload: dict) -> dict:
        type_id = parse_positive_int(payload.get("type_id"), "房型編號")
        guests = parse_positive_int(payload.get("guests"), "入住人數")
        period = StayPeriod.parse(payload.get("check_in", ""), payload.get("check_out", ""))

        pref_raw = payload.get("room_id")
        preferred_room_id = parse_positive_int(pref_raw, "房號編號") if pref_raw not in (None, "") else None

        last_name = (payload.get("last_name") or "").strip()
        first_name = (payload.get("first_name") or "").strip()
        if not (0 < len(last_name) <= 80 and last_name.isprintable()):
            raise DomainError("請填寫有效的姓氏。")
        if not (0 < len(first_name) <= 80 and first_name.isprintable()):
            raise DomainError("請填寫有效的名字。")

        guest_info = {
            "last_name": last_name,
            "first_name": first_name,
            "email": EmailAddress.parse(payload.get("email", "")),
            "phone": PhoneNumber.parse(payload.get("phone", "")),
        }
        return self.reservations.create_reservation(
            type_id=type_id,
            period=period,
            guests=guests,
            guest_info=guest_info,
            preferred_room_id=preferred_room_id,
        )

    def lookup_bookings(self, payload: dict) -> list[dict]:
        phone = PhoneNumber.parse(payload.get("phone", ""))
        resv_raw = str(payload.get("reservation_id") or "").strip()
        email_raw = str(payload.get("email") or "").strip()
        if resv_raw:
            rid = parse_positive_int(resv_raw, "訂房編號")
            return self.reservations.lookup_guest_bookings(phone=phone, email=None, reservation_id=rid)
        if not email_raw:
            raise DomainError("請提供電子郵件或訂房編號，搭配完整聯絡電話查詢。")
        email = EmailAddress.parse(email_raw)
        return self.reservations.lookup_guest_bookings(phone=phone, email=email, reservation_id=None)

    def cancel_booking(self, reservation_id: int, payload: dict, *, session_authorized: bool = False) -> dict:
        if session_authorized:
            return self.reservations.cancel_reservation(reservation_id, session_authorized=True)
        phone = PhoneNumber.parse(payload.get("phone", ""))
        email_raw = str(payload.get("email") or "").strip()
        email = EmailAddress.parse(email_raw) if email_raw else None
        return self.reservations.cancel_reservation(reservation_id, phone=phone, email=email, session_authorized=False)

    def delete_booking(self, reservation_id: int, payload: dict, *, session_authorized: bool = False) -> dict:
        if session_authorized:
            return self.reservations.delete_reservation(reservation_id, session_authorized=True)
        phone = PhoneNumber.parse(payload.get("phone", ""))
        email_raw = str(payload.get("email") or "").strip()
        email = EmailAddress.parse(email_raw) if email_raw else None
        return self.reservations.delete_reservation(reservation_id, phone=phone, email=email, session_authorized=False)

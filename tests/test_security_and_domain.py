"""Red-Capable 安全與領域核心測試（涵蓋紅隊 P0-1, P0-2, P0-3, P0-5, P0-6）。"""
from datetime import date, timedelta
from decimal import Decimal
from secrets import token_bytes
import unittest
from unittest.mock import MagicMock, patch

import app as hotel_app
from domain.policies import ReservationPolicy, assert_guest_phone_matches
from domain.value_objects import (
    ConflictError,
    DomainError,
    EmailAddress,
    GuestName,
    PhoneNumber,
    RoomFloor,
    StayPeriod,
    taipei_today,
)
from infrastructure.pg_repositories import PostgresReservationRepo
from presentation.security import lookup_limiter


class SecurityAndDomainTests(unittest.TestCase):
    def setUp(self):
        hotel_app.app.secret_key = token_bytes(32)
        self.client = hotel_app.app.test_client()
        lookup_limiter.reset()

    def test_global_default_deny_csrf_every_mutating_route(self):
        """動態掃描全站所有寫入端點，缺 X-CSRF-Token 100% 必須回 403！"""
        checked = 0
        for rule in hotel_app.app.url_map.iter_rules():
            for method in (rule.methods or set()) - {"GET", "HEAD", "OPTIONS"}:
                path = rule.rule.replace("<int:reservation_id>", "1").replace("<int:type_id>", "1")
                resp = self.client.open(path, method=method, json={})
                self.assertEqual(resp.status_code, 403, f"{method} {path} 竟未阻擋缺 CSRF 請求！")
                checked += 1
        self.assertGreaterEqual(checked, 6)

    def test_guest_name_rejects_numbers_and_symbols(self):
        for bad in ("1", "23", "１２", "陳123", "Alice2", "@@", "-林", "林-", ""):
            with self.subTest(bad=bad), self.assertRaises(DomainError):
                GuestName.parse(bad, "姓氏")
        for ok in ("林", "星禾", "歐陽", "Mary Jane", "O'Connor", "巴奈·庫穗"):
            with self.subTest(ok=ok):
                self.assertTrue(GuestName.parse(ok, "姓名").value)

    def test_phone_number_vo_normalization(self):
        p1 = PhoneNumber.parse("0912-345-678")
        p2 = PhoneNumber.parse("+886 912 345 678")
        p3 = PhoneNumber.parse("０９１２３４５６７８")
        self.assertEqual(p1, p2)
        self.assertEqual(p1, p3)
        self.assertEqual(p1.normalized, "0912345678")
        for bad in ("DEMO", "01", "TEST-PHONE-01", "abc"):
            with self.subTest(bad=bad), self.assertRaises(DomainError):
                PhoneNumber.parse(bad)

    def test_upsert_guest_phone_hijack_blocked(self):
        """紅隊 P0-1：既有 email 不同手機必須拋 ConflictError (409)，絕不覆寫。"""
        with self.assertRaises(ConflictError):
            assert_guest_phone_matches("0900-000-001", PhoneNumber.parse("0999-888-777"))
        # 相同號碼不同格式允許通過
        assert_guest_phone_matches("0900-000-001", PhoneNumber.parse("+886 900 000 001"))

    def test_cancel_cutoff_strict_and_logic(self):
        """紅隊 P0-3：入住當日或入住中（check_in <= today）絕對不可取消。"""
        today = taipei_today()
        self.assertTrue(ReservationPolicy.can_cancel("Confirmed", today + timedelta(days=1), today))
        self.assertTrue(ReservationPolicy.can_cancel("Pending", today + timedelta(days=2), today))
        self.assertFalse(ReservationPolicy.can_cancel("Confirmed", today, today))
        self.assertFalse(ReservationPolicy.can_cancel("Confirmed", today - timedelta(days=1), today))
        self.assertFalse(ReservationPolicy.can_cancel("Completed", today + timedelta(days=5), today))
        self.assertFalse(ReservationPolicy.can_cancel("Cancelled", today + timedelta(days=5), today))

    def test_lock_preferred_room_enforces_type_id_anti_price_tampering(self):
        """紅隊 P0-2：SQL 必須同時限定 room_id 與 type_id，查無時拋 DomainError 拒訂。"""
        repo = PostgresReservationRepo()
        fake_conn = MagicMock()
        fake_conn.execute.return_value.fetchone.return_value = None
        today = taipei_today()
        period = StayPeriod(today + timedelta(days=5), today + timedelta(days=6))
        with self.assertRaises(DomainError):
            repo._lock_preferred_room(fake_conn, type_id=1, preferred_room_id=13, period=period)
        sql_sent, params = fake_conn.execute.call_args.args
        self.assertIn("r.type_id = %s", sql_sent)
        self.assertEqual(params, (13, 1))

    def test_room_floor_derivation(self):
        self.assertEqual(RoomFloor.from_room_number("201").label, "2F")
        self.assertEqual(RoomFloor.from_room_number("601").label, "6F")
        self.assertEqual(RoomFloor.from_room_number("1205").label, "12F")

    def test_lookup_rate_limit_and_uniform_error(self):
        with self.client.session_transaction() as s:
            s["csrf"] = "tok"
        with patch.object(hotel_app.booking_service, "lookup_bookings", return_value=[]):
            bodies = []
            for _ in range(10):
                r = self.client.post(
                    "/api/my-bookings/lookup",
                    json={"phone": "0900-000-001", "email": "nobody@example.invalid"},
                    headers={"X-CSRF-Token": "tok"},
                )
                self.assertEqual(r.status_code, 404)
                bodies.append(r.get_data(as_text=True))
            self.assertEqual(len(set(bodies)), 1)
            # 第 11 次必須觸發 429 限流
            r11 = self.client.post(
                "/api/my-bookings/lookup",
                json={"phone": "0900-000-001", "email": "nobody@example.invalid"},
                headers={"X-CSRF-Token": "tok"},
            )
            self.assertEqual(r11.status_code, 429)


if __name__ == "__main__":
    unittest.main()

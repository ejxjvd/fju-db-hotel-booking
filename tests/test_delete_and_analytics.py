"""離線測試：驗證 /analytics（移除數學式、日期篩選、每日營收、房態樞紐）與 DELETE /api/reservations/<id>。"""
from datetime import date
from secrets import token_bytes
from time import time
import unittest
from unittest.mock import MagicMock, patch

import app as hotel_app


class MockConn:
    """模擬 psycopg connection.execute() 回傳序列。"""
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql.strip(), params))
        res = self.responses.pop(0) if self.responses else None
        m = MagicMock()
        if isinstance(res, list):
            m.fetchall.return_value = res
            m.fetchone.return_value = res[0] if res else None
        else:
            m.fetchone.return_value = res
            m.fetchall.return_value = [res] if res else []
        return m


class DeleteAndAnalyticsTests(unittest.TestCase):
    def setUp(self):
        hotel_app.app.secret_key = token_bytes(32)
        self.client = hotel_app.app.test_client()

    def _grant(self, rid):
        with self.client.session_transaction() as sess:
            sess["csrf"] = "tok"
            sess["orders"] = {str(rid): int(time()) + 600}

    def test_delete_requires_csrf(self):
        self._grant(12)
        resp = self.client.delete("/api/reservations/12")
        self.assertEqual(resp.status_code, 403)

    def test_delete_requires_session_grant(self):
        with self.client.session_transaction() as sess:
            sess["csrf"] = "tok"
        resp = self.client.delete("/api/reservations/12", headers={"X-CSRF-Token": "tok"})
        self.assertEqual(resp.status_code, 403)

    def test_delete_pending_unpaid_succeeds(self):
        self._grant(12)
        conn = MockConn([
            {"status": "Pending"},
            None,
            None,
            {"reservation_id": 12},
        ])
        cm = MagicMock()
        cm.__enter__.return_value = conn
        cm.__exit__.return_value = False
        with patch.object(hotel_app, "write_database", return_value=cm):
            resp = self.client.delete("/api/reservations/12", headers={"X-CSRF-Token": "tok"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["deleted_reservation_id"], 12)
        self.assertTrue(any("DELETE FROM public.reservations" in c[0] for c in conn.calls))

    def test_delete_confirmed_or_paid_rejected(self):
        self._grant(13)
        conn = MockConn([{"status": "Confirmed"}])
        cm = MagicMock()
        cm.__enter__.return_value = conn
        cm.__exit__.return_value = False
        with patch.object(hotel_app, "write_database", return_value=cm):
            resp = self.client.delete("/api/reservations/13", headers={"X-CSRF-Token": "tok"})
        self.assertEqual(resp.status_code, 409)

        conn2 = MockConn([{"status": "Pending"}, {"?column?": 1}])
        cm2 = MagicMock()
        cm2.__enter__.return_value = conn2
        cm2.__exit__.return_value = False
        with patch.object(hotel_app, "write_database", return_value=cm2):
            resp2 = self.client.delete("/api/reservations/13", headers={"X-CSRF-Token": "tok"})
        self.assertEqual(resp2.status_code, 409)

    def test_analytics_page_hides_math_and_renders_dashboard(self):
        resp_page = self.client.get("/analytics")
        self.assertEqual(resp_page.status_code, 200)
        html = resp_page.get_data(as_text=True)
        self.assertIn("營運營收與即時房態儀表板", html)
        self.assertIn("房型定價與營收對照分析", html)
        self.assertIn("每日營收與入住房數統計", html)
        self.assertIn("房況樞紐總覽與分樓層房態圖", html)
        self.assertNotIn("NOT (existing.check_in_date", html)
        self.assertNotIn("空房間判定方法", html)
        self.assertNotIn("HAVING AVG(rating)", html)

    def test_analytics_api_filters_and_validation(self):
        sample = {
            "filters": {"start_date": "2026-12-01", "end_date": "2026-12-19", "target_date": "2026-12-19", "range": "custom"},
            "overall": {"active_orders": 12, "total_revenue": 64000, "paid_revenue": 57000},
            "revenue_by_type": [{"type_name": "總統套房", "base_price": 8800, "total_revenue": 35200}],
            "daily_revenue": [{"date": "2026-12-19", "occupied_rooms": 2, "nightly_revenue": 7000, "new_bookings": 1}],
            "top_rated_types": [],
            "room_inventory": [],
            "room_pivot": [{"floor": "3F", "type_name": "豪華雙人房", "total_rooms": 3, "available_rooms": 1, "occupied_rooms": 1, "cleaning_rooms": 0, "maintenance_rooms": 1}],
            "room_rack": [{"room_number": "301", "floor": "3F", "effective_status": "Occupied"}],
        }
        with patch.object(hotel_app, "query_analytics", return_value=sample) as mock_q:
            resp = self.client.get("/api/analytics?start_date=2026-12-01&end_date=2026-12-19&target_date=2026-12-19")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["overall"]["active_orders"], 12)
        self.assertEqual(len(body["daily_revenue"]), 1)
        self.assertEqual(body["room_pivot"][0]["occupied_rooms"], 1)
        mock_q.assert_called_once_with(
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 19),
            target_date=date(2026, 12, 19),
            all_time=False,
        )

        # 無效區間回 400
        self.assertEqual(self.client.get("/api/analytics?start_date=2026-12-20&end_date=2026-12-01").status_code, 400)
        self.assertEqual(self.client.get("/api/analytics?start_date=2026-12-01").status_code, 400)

    def test_fake_payment_routes_disabled(self):
        self.assertEqual(self.client.get("/payment?reservation_id=1").status_code, 404)
        self.assertEqual(
            self.client.post("/api/payments", json={"reservation_id": 1, "payment_method": "Cash"}).status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()

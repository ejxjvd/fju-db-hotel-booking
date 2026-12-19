"""離線測試：驗證 /analytics 與 DELETE /api/reservations/<id> 之授權、CSRF 與交易邏輯。"""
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

    def test_analytics_page_and_api(self):
        resp_page = self.client.get("/analytics")
        self.assertEqual(resp_page.status_code, 200)
        self.assertIn("營收報表與空房間判定方法", resp_page.get_data(as_text=True))

        sample = {
            "overall": {"active_orders": 9, "total_revenue": 31800},
            "revenue_by_type": [],
            "top_rated_types": [],
            "room_inventory": [],
        }
        with patch.object(hotel_app, "query_analytics", return_value=sample):
            resp_api = self.client.get("/api/analytics")
        self.assertEqual(resp_api.status_code, 200)
        self.assertEqual(resp_api.get_json()["overall"]["active_orders"], 9)

    def test_fake_payment_routes_disabled(self):
        self.assertEqual(self.client.get("/payment?reservation_id=1").status_code, 404)
        self.assertEqual(
            self.client.post("/api/payments", json={"reservation_id": 1, "payment_method": "Cash"}).status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()

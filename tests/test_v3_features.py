"""V3.0 功能測試：房型內頁、Agoda 即時房態（零營收）、預選房號、我的訂房取消與多筆評價。"""
from datetime import timedelta
from decimal import Decimal
from secrets import token_bytes
import unittest
from unittest.mock import patch

import app as hotel_app
from domain.value_objects import StayPeriod, taipei_today
from presentation.security import lookup_limiter


class V3FeaturesTests(unittest.TestCase):
    def setUp(self):
        hotel_app.app.secret_key = token_bytes(32)
        self.client = hotel_app.app.test_client()
        lookup_limiter.reset()
        with self.client.session_transaction() as s:
            s["csrf"] = "tok"

    def test_legacy_analytics_retired_and_no_revenue_on_availability(self):
        r_redir = self.client.get("/analytics")
        self.assertEqual(r_redir.status_code, 302)
        self.assertIn("/availability", r_redir.headers.get("Location", ""))

        r_gone = self.client.get("/api/analytics")
        self.assertEqual(r_gone.status_code, 410)

        r_page = self.client.get("/availability")
        self.assertEqual(r_page.status_code, 200)
        html = r_page.get_data(as_text=True)
        for forbidden in ("期間訂單總營收", "期間已實收金額", "每日營收", "房型營收分析", "total_revenue"):
            self.assertNotIn(forbidden, html)
        self.assertIn("立即預訂", html)

    def test_availability_past_date_not_bookable(self):
        today = taipei_today()
        fake_rack = {
            "period": {"check_in": (today - timedelta(days=2)).isoformat(), "check_out": (today - timedelta(days=1)).isoformat(), "nights": 1, "bookable": False},
            "summary": {"total_rooms": 14, "available_rooms": 8, "available_capacity": 18, "total_capacity": 35, "min_price": 1800, "max_price": 8800, "avg_price": 3957},
            "floors_with_availability": [],
            "top_rated_types": [],
            "room_pivot": [],
            "room_rack": [],
        }
        with patch.object(hotel_app.catalog_repo, "get_room_rack", return_value=fake_rack):
            resp = self.client.get(
                f"/api/availability?check_in={(today - timedelta(days=2)).isoformat()}&check_out={(today - timedelta(days=1)).isoformat()}"
            )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.get_json()["period"]["bookable"])

    def test_room_detail_page_and_api_includes_type_id(self):
        sample_room = {
            "type_id": 3,
            "type_name": "尊爵雙人房",
            "description": "高樓層景觀房",
            "base_price": Decimal("3500"),
            "capacity": 2,
            "area_sqm": 34,
            "bed_config": "加大雙人床",
            "floor_range": "4F",
            "window_view": "高樓層整面大片落地窗",
            "lighting_note": "高透光雙面採光格局",
            "detailed_intro": "採用高透光整面落地玻璃窗",
            "total_rooms": 3,
            "amenities": [{"amenity_id": 1, "name": "大片落地窗", "category": "採光與景觀", "description": "無遮蔽"}],
            "amenity_names": "大片落地窗",
            "review_count": 5,
            "average_rating": 4.4,
            "reviews": [{"rating": 5, "comment": "採光超棒！", "review_date": "2026-12-01"}],
            "upcoming_blocks": [],
        }
        with patch.object(hotel_app.catalog_repo, "list_room_types_detail", return_value=[sample_room]):
            api = self.client.get("/api/room-types")
        self.assertEqual(api.status_code, 200)
        self.assertEqual(api.get_json()[0]["type_id"], 3)

        with patch.object(hotel_app.catalog_repo, "get_room_type_detail", return_value=sample_room):
            page = self.client.get("/rooms/3")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("高透光雙面採光格局", html)
        self.assertIn("大片落地窗", html)

    def test_booking_page_shows_floor_and_room_number(self):
        today = taipei_today()
        d1 = (today + timedelta(days=3)).isoformat()
        d2 = (today + timedelta(days=5)).isoformat()
        rt = {
            "type_id": 3, "type_name": "尊爵雙人房", "base_price": Decimal("3500"),
            "capacity": 2, "area_sqm": 34, "bed_config": "加大雙人床",
            "window_view": "整面大片落地窗", "lighting_note": "高透光",
        }
        avail = [
            {"room_id": 7, "room_number": "401", "floor": "4F"},
            {"room_id": 8, "room_number": "402", "floor": "4F"},
        ]
        with patch.object(hotel_app.catalog_repo, "get_room_type_detail", return_value=rt), \
             patch.object(hotel_app.catalog_repo, "list_available_rooms_for_type", return_value=avail):
            resp = self.client.get(f"/booking?type_id=3&room_id=8&check_in={d1}&check_out={d2}&guests=2")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("4F · 402 號房", html)
        self.assertIn("room-switcher", html)

    def test_multi_booking_review_lookup_picker(self):
        stays = [
            {"reservation_id": 1, "type_name": "標準單人房", "room_number": "201", "floor": "2F", "check_in": "2026-11-22", "check_out": "2026-11-24", "already_reviewed": True, "my_rating": 4, "expired": False, "can_submit": False},
            {"reservation_id": 2, "type_name": "標準單人房", "room_number": "203", "floor": "2F", "check_in": "2026-12-09", "check_out": "2026-12-11", "already_reviewed": False, "my_rating": None, "expired": False, "can_submit": True},
        ]
        with patch.object(hotel_app.review_repo, "lookup_reviewable", return_value=stays):
            resp = self.client.post(
                "/api/reviews/lookup",
                json={"phone": "+886 900-000-001", "email": "hb4-01@example.invalid"},
                headers={"X-CSRF-Token": "tok"},
            )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()["stays"]
        self.assertEqual(len(body), 2)
        self.assertFalse(body[0]["can_submit"])
        self.assertTrue(body[1]["can_submit"])

    def test_cancel_and_my_bookings_page_render(self):
        self.assertEqual(self.client.get("/my-bookings").status_code, 200)
        with patch.object(hotel_app.reservation_repo, "cancel_reservation", return_value={"reservation_id": 29, "status": "Cancelled"}):
            resp = self.client.post(
                "/api/reservations/29/cancel",
                json={"phone": "0900-000-001", "email": "hb4-01@example.invalid"},
                headers={"X-CSRF-Token": "tok"},
            )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["status"], "Cancelled")

    def test_legacy_review_code_removed_and_demo_hint_present(self):
        r_page = self.client.get("/reviews")
        self.assertEqual(r_page.status_code, 200)
        html = r_page.get_data(as_text=True)
        self.assertNotIn("舊版評價碼", html)
        self.assertIn("一鍵帶入範例帳號並查詢", html)
        r_old = self.client.post(
            "/api/reviews",
            json={"reservation_id": 1, "rating": 5, "comment": "很棒", "auth_mode": "review_code", "review_code": "a" * 32},
            headers={"X-CSRF-Token": "tok"},
        )
        self.assertEqual(r_old.status_code, 400)
        self.assertIn("已停用舊版評價碼", r_old.get_json()["message"])

        r_js = self.client.get("/static/js/availability.js")
        self.assertEqual(r_js.status_code, 200)
        self.assertNotIn("快速下訂空房", r_js.get_data(as_text=True))
        r_js.close()


if __name__ == "__main__":
    unittest.main()

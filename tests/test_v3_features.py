# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""V3.0 功能測試：房型內頁、Agoda 即時房態（零營收）、預選房號、我的訂房取消與多筆評價。"""
# 從 datetime 匯入這裡要使用的功能：timedelta。
from datetime import timedelta
# 從 decimal 匯入這裡要使用的功能：Decimal。
from decimal import Decimal
# 從 secrets 匯入這裡要使用的功能：token_bytes。
from secrets import token_bytes
# 載入 unittest 模組，供後面的程式使用。
import unittest
# 從 unittest.mock 匯入這裡要使用的功能：patch。
from unittest.mock import patch

# 載入 app as hotel_app 模組，供後面的程式使用。
import app as hotel_app
# 從 domain.value_objects 匯入這裡要使用的功能：StayPeriod, taipei_today。
from domain.value_objects import StayPeriod, taipei_today
# 從 presentation.security 匯入這裡要使用的功能：lookup_limiter。
from presentation.security import lookup_limiter


# 驗證 V3 網站功能和舊版功能退役後的行為。
class V3FeaturesTests(unittest.TestCase):
    # 初始化測試用 Flask 客戶端。
    def setUp(self):
        # 設定 hotel_app.app.secret_key：token_bytes(32)。
        hotel_app.app.secret_key = token_bytes(32)
        # 設定 self.client：hotel_app.app.test_client()。
        self.client = hotel_app.app.test_client()
        # 呼叫 lookup_limiter.reset，執行這一步操作。
        lookup_limiter.reset()
        # 進入受管理的資源／交易區塊，離開時由它處理清理：self.client.session_transaction() as s。
        with self.client.session_transaction() as s:
            # 設定 s["csrf"]："tok"。
            s["csrf"] = "tok"

    # 確認舊版分析功能停用，房況頁不顯示營收。
    def test_legacy_analytics_retired_and_no_revenue_on_availability(self):
        # 設定 r_redir：self.client.get("/analytics")。
        r_redir = self.client.get("/analytics")
        # 檢查此測試的預期結果：self.assertEqual(r_redir.status_code, 302)。
        self.assertEqual(r_redir.status_code, 302)
        # 檢查此測試的預期結果：self.assertIn("/availability", r_redir.headers.get("Location", ""))。
        self.assertIn("/availability", r_redir.headers.get("Location", ""))

        # 設定 r_gone：self.client.get("/api/analytics")。
        r_gone = self.client.get("/api/analytics")
        # 檢查此測試的預期結果：self.assertEqual(r_gone.status_code, 410)。
        self.assertEqual(r_gone.status_code, 410)

        # 設定 r_page：self.client.get("/availability")。
        r_page = self.client.get("/availability")
        # 檢查此測試的預期結果：self.assertEqual(r_page.status_code, 200)。
        self.assertEqual(r_page.status_code, 200)
        # 設定 html：r_page.get_data(as_text=True)。
        html = r_page.get_data(as_text=True)
        # 逐一處理迴圈中的項目：forbidden in ("期間訂單總營收", "期間已實收金額", "每日營收", "房型營收分析", "total_revenue")。
        for forbidden in ("期間訂單總營收", "期間已實收金額", "每日營收", "房型營收分析", "total_revenue"):
            # 檢查此測試的預期結果：self.assertNotIn(forbidden, html)。
            self.assertNotIn(forbidden, html)
        # 檢查此測試的預期結果：self.assertIn("立即預訂", html)。
        self.assertIn("立即預訂", html)

    # 確認過去日期可以查詢但不能訂房。
    def test_availability_past_date_not_bookable(self):
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 設定 fake_rack：{。
        fake_rack = {
            # 在回傳／設定資料中放入 period。
            "period": {"check_in": (today - timedelta(days=2)).isoformat(), "check_out": (today - timedelta(days=1)).isoformat(), "nights": 1, "bookable": False},
            # 在回傳／設定資料中放入 摘要。
            "summary": {"total_rooms": 14, "available_rooms": 8, "available_capacity": 18, "total_capacity": 35, "min_price": 1800, "max_price": 8800, "avg_price": 3957},
            # 在回傳／設定資料中放入 floors_with_availability。
            "floors_with_availability": [],
            # 在回傳／設定資料中放入 top_rated_types。
            "top_rated_types": [],
            # 在回傳／設定資料中放入 room_pivot。
            "room_pivot": [],
            # 在回傳／設定資料中放入 room_rack。
            "room_rack": [],
        }
        # 進入受管理的資源／交易區塊，離開時由它處理清理：patch.object(hotel_app.catalog_repo, "get_room_rack", return_value=fake_rack)。
        with patch.object(hotel_app.catalog_repo, "get_room_rack", return_value=fake_rack):
            # 設定 resp：self.client.get(。
            resp = self.client.get(
                f"/api/availability?check_in={(today - timedelta(days=2)).isoformat()}&check_out={(today - timedelta(days=1)).isoformat()}"
            )
        # 檢查此測試的預期結果：self.assertEqual(resp.status_code, 200)。
        self.assertEqual(resp.status_code, 200)
        # 檢查此測試的預期結果：self.assertFalse(resp.get_json()["period"]["bookable"])。
        self.assertFalse(resp.get_json()["period"]["bookable"])

    # 測試房型詳細頁及 API 都包含正確的房型識別。
    def test_room_detail_page_and_api_includes_type_id(self):
        # 設定 sample_room：{。
        sample_room = {
            # 在回傳／設定資料中放入 房型 ID。
            "type_id": 3,
            # 在回傳／設定資料中放入 房型名稱。
            "type_name": "尊爵雙人房",
            # 在回傳／設定資料中放入 描述。
            "description": "高樓層景觀房",
            # 在回傳／設定資料中放入 每晚房價。
            "base_price": Decimal("3500"),
            # 在回傳／設定資料中放入 可容納人數。
            "capacity": 2,
            # 在回傳／設定資料中放入 房間面積（平方公尺）。
            "area_sqm": 34,
            # 在回傳／設定資料中放入 床型配置。
            "bed_config": "加大雙人床",
            # 在回傳／設定資料中放入 樓層範圍。
            "floor_range": "4F",
            # 在回傳／設定資料中放入 窗戶與景觀。
            "window_view": "高樓層整面大片落地窗",
            # 在回傳／設定資料中放入 採光說明。
            "lighting_note": "高透光雙面採光格局",
            # 在回傳／設定資料中放入 詳細介紹。
            "detailed_intro": "採用高透光整面落地玻璃窗",
            # 在回傳／設定資料中放入 total_rooms。
            "total_rooms": 3,
            # 在回傳／設定資料中放入 設施資料。
            "amenities": [{"amenity_id": 1, "name": "大片落地窗", "category": "採光與景觀", "description": "無遮蔽"}],
            # 在回傳／設定資料中放入 amenity_names。
            "amenity_names": "大片落地窗",
            # 在回傳／設定資料中放入 評價數量。
            "review_count": 5,
            # 在回傳／設定資料中放入 average_rating。
            "average_rating": 4.4,
            # 在回傳／設定資料中放入 reviews。
            "reviews": [{"rating": 5, "comment": "採光超棒！", "review_date": "2026-12-01"}],
            # 在回傳／設定資料中放入 upcoming_blocks。
            "upcoming_blocks": [],
        }
        # 進入受管理的資源／交易區塊，離開時由它處理清理：patch.object(hotel_app.catalog_repo, "list_room_types_detail", return_value=[sample_r…。
        with patch.object(hotel_app.catalog_repo, "list_room_types_detail", return_value=[sample_room]):
            # 設定 api：self.client.get("/api/room-types")。
            api = self.client.get("/api/room-types")
        # 檢查此測試的預期結果：self.assertEqual(api.status_code, 200)。
        self.assertEqual(api.status_code, 200)
        # 檢查此測試的預期結果：self.assertEqual(api.get_json()[0]["type_id"], 3)。
        self.assertEqual(api.get_json()[0]["type_id"], 3)

        # 進入受管理的資源／交易區塊，離開時由它處理清理：patch.object(hotel_app.catalog_repo, "get_room_type_detail", return_value=sample_room…。
        with patch.object(hotel_app.catalog_repo, "get_room_type_detail", return_value=sample_room):
            # 設定 page：self.client.get("/rooms/3")。
            page = self.client.get("/rooms/3")
        # 檢查此測試的預期結果：self.assertEqual(page.status_code, 200)。
        self.assertEqual(page.status_code, 200)
        # 設定 html：page.get_data(as_text=True)。
        html = page.get_data(as_text=True)
        # 檢查此測試的預期結果：self.assertIn("高透光雙面採光格局", html)。
        self.assertIn("高透光雙面採光格局", html)
        # 檢查此測試的預期結果：self.assertIn("大片落地窗", html)。
        self.assertIn("大片落地窗", html)

    # 確認訂房頁顯示房號及樓層。
    def test_booking_page_shows_floor_and_room_number(self):
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 設定 d1：(today + timedelta(days=3)).isoformat()。
        d1 = (today + timedelta(days=3)).isoformat()
        # 設定 d2：(today + timedelta(days=5)).isoformat()。
        d2 = (today + timedelta(days=5)).isoformat()
        # 設定 房型資料：{。
        rt = {
            # 在回傳／設定資料中放入 房型 ID。
            "type_id": 3, "type_name": "尊爵雙人房", "base_price": Decimal("3500"),
            # 在回傳／設定資料中放入 可容納人數。
            "capacity": 2, "area_sqm": 34, "bed_config": "加大雙人床",
            # 在回傳／設定資料中放入 窗戶與景觀。
            "window_view": "整面大片落地窗", "lighting_note": "高透光",
        }
        # 設定 avail：[。
        avail = [
            # 提供這一步所需的參數、值或運算式：{"room_id": 7, "room_number": "401", "floor": "4F"},。
            {"room_id": 7, "room_number": "401", "floor": "4F"},
            # 提供這一步所需的參數、值或運算式：{"room_id": 8, "room_number": "402", "floor": "4F"},。
            {"room_id": 8, "room_number": "402", "floor": "4F"},
        ]
        # 進入受管理的資源／交易區塊，離開時由它處理清理：patch.object(hotel_app.catalog_repo, "get_room_type_detail", return_value=rt), \。
        with patch.object(hotel_app.catalog_repo, "get_room_type_detail", return_value=rt), \
             patch.object(hotel_app.catalog_repo, "list_available_rooms_for_type", return_value=avail):
            resp = self.client.get(f"/booking?type_id=3&room_id=8&check_in={d1}&check_out={d2}&guests=2")
        # 檢查此測試的預期結果：self.assertEqual(resp.status_code, 200)。
        self.assertEqual(resp.status_code, 200)
        # 設定 html：resp.get_data(as_text=True)。
        html = resp.get_data(as_text=True)
        # 檢查此測試的預期結果：self.assertIn("4F · 402 號房", html)。
        self.assertIn("4F · 402 號房", html)
        # 檢查此測試的預期結果：self.assertIn("room-switcher", html)。
        self.assertIn("room-switcher", html)

    # 測試同一客人多筆住宿的評價選擇流程。
    def test_multi_booking_review_lookup_picker(self):
        # 設定 stays：[。
        stays = [
            # 提供這一步所需的參數、值或運算式：{"reservation_id": 1, "type_name": "標準單人房", "room_number": "201", "floor": "2F", "che…。
            {"reservation_id": 1, "type_name": "標準單人房", "room_number": "201", "floor": "2F", "check_in": "2026-11-22", "check_out": "2026-11-24", "already_reviewed": True, "my_rating": 4, "expired": False, "can_submit": False},
            # 提供這一步所需的參數、值或運算式：{"reservation_id": 2, "type_name": "標準單人房", "room_number": "203", "floor": "2F", "che…。
            {"reservation_id": 2, "type_name": "標準單人房", "room_number": "203", "floor": "2F", "check_in": "2026-12-09", "check_out": "2026-12-11", "already_reviewed": False, "my_rating": None, "expired": False, "can_submit": True},
        ]
        # 進入受管理的資源／交易區塊，離開時由它處理清理：patch.object(hotel_app.review_repo, "lookup_reviewable", return_value=stays)。
        with patch.object(hotel_app.review_repo, "lookup_reviewable", return_value=stays):
            # 設定 resp：self.client.post(。
            resp = self.client.post(
                # 提供這一步所需的參數、值或運算式："/api/reviews/lookup",。
                "/api/reviews/lookup",
                # 設定 json：{"phone": "+886 900-000-001", "email": "hb4-01@example.invalid"}。
                json={"phone": "+886 900-000-001", "email": "hb4-01@example.invalid"},
                # 設定 HTTP 標頭：{"X-CSRF-Token": "tok"}。
                headers={"X-CSRF-Token": "tok"},
            )
        # 檢查此測試的預期結果：self.assertEqual(resp.status_code, 200)。
        self.assertEqual(resp.status_code, 200)
        # 設定 回應或請求內容：resp.get_json()["stays"]。
        body = resp.get_json()["stays"]
        # 檢查此測試的預期結果：self.assertEqual(len(body), 2)。
        self.assertEqual(len(body), 2)
        # 檢查此測試的預期結果：self.assertFalse(body[0]["can_submit"])。
        self.assertFalse(body[0]["can_submit"])
        # 檢查此測試的預期結果：self.assertTrue(body[1]["can_submit"])。
        self.assertTrue(body[1]["can_submit"])

    # 測試取消與我的訂單頁面能正常呈現。
    def test_cancel_and_my_bookings_page_render(self):
        # 檢查此測試的預期結果：self.assertEqual(self.client.get("/my-bookings").status_code, 200)。
        self.assertEqual(self.client.get("/my-bookings").status_code, 200)
        # 進入受管理的資源／交易區塊，離開時由它處理清理：patch.object(hotel_app.reservation_repo, "cancel_reservation", return_value={"reserva…。
        with patch.object(hotel_app.reservation_repo, "cancel_reservation", return_value={"reservation_id": 29, "status": "Cancelled"}):
            # 設定 resp：self.client.post(。
            resp = self.client.post(
                # 提供這一步所需的參數、值或運算式："/api/reservations/29/cancel",。
                "/api/reservations/29/cancel",
                # 設定 json：{"phone": "0900-000-001", "email": "hb4-01@example.invalid"}。
                json={"phone": "0900-000-001", "email": "hb4-01@example.invalid"},
                # 設定 HTTP 標頭：{"X-CSRF-Token": "tok"}。
                headers={"X-CSRF-Token": "tok"},
            )
        # 檢查此測試的預期結果：self.assertEqual(resp.status_code, 200)。
        self.assertEqual(resp.status_code, 200)
        # 檢查此測試的預期結果：self.assertEqual(resp.get_json()["status"], "Cancelled")。
        self.assertEqual(resp.get_json()["status"], "Cancelled")

    # 驗證舊版評價碼不再使用，且畫面有適合的提示。
    def test_legacy_review_code_removed_and_demo_hint_present(self):
        # 設定 r_page：self.client.get("/reviews")。
        r_page = self.client.get("/reviews")
        # 檢查此測試的預期結果：self.assertEqual(r_page.status_code, 200)。
        self.assertEqual(r_page.status_code, 200)
        # 設定 html：r_page.get_data(as_text=True)。
        html = r_page.get_data(as_text=True)
        # 檢查此測試的預期結果：self.assertNotIn("舊版評價碼", html)。
        self.assertNotIn("舊版評價碼", html)
        # 檢查此測試的預期結果：self.assertIn("一鍵帶入範例帳號並查詢", html)。
        self.assertIn("一鍵帶入範例帳號並查詢", html)
        # 設定 r_old：self.client.post(。
        r_old = self.client.post(
            # 提供這一步所需的參數、值或運算式："/api/reviews",。
            "/api/reviews",
            # 設定 json：{"reservation_id": 1, "rating": 5, "comment": "很棒", "auth_mode": "review_code", "revi…。
            json={"reservation_id": 1, "rating": 5, "comment": "很棒", "auth_mode": "review_code", "review_code": "a" * 32},
            # 設定 HTTP 標頭：{"X-CSRF-Token": "tok"}。
            headers={"X-CSRF-Token": "tok"},
        )
        # 檢查此測試的預期結果：self.assertEqual(r_old.status_code, 400)。
        self.assertEqual(r_old.status_code, 400)
        # 檢查此測試的預期結果：self.assertIn("已停用舊版評價碼", r_old.get_json()["message"])。
        self.assertIn("已停用舊版評價碼", r_old.get_json()["message"])

        # 設定 r_js：self.client.get("/static/js/availability.js")。
        r_js = self.client.get("/static/js/availability.js")
        # 檢查此測試的預期結果：self.assertEqual(r_js.status_code, 200)。
        self.assertEqual(r_js.status_code, 200)
        # 檢查此測試的預期結果：self.assertNotIn("快速下訂空房", r_js.get_data(as_text=True))。
        self.assertNotIn("快速下訂空房", r_js.get_data(as_text=True))
        # 呼叫 r_js.close，執行這一步操作。
        r_js.close()


# 檢查條件是否成立：__name__ == "__main__"。
if __name__ == "__main__":
    # 呼叫 unittest.main，執行這一步操作。
    unittest.main()

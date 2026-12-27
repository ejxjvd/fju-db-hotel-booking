# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""Red-Capable 安全與領域核心測試（涵蓋紅隊 P0-1, P0-2, P0-3, P0-5, P0-6）。"""
# 從 datetime 匯入這裡要使用的功能：date, timedelta。
from datetime import date, timedelta
# 從 decimal 匯入這裡要使用的功能：Decimal。
from decimal import Decimal
# 從 secrets 匯入這裡要使用的功能：token_bytes。
from secrets import token_bytes
# 載入 unittest 模組，供後面的程式使用。
import unittest
# 從 unittest.mock 匯入這裡要使用的功能：MagicMock, patch。
from unittest.mock import MagicMock, patch

# 載入 app as hotel_app 模組，供後面的程式使用。
import app as hotel_app
# 從 domain.policies 匯入這裡要使用的功能：ReservationPolicy, assert_guest_phone_matches。
from domain.policies import ReservationPolicy, assert_guest_phone_matches
# 從 domain.value_objects 匯入這裡要使用的功能。
from domain.value_objects import (
    # 提供 ConflictError 這項匯入名稱、參數或資料值。
    ConflictError,
    # 提供 DomainError 這項匯入名稱、參數或資料值。
    DomainError,
    # 提供 EmailAddress 這項匯入名稱、參數或資料值。
    EmailAddress,
    # 提供 GuestName 這項匯入名稱、參數或資料值。
    GuestName,
    # 提供 PhoneNumber 這項匯入名稱、參數或資料值。
    PhoneNumber,
    # 提供 RoomFloor 這項匯入名稱、參數或資料值。
    RoomFloor,
    # 提供 StayPeriod 這項匯入名稱、參數或資料值。
    StayPeriod,
    # 提供 taipei_today 這項匯入名稱、參數或資料值。
    taipei_today,
)
# 從 infrastructure.pg_repositories 匯入這裡要使用的功能：PostgresReservationRepo。
from infrastructure.pg_repositories import PostgresReservationRepo
# 從 presentation.security 匯入這裡要使用的功能：lookup_limiter。
from presentation.security import lookup_limiter


# 驗證共用安全機制和領域規則。
class SecurityAndDomainTests(unittest.TestCase):
    # 初始化測試客戶端及環境。
    def setUp(self):
        # 設定 hotel_app.app.secret_key：token_bytes(32)。
        hotel_app.app.secret_key = token_bytes(32)
        # 設定 self.client：hotel_app.app.test_client()。
        self.client = hotel_app.app.test_client()
        # 呼叫 lookup_limiter.reset，執行這一步操作。
        lookup_limiter.reset()

    # 逐一確認修改資料的路由不能繞過全站 CSRF 機制。
    def test_global_default_deny_csrf_every_mutating_route(self):
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """動態掃描全站所有寫入端點，缺 X-CSRF-Token 100% 必須回 403！"""
        # 設定 checked：0。
        checked = 0
        # 逐一處理迴圈中的項目：rule in hotel_app.app.url_map.iter_rules()。
        for rule in hotel_app.app.url_map.iter_rules():
            # 逐一處理迴圈中的項目：method in (rule.methods or set()) - {"GET", "HEAD", "OPTIONS"}。
            for method in (rule.methods or set()) - {"GET", "HEAD", "OPTIONS"}:
                # 設定 path：rule.rule.replace("<int:reservation_id>", "1").replace("<int:type_id>", "1")。
                path = rule.rule.replace("<int:reservation_id>", "1").replace("<int:type_id>", "1")
                # 設定 resp：self.client.open(path, method=method, json={})。
                resp = self.client.open(path, method=method, json={})
                self.assertEqual(resp.status_code, 403, f"{method} {path} 竟未阻擋缺 CSRF 請求！")
                # 更新 checked 的累計值或組合值：1。
                checked += 1
        # 檢查此測試的預期結果：self.assertGreaterEqual(checked, 6)。
        self.assertGreaterEqual(checked, 6)

    # 驗證姓名欄位拒絕數字和不允許的符號。
    def test_guest_name_rejects_numbers_and_symbols(self):
        # 逐一處理迴圈中的項目：bad in ("1", "23", "１２", "陳123", "Alice2", "@@", "-林", "林-", "")。
        for bad in ("1", "23", "１２", "陳123", "Alice2", "@@", "-林", "林-", ""):
            # 進入受管理的資源／交易區塊，離開時由它處理清理：self.subTest(bad=bad), self.assertRaises(DomainError)。
            with self.subTest(bad=bad), self.assertRaises(DomainError):
                # 呼叫 GuestName.parse，執行這一步操作。
                GuestName.parse(bad, "姓氏")
        # 逐一處理迴圈中的項目：ok in ("林", "星禾", "歐陽", "Mary Jane", "O'Connor", "巴奈·庫穗")。
        for ok in ("林", "星禾", "歐陽", "Mary Jane", "O'Connor", "巴奈·庫穗"):
            # 進入受管理的資源／交易區塊，離開時由它處理清理：self.subTest(ok=ok)。
            with self.subTest(ok=ok):
                # 檢查此測試的預期結果：self.assertTrue(GuestName.parse(ok, "姓名").value)。
                self.assertTrue(GuestName.parse(ok, "姓名").value)

    # 測試不同寫法的電話可以正規化。
    def test_phone_number_vo_normalization(self):
        # 設定 p1：PhoneNumber.parse("0912-345-678")。
        p1 = PhoneNumber.parse("0912-345-678")
        # 設定 p2：PhoneNumber.parse("+886 912 345 678")。
        p2 = PhoneNumber.parse("+886 912 345 678")
        # 設定 p3：PhoneNumber.parse("０９１２３４５６７８")。
        p3 = PhoneNumber.parse("０９１２３４５６７８")
        # 檢查此測試的預期結果：self.assertEqual(p1, p2)。
        self.assertEqual(p1, p2)
        # 檢查此測試的預期結果：self.assertEqual(p1, p3)。
        self.assertEqual(p1, p3)
        # 檢查此測試的預期結果：self.assertEqual(p1.normalized, "0912345678")。
        self.assertEqual(p1.normalized, "0912345678")
        # 逐一處理迴圈中的項目：bad in ("DEMO", "01", "TEST-PHONE-01", "abc")。
        for bad in ("DEMO", "01", "TEST-PHONE-01", "abc"):
            # 進入受管理的資源／交易區塊，離開時由它處理清理：self.subTest(bad=bad), self.assertRaises(DomainError)。
            with self.subTest(bad=bad), self.assertRaises(DomainError):
                # 呼叫 PhoneNumber.parse，執行這一步操作。
                PhoneNumber.parse(bad)

    # 確認不能用別人的 Email 配上不同電話冒用客資。
    def test_upsert_guest_phone_hijack_blocked(self):
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """紅隊 P0-1：既有 email 不同手機必須拋 ConflictError (409)，絕不覆寫。"""
        # 進入受管理的資源／交易區塊，離開時由它處理清理：self.assertRaises(ConflictError)。
        with self.assertRaises(ConflictError):
            # 呼叫 assert_guest_phone_matches，執行這一步操作。
            assert_guest_phone_matches("0900-000-001", PhoneNumber.parse("0999-888-777"))
        # 相同號碼不同格式允許通過
        # 呼叫 assert_guest_phone_matches，執行這一步操作。
        assert_guest_phone_matches("0900-000-001", PhoneNumber.parse("+886 900 000 001"))

    # 驗證取消訂單的截止日期。
    def test_cancel_cutoff_strict_and_logic(self):
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """紅隊 P0-3：入住當日或入住中（check_in <= today）絕對不可取消。"""
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 檢查此測試的預期結果：self.assertTrue(ReservationPolicy.can_cancel("Confirmed", today + timedelta(days=1), …。
        self.assertTrue(ReservationPolicy.can_cancel("Confirmed", today + timedelta(days=1), today))
        # 檢查此測試的預期結果：self.assertTrue(ReservationPolicy.can_cancel("Pending", today + timedelta(days=2), to…。
        self.assertTrue(ReservationPolicy.can_cancel("Pending", today + timedelta(days=2), today))
        # 檢查此測試的預期結果：self.assertFalse(ReservationPolicy.can_cancel("Confirmed", today, today))。
        self.assertFalse(ReservationPolicy.can_cancel("Confirmed", today, today))
        # 檢查此測試的預期結果：self.assertFalse(ReservationPolicy.can_cancel("Confirmed", today - timedelta(days=1),…。
        self.assertFalse(ReservationPolicy.can_cancel("Confirmed", today - timedelta(days=1), today))
        # 檢查此測試的預期結果：self.assertFalse(ReservationPolicy.can_cancel("Completed", today + timedelta(days=5),…。
        self.assertFalse(ReservationPolicy.can_cancel("Completed", today + timedelta(days=5), today))
        # 檢查此測試的預期結果：self.assertFalse(ReservationPolicy.can_cancel("Cancelled", today + timedelta(days=5),…。
        self.assertFalse(ReservationPolicy.can_cancel("Cancelled", today + timedelta(days=5), today))

    # 指定房間時檢查房型 ID，避免使用者竄改預訂條件。
    def test_lock_preferred_room_enforces_type_id_anti_price_tampering(self):
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """紅隊 P0-2：SQL 必須同時限定 room_id 與 type_id，查無時拋 DomainError 拒訂。"""
        # 設定 資料庫操作物件：PostgresReservationRepo()。
        repo = PostgresReservationRepo()
        # 設定 fake_conn：MagicMock()。
        fake_conn = MagicMock()
        # 設定 fake_conn.execute.return_value.fetchone.return_value：None。
        fake_conn.execute.return_value.fetchone.return_value = None
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 設定 period：StayPeriod(today + timedelta(days=5), today + timedelta(days=6))。
        period = StayPeriod(today + timedelta(days=5), today + timedelta(days=6))
        # 進入受管理的資源／交易區塊，離開時由它處理清理：self.assertRaises(DomainError)。
        with self.assertRaises(DomainError):
            # 呼叫 repo._lock_preferred_room，執行這一步操作。
            repo._lock_preferred_room(fake_conn, type_id=1, preferred_room_id=13, period=period)
        # 依參數執行 SQL，取得 sql_sent, params；SQL 的資料值由參數傳入。
        sql_sent, params = fake_conn.execute.call_args.args
        # 檢查此測試的預期結果：self.assertIn("r.type_id = %s", sql_sent)。
        self.assertIn("r.type_id = %s", sql_sent)
        # 檢查此測試的預期結果：self.assertEqual(params, (13, 1))。
        self.assertEqual(params, (13, 1))

    # 確認樓層推算符合房號規則。
    def test_room_floor_derivation(self):
        # 檢查此測試的預期結果：self.assertEqual(RoomFloor.from_room_number("201").label, "2F")。
        self.assertEqual(RoomFloor.from_room_number("201").label, "2F")
        # 檢查此測試的預期結果：self.assertEqual(RoomFloor.from_room_number("601").label, "6F")。
        self.assertEqual(RoomFloor.from_room_number("601").label, "6F")
        # 檢查此測試的預期結果：self.assertEqual(RoomFloor.from_room_number("1205").label, "12F")。
        self.assertEqual(RoomFloor.from_room_number("1205").label, "12F")

    # 測試大量查單受限，錯誤訊息也不會洩漏某筆訂單是否存在。
    def test_lookup_rate_limit_and_uniform_error(self):
        # 進入受管理的資源／交易區塊，離開時由它處理清理：self.client.session_transaction() as s。
        with self.client.session_transaction() as s:
            # 設定 s["csrf"]："tok"。
            s["csrf"] = "tok"
        # 進入受管理的資源／交易區塊，離開時由它處理清理：patch.object(hotel_app.booking_service, "lookup_bookings", return_value=[])。
        with patch.object(hotel_app.booking_service, "lookup_bookings", return_value=[]):
            # 設定 bodies：[]。
            bodies = []
            # 逐一處理迴圈中的項目：_ in range(10)。
            for _ in range(10):
                # 設定 目前資料或回應：self.client.post(。
                r = self.client.post(
                    # 提供這一步所需的參數、值或運算式："/api/my-bookings/lookup",。
                    "/api/my-bookings/lookup",
                    # 設定 json：{"phone": "0900-000-001", "email": "nobody@example.invalid"}。
                    json={"phone": "0900-000-001", "email": "nobody@example.invalid"},
                    # 設定 HTTP 標頭：{"X-CSRF-Token": "tok"}。
                    headers={"X-CSRF-Token": "tok"},
                )
                # 檢查此測試的預期結果：self.assertEqual(r.status_code, 404)。
                self.assertEqual(r.status_code, 404)
                # 將這筆資料加入清單：bodies.append(r.get_data(as_text=True))。
                bodies.append(r.get_data(as_text=True))
            # 檢查此測試的預期結果：self.assertEqual(len(set(bodies)), 1)。
            self.assertEqual(len(set(bodies)), 1)
            # 第 11 次必須觸發 429 限流
            # 設定 r11：self.client.post(。
            r11 = self.client.post(
                # 提供這一步所需的參數、值或運算式："/api/my-bookings/lookup",。
                "/api/my-bookings/lookup",
                # 設定 json：{"phone": "0900-000-001", "email": "nobody@example.invalid"}。
                json={"phone": "0900-000-001", "email": "nobody@example.invalid"},
                # 設定 HTTP 標頭：{"X-CSRF-Token": "tok"}。
                headers={"X-CSRF-Token": "tok"},
            )
            # 檢查此測試的預期結果：self.assertEqual(r11.status_code, 429)。
            self.assertEqual(r11.status_code, 429)


# 檢查條件是否成立：__name__ == "__main__"。
if __name__ == "__main__":
    # 呼叫 unittest.main，執行這一步操作。
    unittest.main()

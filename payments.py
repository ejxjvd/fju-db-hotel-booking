"""課程模擬付款：只處理訂房全額，不接收金融帳戶資料。"""
from secrets import compare_digest, token_urlsafe
from time import time
from zoneinfo import ZoneInfo

from flask import Blueprint, jsonify, render_template, request, session

from db import database, write_database
from expire_pending import HOLD_MINUTES

payments = Blueprint("payments", __name__)
METHODS = {"CreditCard": "信用卡", "BankTransfer": "銀行轉帳", "Cash": "現金"}
TAIPEI = ZoneInfo("Asia/Taipei")


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = token_urlsafe(32)
    return session["csrf"]


@payments.before_app_request
def protect_writes():
    # 訂房、刪除未付款訂單與推薦／評價均須提供目前瀏覽器工作階段的防偽碼。
    if request.method in ("POST", "DELETE") and request.endpoint in (
        "reserve", "delete_reservation", "reviews.submit", "recommendations.recommend"
    ):
        token = request.headers.get("X-CSRF-Token", "")
        if not token or not token.isascii() or not compare_digest(token, session.get("csrf", "")):
            return jsonify(message="表單驗證失敗，請重新載入頁面。"), 403


@payments.after_app_request
def private_pages(response):
    if request.endpoint in ("booking", "reserve", "delete_reservation") or request.blueprint in ("payments", "reviews", "recommendations"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
    return response


def grant_payment(reservation_id):
    # 只在訂房交易成功後授權。簽章 Cookie 內不存房客、價格等資料。
    now = int(time())
    grants = {key: expiry for key, expiry in session.get("orders", {}).items() if expiry > now}
    grants[str(reservation_id)] = now + HOLD_MINUTES * 60
    session["orders"] = grants


class PaymentError(Exception):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


@payments.app_errorhandler(PaymentError)
def payment_error(error):
    return jsonify(message=str(error)), error.code


def authorize(value):
    raw = str(value)
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 10 or not 1 <= int(raw) <= 2147483647:
        raise PaymentError("訂房編號格式不正確。", 400)
    rid = int(raw)
    if session.get("orders", {}).get(str(rid), 0) <= time():
        raise PaymentError("請在完成訂房的瀏覽器中，於訂房後 30 分鐘內開啟付款頁。", 403)
    return rid


def summary(rid):
    with database() as conn:
        order = conn.execute("""
            SELECT b.reservation_id, t.type_name, r.room_number,
                   b.check_in_date::text AS check_in, b.check_out_date::text AS check_out,
                   b.check_out_date - b.check_in_date AS nights,
                   b.total_price, b.status, p.payment_id, p.amount, p.payment_method,
                   p.payment_status, p.payment_date,
                   b.created_at < statement_timestamp() - make_interval(mins => %s) AS expired,
                   count(p.payment_id) OVER () AS records
            FROM public.reservations b
            JOIN public.rooms r USING (room_id)
            JOIN public.room_types t USING (type_id)
            LEFT JOIN public.payments p USING (reservation_id)
            WHERE b.reservation_id = %s
        """, (HOLD_MINUTES, rid)).fetchone()
    if not order:
        raise PaymentError("找不到訂房紀錄。", 404)
    if order.pop("records") > 1:
        raise PaymentError("付款紀錄不一致，無法進行全額付款。", 409)
    if order["payment_date"]:
        order["payment_date"] = order["payment_date"].astimezone(TAIPEI).isoformat(timespec="seconds")
    order["payable"] = not order.pop("expired") and order["status"] == "Pending" and order["payment_status"] in (None, "Pending")
    return order


def settle(conn, rid, method):
    # 先鎖訂房，再查付款。等待鎖的請求會看見先前交易已提交的狀態。
    order = conn.execute("""
        SELECT status, total_price FROM public.reservations
        WHERE reservation_id = %s FOR UPDATE
    """, (rid,)).fetchone()
    if not order:
        raise PaymentError("找不到訂房紀錄。", 404)
    if order["status"] != "Pending":
        raise PaymentError("此訂單目前不可付款，請重新載入查看狀態。", 409)

    # 等待資料列鎖後再依資料庫時間確認，避免等待期間跨過付款期限。
    if conn.execute("""
        SELECT created_at < statement_timestamp() - make_interval(mins => %s) AS expired
        FROM public.reservations WHERE reservation_id = %s
    """, (HOLD_MINUTES, rid)).fetchone()["expired"]:
        raise PaymentError("訂房已逾付款期限，請重新查詢。", 409)

    rows = conn.execute("""
        SELECT payment_id, payment_status FROM public.payments
        WHERE reservation_id = %s FOR UPDATE
    """, (rid,)).fetchall()
    if len(rows) > 1 or (rows and rows[0]["payment_status"] != "Pending"):
        raise PaymentError("已有付款紀錄，無法再次全額付款。", 409)

    if rows:
        result = conn.execute("""
            UPDATE public.payments
            SET amount = %s, payment_method = %s, payment_status = 'Paid',
                payment_date = statement_timestamp()
            WHERE payment_id = %s AND payment_status = 'Pending'
            RETURNING payment_id, amount, payment_method, payment_status, payment_date
        """, (order["total_price"], method, rows[0]["payment_id"])).fetchone()
    else:
        result = conn.execute("""
            INSERT INTO public.payments
                (reservation_id, amount, payment_method, payment_status, payment_date)
            VALUES (%s, %s, %s, 'Paid', statement_timestamp())
            RETURNING payment_id, amount, payment_method, payment_status, payment_date
        """, (rid, order["total_price"], method)).fetchone()

    # 更新失敗須拋出例外，讓交易管理器將前一步一併回滾。
    if not result or conn.execute("""
        UPDATE public.reservations SET status = 'Confirmed'
        WHERE reservation_id = %s AND status = 'Pending'
    """, (rid,)).rowcount != 1:
        raise PaymentError("訂單狀態已變更，付款未完成。", 409)
    result["payment_date"] = result["payment_date"].astimezone(TAIPEI).isoformat(timespec="seconds")
    return dict(result, reservation_id=rid, status="Confirmed")

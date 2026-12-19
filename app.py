from datetime import date, datetime, timedelta
from secrets import token_bytes
from decimal import Decimal
import re

from threading import Lock
from time import monotonic
from uuid import uuid4

import psycopg
from flask import Flask, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from db import DatabaseNotConfigured, database, write_database

from settings import settings, secret
from payments import authorize, csrf_token, grant_payment, payments
from recommendations import recommendations
from stay import InvalidStay, NO_OVERLAP, TAIPEI, stay_params
from reviews import init_review_key, review_code, reviews

app = Flask(__name__)
# 支援 Azure App Service / 反向代理傳遞 HTTPS 與真實來源資訊
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# 本機可不設定固定密鑰。多程序環境需共用安全的 Session 金鑰。
_config = settings()
app.config.update(
    SECRET_KEY=secret(_config, "SESSION_SECRET_KEY") or token_bytes(32),
    SESSION_COOKIE_SECURE=(_config.get("SESSION_COOKIE_SECURE") or "").lower() in ("true", "1", "yes"),
    MAX_CONTENT_LENGTH=16384,
    SESSION_COOKIE_NAME="hotel_booking_session",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
)
app.register_blueprint(payments)
init_review_key(app, secret(_config, "REVIEW_SIGNING_KEY"))
del _config
app.register_blueprint(reviews)
app.register_blueprint(recommendations)


@app.errorhandler(413)
def request_too_large(error):
    return jsonify(message="輸入內容過長，請縮短後再試。"), 413


@app.get("/favicon.ico")
def favicon():
    return app.send_static_file("favicon.svg")


@app.get("/")
def index():
    return render_template("index.html")


# 只回傳公開訊息，不將底層連線錯誤或設定內容寫入日誌。
@app.errorhandler(DatabaseNotConfigured)
def missing_config(error):
    return jsonify(status="unconfigured", message="資料庫尚未設定"), 503


@app.errorhandler(psycopg.Error)
def database_error(error):
    return jsonify(status="unavailable", message="資料庫暫時無法使用"), 503


def _has_routine(conn, name):
    row = conn.execute(
        """
        SELECT 1 FROM information_schema.routines
        WHERE routine_schema = 'public' AND routine_name = %s
        LIMIT 1
        """,
        (name,),
    ).fetchone()
    return bool(row)


def _has_view(conn, name):
    row = conn.execute(
        """
        SELECT 1 FROM information_schema.views
        WHERE table_schema = 'public' AND table_name = %s
        LIMIT 1
        """,
        (name,),
    ).fetchone()
    return bool(row)


def _has_column(conn, table, column):
    row = conn.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
        LIMIT 1
        """,
        (table, column),
    ).fetchone()
    return bool(row)


@app.get("/api/health")
def health():
    with database() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    return jsonify(status="ok", message="資料庫連線成功")


@app.get("/api/room-types")
def room_types():
    # 使用參數綁定，列出所有符合房型容量限制的資料。
    with database() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT type_name, description, base_price, capacity
                FROM public.room_types
                WHERE capacity >= %s
                ORDER BY base_price, type_id
                """,
                (1,),
            )
            rooms = cursor.fetchall()
    return jsonify(rooms)


@app.errorhandler(InvalidStay)
def invalid_stay(error):
    return jsonify(message=str(error)), 400


@app.get("/api/rooms/search")
def search_rooms():
    params = stay_params(request.args)
    budget = request.args.get("budget", "").strip()
    if budget and not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", budget):
        raise InvalidStay("每晚預算須為非負數，整數最多 10 位，小數最多 2 位。")

    # 優先呼叫 database/advanced.sql 封裝之 fn_get_available_rooms；若尚未執行 advanced.sql 則回退至等價內嵌 SQL
    params["budget"] = Decimal(budget) if budget else None
    with database() as conn:
        if _has_routine(conn, "fn_get_available_rooms"):
            rows = conn.execute(
                """
                SELECT type_id, type_name, description, capacity, base_price,
                       available_count, nights, total_price
                FROM public.fn_get_available_rooms(
                    %(arrival)s, %(departure)s, %(guests)s, %(budget)s, NULL
                )
                """,
                params,
            ).fetchall()
            return jsonify(rows)
        rows = conn.execute(
            """
            SELECT t.type_id, t.type_name, t.description, t.capacity, t.base_price,
                   count(*) AS available_count, %(nights)s::integer AS nights,
                   t.base_price * %(nights)s AS total_price
            FROM public.room_types t JOIN public.rooms r USING (type_id)
            WHERE r.current_status = 'Available'
              AND t.capacity >= %(guests)s
              AND (%(budget)s::numeric IS NULL OR t.base_price <= %(budget)s)
              AND """ + NO_OVERLAP + """
            GROUP BY t.type_id
            ORDER BY t.base_price, t.type_id
            """,
            params,
        ).fetchall()
        return jsonify(rows)


def _parse_iso_date(raw, label):
    val = (raw or "").strip()
    if not val:
        return None
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", val):
        raise InvalidStay(f"{label}格式不正確，請使用 YYYY-MM-DD。")
    try:
        return date.fromisoformat(val)
    except ValueError:
        raise InvalidStay(f"{label}不是有效的日曆日期。")


def parse_analytics_filters(args):
    today = datetime.now(TAIPEI).date()
    range_mode = (args.get("range") or "").strip().lower()
    target_date = _parse_iso_date(args.get("target_date"), "房態檢視日期") or today
    if range_mode == "all":
        return {"start_date": None, "end_date": None, "target_date": target_date, "all_time": True}

    start_raw = args.get("start_date")
    end_raw = args.get("end_date")
    if bool((start_raw or "").strip()) != bool((end_raw or "").strip()):
        raise InvalidStay("請同時提供開始日期與結束日期。")

    if start_raw and end_raw:
        start_date = _parse_iso_date(start_raw, "開始日期")
        end_date = _parse_iso_date(end_raw, "結束日期")
    else:
        end_date = today
        start_date = today - timedelta(days=29)

    if start_date > end_date:
        raise InvalidStay("開始日期不可晚於結束日期。")
    if (end_date - start_date).days > 366:
        raise InvalidStay("查詢日期區間最多 366 天。")

    return {"start_date": start_date, "end_date": end_date, "target_date": target_date, "all_time": False}


def query_analytics(start_date=None, end_date=None, target_date=None, all_time=False):
    """營運營收分析、每日統計與分樓層即時房態（搭配日期篩選與房態日期）。"""
    today = datetime.now(TAIPEI).date()
    target_date = target_date or today
    if not all_time and (start_date is None or end_date is None):
        end_date = today
        start_date = today - timedelta(days=29)

    date_where = ""
    date_params = {}
    if not all_time:
        date_where = " AND b.check_in_date BETWEEN %(start_date)s AND %(end_date)s"
        date_params = {"start_date": start_date, "end_date": end_date}

    with database() as conn:
        overall = conn.execute(
            """
            WITH paid_totals AS (
                SELECT p.reservation_id,
                       sum(p.amount) FILTER (WHERE p.payment_status = 'Paid') AS paid_amount
                FROM public.payments p
                GROUP BY p.reservation_id
            )
            SELECT count(b.reservation_id) AS active_orders,
                   coalesce(sum(b.check_out_date - b.check_in_date), 0) AS total_nights,
                   coalesce(sum(b.total_price), 0) AS total_revenue,
                   round(coalesce(avg(b.total_price), 0), 2) AS avg_order_amount,
                   coalesce(max(b.total_price), 0) AS max_order_amount,
                   coalesce(min(b.total_price), 0) AS min_order_amount,
                   coalesce(sum(pt.paid_amount), 0) AS paid_revenue
            FROM public.reservations b
            LEFT JOIN paid_totals pt ON pt.reservation_id = b.reservation_id
            WHERE b.status <> 'Cancelled'""" + date_where,
            date_params,
        ).fetchone()

        revenue_rows = conn.execute(
            """
            WITH paid_totals AS (
                SELECT p.reservation_id,
                       sum(p.amount) FILTER (WHERE p.payment_status = 'Paid') AS paid_amount
                FROM public.payments p
                GROUP BY p.reservation_id
            )
            SELECT t.type_id,
                   t.type_name,
                   t.base_price,
                   t.capacity,
                   count(b.reservation_id) AS booking_count,
                   coalesce(sum(b.check_out_date - b.check_in_date), 0) AS total_nights,
                   coalesce(sum(b.total_price), 0) AS total_revenue,
                   round(coalesce(avg(b.total_price), 0), 2) AS avg_order_amount,
                   coalesce(max(b.total_price), 0) AS max_order_amount,
                   coalesce(min(b.total_price), 0) AS min_order_amount,
                   coalesce(sum(pt.paid_amount), 0) AS paid_revenue
            FROM public.room_types t
            LEFT JOIN public.rooms r USING (type_id)
            LEFT JOIN public.reservations b
                   ON b.room_id = r.room_id AND b.status <> 'Cancelled'""" + date_where + """
            LEFT JOIN paid_totals pt ON pt.reservation_id = b.reservation_id
            GROUP BY t.type_id, t.type_name, t.base_price, t.capacity
            ORDER BY total_revenue DESC, t.base_price, t.type_id
            """,
            date_params,
        ).fetchall()

        if all_time:
            bounds = conn.execute(
                """
                SELECT min(check_in_date) AS min_d
                FROM public.reservations
                WHERE status <> 'Cancelled'
                """
            ).fetchone()
            daily_end = today
            min_d = bounds["min_d"] if bounds and bounds["min_d"] else (today - timedelta(days=29))
            daily_start = max(min_d, today - timedelta(days=89))
            if daily_start > daily_end:
                daily_start = daily_end - timedelta(days=29)
        else:
            daily_start = start_date
            daily_end = end_date

        daily_rows = conn.execute(
            """
            SELECT d.stat_date::text AS date,
                   count(b.reservation_id) AS occupied_rooms,
                   coalesce(sum(t.base_price), 0) AS nightly_revenue,
                   count(b.reservation_id) FILTER (WHERE b.check_in_date = d.stat_date) AS new_bookings
            FROM generate_series(%(daily_start)s::date, %(daily_end)s::date, interval '1 day') AS gs(stat_date)
            CROSS JOIN LATERAL (SELECT gs.stat_date::date AS stat_date) d
            LEFT JOIN public.reservations b
                   ON b.status <> 'Cancelled'
                  AND b.check_in_date <= d.stat_date
                  AND b.check_out_date > d.stat_date
            LEFT JOIN public.rooms r ON r.room_id = b.room_id
            LEFT JOIN public.room_types t ON t.type_id = r.type_id
            GROUP BY d.stat_date
            ORDER BY d.stat_date
            """,
            {"daily_start": daily_start, "daily_end": daily_end},
        ).fetchall()

        top_rated_rows = conn.execute(
            """
            SELECT t.type_id,
                   t.type_name,
                   count(v.review_id) AS review_count,
                   round(avg(v.rating), 2)::float AS average_rating
            FROM public.room_types t
            JOIN public.rooms r USING (type_id)
            JOIN public.reservations b ON b.room_id = r.room_id
            JOIN public.reviews v ON v.reservation_id = b.reservation_id
            GROUP BY t.type_id, t.type_name
            HAVING count(v.review_id) >= 1 AND avg(v.rating) >= 4.0
            ORDER BY average_rating DESC, review_count DESC, t.type_id
            """
        ).fetchall()

        if _has_view(conn, "v_available_rooms_summary"):
            inventory_rows = conn.execute(
                """
                SELECT type_id, type_name, base_price, capacity,
                       total_rooms, available_status_rooms, cleaning_rooms, maintenance_rooms
                FROM public.v_available_rooms_summary
                ORDER BY base_price, type_id
                """
            ).fetchall()
        else:
            inventory_rows = conn.execute(
                """
                SELECT t.type_id,
                       t.type_name,
                       t.base_price,
                       t.capacity,
                       count(r.room_id) AS total_rooms,
                       count(r.room_id) FILTER (WHERE r.current_status = 'Available') AS available_status_rooms,
                       count(r.room_id) FILTER (WHERE r.current_status = 'Cleaning') AS cleaning_rooms,
                       count(r.room_id) FILTER (WHERE r.current_status = 'Maintenance') AS maintenance_rooms
                FROM public.room_types t
                LEFT JOIN public.rooms r USING (type_id)
                GROUP BY t.type_id, t.type_name, t.base_price, t.capacity
                ORDER BY t.base_price, t.type_id
                """
            ).fetchall()

        rack_rows = conn.execute(
            """
            SELECT r.room_id,
                   r.room_number,
                   left(r.room_number, 1) || 'F' AS floor,
                   t.type_id,
                   t.type_name,
                   t.capacity,
                   t.base_price,
                   r.current_status,
                   b.reservation_id,
                   b.check_in_date::text AS check_in_date,
                   b.check_out_date::text AS check_out_date,
                   b.status AS reservation_status,
                   CASE
                       WHEN r.current_status = 'Maintenance' THEN 'Maintenance'
                       WHEN r.current_status = 'Cleaning' THEN 'Cleaning'
                       WHEN b.reservation_id IS NOT NULL THEN 'Occupied'
                       ELSE 'Available'
                   END AS effective_status
            FROM public.rooms r
            JOIN public.room_types t ON t.type_id = r.type_id
            LEFT JOIN LATERAL (
                SELECT res.reservation_id, res.check_in_date, res.check_out_date, res.status
                FROM public.reservations res
                WHERE res.room_id = r.room_id
                  AND res.status <> 'Cancelled'
                  AND res.check_in_date <= %(target_date)s
                  AND res.check_out_date > %(target_date)s
                ORDER BY res.check_in_date DESC
                LIMIT 1
            ) b ON TRUE
            ORDER BY r.room_number
            """,
            {"target_date": target_date},
        ).fetchall()

    # 依樓層與房型彙整樞紐統計，保證與房態卡片完全一致
    pivot_map = {}
    for row in rack_rows:
        key = (row["floor"], row["type_id"], row["type_name"], row["base_price"], row["capacity"])
        item = pivot_map.setdefault(key, {
            "floor": row["floor"],
            "type_id": row["type_id"],
            "type_name": row["type_name"],
            "base_price": row["base_price"],
            "capacity": row["capacity"],
            "total_rooms": 0,
            "available_rooms": 0,
            "occupied_rooms": 0,
            "cleaning_rooms": 0,
            "maintenance_rooms": 0,
        })
        item["total_rooms"] += 1
        st = row["effective_status"]
        if st == "Available":
            item["available_rooms"] += 1
        elif st == "Occupied":
            item["occupied_rooms"] += 1
        elif st == "Cleaning":
            item["cleaning_rooms"] += 1
        elif st == "Maintenance":
            item["maintenance_rooms"] += 1

    room_pivot = sorted(pivot_map.values(), key=lambda x: (x["floor"], x["base_price"], x["type_id"]))

    return {
        "filters": {
            "start_date": daily_start.isoformat(),
            "end_date": daily_end.isoformat(),
            "target_date": target_date.isoformat(),
            "range": "all" if all_time else "custom",
        },
        "overall": overall,
        "revenue_by_type": revenue_rows,
        "daily_revenue": daily_rows,
        "top_rated_types": top_rated_rows,
        "room_inventory": inventory_rows,
        "room_pivot": room_pivot,
        "room_rack": rack_rows,
    }


@app.get("/analytics")
def analytics_page():
    return render_template("analytics.html")


@app.get("/api/analytics")
def analytics_api():
    filters = parse_analytics_filters(request.args)
    return jsonify(query_analytics(**filters))


# 訂房頁與寫入端點共用日期、人數及房型驗證。
def booking_params(data):
    params = stay_params(data)
    key = str(data.get("type_id", ""))
    if not re.fullmatch(r"[1-9][0-9]{0,9}", key) or int(key) > 2147483647:
        raise InvalidStay("請先選擇房型。")
    params["type_id"] = int(key)
    return params


def read_type(conn, params):
    room_type = conn.execute("""
        SELECT type_name, base_price, capacity
        FROM public.room_types WHERE type_id = %(type_id)s
    """, params).fetchone()
    if not room_type or params["guests"] > room_type["capacity"]:
        raise InvalidStay("房型不存在或入住人數超過房型容量。")
    total = room_type["base_price"] * params["nights"]
    if total >= Decimal("10000000000"):
        raise InvalidStay("住宿金額超出可接受的範圍，請縮短住宿期間。")
    return dict(room_type, total_price=total)


@app.get("/booking")
def booking():
    try:
        params = booking_params(request.args)
        with database() as conn:
            room = read_type(conn, params)
    except InvalidStay as exc:
        return render_template("booking.html", error=str(exc)), 400
    return render_template("booking.html", stay=params, room=room, token=uuid4().hex, csrf=csrf_token())


def guest_fields(data):
    guest = {}
    for key, limit in (("last_name", 80), ("first_name", 80), ("email", 254), ("phone", 30)):
        value = data.get(key)
        if not isinstance(value, str) or not 0 < len(value.strip()) <= limit or not value.isprintable():
            raise InvalidStay("請完整填寫有效的房客資料。")
        guest[key] = value.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", guest["email"]):
        raise InvalidStay("請輸入有效的電子郵件。")
    if not re.fullmatch(r"\+?[0-9() -]+", guest["phone"]) or not 7 <= len(re.sub(r"\D", "", guest["phone"])) <= 15:
        raise InvalidStay("請輸入有效的聯絡電話（7 至 15 位數字）。")
    return guest


def allocate_room(conn, params):
    # 固定依編號鎖定候選房間。等待其他交易提交後，用新查詢取得最新訂單。
    after = 0
    while True:
        candidate = conn.execute("""
            SELECT r.room_id, r.room_number FROM public.rooms r
            WHERE r.type_id = %(type_id)s AND r.current_status = 'Available'
              AND r.room_id > %(after)s AND """ + NO_OVERLAP + """
            ORDER BY r.room_id LIMIT 1 FOR UPDATE OF r
        """, dict(params, after=after)).fetchone()
        if not candidate:
            return None
        after = candidate["room_id"]
        if conn.execute("""
            SELECT 1 FROM public.rooms r WHERE r.room_id = %(room_id)s AND """ + NO_OVERLAP,
            dict(params, room_id=after)
        ).fetchone():
            return candidate


def upsert_guest(conn, guest):
    # 依 lower(email) 去重房客紀錄，搭配 advisory lock 防止兩位同信箱新客併發註冊撞唯一約束
    email_key = guest["email"].strip().lower()
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (email_key,))
    existing = conn.execute("""
        SELECT guest_id FROM public.guests
        WHERE lower(email) = %(email_key)s
        ORDER BY guest_id
        LIMIT 1 FOR UPDATE
    """, {"email_key": email_key}).fetchone()
    if existing:
        conn.execute("""
            UPDATE public.guests
            SET last_name = %(last_name)s,
                first_name = %(first_name)s,
                phone = %(phone)s
            WHERE guest_id = %(guest_id)s
        """, {**guest, "guest_id": existing["guest_id"]})
        return existing
    return conn.execute("""
        INSERT INTO public.guests (last_name, first_name, email, phone)
        VALUES (%(last_name)s, %(first_name)s, %(email)s, %(phone)s)
        RETURNING guest_id
    """, {**guest, "email": email_key}).fetchone()


def save_reservation(params, guest):
    # 離開交易區塊成功提交後，才將編號、房號與金額交給前端。
    with write_database() as conn:
        room = read_type(conn, params)
        assigned = allocate_room(conn, params)
        if not assigned:
            return None
        person = upsert_guest(conn, guest)
        if _has_column(conn, "reservations", "guest_count"):
            order = conn.execute("""
                INSERT INTO public.reservations
                    (guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count)
                VALUES (%(guest_id)s, %(room_id)s, %(arrival)s, %(departure)s, %(total_price)s, 'Pending', %(guests)s)
                RETURNING reservation_id, status, total_price, created_at
            """, {**person, **assigned, **params, **room}).fetchone()
        else:
            order = conn.execute("""
                INSERT INTO public.reservations
                    (guest_id, room_id, check_in_date, check_out_date, total_price, status)
                VALUES (%(guest_id)s, %(room_id)s, %(arrival)s, %(departure)s, %(total_price)s, 'Pending')
                RETURNING reservation_id, status, total_price, created_at
            """, {**person, **assigned, **params, **room}).fetchone()
        order["review_code"] = review_code(order["reservation_id"], order.pop("created_at"))
        return dict(order, type_name=room["type_name"], room_number=assigned["room_number"],
                    check_in=params["arrival"].isoformat(), check_out=params["departure"].isoformat(),
                    guests=params["guests"], nights=params["nights"], base_price=room["base_price"])


# 本機單一程序只暫存表單識別碼，不儲存房客個資。
_submissions = {}
_submission_lock = Lock()


@app.post("/api/reservations")
def reserve():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(message="請以 JSON 提交訂房資料。"), 400
    params = booking_params(data)
    guest = guest_fields(data)
    token = request.headers.get("Idempotency-Key")
    if token is not None:
        if not re.fullmatch("[0-9a-f]{32}", token):
            return jsonify(message="表單識別碼無效，請重新載入。"), 400
        with _submission_lock:
            now = monotonic()
            for key in [k for k, expiry in _submissions.items() if expiry <= now]:
                del _submissions[key]
            if token in _submissions:
                return jsonify(message="此表單已送出，請勿重複訂房。"), 409
            _submissions[token] = now + 1800
    order = None
    try:
        order = save_reservation(params, guest)
    finally:
        if token and order is None:
            with _submission_lock:
                _submissions.pop(token, None)
    if order is None:
        return jsonify(message="此房型在所選日期已無空房，請重新搜尋。"), 409
    grant_payment(order["reservation_id"])
    return jsonify(order), 201


def delete_unpaid_reservation(conn, rid):
    """在交易內鎖定訂單並安全刪除未付款（Pending/Cancelled）紀錄，釋放房間。"""
    order = conn.execute("""
        SELECT status FROM public.reservations
        WHERE reservation_id = %s FOR UPDATE
    """, (rid,)).fetchone()
    if not order:
        return None, ("找不到訂房紀錄。", 404)
    if order["status"] not in ("Pending", "Cancelled"):
        return None, ("已付款確認或已完成之訂單不可刪除。", 409)
    paid_row = conn.execute("""
        SELECT 1 FROM public.payments
        WHERE reservation_id = %s AND payment_status = 'Paid'
        LIMIT 1
    """, (rid,)).fetchone()
    if paid_row:
        return None, ("此訂單已有成功付款紀錄，不可刪除。", 409)
    conn.execute("""
        DELETE FROM public.payments
        WHERE reservation_id = %s AND payment_status <> 'Paid'
    """, (rid,))
    deleted = conn.execute("""
        DELETE FROM public.reservations
        WHERE reservation_id = %s
        RETURNING reservation_id
    """, (rid,)).fetchone()
    return deleted, None


@app.delete("/api/reservations/<int:reservation_id>")
def delete_reservation(reservation_id):
    rid = authorize(reservation_id)
    with write_database() as conn:
        deleted, err = delete_unpaid_reservation(conn, rid)
        if err:
            msg, code = err
            return jsonify(message=msg), code
    return jsonify(
        deleted_reservation_id=deleted["reservation_id"],
        message="未付款訂單已取消並刪除，房間已立即釋放。",
    ), 200


if __name__ == "__main__":
    cfg = settings()
    app.run(host=cfg.get("FLASK_RUN_HOST") or "127.0.0.1", port=int(cfg.get("FLASK_RUN_PORT") or 5000),
            debug=False, load_dotenv=False)

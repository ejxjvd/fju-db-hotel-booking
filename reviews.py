"""住宿評價：公開內容與訂房授權分開處理。"""
import hashlib
import hmac
from pathlib import Path
import re
import secrets

from flask import Blueprint, current_app, jsonify, render_template, request

from db import database, write_database
from payments import csrf_token

reviews = Blueprint("reviews", __name__)


def init_review_key(app, configured_key=None):
    if configured_key is not None:
        app.config["REVIEW_KEY"] = configured_key
        return
    # 本機簽章金鑰跨重啟保留，instance/ 已排除於 Git，與付款 Session 分離。
    path = Path(app.instance_path) / "review.key"
    path.parent.mkdir(exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    key = path.read_bytes()
    if len(key) != 32:
        raise RuntimeError("評價金鑰格式不正確")
    app.config["REVIEW_KEY"] = key


def review_code(reservation_id, created_at):
    # 編號與訂房建立時間一起簽章，避免不同資料庫重用流水號。
    payload = f"{reservation_id}:{created_at.timestamp():.6f}".encode()
    return hmac.new(current_app.config["REVIEW_KEY"], payload, hashlib.sha256).hexdigest()[:32]


@reviews.get("/reviews")
def page():
    return render_template("review.html", csrf=csrf_token())


@reviews.get("/api/reviews/summary")
def summary():
    # 保留零評價的房型；AVG 在沒有資料時回傳 NULL。
    with database() as conn:
        rows = conn.execute("""
            SELECT t.type_id, t.type_name, count(v.review_id) AS review_count,
                   round(avg(v.rating), 1)::float AS average_rating
            FROM public.room_types t
            LEFT JOIN public.rooms r USING (type_id)
            LEFT JOIN public.reservations b USING (room_id)
            LEFT JOIN public.reviews v USING (reservation_id)
            GROUP BY t.type_id ORDER BY t.base_price, t.type_id
        """).fetchall()
        overall = conn.execute("""
            SELECT count(*) AS review_count, round(avg(rating), 1)::float AS average_rating
            FROM public.reviews
        """).fetchone()
    return jsonify(overall=overall, room_types=rows)


@reviews.get("/api/reviews")
def public_reviews():
    raw = request.args.get("type_id")
    if raw is not None and (not re.fullmatch("[1-9][0-9]{0,9}", raw) or int(raw) > 2147483647):
        return jsonify(message="房型編號無效。"), 400
    key = int(raw) if raw else None
    # 公開端點不查詢房客資料，不傳回訂房編號、房號或入住日期。
    with database() as conn:
        rows = conn.execute("""
            SELECT t.type_name, v.rating, v.comment,
                   to_char(v.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD') AS review_date
            FROM public.reviews v
            JOIN public.reservations b USING (reservation_id)
            JOIN public.rooms r USING (room_id)
            JOIN public.room_types t USING (type_id)
            WHERE (%s::integer IS NULL OR t.type_id = %s)
            ORDER BY v.created_at DESC, v.review_id DESC
        """, (key, key)).fetchall()
    return jsonify(rows)


@reviews.post("/api/reviews")
def submit():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(message="請提供有效的評價資料。"), 400
    rid = str(data.get("reservation_id", ""))
    rating = data.get("rating")
    comment = data.get("comment")
    code = data.get("review_code")
    if not re.fullmatch("[1-9][0-9]{0,9}", rid) or int(rid) > 2147483647:
        return jsonify(message="請輸入有效的訂房編號。"), 400
    if type(rating) is not int or not 1 <= rating <= 5:
        return jsonify(message="請選擇 1 至 5 顆星。"), 400
    if (not isinstance(comment, str) or not comment.strip() or len(comment) > 500
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", comment)):
        return jsonify(message="請填寫 1 至 500 字的住宿評論。"), 400
    if re.search(r"@|(?:[0-9][ ().+-]*){8}|[A-Za-z][12][0-9]{8}", comment):
        return jsonify(message="請移除電子郵件、電話或證件號碼後再送出。"), 400

    denied = (jsonify(message="訂房編號或評價碼無效。"), 403)
    if not isinstance(code, str) or not re.fullmatch("[0-9a-f]{32}", code):
        return denied
    rid = int(rid)
    with write_database() as conn:
        # 同一筆訂房依序驗證；唯一限制再防止其他途徑並行寫入。
        order = conn.execute("""
            SELECT created_at, status,
                   (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date - check_out_date AS days
            FROM public.reservations WHERE reservation_id = %s FOR UPDATE
        """, (rid,)).fetchone()
        if not order or not hmac.compare_digest(code, review_code(rid, order["created_at"])):
            return denied
        if order["status"] != "Completed" or order["days"] < 0:
            return jsonify(message="須到退房日並由管理者確認完成住宿後，才可評價。"), 409
        if order["days"] > 30:
            return jsonify(message="已超過退房後 30 天的評價期限。"), 403
        result = conn.execute("""
            INSERT INTO public.reviews (reservation_id, rating, comment, created_at)
            VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
            ON CONFLICT (reservation_id) DO NOTHING
            RETURNING review_id
        """, (rid, rating, comment.strip())).fetchone()
        if not result:
            return jsonify(message="這筆訂房已提交過評價。"), 409
    return jsonify(result), 201

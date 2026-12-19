"""豪華訂房系統 V3.0 — Flask 入口與 Pragmatic Hexagonal Lite 依賴注入組裝。
保持 `gunicorn app:app` 啟動介面 100% 相容。
"""
from datetime import timedelta
import os
import re
from secrets import token_bytes
from threading import Lock
from time import monotonic
from uuid import uuid4

from flask import Flask, jsonify, redirect, render_template, request, url_for
import psycopg
from werkzeug.middleware.proxy_fix import ProxyFix

from application.availability_service import AvailabilityService
from application.booking_service import BookingService
from application.concierge_service import ConciergeService
from application.review_service import ReviewService
from db import DatabaseNotConfigured, database
from domain.value_objects import ConflictError, DomainError, OffTopicQueryError
from infrastructure.llm_concierge_acl import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    GroqConciergeAdapter,
    provider_label,
)
from infrastructure.pg_repositories import (
    PostgresReservationRepo,
    PostgresReviewRepo,
    PostgresRoomCatalogRepo,
)
from presentation.security import (
    client_ip,
    csrf_token,
    grant_order_session,
    has_order_session,
    init_security,
    llm_limiter,
    lookup_limiter,
)
from reviews import init_review_key, review_code
from settings import secret, settings

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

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
init_review_key(app, secret(_config, "REVIEW_SIGNING_KEY"))
init_security(app)
del _config

# ----------------------------------------------------------------------------
# 依賴注入（Composition Root）
# ----------------------------------------------------------------------------
catalog_repo = PostgresRoomCatalogRepo()
reservation_repo = PostgresReservationRepo()
review_repo = PostgresReviewRepo()

availability_service = AvailabilityService(catalog_repo)
booking_service = BookingService(catalog_repo, reservation_repo)
review_service = ReviewService(review_repo)


def _llm_settings() -> tuple[str, str, str, str]:
    cfg = settings()
    key = (cfg.get("LLM_API_KEY") or cfg.get("OPENAI_API_KEY") or "").strip()
    model = (cfg.get("LLM_MODEL") or cfg.get("OPENAI_MODEL") or "").strip() or DEFAULT_MODEL
    base_url = (cfg.get("LLM_BASE_URL") or cfg.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL).strip()
    llm_mode = (cfg.get("LLM_CONCIERGE_MODE") or os.environ.get("LLM_CONCIERGE_MODE") or "semantic").strip().lower()
    return key, model, base_url, llm_mode


def get_concierge_service() -> ConciergeService:
    key, model, base_url, llm_mode = _llm_settings()
    adapter = GroqConciergeAdapter(key, model, base_url) if key else None
    return ConciergeService(catalog_repo, llm_limiter, adapter, llm_mode=llm_mode)


# ----------------------------------------------------------------------------
# 全域錯誤處理
# ----------------------------------------------------------------------------
@app.errorhandler(413)
def request_too_large(error):
    return jsonify(message="輸入內容過長，請縮短後再試。"), 413


@app.errorhandler(OffTopicQueryError)
def handle_off_topic(error):
    return jsonify(status="rejected_off_topic", message=str(error)), 400


@app.errorhandler(ConflictError)
def handle_conflict(error):
    body = {"message": str(error)}
    if error.payload:
        body.update(error.payload)
    return jsonify(body), 409


@app.errorhandler(DomainError)
def handle_domain_error(error):
    return jsonify(message=str(error)), error.http_status


@app.errorhandler(DatabaseNotConfigured)
def missing_config(error):
    return jsonify(status="unconfigured", message="資料庫尚未設定"), 503


@app.errorhandler(psycopg.Error)
def database_error(error):
    return jsonify(status="unavailable", message="資料庫暫時無法使用"), 503


# ----------------------------------------------------------------------------
# 靜態與首頁／房型目錄／房型詳細內頁（Ticket-07）
# ----------------------------------------------------------------------------
@app.get("/favicon.ico")
def favicon():
    return app.send_static_file("favicon.svg")


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    with database() as conn:
        conn.execute("SELECT 1").fetchone()
    return jsonify(status="ok", message="資料庫連線成功")


@app.get("/rooms")
def rooms_catalog():
    room_types = availability_service.list_room_types()
    return render_template("rooms_catalog.html", room_types=room_types)


@app.get("/rooms/<int:type_id>")
def room_detail(type_id: int):
    rt = availability_service.get_room_detail(type_id)
    if not rt:
        return render_template("room_detail.html", room=None), 404
    grouped: dict[str, list[dict]] = {}
    for am in rt.get("amenities") or []:
        grouped.setdefault(am["category"], []).append(am)
    return render_template("room_detail.html", room=rt, grouped_amenities=grouped)


@app.get("/api/room-types")
def room_types_api():
    return jsonify(availability_service.list_room_types())


@app.get("/api/rooms/search")
def search_rooms_api():
    from decimal import Decimal
    from domain.value_objects import StayPeriod

    period = StayPeriod.parse(request.args.get("check_in", ""), request.args.get("check_out", ""))
    guests_raw = request.args.get("guests", "")
    if not re.fullmatch(r"[1-9][0-9]{0,8}", guests_raw):
        raise DomainError("入住人數須為正整數。")
    budget_raw = (request.args.get("budget") or "").strip()
    if budget_raw and not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", budget_raw):
        raise DomainError("每晚預算須為非負數，整數最多 10 位，小數最多 2 位。")
    budget = Decimal(budget_raw) if budget_raw else None
    rows = catalog_repo.search_available_room_types(period, int(guests_raw), budget, None)
    return jsonify(rows)


# ----------------------------------------------------------------------------
# 即時房態儀表板（Ticket-08：Agoda/Booking 風格，零商業營收）
# ----------------------------------------------------------------------------
@app.get("/availability")
def availability_page():
    return render_template("availability.html")


@app.get("/api/availability")
def availability_api():
    return jsonify(
        availability_service.get_rack_for_dates(
            request.args.get("check_in"),
            request.args.get("check_out"),
        )
    )


# 舊版營收路由安全退役（紅隊建議：302 轉導 + 410 Gone 絕不再洩漏商業營收）
@app.get("/analytics")
def legacy_analytics_redirect():
    return redirect(url_for("availability_page"), code=302)


@app.get("/api/analytics")
def legacy_analytics_gone():
    return jsonify(message="營運營收報表已移出旅客前台，請改用 /api/availability 查詢即時房態。"), 410


# ----------------------------------------------------------------------------
# 確認訂房（顯示預選房號／樓層 + 切換同房型空房 + 防改價，Ticket-04）
# ----------------------------------------------------------------------------
@app.get("/booking")
def booking():
    try:
        ctx = booking_service.prepare_booking_page(
            type_id_raw=request.args.get("type_id"),
            check_in_raw=request.args.get("check_in"),
            check_out_raw=request.args.get("check_out"),
            guests_raw=request.args.get("guests", "2"),
            room_id_raw=request.args.get("room_id"),
        )
    except (DomainError, ConflictError) as exc:
        alts = exc.payload.get("available_alternatives", []) if isinstance(exc, ConflictError) else []
        return render_template(
            "booking.html",
            error=str(exc),
            alternatives=alts,
            fallback_query={
                "type_id": request.args.get("type_id", ""),
                "check_in": request.args.get("check_in", ""),
                "check_out": request.args.get("check_out", ""),
                "guests": request.args.get("guests", "2"),
            },
        ), exc.http_status
    return render_template("booking.html", **ctx, token=uuid4().hex, csrf=csrf_token())


_submissions: dict[str, float] = {}
_submission_lock = Lock()


@app.post("/api/reservations")
def reserve():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(message="請以 JSON 提交訂房資料。"), 400
    token = request.headers.get("Idempotency-Key")
    if token is not None:
        if not re.fullmatch(r"[0-9a-f]{32}", token):
            return jsonify(message="表單識別碼無效，請重新載入。"), 400
        with _submission_lock:
            now = monotonic()
            for key in [k for k, exp in _submissions.items() if exp <= now]:
                del _submissions[key]
            if token in _submissions:
                return jsonify(message="此表單已送出，請勿重複訂房。"), 409
            _submissions[token] = now + 1800
    order = None
    try:
        order = booking_service.create_booking(data)
    finally:
        if token and order is None:
            with _submission_lock:
                _submissions.pop(token, None)

    order["review_code"] = review_code(order["reservation_id"], order.pop("created_at"))
    grant_order_session(order["reservation_id"])
    return jsonify(order), 201


# ----------------------------------------------------------------------------
# 我的訂房：自助查詢、入住前隨時取消、刪除已取消紀錄（Ticket-05）
# ----------------------------------------------------------------------------
@app.get("/my-bookings")
def my_bookings_page():
    return render_template("my_bookings.html", csrf=csrf_token())


@app.post("/api/my-bookings/lookup")
def my_bookings_lookup():
    if not lookup_limiter.allow(f"lookup:{client_ip()}"):
        return jsonify(message="查詢過於頻繁，請稍候再試。"), 429
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(message="請以 JSON 提交查詢資料。"), 400
    rows = booking_service.lookup_bookings(data)
    if not rows:
        return jsonify(message="找不到相符的訂房紀錄，請確認輸入資訊是否正確。"), 404
    return jsonify({"bookings": rows})


@app.post("/api/reservations/<int:reservation_id>/cancel")
def cancel_reservation(reservation_id: int):
    data = request.get_json(silent=True) or {}
    sess_ok = has_order_session(reservation_id)
    if not sess_ok and not lookup_limiter.allow(f"cancel:{client_ip()}"):
        return jsonify(message="操作過於頻繁，請稍候再試。"), 429
    cancelled = booking_service.cancel_booking(reservation_id, data, session_authorized=sess_ok)
    return jsonify(
        cancelled_reservation_id=cancelled["reservation_id"],
        status=cancelled["status"],
        message="訂房已取消，房間已立即釋放供其他旅客預訂。",
    ), 200


@app.delete("/api/reservations/<int:reservation_id>")
def delete_reservation(reservation_id: int):
    data = request.get_json(silent=True) or {}
    sess_ok = has_order_session(reservation_id)
    if not sess_ok and not lookup_limiter.allow(f"delete:{client_ip()}"):
        return jsonify(message="操作過於頻繁，請稍候再試。"), 429
    deleted = booking_service.delete_booking(reservation_id, data, session_authorized=sess_ok)
    return jsonify(
        deleted_reservation_id=deleted["reservation_id"],
        message="訂房紀錄已永久刪除，房間已釋放。",
    ), 200


# ----------------------------------------------------------------------------
# 住宿評價：三策略驗證 + 一人多筆待評選單（Ticket-06）
# ----------------------------------------------------------------------------
@app.get("/reviews")
def reviews_page():
    return render_template("review.html", csrf=csrf_token())


@app.get("/api/reviews/summary")
def reviews_summary_api():
    return jsonify(review_service.summary())


@app.get("/api/reviews")
def reviews_public_api():
    return jsonify(review_service.list_public(request.args.get("type_id")))


@app.post("/api/reviews/lookup")
def reviews_lookup_api():
    if not lookup_limiter.allow(f"rev_lookup:{client_ip()}"):
        return jsonify(message="查詢過於頻繁，請稍候再試。"), 429
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(message="請提供有效的查詢資料。"), 400
    rows = review_service.lookup_reviewable(data)
    if not rows:
        return jsonify(message="找不到相符的已完成住宿紀錄，請確認手機號碼與電子郵件。"), 404
    return jsonify({"stays": rows})


@app.post("/api/reviews")
def reviews_submit_api():
    if not lookup_limiter.allow(f"rev_submit:{client_ip()}"):
        return jsonify(message="提交過於頻繁，請稍候再試。"), 429
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(message="請提供有效的評價資料。"), 400
    result = review_service.submit_review(data, review_code)
    return jsonify(result), 201


# ----------------------------------------------------------------------------
# AI 智慧訂房顧問（Ticket-09：語意知識注入 + 三層防線 + ACL 防腐層）
# ----------------------------------------------------------------------------
@app.get("/ai-booking")
def ai_booking_page():
    key, model, base_url, _ = _llm_settings()
    adapter_model = GroqConciergeAdapter(key, model, base_url).model if key else model
    return render_template(
        "ai_booking.html",
        csrf=csrf_token(),
        enabled=bool(key),
        provider_name=provider_label(base_url),
        model_name=adapter_model or "未設定",
    )


@app.get("/recommend")
def recommend_page():
    return redirect(url_for("ai_booking_page"), code=302)


@app.post("/api/recommend")
def recommend_api():
    request.max_content_length = 4096
    data = request.get_json(silent=True)
    return jsonify(get_concierge_service().recommend(data))


if __name__ == "__main__":
    cfg = settings()
    app.run(
        host=cfg.get("FLASK_RUN_HOST") or "127.0.0.1",
        port=int(cfg.get("FLASK_RUN_PORT") or 5000),
        debug=False,
        load_dotenv=False,
    )

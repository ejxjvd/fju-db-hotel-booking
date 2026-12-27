# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""豪華訂房系統 V3.0 — Flask 入口與 Pragmatic Hexagonal Lite 依賴注入組裝。
保持 `gunicorn app:app` 啟動介面 100% 相容。
"""
# 從 datetime 匯入這裡要使用的功能：timedelta。
from datetime import timedelta
# 載入 os 模組，供後面的程式使用。
import os
# 載入 re 模組，供後面的程式使用。
import re
# 從 secrets 匯入這裡要使用的功能：token_bytes。
from secrets import token_bytes
# 從 threading 匯入這裡要使用的功能：Lock。
from threading import Lock
# 從 time 匯入這裡要使用的功能：monotonic。
from time import monotonic
# 從 uuid 匯入這裡要使用的功能：uuid4。
from uuid import uuid4

# 從 flask 匯入這裡要使用的功能：Flask, jsonify, redirect, render_template, request, url_for。
from flask import Flask, jsonify, redirect, render_template, request, url_for
# 載入 psycopg 模組，供後面的程式使用。
import psycopg
# 從 werkzeug.middleware.proxy_fix 匯入這裡要使用的功能：ProxyFix。
from werkzeug.middleware.proxy_fix import ProxyFix

# 從 application.availability_service 匯入這裡要使用的功能：AvailabilityService。
from application.availability_service import AvailabilityService
# 從 application.booking_service 匯入這裡要使用的功能：BookingService。
from application.booking_service import BookingService
# 從 application.concierge_service 匯入這裡要使用的功能：ConciergeService。
from application.concierge_service import ConciergeService
# 從 application.review_service 匯入這裡要使用的功能：ReviewService。
from application.review_service import ReviewService
# 從 db 匯入這裡要使用的功能：DatabaseNotConfigured, database。
from db import DatabaseNotConfigured, database
# 從 domain.value_objects 匯入這裡要使用的功能：ConflictError, DomainError, OffTopicQueryError。
from domain.value_objects import ConflictError, DomainError, OffTopicQueryError
# 從 infrastructure.llm_concierge_acl 匯入這裡要使用的功能。
from infrastructure.llm_concierge_acl import (
    # 提供 DEFAULT_BASE_URL 這項匯入名稱、參數或資料值。
    DEFAULT_BASE_URL,
    # 提供 DEFAULT_MODEL 這項匯入名稱、參數或資料值。
    DEFAULT_MODEL,
    # 提供 GroqConciergeAdapter 這項匯入名稱、參數或資料值。
    GroqConciergeAdapter,
    # 提供 provider_label 這項匯入名稱、參數或資料值。
    provider_label,
)
# 從 infrastructure.pg_repositories 匯入這裡要使用的功能。
from infrastructure.pg_repositories import (
    # 提供 PostgresReservationRepo 這項匯入名稱、參數或資料值。
    PostgresReservationRepo,
    # 提供 PostgresReviewRepo 這項匯入名稱、參數或資料值。
    PostgresReviewRepo,
    # 提供 PostgresRoomCatalogRepo 這項匯入名稱、參數或資料值。
    PostgresRoomCatalogRepo,
)
# 從 presentation.security 匯入這裡要使用的功能。
from presentation.security import (
    # 提供 client_ip 這項匯入名稱、參數或資料值。
    client_ip,
    # 提供 csrf_token 這項匯入名稱、參數或資料值。
    csrf_token,
    # 提供 grant_order_session 這項匯入名稱、參數或資料值。
    grant_order_session,
    # 提供 has_order_session 這項匯入名稱、參數或資料值。
    has_order_session,
    # 提供 init_security 這項匯入名稱、參數或資料值。
    init_security,
    # 提供 llm_limiter 這項匯入名稱、參數或資料值。
    llm_limiter,
    # 提供 lookup_limiter 這項匯入名稱、參數或資料值。
    lookup_limiter,
)
# 從 reviews 匯入這裡要使用的功能：init_review_key, review_code。
from reviews import init_review_key, review_code
# 從 settings 匯入這裡要使用的功能：secret, settings。
from settings import secret, settings

# 建立 Flask 網站，讓反向代理傳來的網址與來源資訊能正確使用。
app = Flask(__name__)
# 設定 app.wsgi_app：ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)。
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# 從環境設定讀取金鑰和 Cookie 選項，避免把正式環境的秘密寫死。
_config = settings()
# 呼叫 app.config.update，執行這一步操作。
app.config.update(
    # 設定 Session 簽章金鑰，沒有設定時產生隨機金鑰。
    SECRET_KEY=secret(_config, "SESSION_SECRET_KEY") or token_bytes(32),
    # 依環境設定是否只允許 HTTPS 傳送 Session Cookie。
    SESSION_COOKIE_SECURE=(_config.get("SESSION_COOKIE_SECURE") or "").lower() in ("true", "1", "yes"),
    # 限制請求內容大小，避免超大輸入占用網站資源。
    MAX_CONTENT_LENGTH=16384,
    # 設定 SESSION_COOKIE_NAME："hotel_booking_session"。
    SESSION_COOKIE_NAME="hotel_booking_session",
    # 禁止前端 JavaScript 讀取 Session Cookie。
    SESSION_COOKIE_HTTPONLY=True,
    # 限制跨站傳送 Cookie，降低跨站請求風險。
    SESSION_COOKIE_SAMESITE="Strict",
    # 設定永久 Session 的有效期限。
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
)
# 把安全檢查掛到整個 Flask 網站，所有請求都會經過這一層。
init_review_key(app, secret(_config, "REVIEW_SIGNING_KEY"))
# 呼叫 init_security，執行這一步操作。
init_security(app)
# 移除指定的資料：_config。
del _config

# ----------------------------------------------------------------------------
# 依賴注入（Composition Root）
# ----------------------------------------------------------------------------
# 先建立資料庫存取物件，再交給各功能的 Service 使用。
catalog_repo = PostgresRoomCatalogRepo()
# 設定 訂單資料操作物件：PostgresReservationRepo()。
reservation_repo = PostgresReservationRepo()
# 設定 評價資料操作物件：PostgresReviewRepo()。
review_repo = PostgresReviewRepo()

# Service 負責業務邏輯，路由只接收參數和整理回應。
availability_service = AvailabilityService(catalog_repo)
# 設定 booking_service：BookingService(catalog_repo, reservation_repo)。
booking_service = BookingService(catalog_repo, reservation_repo)
# 設定 review_service：ReviewService(review_repo)。
review_service = ReviewService(review_repo)


# 整理 AI 服務的環境設定，沒有金鑰時仍能使用本地推薦。
def _llm_settings() -> tuple[str, str, str, str]:
    # 設定 cfg：環境設定。
    cfg = settings()
    # 設定 識別鍵：(cfg.get("LLM_API_KEY") or cfg.get("OPENAI_API_KEY") or "").strip()。
    key = (cfg.get("LLM_API_KEY") or cfg.get("OPENAI_API_KEY") or "").strip()
    # 設定 AI 模型：(cfg.get("LLM_MODEL") or cfg.get("OPENAI_MODEL") or "").strip() or DEFAULT_MODEL。
    model = (cfg.get("LLM_MODEL") or cfg.get("OPENAI_MODEL") or "").strip() or DEFAULT_MODEL
    # 設定外部模型 API 的網址。
    base_url = (cfg.get("LLM_BASE_URL") or cfg.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL).strip()
    # 從環境變數取得 llm_mode。
    llm_mode = (cfg.get("LLM_CONCIERGE_MODE") or os.environ.get("LLM_CONCIERGE_MODE") or "semantic").strip().lower()
    # 將結果回傳給呼叫端：key, model, base_url, llm_mode。
    return key, model, base_url, llm_mode


# 有設定金鑰才建立模型介接器，不讓 AI 故障拖垮訂房。
def get_concierge_service() -> ConciergeService:
    # 設定 key, model, base_url, llm_mode：_llm_settings()。
    key, model, base_url, llm_mode = _llm_settings()
    # 設定 adapter：GroqConciergeAdapter(key, model, base_url) if key else None。
    adapter = GroqConciergeAdapter(key, model, base_url) if key else None
    # 將結果回傳給呼叫端：ConciergeService(catalog_repo, llm_limiter, adapter, llm_mode=llm_mode)。
    return ConciergeService(catalog_repo, llm_limiter, adapter, llm_mode=llm_mode)


# ----------------------------------------------------------------------------
# 全域錯誤處理
# ----------------------------------------------------------------------------
# 統一處理錯誤並回傳適合前端的訊息。
@app.errorhandler(413)
# 定義 request_too_large 函式，將這段操作封裝起來供其他地方呼叫。
def request_too_large(error):
    # 將結果回傳給呼叫端：jsonify(message="輸入內容過長，請縮短後再試。"), 413。
    return jsonify(message="輸入內容過長，請縮短後再試。"), 413


# 使用裝飾器為下面的函式或類別設定行為：@app.errorhandler(OffTopicQueryError)。
@app.errorhandler(OffTopicQueryError)
# 定義 handle_off_topic 函式，將這段操作封裝起來供其他地方呼叫。
def handle_off_topic(error):
    # 將結果回傳給呼叫端：jsonify(status="rejected_off_topic", message=str(error)), 400。
    return jsonify(status="rejected_off_topic", message=str(error)), 400


# 使用裝飾器為下面的函式或類別設定行為：@app.errorhandler(ConflictError)。
@app.errorhandler(ConflictError)
# 定義 handle_conflict 函式，將這段操作封裝起來供其他地方呼叫。
def handle_conflict(error):
    # 設定 回應或請求內容：{"message": str(error)}。
    body = {"message": str(error)}
    # 檢查條件是否成立：error.payload。
    if error.payload:
        # 呼叫 body.update，執行這一步操作。
        body.update(error.payload)
    # 將結果回傳給呼叫端：jsonify(body), 409。
    return jsonify(body), 409


# 使用裝飾器為下面的函式或類別設定行為：@app.errorhandler(DomainError)。
@app.errorhandler(DomainError)
# 定義 handle_domain_error 函式，將這段操作封裝起來供其他地方呼叫。
def handle_domain_error(error):
    # 將結果回傳給呼叫端：jsonify(message=str(error)), error.http_status。
    return jsonify(message=str(error)), error.http_status


# 使用裝飾器為下面的函式或類別設定行為：@app.errorhandler(DatabaseNotConfigured)。
@app.errorhandler(DatabaseNotConfigured)
# 定義 missing_config 函式，將這段操作封裝起來供其他地方呼叫。
def missing_config(error):
    # 將結果回傳給呼叫端：jsonify(status="unconfigured", message="資料庫尚未設定"), 503。
    return jsonify(status="unconfigured", message="資料庫尚未設定"), 503


# 使用裝飾器為下面的函式或類別設定行為：@app.errorhandler(psycopg.Error)。
@app.errorhandler(psycopg.Error)
# 定義 database_error 函式，將這段操作封裝起來供其他地方呼叫。
def database_error(error):
    # 將結果回傳給呼叫端：jsonify(status="unavailable", message="資料庫暫時無法使用"), 503。
    return jsonify(status="unavailable", message="資料庫暫時無法使用"), 503


# ----------------------------------------------------------------------------
# 靜態與首頁／房型目錄／房型詳細內頁（Ticket-07）
# ----------------------------------------------------------------------------
# 將下面的函式註冊為對應的 Flask 路由：@app.get("/favicon.ico")。
@app.get("/favicon.ico")
# 定義 favicon 函式，將這段操作封裝起來供其他地方呼叫。
def favicon():
    # 將結果回傳給呼叫端：app.send_static_file("favicon.svg")。
    return app.send_static_file("favicon.svg")


# 將下面的函式註冊為對應的 Flask 路由：@app.get("/")。
@app.get("/")
# 定義 index 函式，將這段操作封裝起來供其他地方呼叫。
def index():
    # 將結果回傳給呼叫端：render_template("index.html")。
    return render_template("index.html")


# 用最簡單的 SELECT 1 確認後端真的能連到資料庫。
@app.get("/api/health")
# 定義 health 函式，將這段操作封裝起來供其他地方呼叫。
def health():
    # 進入受管理的資源／交易區塊，離開時由它處理清理：database() as conn。
    with database() as conn:
        # 透過資料庫連線執行 SQL 指令。
        conn.execute("SELECT 1").fetchone()
    # 將結果回傳給呼叫端：jsonify(status="ok", message="資料庫連線成功")。
    return jsonify(status="ok", message="資料庫連線成功")


# 房型清單直接由資料庫讀取，不用在前端寫死房價。
@app.get("/rooms")
# 定義 rooms_catalog 函式，將這段操作封裝起來供其他地方呼叫。
def rooms_catalog():
    # 設定 room_types：availability_service.list_room_types()。
    room_types = availability_service.list_room_types()
    # 將結果回傳給呼叫端：render_template("rooms_catalog.html", room_types=room_types)。
    return render_template("rooms_catalog.html", room_types=room_types)


# 依房型 ID 取得介紹資訊。
@app.get("/rooms/<int:type_id>")
# 定義 room_detail 函式，將這段操作封裝起來供其他地方呼叫。
def room_detail(type_id: int):
    # 找不到指定房型就回傳 404。
    rt = availability_service.get_room_detail(type_id)
    # 檢查條件是否成立：not rt。
    if not rt:
        # 將結果回傳給呼叫端：render_template("room_detail.html", room=None), 404。
        return render_template("room_detail.html", room=None), 404
    # 整理房型設施，讓詳細頁能依類別顯示。
    grouped: dict[str, list[dict]] = {}
    # 逐一處理迴圈中的項目：am in rt.get("amenities") or []。
    for am in rt.get("amenities") or []:
        # 將這筆資料加入清單：grouped.setdefault(am["category"], []).append(am)。
        grouped.setdefault(am["category"], []).append(am)
    # 將結果回傳給呼叫端：render_template("room_detail.html", room=rt, grouped_amenities=grouped)。
    return render_template("room_detail.html", room=rt, grouped_amenities=grouped)


# 將下面的函式註冊為對應的 Flask 路由：@app.get("/api/room-types")。
@app.get("/api/room-types")
# 定義 room_types_api 函式，將這段操作封裝起來供其他地方呼叫。
def room_types_api():
    # 將結果回傳給呼叫端：jsonify(availability_service.list_room_types())。
    return jsonify(availability_service.list_room_types())


# 即時空房查詢的 API，前端在這裡送入條件。
@app.get("/api/rooms/search")
# 定義 search_rooms_api 函式，將這段操作封裝起來供其他地方呼叫。
def search_rooms_api():
    # 從 decimal 匯入這裡要使用的功能：Decimal。
    from decimal import Decimal
    # 從 domain.value_objects 匯入這裡要使用的功能：StayPeriod。
    from domain.value_objects import StayPeriod

    # 先把入住和退房日期轉成日期物件，後續才能比較。
    period = StayPeriod.parse(request.args.get("check_in", ""), request.args.get("check_out", ""))
    # 從 HTTP 請求取得 guests_raw，供後續驗證或處理。
    guests_raw = request.args.get("guests", "")
    # 限制人數的輸入格式，避免不合理的查詢。
    if not re.fullmatch(r"[1-9][0-9]{0,8}", guests_raw):
        # 拋出例外，中止目前流程：DomainError("入住人數須為正整數。")。
        raise DomainError("入住人數須為正整數。")
    # 預算是選填條件，交給後端統一處理。
    budget_raw = (request.args.get("budget") or "").strip()
    # 檢查條件是否成立：budget_raw and not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", budget_raw)。
    if budget_raw and not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", budget_raw):
        # 拋出例外，中止目前流程：DomainError("每晚預算須為非負數，整數最多 10 位，小數最多 2 位。")。
        raise DomainError("每晚預算須為非負數，整數最多 10 位，小數最多 2 位。")
    # 將 budget 轉成 Decimal 金額或精確數值。
    budget = Decimal(budget_raw) if budget_raw else None
    # 將資料庫查詢結果整理成 JSON 給前端顯示。
    rows = catalog_repo.search_available_room_types(period, int(guests_raw), budget, None)
    # 將結果回傳給呼叫端：jsonify(rows)。
    return jsonify(rows)


# ----------------------------------------------------------------------------
# 即時房態儀表板（Ticket-08：Agoda/Booking 風格，零商業營收）
# ----------------------------------------------------------------------------
# 提供即時房態的頁面，實際資料另外向 API 取得。
@app.get("/availability")
# 定義 availability_page 函式，將這段操作封裝起來供其他地方呼叫。
def availability_page():
    # 將結果回傳給呼叫端：render_template("availability.html")。
    return render_template("availability.html")


# 房況 API 會依指定日期區間即時計算可訂狀態。
@app.get("/api/availability")
# 定義 availability_api 函式，將這段操作封裝起來供其他地方呼叫。
def availability_api():
    # 將結果回傳給呼叫端：jsonify(。
    return jsonify(
        # 呼叫 availability_service.get_rack_for_dates，執行這一步操作。
        availability_service.get_rack_for_dates(
            # 呼叫 request.args.get，執行這一步操作。
            request.args.get("check_in"),
            # 呼叫 request.args.get，執行這一步操作。
            request.args.get("check_out"),
        )
    )


# 舊版營收路由安全退役（紅隊建議：302 轉導 + 410 Gone 絕不再洩漏商業營收）
# 保留舊版路由的回應，避免前端誤用已停用的功能。
@app.get("/analytics")
# 定義 legacy_analytics_redirect 函式，將這段操作封裝起來供其他地方呼叫。
def legacy_analytics_redirect():
    # 將結果回傳給呼叫端：redirect(url_for("availability_page"), code=302)。
    return redirect(url_for("availability_page"), code=302)


# 將下面的函式註冊為對應的 Flask 路由：@app.get("/api/analytics")。
@app.get("/api/analytics")
# 定義 legacy_analytics_gone 函式，將這段操作封裝起來供其他地方呼叫。
def legacy_analytics_gone():
    # 將結果回傳給呼叫端：jsonify(message="營運營收報表已移出旅客前台，請改用 /api/availability 查詢即時房態。"), 410。
    return jsonify(message="營運營收報表已移出旅客前台，請改用 /api/availability 查詢即時房態。"), 410


# ----------------------------------------------------------------------------
# 確認訂房（顯示預選房號／樓層 + 切換同房型空房 + 防改價，Ticket-04）
# ----------------------------------------------------------------------------
# 進入訂房頁先預覽日期、價格與可分配的房間。
@app.get("/booking")
# 定義 booking 函式，將這段操作封裝起來供其他地方呼叫。
def booking():
    # 嘗試執行這段可能發生錯誤的操作。
    try:
        # 設定 ctx：booking_service.prepare_booking_page(。
        ctx = booking_service.prepare_booking_page(
            # 從 HTTP 請求取得 type_id_raw，供後續驗證或處理。
            type_id_raw=request.args.get("type_id"),
            # 從 HTTP 請求取得 check_in_raw，供後續驗證或處理。
            check_in_raw=request.args.get("check_in"),
            # 從 HTTP 請求取得 check_out_raw，供後續驗證或處理。
            check_out_raw=request.args.get("check_out"),
            # 從 HTTP 請求取得 guests_raw，供後續驗證或處理。
            guests_raw=request.args.get("guests", "2"),
            # 從 HTTP 請求取得 room_id_raw，供後續驗證或處理。
            room_id_raw=request.args.get("room_id"),
        )
    # 若原先選的房間不再可用，整理替代選擇給使用者。
    except (DomainError, ConflictError) as exc:
        # 設定 alts：exc.payload.get("available_alternatives", []) if isinstance(exc, ConflictError) else …。
        alts = exc.payload.get("available_alternatives", []) if isinstance(exc, ConflictError) else []
        # 將結果回傳給呼叫端：render_template(。
        return render_template(
            # 提供這一步所需的參數、值或運算式："booking.html",。
            "booking.html",
            # 設定 錯誤資訊：str(exc)。
            error=str(exc),
            # 設定 alternatives：alts。
            alternatives=alts,
            # 設定 fallback_query：{。
            fallback_query={
                # 在回傳／設定資料中放入 房型 ID。
                "type_id": request.args.get("type_id", ""),
                # 在回傳／設定資料中放入 入住日。
                "check_in": request.args.get("check_in", ""),
                # 在回傳／設定資料中放入 退房日。
                "check_out": request.args.get("check_out", ""),
                # 在回傳／設定資料中放入 入住人數。
                "guests": request.args.get("guests", "2"),
            },
        # 提供這一步所需的參數、值或運算式：), exc.http_status。
        ), exc.http_status
    # 建立這次訂單用的識別與防偽資料。
    return render_template("booking.html", **ctx, token=uuid4().hex, csrf=csrf_token())


# 這是程序內的提交防重機制，和 PostgreSQL 的房間列鎖不同。
_submissions: dict[str, float] = {}
# 建立 Python 程序內的鎖，保護共用的送單識別紀錄。
_submission_lock = Lock()


# 真正建立訂單的入口，不能只相信前端顯示的空房結果。
@app.post("/api/reservations")
# 定義 reserve 函式，將這段操作封裝起來供其他地方呼叫。
def reserve():
    # 檢查使用者送來的 JSON，避免空白或錯誤格式直接進入資料庫。
    data = request.get_json(silent=True)
    # 檢查條件是否成立：not isinstance(data, dict)。
    if not isinstance(data, dict):
        # 將結果回傳給呼叫端：jsonify(message="請以 JSON 提交訂房資料。"), 400。
        return jsonify(message="請以 JSON 提交訂房資料。"), 400
    # 同一次操作使用相同的冪等鍵，避免連按送出重複訂單。
    token = request.headers.get("Idempotency-Key")
    # 檢查條件是否成立：token is not None。
    if token is not None:
        # 檢查條件是否成立：not re.fullmatch(r"[0-9a-f]{32}", token)。
        if not re.fullmatch(r"[0-9a-f]{32}", token):
            # 將結果回傳給呼叫端：jsonify(message="表單識別碼無效，請重新載入。"), 400。
            return jsonify(message="表單識別碼無效，請重新載入。"), 400
        # 用程序內的鎖保護防重紀錄，並清除過期紀錄。
        with _submission_lock:
            # 設定 now：monotonic()。
            now = monotonic()
            # 逐一處理迴圈中的項目：key in [k for k, exp in _submissions.items() if exp <= now]。
            for key in [k for k, exp in _submissions.items() if exp <= now]:
                # 移除指定的資料：_submissions[key]。
                del _submissions[key]
            # 檢查條件是否成立：token in _submissions。
            if token in _submissions:
                # 將結果回傳給呼叫端：jsonify(message="此表單已送出，請勿重複訂房。"), 409。
                return jsonify(message="此表單已送出，請勿重複訂房。"), 409
            # 設定 _submissions[token]：now + 1800。
            _submissions[token] = now + 1800
    # 開始真正訂房；若失敗，釋放此次提交的識別鍵。
    order = None
    # 嘗試執行這段可能發生錯誤的操作。
    try:
        # 設定 order：booking_service.create_booking(data)。
        order = booking_service.create_booking(data)
    # 不論成功或失敗，都會執行此清理區塊。
    finally:
        # 檢查條件是否成立：token and order is None。
        if token and order is None:
            # 進入受管理的資源／交易區塊，離開時由它處理清理：_submission_lock。
            with _submission_lock:
                # 呼叫 _submissions.pop，執行這一步操作。
                _submissions.pop(token, None)

    # 完成訂房後授權這個瀏覽器管理自己的訂單。
    order.pop("created_at", None)
    # 呼叫 grant_order_session，執行這一步操作。
    grant_order_session(order["reservation_id"])
    # 將結果回傳給呼叫端：jsonify(order), 201。
    return jsonify(order), 201


# ----------------------------------------------------------------------------
# 我的訂房：自助查詢、入住前隨時取消、刪除已取消紀錄（Ticket-05）
# ----------------------------------------------------------------------------
# 將下面的函式註冊為對應的 Flask 路由：@app.get("/my-bookings")。
@app.get("/my-bookings")
# 定義 my_bookings_page 函式，將這段操作封裝起來供其他地方呼叫。
def my_bookings_page():
    # 將結果回傳給呼叫端：render_template("my_bookings.html", csrf=csrf_token())。
    return render_template("my_bookings.html", csrf=csrf_token())


# 查訂單之前限制查詢頻率，降低連續猜測客人資料的風險。
@app.post("/api/my-bookings/lookup")
# 定義 my_bookings_lookup 函式，將這段操作封裝起來供其他地方呼叫。
def my_bookings_lookup():
    if not lookup_limiter.allow(f"lookup:{client_ip()}"):
        # 將結果回傳給呼叫端：jsonify(message="查詢過於頻繁，請稍候再試。"), 429。
        return jsonify(message="查詢過於頻繁，請稍候再試。"), 429
    # 從 HTTP 請求取得 資料，供後續驗證或處理。
    data = request.get_json(silent=True)
    # 檢查條件是否成立：not isinstance(data, dict)。
    if not isinstance(data, dict):
        # 將結果回傳給呼叫端：jsonify(message="請以 JSON 提交查詢資料。"), 400。
        return jsonify(message="請以 JSON 提交查詢資料。"), 400
    # 設定 查詢資料列：booking_service.lookup_bookings(data)。
    rows = booking_service.lookup_bookings(data)
    # 檢查條件是否成立：not rows。
    if not rows:
        # 將結果回傳給呼叫端：jsonify(message="找不到相符的訂房紀錄，請確認輸入資訊是否正確。"), 404。
        return jsonify(message="找不到相符的訂房紀錄，請確認輸入資訊是否正確。"), 404
    # 將結果回傳給呼叫端：jsonify({"bookings": rows})。
    return jsonify({"bookings": rows})


# 取消訂單時要重新核對使用者身分或有效的 Session。
@app.post("/api/reservations/<int:reservation_id>/cancel")
# 定義 cancel_reservation 函式，將這段操作封裝起來供其他地方呼叫。
def cancel_reservation(reservation_id: int):
    # 從 HTTP 請求取得 資料，供後續驗證或處理。
    data = request.get_json(silent=True) or {}
    # 設定 sess_ok：has_order_session(reservation_id)。
    sess_ok = has_order_session(reservation_id)
    if not sess_ok and not lookup_limiter.allow(f"cancel:{client_ip()}"):
        # 將結果回傳給呼叫端：jsonify(message="操作過於頻繁，請稍候再試。"), 429。
        return jsonify(message="操作過於頻繁，請稍候再試。"), 429
    # 設定 cancelled：booking_service.cancel_booking(reservation_id, data, session_authorized=sess_ok)。
    cancelled = booking_service.cancel_booking(reservation_id, data, session_authorized=sess_ok)
    # 將結果回傳給呼叫端：jsonify(。
    return jsonify(
        # 設定 cancelled_reservation_id：cancelled["reservation_id"]。
        cancelled_reservation_id=cancelled["reservation_id"],
        # 設定 狀態：cancelled["status"]。
        status=cancelled["status"],
        # 設定 提示訊息："訂房已取消，房間已立即釋放供其他旅客預訂。"。
        message="訂房已取消，房間已立即釋放供其他旅客預訂。",
    # 提供這一步所需的參數、值或運算式：), 200。
    ), 200


# 刪除與取消是不同操作，交由 Service 判斷是否允許。
@app.delete("/api/reservations/<int:reservation_id>")
# 定義 delete_reservation 函式，將這段操作封裝起來供其他地方呼叫。
def delete_reservation(reservation_id: int):
    # 從 HTTP 請求取得 資料，供後續驗證或處理。
    data = request.get_json(silent=True) or {}
    # 設定 sess_ok：has_order_session(reservation_id)。
    sess_ok = has_order_session(reservation_id)
    if not sess_ok and not lookup_limiter.allow(f"delete:{client_ip()}"):
        # 將結果回傳給呼叫端：jsonify(message="操作過於頻繁，請稍候再試。"), 429。
        return jsonify(message="操作過於頻繁，請稍候再試。"), 429
    # 設定 deleted：booking_service.delete_booking(reservation_id, data, session_authorized=sess_ok)。
    deleted = booking_service.delete_booking(reservation_id, data, session_authorized=sess_ok)
    # 將結果回傳給呼叫端：jsonify(。
    return jsonify(
        # 設定 deleted_reservation_id：deleted["reservation_id"]。
        deleted_reservation_id=deleted["reservation_id"],
        # 設定 提示訊息："訂房紀錄已永久刪除，房間已釋放。"。
        message="訂房紀錄已永久刪除，房間已釋放。",
    # 提供這一步所需的參數、值或運算式：), 200。
    ), 200


# ----------------------------------------------------------------------------
# 住宿評價：三策略驗證 + 一人多筆待評選單（Ticket-06）
# ----------------------------------------------------------------------------
# 將下面的函式註冊為對應的 Flask 路由：@app.get("/reviews")。
@app.get("/reviews")
# 定義 reviews_page 函式，將這段操作封裝起來供其他地方呼叫。
def reviews_page():
    # 將結果回傳給呼叫端：render_template("review.html", csrf=csrf_token())。
    return render_template("review.html", csrf=csrf_token())


# 公開評價只顯示適合公開的資訊。
@app.get("/api/reviews/summary")
# 定義 reviews_summary_api 函式，將這段操作封裝起來供其他地方呼叫。
def reviews_summary_api():
    # 將結果回傳給呼叫端：jsonify(review_service.summary())。
    return jsonify(review_service.summary())


# 將下面的函式註冊為對應的 Flask 路由：@app.get("/api/reviews")。
@app.get("/api/reviews")
# 定義 reviews_public_api 函式，將這段操作封裝起來供其他地方呼叫。
def reviews_public_api():
    # 將結果回傳給呼叫端：jsonify(review_service.list_public(request.args.get("type_id")))。
    return jsonify(review_service.list_public(request.args.get("type_id")))


# 提交評價前先查詢客人的有效住宿紀錄。
@app.post("/api/reviews/lookup")
# 定義 reviews_lookup_api 函式，將這段操作封裝起來供其他地方呼叫。
def reviews_lookup_api():
    if not lookup_limiter.allow(f"rev_lookup:{client_ip()}"):
        # 將結果回傳給呼叫端：jsonify(message="查詢過於頻繁，請稍候再試。"), 429。
        return jsonify(message="查詢過於頻繁，請稍候再試。"), 429
    # 從 HTTP 請求取得 資料，供後續驗證或處理。
    data = request.get_json(silent=True)
    # 檢查條件是否成立：not isinstance(data, dict)。
    if not isinstance(data, dict):
        # 將結果回傳給呼叫端：jsonify(message="請提供有效的查詢資料。"), 400。
        return jsonify(message="請提供有效的查詢資料。"), 400
    # 設定 查詢資料列：review_service.lookup_reviewable(data)。
    rows = review_service.lookup_reviewable(data)
    # 檢查條件是否成立：not rows。
    if not rows:
        # 將結果回傳給呼叫端：jsonify(message="找不到相符的已完成住宿紀錄，請確認手機號碼與電子郵件。"), 404。
        return jsonify(message="找不到相符的已完成住宿紀錄，請確認手機號碼與電子郵件。"), 404
    # 將結果回傳給呼叫端：jsonify({"stays": rows})。
    return jsonify({"stays": rows})


# 送出評價時由後端重新檢查資格與內容。
@app.post("/api/reviews")
# 定義 reviews_submit_api 函式，將這段操作封裝起來供其他地方呼叫。
def reviews_submit_api():
    if not lookup_limiter.allow(f"rev_submit:{client_ip()}"):
        # 將結果回傳給呼叫端：jsonify(message="提交過於頻繁，請稍候再試。"), 429。
        return jsonify(message="提交過於頻繁，請稍候再試。"), 429
    # 從 HTTP 請求取得 資料，供後續驗證或處理。
    data = request.get_json(silent=True)
    # 檢查條件是否成立：not isinstance(data, dict)。
    if not isinstance(data, dict):
        # 將結果回傳給呼叫端：jsonify(message="請提供有效的評價資料。"), 400。
        return jsonify(message="請提供有效的評價資料。"), 400
    # 設定 處理結果：review_service.submit_review(data)。
    result = review_service.submit_review(data)
    # 將結果回傳給呼叫端：jsonify(result), 201。
    return jsonify(result), 201


# ----------------------------------------------------------------------------
# AI 智慧訂房顧問（Ticket-09：語意知識注入 + 三層防線 + ACL 防腐層）
# ----------------------------------------------------------------------------
# 提供 AI 訂房頁／服務狀態，前端不需要知道金鑰。
@app.get("/ai-booking")
# 定義 ai_booking_page 函式，將這段操作封裝起來供其他地方呼叫。
def ai_booking_page():
    # 設定 key, model, base_url, _：_llm_settings()。
    key, model, base_url, _ = _llm_settings()
    # 設定 adapter_model：GroqConciergeAdapter(key, model, base_url).model if key else model。
    adapter_model = GroqConciergeAdapter(key, model, base_url).model if key else model
    # 將結果回傳給呼叫端：render_template(。
    return render_template(
        # 提供這一步所需的參數、值或運算式："ai_booking.html",。
        "ai_booking.html",
        # 設定 CSRF 防偽碼：csrf_token()。
        csrf=csrf_token(),
        # 設定 是否啟用：bool(key)。
        enabled=bool(key),
        # 設定 provider_name：provider_label(base_url)。
        provider_name=provider_label(base_url),
        # 設定 model_name：adapter_model or "未設定"。
        model_name=adapter_model or "未設定",
    )


# 將下面的函式註冊為對應的 Flask 路由：@app.get("/recommend")。
@app.get("/recommend")
# 定義 recommend_page 函式，將這段操作封裝起來供其他地方呼叫。
def recommend_page():
    # 將結果回傳給呼叫端：redirect(url_for("ai_booking_page"), code=302)。
    return redirect(url_for("ai_booking_page"), code=302)


# 限制送進推薦服務的文字長度，避免不必要的大量輸入。
@app.post("/api/recommend")
# 定義 recommend_api 函式，將這段操作封裝起來供其他地方呼叫。
def recommend_api():
    # 設定 request.max_content_length：4096。
    request.max_content_length = 4096
    # 從 HTTP 請求取得 資料，供後續驗證或處理。
    data = request.get_json(silent=True)
    # 將結果回傳給呼叫端：jsonify(get_concierge_service().recommend(data))。
    return jsonify(get_concierge_service().recommend(data))


# 本機直接執行此檔時才啟動 Flask。
if __name__ == "__main__":
    # 設定 cfg：環境設定。
    cfg = settings()
    # 呼叫 app.run，執行這一步操作。
    app.run(
        # 設定 host：cfg.get("FLASK_RUN_HOST") or "127.0.0.1"。
        host=cfg.get("FLASK_RUN_HOST") or "127.0.0.1",
        # 設定 port：int(cfg.get("FLASK_RUN_PORT") or 5000)。
        port=int(cfg.get("FLASK_RUN_PORT") or 5000),
        # 設定 debug：False。
        debug=False,
        # 設定 load_dotenv：False。
        load_dotenv=False,
    )

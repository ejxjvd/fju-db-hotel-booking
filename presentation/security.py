# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""全域資安基底（Ticket-01）：Default-Deny CSRF、安全標頭、Per-IP 滑動視窗限流。"""
# 從 collections 匯入這裡要使用的功能：deque。
from collections import deque
# 從 secrets 匯入這裡要使用的功能：compare_digest, token_urlsafe。
from secrets import compare_digest, token_urlsafe
# 從 threading 匯入這裡要使用的功能：Lock。
from threading import Lock
# 從 time 匯入這裡要使用的功能：monotonic, time。
from time import monotonic, time

# 從 flask 匯入這裡要使用的功能：current_app, jsonify, request, session。
from flask import current_app, jsonify, request, session

# 整理需要額外隱私保護的路由前綴。
PRIVATE_PREFIXES = (
    # 提供這一步所需的參數、值或運算式："/api/",。
    "/api/",
    # 提供這一步所需的參數、值或運算式："/booking",。
    "/booking",
    # 提供這一步所需的參數、值或運算式："/my-bookings",。
    "/my-bookings",
    # 提供這一步所需的參數、值或運算式："/reviews",。
    "/reviews",
    # 提供這一步所需的參數、值或運算式："/ai-booking",。
    "/ai-booking",
    # 提供這一步所需的參數、值或運算式："/recommend",。
    "/recommend",
    # 提供這一步所需的參數、值或運算式："/availability",。
    "/availability",
)
# 列出可能修改伺服器資料的 HTTP 方法。
MUTATING_METHODS = ("POST", "PUT", "PATCH", "DELETE")
# 設定 HOLD_MINUTES：30。
HOLD_MINUTES = 30


# 用本地記憶體限制短時間內的重複請求。
class SlidingWindowRateLimiter:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """執行緒安全之滑動視窗限流器（符合 RateLimiterPort 介面，未來可插拔 Redis）。"""

    # 將允許的次數和時間窗口封裝在限流器。
    def __init__(self, max_requests: int, window_seconds: int):
        # 設定 self.max_requests：max_requests。
        self.max_requests = max_requests
        # 設定 self.window_seconds：window_seconds。
        self.window_seconds = window_seconds
        # 設定 self._buckets：{}。
        self._buckets: dict[str, deque[float]] = {}
        # 設定 self._lock：Lock()。
        self._lock = Lock()

    # 判斷這次請求是否超過限制。
    def allow(self, key: str) -> bool:
        # 使用單調時間計算間隔，避免系統時間調整造成錯誤。
        now = monotonic()
        # 設定 cutoff：now - self.window_seconds。
        cutoff = now - self.window_seconds
        # 用程序內的鎖保護多個請求共用的計數資料。
        with self._lock:
            # 設定 bucket：self._buckets.setdefault(key, deque())。
            bucket = self._buckets.setdefault(key, deque())
            # 移除已超過時間窗口的舊紀錄。
            while bucket and bucket[0] <= cutoff:
                # 呼叫 bucket.popleft，執行這一步操作。
                bucket.popleft()
            # 超出限制時拒絕新的請求。
            if len(bucket) >= self.max_requests:
                # 將結果回傳給呼叫端：False。
                return False
            # 將這筆資料加入清單：bucket.append(now)。
            bucket.append(now)
            # 定期清理過期空桶，防止長時間運行記憶體洩漏
            # 定期清除不再使用的紀錄。
            if len(self._buckets) > 2048:
                # 設定 stale：[k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]。
                stale = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
                # 逐一處理迴圈中的項目：k in stale。
                for k in stale:
                    # 移除指定的資料：self._buckets[k]。
                    del self._buckets[k]
            # 將結果回傳給呼叫端：True。
            return True

    # 提供測試重設限流紀錄的方法。
    def reset(self) -> None:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：self._lock。
        with self._lock:
            # 呼叫 self._buckets.clear，執行這一步操作。
            self._buckets.clear()


# 對訂單與評價查詢使用不同的頻率限制。
lookup_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=300)
# 設定 llm_limiter：SlidingWindowRateLimiter(max_requests=25, window_seconds=60)。
llm_limiter = SlidingWindowRateLimiter(max_requests=25, window_seconds=60)


# 取得經過可信代理處理的來源 IP。
def client_ip() -> str:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """讀取經 ProxyFix 正規化後之真實用戶端 IP。"""
    # 將結果回傳給呼叫端：(request.remote_addr or "unknown").strip()[:64]。
    return (request.remote_addr or "unknown").strip()[:64]


# 為 Session 建立或取得 CSRF Token。
def csrf_token() -> str:
    # 檢查條件是否成立："csrf" not in session。
    if "csrf" not in session:
        # 設定 session["csrf"]：token_urlsafe(32)。
        session["csrf"] = token_urlsafe(32)
    # 將結果回傳給呼叫端：session["csrf"]。
    return session["csrf"]


# 訂房成功後記錄目前瀏覽器可管理的訂單。
def grant_order_session(reservation_id: int) -> None:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """僅於訂房成功後授權目前瀏覽器 Session 30 分鐘快速操作。"""
    # 設定 now：int(time())。
    now = int(time())
    # 設定 grants：{k: exp for k, exp in session.get("orders", {}).items() if exp > now}。
    grants = {k: exp for k, exp in session.get("orders", {}).items() if exp > now}
    # 提供這一步所需的參數、值或運算式：grants[str(reservation_id)] = now + HOLD_MINUTES * 60。
    grants[str(reservation_id)] = now + HOLD_MINUTES * 60
    # 設定 session["orders"]：grants。
    session["orders"] = grants


# 授權存有時效，不永久允許這個瀏覽器操作。
def has_order_session(reservation_id: int) -> bool:
    # 將結果回傳給呼叫端：session.get("orders", {}).get(str(reservation_id), 0) > time()。
    return session.get("orders", {}).get(str(reservation_id), 0) > time()


# 將共通安全規則註冊到 Flask。
def init_security(app) -> None:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """註冊全域 Default-Deny CSRF 防護與私有頁面安全標頭。"""

    # 每個請求進入路由前先執行安全檢查。
    @app.before_request
    # 定義 _enforce_csrf_default_deny 函式，將這段操作封裝起來供其他地方呼叫。
    def _enforce_csrf_default_deny():
        # 會修改資料的請求需要進行 CSRF 檢查。
        if request.method not in MUTATING_METHODS:
            # 將結果回傳給呼叫端：None。
            return None
        # 依路由規則決定是否例外。
        view = current_app.view_functions.get(request.endpoint or "")
        # 檢查條件是否成立：view is not None and getattr(view, "_csrf_exempt", False)。
        if view is not None and getattr(view, "_csrf_exempt", False):
            # 將結果回傳給呼叫端：None。
            return None
        # 安全地比對收到的 Token。
        token = request.headers.get("X-CSRF-Token", "")
        # 設定 expected：session.get("csrf", "")。
        expected = session.get("csrf", "")
        # 檢查條件是否成立：not token or not expected or not token.isascii() or not compare_digest(token, expecte…。
        if not token or not expected or not token.isascii() or not compare_digest(token, expected):
            # 將結果回傳給呼叫端：jsonify(message="表單驗證失敗，請重新載入頁面。"), 403。
            return jsonify(message="表單驗證失敗，請重新載入頁面。"), 403
        # 將結果回傳給呼叫端：None。
        return None

    # 路由回應後再統一加上安全相關 HTTP Header。
    @app.after_request
    # 定義 _apply_security_headers 函式，將這段操作封裝起來供其他地方呼叫。
    def _apply_security_headers(response):
        # 從 HTTP 請求取得 path，供後續驗證或處理。
        path = request.path or ""
        # 敏感頁面避免被瀏覽器或代理快取。
        if any(path.startswith(p) for p in PRIVATE_PREFIXES):
            # 提供這一步所需的參數、值或運算式：response.headers["Cache-Control"] = "no-store"。
            response.headers["Cache-Control"] = "no-store"
            # 提供這一步所需的參數、值或運算式：response.headers["X-Frame-Options"] = "DENY"。
            response.headers["X-Frame-Options"] = "DENY"
        # 防止瀏覽器任意猜測內容類型，並控制來源資訊。
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        # 呼叫 response.headers.setdefault，執行這一步操作。
        response.headers.setdefault("Referrer-Policy", "same-origin")
        # 將結果回傳給呼叫端：HTTP 回應。
        return response

"""全域資安基底（Ticket-01）：Default-Deny CSRF、安全標頭、Per-IP 滑動視窗限流。"""
from collections import deque
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic, time

from flask import current_app, jsonify, request, session

PRIVATE_PREFIXES = (
    "/api/",
    "/booking",
    "/my-bookings",
    "/reviews",
    "/ai-booking",
    "/recommend",
    "/availability",
)
MUTATING_METHODS = ("POST", "PUT", "PATCH", "DELETE")
HOLD_MINUTES = 30


class SlidingWindowRateLimiter:
    """執行緒安全之滑動視窗限流器（符合 RateLimiterPort 介面，未來可插拔 Redis）。"""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            # 定期清理過期空桶，防止長時間運行記憶體洩漏
            if len(self._buckets) > 2048:
                stale = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


lookup_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=300)
llm_limiter = SlidingWindowRateLimiter(max_requests=25, window_seconds=60)


def client_ip() -> str:
    """讀取經 ProxyFix 正規化後之真實用戶端 IP。"""
    return (request.remote_addr or "unknown").strip()[:64]


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = token_urlsafe(32)
    return session["csrf"]


def grant_order_session(reservation_id: int) -> None:
    """僅於訂房成功後授權目前瀏覽器 Session 30 分鐘快速操作。"""
    now = int(time())
    grants = {k: exp for k, exp in session.get("orders", {}).items() if exp > now}
    grants[str(reservation_id)] = now + HOLD_MINUTES * 60
    session["orders"] = grants


def has_order_session(reservation_id: int) -> bool:
    return session.get("orders", {}).get(str(reservation_id), 0) > time()


def init_security(app) -> None:
    """註冊全域 Default-Deny CSRF 防護與私有頁面安全標頭。"""

    @app.before_request
    def _enforce_csrf_default_deny():
        if request.method not in MUTATING_METHODS:
            return None
        view = current_app.view_functions.get(request.endpoint or "")
        if view is not None and getattr(view, "_csrf_exempt", False):
            return None
        token = request.headers.get("X-CSRF-Token", "")
        expected = session.get("csrf", "")
        if not token or not expected or not token.isascii() or not compare_digest(token, expected):
            return jsonify(message="表單驗證失敗，請重新載入頁面。"), 403
        return None

    @app.after_request
    def _apply_security_headers(response):
        path = request.path or ""
        if any(path.startswith(p) for p in PRIVATE_PREFIXES):
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Frame-Options"] = "DENY"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

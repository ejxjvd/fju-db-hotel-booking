from contextlib import contextmanager
from settings import settings

import psycopg
from flask import current_app, has_app_context
from psycopg.rows import dict_row


class DatabaseNotConfigured(Exception):
    """本機或雲端環境設定尚未填妥。"""


@contextmanager
def _connection(*, writable):
    # 直接讀取專案設定，避免密碼中的 ${...} 被展開。
    config = settings()
    if not all(config.get(key) for key in (
        "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"
    )):
        raise DatabaseNotConfigured

    sslmode = (config.get("DB_SSLMODE") or "prefer").strip()

    # 每次請求使用獨立交易。離開區塊時自動結束交易並關閉連線。
    # 展示程序使用獨立資料庫，名稱只能由本機啟動工具設定。
    if has_app_context() and "DEMO_DATABASE" in current_app.config:
        config["DB_NAME"] = current_app.config["DEMO_DATABASE"]
        config["DB_HOST"] = "localhost"
        sslmode = "prefer"
    with psycopg.connect(
        host=config["DB_HOST"],
        port=config["DB_PORT"],
        dbname=config["DB_NAME"],
        user=config["DB_USER"],
        password=config["DB_PASSWORD"],
        sslmode=sslmode,
        connect_timeout=8,
        options="-c statement_timeout=5000 -c timezone=Asia/Taipei",
        row_factory=dict_row,
    ) as conn:
        # 明確使用讀取已提交，讓鎖定後的第二次查詢看見剛提交的訂房。
        conn.isolation_level = psycopg.IsolationLevel.READ_COMMITTED
        conn.read_only = not writable
        with conn.transaction():
            yield conn


def database():
    """查詢使用唯讀交易。"""
    return _connection(writable=False)


def write_database():
    """訂房與刪除專用交易，例外離開時自動回滾。"""
    return _connection(writable=True)

# 從 contextlib 匯入這裡要使用的功能：contextmanager。
from contextlib import contextmanager
# 從 settings 匯入這裡要使用的功能：settings。
from settings import settings

# 載入 psycopg 模組，供後面的程式使用。
import psycopg
# 從 flask 匯入這裡要使用的功能：current_app, has_app_context。
from flask import current_app, has_app_context
# 從 psycopg.rows 匯入這裡要使用的功能：dict_row。
from psycopg.rows import dict_row


# 統一資料庫未正確設定時的錯誤。
class DatabaseNotConfigured(Exception):
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """本機或雲端環境設定尚未填妥。"""


# 用 context manager 統一管理連線生命週期。
@contextmanager
# 定義 _connection 函式，將這段操作封裝起來供其他地方呼叫。
def _connection(*, writable):
    # 直接讀取專案設定，避免密碼中的 ${...} 被展開。
    # 讀取環境變數的資料庫連線設定。
    config = settings()
    # 檢查條件是否成立：not all(config.get(key) for key in (。
    if not all(config.get(key) for key in (
        # 提供這一步所需的參數、值或運算式："DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"。
        "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"
    )):
        # 拋出例外，中止目前流程：DatabaseNotConfigured。
        raise DatabaseNotConfigured

    # 正式部署可依設定啟用 SSL。
    sslmode = (config.get("DB_SSLMODE") or "prefer").strip()

    # 每次請求使用獨立交易。離開區塊時自動結束交易並關閉連線。
    # 展示程序使用獨立資料庫，名稱只能由本機啟動工具設定。
    # 有些部署環境需要限制資料庫設定，避免連錯。
    if has_app_context() and "DEMO_DATABASE" in current_app.config:
        # 設定 config["DB_NAME"]：current_app.config["DEMO_DATABASE"]。
        config["DB_NAME"] = current_app.config["DEMO_DATABASE"]
        # 設定 config["DB_HOST"]："localhost"。
        config["DB_HOST"] = "localhost"
        # 設定資料庫 SSL 的連線方式。
        sslmode = "prefer"
    # 建立 PostgreSQL 連線，查詢結果以欄位名稱取得，並設定逾時。
    with psycopg.connect(
        # 設定 host：config["DB_HOST"]。
        host=config["DB_HOST"],
        # 設定 port：config["DB_PORT"]。
        port=config["DB_PORT"],
        # 設定 dbname：config["DB_NAME"]。
        dbname=config["DB_NAME"],
        # 設定 user：config["DB_USER"]。
        user=config["DB_USER"],
        # 此區塊暫時不執行其他操作：word=config["DB_PASSWORD"]。
        password=config["DB_PASSWORD"],
        # 設定資料庫 SSL 的連線方式。
        sslmode=sslmode,
        # 限制建立資料庫連線的等待時間。
        connect_timeout=8,
        # 設定 options："-c statement_timeout=5000 -c timezone=Asia/Taipei"。
        options="-c statement_timeout=5000 -c timezone=Asia/Taipei",
        # 以欄位名稱取得 SQL 查詢結果。
        row_factory=dict_row,
    # 提供這一步所需的參數、值或運算式：) as conn:。
    ) as conn:
        # 明確使用讀取已提交，讓鎖定後的第二次查詢看見剛提交的訂房。
        # 使用 READ COMMITTED，讓後續 SQL 可以看到其他已提交的交易。
        conn.isolation_level = psycopg.IsolationLevel.READ_COMMITTED
        # 唯讀查詢不需要修改資料。
        conn.read_only = not writable
        # 交易區塊成功會提交，發生例外就回滾。
        with conn.transaction():
            # 將結果交給呼叫端，保留目前執行狀態：資料庫連線。
            yield conn


# 一般查詢使用唯讀連線。
def database():
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """查詢使用唯讀交易。"""
    # 將結果回傳給呼叫端：_connection(writable=False)。
    return _connection(writable=False)


# 新增、修改、刪除則透過寫入交易。
def write_database():
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """訂房與刪除專用交易，例外離開時自動回滾。"""
    # 將結果回傳給呼叫端：_connection(writable=True)。
    return _connection(writable=True)

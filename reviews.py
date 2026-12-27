# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""評價簽章金鑰工具（供 reviews 與舊版評價碼向後相容策略共用）。"""
# 載入 hashlib 模組，供後面的程式使用。
import hashlib
# 載入 hmac 模組，供後面的程式使用。
import hmac
# 從 pathlib 匯入這裡要使用的功能：Path。
from pathlib import Path
# 載入 secrets 模組，供後面的程式使用。
import secrets

# 從 flask 匯入這裡要使用的功能：current_app。
from flask import current_app


# 初始化評價簽章使用的金鑰。
def init_review_key(app, configured_key=None):
    # 檢查條件是否成立：configured_key is not None。
    if configured_key is not None:
        # 設定 app.config["REVIEW_KEY"]：configured_key。
        app.config["REVIEW_KEY"] = configured_key
        # 將結果回傳給呼叫端。
        return
    # 設定 path：Path(app.instance_path) / "review.key"。
    path = Path(app.instance_path) / "review.key"
    # 呼叫 path.parent.mkdir，執行這一步操作。
    path.parent.mkdir(exist_ok=True)
    # 嘗試執行這段可能發生錯誤的操作。
    try:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：path.open("xb") as stream。
        with path.open("xb") as stream:
            # 呼叫 stream.write，執行這一步操作。
            stream.write(secrets.token_bytes(32))
    # 遇到指定例外時執行錯誤處理：FileExistsError。
    except FileExistsError:
        # 此區塊暫時不執行其他操作。
        pass
    # 設定 識別鍵：path.read_bytes()。
    key = path.read_bytes()
    # 檢查條件是否成立：len(key) != 32。
    if len(key) != 32:
        # 拋出例外，中止目前流程：RuntimeError("評價金鑰格式不正確")。
        raise RuntimeError("評價金鑰格式不正確")
    # 設定 app.config["REVIEW_KEY"]：識別鍵。
    app.config["REVIEW_KEY"] = key


# 根據訂單資料產生舊版評價識別碼。
def review_code(reservation_id, created_at):
    payload = f"{reservation_id}:{created_at.timestamp():.6f}".encode()
    # 將結果回傳給呼叫端：hmac.new(current_app.config["REVIEW_KEY"], payload, hashlib.sha256).hexdigest()[:32]。
    return hmac.new(current_app.config["REVIEW_KEY"], payload, hashlib.sha256).hexdigest()[:32]

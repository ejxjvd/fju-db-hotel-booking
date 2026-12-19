"""評價簽章金鑰工具（供 reviews 與舊版評價碼向後相容策略共用）。"""
import hashlib
import hmac
from pathlib import Path
import secrets

from flask import current_app


def init_review_key(app, configured_key=None):
    if configured_key is not None:
        app.config["REVIEW_KEY"] = configured_key
        return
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
    payload = f"{reservation_id}:{created_at.timestamp():.6f}".encode()
    return hmac.new(current_app.config["REVIEW_KEY"], payload, hashlib.sha256).hexdigest()[:32]

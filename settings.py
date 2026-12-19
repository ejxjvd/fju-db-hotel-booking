"""專案設定以程序環境變數優先，未設定時才讀取專案根目錄的 .env。"""
import os
from pathlib import Path

from dotenv import dotenv_values


def settings():
    return {**dotenv_values(Path(__file__).with_name(".env"), interpolate=False), **os.environ}


def secret(config, name):
    """可選用 32 位元組十六進位金鑰，拒絕無效格式且不回傳原始設定值。"""
    value = config.get(name)
    if not value:
        return None
    try:
        key = bytes.fromhex(value)
        if len(key) == 32:
            return key
    except ValueError:
        pass
    raise RuntimeError(f"{name} 需為 64 個十六進位字元。")

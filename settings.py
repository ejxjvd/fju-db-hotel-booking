# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""專案設定以程序環境變數優先，未設定時才讀取專案根目錄的 .env。"""
# 載入 os 模組，供後面的程式使用。
import os
# 從 pathlib 匯入這裡要使用的功能：Path。
from pathlib import Path

# 從 dotenv 匯入這裡要使用的功能：dotenv_values。
from dotenv import dotenv_values


# 合併環境變數與 .env 的設定，讓部署和本機可以使用不同連線。
def settings():
    # 將結果回傳給呼叫端：{**dotenv_values(Path(__file__).with_name(".env"), interpolate=False), **os.environ}。
    return {**dotenv_values(Path(__file__).with_name(".env"), interpolate=False), **os.environ}


# 讀取指定的秘密設定，不將金鑰寫死在程式碼中。
def secret(config, name):
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """可選用 32 位元組十六進位金鑰，拒絕無效格式且不回傳原始設定值。"""
    # 設定 數值：config.get(name)。
    value = config.get(name)
    # 檢查條件是否成立：not value。
    if not value:
        # 將結果回傳給呼叫端：None。
        return None
    # 嘗試執行這段可能發生錯誤的操作。
    try:
        # 設定 識別鍵：bytes.fromhex(value)。
        key = bytes.fromhex(value)
        # 檢查條件是否成立：len(key) == 32。
        if len(key) == 32:
            # 將結果回傳給呼叫端：識別鍵。
            return key
    # 遇到指定例外時執行錯誤處理：ValueError。
    except ValueError:
        # 此區塊暫時不執行其他操作。
        pass
    raise RuntimeError(f"{name} 需為 64 個十六進位字元。")

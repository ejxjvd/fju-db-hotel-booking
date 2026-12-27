# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""本機管理指令（V3.0 現場付款預約制，零 payments 依賴）。
預設唯讀預覽逾時之 Pending 訂房；僅 --apply 會轉為 Cancelled。
"""
# 載入 argparse 模組，供後面的程式使用。
import argparse

# 載入 psycopg 模組，供後面的程式使用。
import psycopg

# 從 db 匯入這裡要使用的功能：DatabaseNotConfigured, database, write_database。
from db import DatabaseNotConfigured, database, write_database

# 設定 Pending 訂單最多保留幾分鐘。
HOLD_MINUTES = 30
# 定義待處理且超過期限的訂單查詢。
# 下方 SQL 的各個條件說明（保留原查詢字串）：
# SQL：選出查詢需要的欄位或運算結果：SELECT b.reservation_id。
# SQL：指定資料來源：FROM public.reservations b。
# SQL：篩選符合條件的資料列：WHERE b.status = 'Pending'。
# SQL：再加一個必須同時成立的篩選條件：AND b.created_at < statement_timestamp() - make_interval(mins => %s)。
# SQL：指定結果的排序方式：ORDER BY b.reservation_id。
CANDIDATES = """
    SELECT b.reservation_id
    FROM public.reservations b
    WHERE b.status = 'Pending'
      AND b.created_at < statement_timestamp() - make_interval(mins => %s)
    ORDER BY b.reservation_id
"""


# 依 apply 參數決定只預覽或真的更新過期訂單。
def expire(conn, apply=False):
    # 設定 query：CANDIDATES + (" FOR UPDATE OF b" if apply else "")。
    query = CANDIDATES + (" FOR UPDATE OF b" if apply else "")
    # 依參數執行 SQL，取得 查詢資料列；SQL 的資料值由參數傳入。
    rows = conn.execute(query, (HOLD_MINUTES,)).fetchall()
    # 設定 affected：[]。
    affected = []
    # 逐一處理迴圈中的項目：row in rows。
    for row in rows:
        # 設定 訂單 ID：row["reservation_id"]。
        rid = row["reservation_id"]
        # 檢查條件是否成立：apply。
        if apply:
            # 依參數執行 SQL，取得 changed；SQL 的資料值由參數傳入。
            # 下方 SQL 的各個條件說明（保留原查詢字串）：
            # SQL：更新符合條件的既有資料：UPDATE public.reservations。
            # SQL：設定欄位或目前連線的執行環境：SET status = 'Cancelled', cancelled_at = statement_timestamp()。
            # SQL：篩選符合條件的資料列：WHERE reservation_id = %s AND status = 'Pending'。
            # SQL：再加一個必須同時成立的篩選條件：AND created_at < statement_timestamp() - make_interval(mins => %s)。
            # SQL：異動完成時直接回傳指定欄位：RETURNING reservation_id。
            changed = conn.execute("""
                UPDATE public.reservations
                SET status = 'Cancelled', cancelled_at = statement_timestamp()
                WHERE reservation_id = %s AND status = 'Pending'
                  AND created_at < statement_timestamp() - make_interval(mins => %s)
                RETURNING reservation_id
            """, (rid, HOLD_MINUTES)).fetchone()
            # 檢查條件是否成立：not changed。
            if not changed:
                # 跳過目前這次迴圈。
                continue
        # 將這筆資料加入清單：affected.append(rid)。
        affected.append(rid)
    # 將結果回傳給呼叫端：affected。
    return affected


# 從命令列讀取參數並建立資料庫連線。
def main():
    # 設定 parser：argparse.ArgumentParser(description="檢查超過 30 分鐘的 Pending 暫留訂房")。
    parser = argparse.ArgumentParser(description="檢查超過 30 分鐘的 Pending 暫留訂房")
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("--apply", action="store_true", help="實際取消，未指定時只預覽")
    # 設定 傳入參數：parser.parse_args()。
    args = parser.parse_args()
    # 嘗試執行這段可能發生錯誤的操作。
    try:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：(write_database() if args.apply else database()) as conn。
        with (write_database() if args.apply else database()) as conn:
            # 設定 target：conn.info.dbname。
            target = conn.info.dbname
            # 設定 ids：expire(conn, args.apply)。
            ids = expire(conn, args.apply)
    # 遇到指定例外時執行錯誤處理：(DatabaseNotConfigured, psycopg.Error)。
    except (DatabaseNotConfigured, psycopg.Error):
        # 拋出例外，中止目前流程：SystemExit("操作未完成，請檢查資料庫設定與權限。")。
        raise SystemExit("操作未完成，請檢查資料庫設定與權限。")
    # 呼叫 print，執行這一步操作。
    print("資料庫", target, "已取消" if args.apply else "唯讀預覽", len(ids), "筆")
    # 檢查條件是否成立：ids。
    if ids:
        # 呼叫 print，執行這一步操作。
        print("訂房編號", ", ".join(map(str, ids)))


# 只有直接執行檔案才啟動命令列工具。
if __name__ == "__main__":
    # 呼叫 main，執行這一步操作。
    main()

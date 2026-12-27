# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""僅從本機終端執行的退房管理工具（V3.0 現場付款預約制，零 payments 依賴）。"""
# 載入 argparse 模組，供後面的程式使用。
import argparse
# 從 getpass 匯入這裡要使用的功能：getpass。
from getpass import getpass

# 載入 psycopg 模組，供後面的程式使用。
import psycopg

# 從 settings 匯入這裡要使用的功能：settings as load_settings。
from settings import settings as load_settings


# 以指定訂單 ID 完成符合條件的住宿。
def complete(conn, rid):
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """僅允許將已到退房日（Asia/Taipei）之 Confirmed 訂單轉為 Completed。"""
    # 將結果回傳給呼叫端：conn.execute("""。
    # 下方 SQL 的各個條件說明（保留原查詢字串）：
    # SQL：更新符合條件的既有資料：UPDATE public.reservations AS b。
    # SQL：設定欄位或目前連線的執行環境：SET status = 'Completed'。
    # SQL：篩選符合條件的資料列：WHERE b.reservation_id = %s。
    # SQL：再加一個必須同時成立的篩選條件：AND b.status = 'Confirmed'。
    # SQL：再加一個必須同時成立的篩選條件：AND b.check_out_date <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::dat…。
    # SQL：異動完成時直接回傳指定欄位：RETURNING reservation_id, created_at。
    return conn.execute("""
        UPDATE public.reservations AS b
        SET status = 'Completed'
        WHERE b.reservation_id = %s
          AND b.status = 'Confirmed'
          AND b.check_out_date <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date
        RETURNING reservation_id, created_at
    """, (rid,)).fetchone()


# 批次將符合完成條件的訂單更新為完成狀態。
def complete_all_due(conn):
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """批次呼叫 sp_complete_past_reservations() 完成已到期住宿。"""
    # 透過資料庫連線執行 SQL 指令。
    conn.execute("CALL public.sp_complete_past_reservations()")


# 命令列管理入口，執行指定的管理操作。
def main():
    # 設定 parser：argparse.ArgumentParser(description="本機退房管理（V3.0）")。
    parser = argparse.ArgumentParser(description="本機退房管理（V3.0）")
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("reservation_id", type=int, help="要標記為 Completed 之訂房編號")
    # 設定 傳入參數：parser.parse_args()。
    args = parser.parse_args()
    # 設定 cfg：load_settings()。
    cfg = load_settings()
    # 設定 pwd：getpass("PostgreSQL 管理員密碼（輸入不會顯示）：")。
    pwd = getpass("PostgreSQL 管理員密碼（輸入不會顯示）：")
    # 檢查條件是否成立：not pwd。
    if not pwd:
        # 拋出例外，中止目前流程：SystemExit("未提供認證。")。
        raise SystemExit("未提供認證。")
    # 進入受管理的資源／交易區塊，離開時由它處理清理：psycopg.connect(。
    with psycopg.connect(
        # 設定 host：cfg["DB_HOST"]。
        host=cfg["DB_HOST"],
        # 設定 port：cfg["DB_PORT"]。
        port=cfg["DB_PORT"],
        # 設定 dbname：cfg["DB_NAME"]。
        dbname=cfg["DB_NAME"],
        # 設定 user：cfg["DB_USER"]。
        user=cfg["DB_USER"],
        # 此區塊暫時不執行其他操作：word=pwd。
        password=pwd,
        # 設定 options："-c timezone=Asia/Taipei"。
        options="-c timezone=Asia/Taipei",
    # 提供這一步所需的參數、值或運算式：) as conn:。
    ) as conn:
        # 設定 處理結果：complete(conn, args.reservation_id)。
        result = complete(conn, args.reservation_id)
    # 呼叫 print，執行這一步操作。
    print("已完成退房。" if result else "未更新，請確認訂單狀態為 Confirmed 且已達退房日。")


# 檢查條件是否成立：__name__ == "__main__"。
if __name__ == "__main__":
    # 呼叫 main，執行這一步操作。
    main()

"""僅從本機終端執行的退房管理工具（V3.0 現場付款預約制，零 payments 依賴）。"""
import argparse
from getpass import getpass

import psycopg

from settings import settings as load_settings


def complete(conn, rid):
    """僅允許將已到退房日（Asia/Taipei）之 Confirmed 訂單轉為 Completed。"""
    return conn.execute("""
        UPDATE public.reservations AS b
        SET status = 'Completed'
        WHERE b.reservation_id = %s
          AND b.status = 'Confirmed'
          AND b.check_out_date <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date
        RETURNING reservation_id, created_at
    """, (rid,)).fetchone()


def complete_all_due(conn):
    """批次呼叫 sp_complete_past_reservations() 完成已到期住宿。"""
    conn.execute("CALL public.sp_complete_past_reservations()")


def main():
    parser = argparse.ArgumentParser(description="本機退房管理（V3.0）")
    parser.add_argument("reservation_id", type=int, help="要標記為 Completed 之訂房編號")
    args = parser.parse_args()
    cfg = load_settings()
    pwd = getpass("PostgreSQL 管理員密碼（輸入不會顯示）：")
    if not pwd:
        raise SystemExit("未提供認證。")
    with psycopg.connect(
        host=cfg["DB_HOST"],
        port=cfg["DB_PORT"],
        dbname=cfg["DB_NAME"],
        user=cfg["DB_USER"],
        password=pwd,
        options="-c timezone=Asia/Taipei",
    ) as conn:
        result = complete(conn, args.reservation_id)
    print("已完成退房。" if result else "未更新，請確認訂單狀態為 Confirmed 且已達退房日。")


if __name__ == "__main__":
    main()

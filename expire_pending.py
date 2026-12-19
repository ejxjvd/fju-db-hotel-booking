"""本機管理指令（V3.0 現場付款預約制，零 payments 依賴）。
預設唯讀預覽逾時之 Pending 訂房；僅 --apply 會轉為 Cancelled。
"""
import argparse

import psycopg

from db import DatabaseNotConfigured, database, write_database

HOLD_MINUTES = 30
CANDIDATES = """
    SELECT b.reservation_id
    FROM public.reservations b
    WHERE b.status = 'Pending'
      AND b.created_at < statement_timestamp() - make_interval(mins => %s)
    ORDER BY b.reservation_id
"""


def expire(conn, apply=False):
    query = CANDIDATES + (" FOR UPDATE OF b" if apply else "")
    rows = conn.execute(query, (HOLD_MINUTES,)).fetchall()
    affected = []
    for row in rows:
        rid = row["reservation_id"]
        if apply:
            changed = conn.execute("""
                UPDATE public.reservations
                SET status = 'Cancelled', cancelled_at = statement_timestamp()
                WHERE reservation_id = %s AND status = 'Pending'
                  AND created_at < statement_timestamp() - make_interval(mins => %s)
                RETURNING reservation_id
            """, (rid, HOLD_MINUTES)).fetchone()
            if not changed:
                continue
        affected.append(rid)
    return affected


def main():
    parser = argparse.ArgumentParser(description="檢查超過 30 分鐘的 Pending 暫留訂房")
    parser.add_argument("--apply", action="store_true", help="實際取消，未指定時只預覽")
    args = parser.parse_args()
    try:
        with (write_database() if args.apply else database()) as conn:
            target = conn.info.dbname
            ids = expire(conn, args.apply)
    except (DatabaseNotConfigured, psycopg.Error):
        raise SystemExit("操作未完成，請檢查資料庫設定與權限。")
    print("資料庫", target, "已取消" if args.apply else "唯讀預覽", len(ids), "筆")
    if ids:
        print("訂房編號", ", ".join(map(str, ids)))


if __name__ == "__main__":
    main()

"""本機管理指令。預設唯讀預覽，只有 --apply 會執行取消。"""
import argparse

import psycopg

from db import DatabaseNotConfigured, database, write_database

HOLD_MINUTES = 30
CANDIDATES = """
    SELECT b.reservation_id
    FROM public.reservations b
    WHERE b.status = 'Pending'
      AND b.created_at < statement_timestamp() - make_interval(mins => %s)
      AND NOT EXISTS (
          SELECT 1 FROM public.payments p
          WHERE p.reservation_id = b.reservation_id AND p.payment_status = 'Paid'
      )
    ORDER BY b.reservation_id
"""


def expire(conn, apply=False):
    """呼叫端管理交易。依訂房、付款順序取鎖，與付款處理一致。"""
    query = CANDIDATES + (" FOR UPDATE OF b" if apply else "")
    rows = conn.execute(query, (HOLD_MINUTES,)).fetchall()
    affected = []
    payments = 0
    for row in rows:
        rid = row["reservation_id"]
        if apply:
            # 取得訂房鎖後重讀付款，不能只依賴等待鎖之前的查詢結果。
            records = conn.execute("""
                SELECT payment_status FROM public.payments
                WHERE reservation_id = %s FOR UPDATE
            """, (rid,)).fetchall()
            if any(p["payment_status"] == "Paid" for p in records):
                continue
            changed = conn.execute("""
                UPDATE public.reservations SET status = 'Cancelled'
                WHERE reservation_id = %s AND status = 'Pending'
                  AND created_at < statement_timestamp() - make_interval(mins => %s)
                RETURNING reservation_id
            """, (rid, HOLD_MINUTES)).fetchone()
            if not changed:
                continue
            payments += conn.execute("""
                UPDATE public.payments SET payment_status = 'Cancelled'
                WHERE reservation_id = %s AND payment_status = 'Pending'
            """, (rid,)).rowcount
        affected.append(rid)
    return affected, payments


def main():
    parser = argparse.ArgumentParser(description="檢查超過 30 分鐘的未付款訂房")
    parser.add_argument("--apply", action="store_true", help="實際取消，未指定時只預覽")
    args = parser.parse_args()
    try:
        with (write_database() if args.apply else database()) as conn:
            target = conn.info.dbname
            ids, count = expire(conn, args.apply)
    except (DatabaseNotConfigured, psycopg.Error):
        raise SystemExit("操作未完成，請檢查資料庫設定、權限及鎖定情形，再重新預覽。")
    print("資料庫", target, "已取消" if args.apply else "唯讀預覽", len(ids), "筆")
    if ids:
        print("訂房編號", ", ".join(map(str, ids)))
    if args.apply:
        print("同步取消待付款紀錄", count, "筆")


if __name__ == "__main__":
    main()

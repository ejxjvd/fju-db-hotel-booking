"""互動式初始化／重建 Azure Database for PostgreSQL 17（hotel_booking · V3.0 7 實體 8 表）。

使用方式：
    .\\.venv\\Scripts\\python.exe scripts\\init_azure_db.py
    .\\.venv\\Scripts\\python.exe scripts\\init_azure_db.py --rebuild-schema   # V2 -> V3 完整重建
    .\\.venv\\Scripts\\python.exe scripts\\init_azure_db.py --reseed           # 清空資料並重匯 seed
"""
import argparse
import getpass
import os
from pathlib import Path
import sys

import psycopg

ROOT = Path(__file__).resolve().parent.parent
DB_DIR = ROOT / "database"


def connect(host: str, port: int, dbname: str, user: str, password: str, autocommit: bool = False):
    return psycopg.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        sslmode="require",
        connect_timeout=15,
        options="-c timezone=Asia/Taipei",
        autocommit=autocommit,
    )


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)


def run_verify(conn: psycopg.Connection) -> None:
    sql = (DB_DIR / "verify.sql").read_text(encoding="utf-8")
    titles = [
        "① 資料表與自動主鍵（預期 8 張表）",
        "② 約束總覽（PK / FK / UQ / CK）",
        "③ 種子資料筆數核對（合計預期 146 筆）",
        "④ 雙表重疊檢查（訂單×訂單、訂單×房務排程，預期 0 列）",
        "⑤ 進階資料庫物件（索引 / View / 函式 / 程序 / Trigger）",
        "⑥ 殘留舊版 V2 物件檢查（預期 0 列）",
    ]
    with conn.cursor() as cur:
        cur.execute(sql)
        idx = 0
        while True:
            title = titles[idx] if idx < len(titles) else f"查詢 #{idx + 1}"
            print(f"\n--- {title} ---")
            if cur.description:
                cols = [d.name for d in cur.description]
                rows = cur.fetchall()
                print(f"筆數：{len(rows)} | 欄位：{', '.join(cols)}")
                for row in rows[:20]:
                    print("  ", row)
                if idx == 2:
                    for row in rows:
                        if row[-1] is not True:
                            raise RuntimeError(f"種子筆數不符預期：{row}")
                if idx in (3, 5) and len(rows) != 0:
                    raise RuntimeError(f"檢查失敗（應為 0 列）：{rows}")
            if not cur.nextset():
                break
            idx += 1


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化 Azure PostgreSQL 17 資料庫（V3.0）")
    parser.add_argument("--host", default="fju-hotelrv.postgres.database.azure.com")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--user", default="hotelrv")
    parser.add_argument("--dbname", default="hotel_booking")
    parser.add_argument("--rebuild-schema", action="store_true", help="執行 migrate_v2_to_v3.sql 並重建全部 V3 物件")
    parser.add_argument("--reseed", action="store_true", help="清空 8 張 V3 資料表並重匯最新 seed.sql")
    args = parser.parse_args()

    password = os.environ.get("PGPASSWORD") or getpass.getpass(
        f"請輸入 PostgreSQL 密碼（{args.user}@{args.host}，輸入不會顯示）："
    )
    if not password:
        print("未輸入密碼，已中止。")
        return 1

    try:
        print(f"[1/4] 以 SSL require 連線至 {args.host}:{args.port}/postgres ...")
        with connect(args.host, args.port, "postgres", args.user, password, autocommit=True) as conn:
            exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (args.dbname,)).fetchone()
            if not exists:
                if not args.dbname.isidentifier():
                    raise ValueError(f"不合法的資料庫名稱：{args.dbname}")
                conn.execute(f'CREATE DATABASE "{args.dbname}" WITH ENCODING \'UTF8\' TEMPLATE template0')
                print(f"      已建立資料庫 {args.dbname}（UTF8）。")
            else:
                print(f"      資料庫 {args.dbname} 已存在。")

        print(f"[2/4] 切換至 {args.dbname} 套用 V3.0 結構與種子資料 ...")
        with connect(args.host, args.port, args.dbname, args.user, password, autocommit=True) as conn:
            has_v3 = conn.execute("SELECT to_regclass('public.room_schedules') IS NOT NULL").fetchone()[0]
            if args.rebuild_schema or not has_v3:
                print("      執行 database/migrate_v2_to_v3.sql（清除舊 V2 結構）...")
                run_sql_file(conn, DB_DIR / "migrate_v2_to_v3.sql")
                print("      執行 database/schema.sql（建立 7 實體 8 表）...")
                run_sql_file(conn, DB_DIR / "schema.sql")
                print("      執行 database/seed.sql（匯入 146 筆種子資料）...")
                run_sql_file(conn, DB_DIR / "seed.sql")
            elif args.reseed:
                print("      --reseed：清空 8 張 V3 資料表並重置編號 ...")
                conn.execute(
                    "TRUNCATE TABLE public.reviews, public.reservations, public.room_schedules, "
                    "public.room_type_amenities, public.amenities, public.rooms, public.room_types, "
                    "public.guests RESTART IDENTITY CASCADE"
                )
                run_sql_file(conn, DB_DIR / "seed.sql")
            else:
                rt_count = conn.execute("SELECT count(*) FROM public.room_types").fetchone()[0]
                if rt_count == 0:
                    run_sql_file(conn, DB_DIR / "seed.sql")
                else:
                    print(f"      偵測到已有 V3 結構與 {rt_count} 種房型，保留既有資料。")

            print("[3/4] 執行冪等進階物件 database/advanced.sql ...")
            run_sql_file(conn, DB_DIR / "advanced.sql")

            print("[4/4] 執行全套驗證 database/verify.sql ...")
            run_verify(conn)

        print("\n✅ AZURE POSTGRESQL 17（V3.0 7 實體 8 表）初始化與驗證全部通過！")
        return 0
    except Exception as exc:
        print(f"\n❌ 執行失敗：{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

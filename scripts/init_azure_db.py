"""互動式初始化 Azure Database for PostgreSQL 17（hotel_booking）。

使用方式（請在自己的 PowerShell 執行，密碼不會寫入硬碟或紀錄）：
    .\\.venv\\Scripts\\python.exe scripts\\init_azure_db.py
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
        autocommit=autocommit,
    )


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    # SQL 檔本身自帶 BEGIN; ... COMMIT;，在 autocommit=True 連線上直接執行避免 savepoint 衝突。
    with conn.cursor() as cur:
        cur.execute(sql)


def run_verify(conn: psycopg.Connection) -> None:
    sql = (DB_DIR / "verify.sql").read_text(encoding="utf-8")
    titles = [
        "① 資料表與自動主鍵（預期 6 張表）",
        "② 約束定義與驗證狀態",
        "③ 種子資料筆數核對（合計預期 121 筆）",
        "④ 房型與房況統計（合計預期 14 間）",
        "⑤ 有效訂單重疊檢查（預期 0 列）",
        "⑥ 六表聯查核對（預期 28 列）",
        "⑦ 進階資料庫物件（索引 / View / 函式 / 程序 / Trigger）",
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
                for row in rows[:15]:
                    print("  ", row)
                if len(rows) > 15:
                    print(f"  ...（其餘 {len(rows) - 15} 列省略）")
                if idx == 4 and len(rows) != 0:
                    raise RuntimeError(f"重疊訂單檢查失敗：發現 {len(rows)} 筆重疊！")
                if idx == 2:
                    for row in rows:
                        if row[-1] is not True:
                            raise RuntimeError(f"種子筆數不符預期：{row}")
            if not cur.nextset():
                break
            idx += 1


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化 Azure PostgreSQL 17 資料庫")
    parser.add_argument("--host", default="fju-hotelrv.postgres.database.azure.com")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--user", default="hotelrv")
    parser.add_argument("--dbname", default="hotel_booking")
    parser.add_argument("--reseed", action="store_true", help="清空既有資料表並重新匯入最新 seed.sql（保留 schema）")
    args = parser.parse_args()

    password = os.environ.get("PGPASSWORD") or getpass.getpass(f"請輸入 PostgreSQL 密碼（{args.user}@{args.host}，輸入不會顯示）：")
    if not password:
        print("未輸入密碼，已中止。")
        return 1

    try:
        print(f"[1/4] 以 SSL require 連線至 {args.host}:{args.port}/postgres ...")
        with connect(args.host, args.port, "postgres", args.user, password, autocommit=True) as conn:
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (args.dbname,)
            ).fetchone()
            if exists:
                print(f"      資料庫 {args.dbname} 已存在，跳過建立。")
            else:
                if not args.dbname.isidentifier():
                    raise ValueError(f"不合法的資料庫名稱：{args.dbname}")
                conn.execute(
                    f'CREATE DATABASE "{args.dbname}" WITH ENCODING \'UTF8\' TEMPLATE template0'
                )
                print(f"      已建立資料庫 {args.dbname}（UTF8）。")

        print(f"[2/4] 切換至 {args.dbname} 檢查既有資料表與種子 ...")
        with connect(args.host, args.port, args.dbname, args.user, password, autocommit=True) as conn:
            has_room_types = conn.execute(
                "SELECT to_regclass('public.room_types') IS NOT NULL"
            ).fetchone()[0]
            if has_room_types:
                print("      偵測到 public.room_types 已存在，跳過 schema.sql。")
            else:
                print("      執行 database/schema.sql ...")
                run_sql_file(conn, DB_DIR / "schema.sql")
                print("      schema.sql 執行完成。")

            if args.reseed:
                print("      --reseed 已啟用：清空六張資料表並重置自動編號 ...")
                conn.execute(
                    "TRUNCATE TABLE public.reviews, public.payments, public.reservations, "
                    "public.guests, public.rooms, public.room_types RESTART IDENTITY CASCADE"
                )
                print("      重新匯入最新 database/seed.sql ...")
                run_sql_file(conn, DB_DIR / "seed.sql")
                print("      seed.sql 執行完成。")
            else:
                rt_count = conn.execute("SELECT count(*) FROM public.room_types").fetchone()[0]
                if rt_count == 0:
                    print("      偵測到尚無種子資料，執行 database/seed.sql ...")
                    run_sql_file(conn, DB_DIR / "seed.sql")
                    print("      seed.sql 執行完成。")
                else:
                    print(f"      偵測到已有 {rt_count} 筆房型資料，跳過 seed.sql（避免重複匯入）。")

            print("[3/4] 執行冪等進階物件 database/advanced.sql ...")
            run_sql_file(conn, DB_DIR / "advanced.sql")
            print("      advanced.sql 執行完成。")

            print("[4/4] 執行全套驗證 database/verify.sql ...")
            run_verify(conn)

        print("\n✅ AZURE POSTGRESQL 17 初始化與驗證全部通過！")
        return 0
    except psycopg.OperationalError as exc:
        print(f"\n❌ 資料庫連線失敗：{exc}")
        print("提示：")
        print("  1. 請確認 Azure Portal → fju-hotelrv（PostgreSQL）→「網路」已勾選允許 Azure 服務，且已「新增目前的用戶端 IP 位址」並按儲存。")
        print("  2. 請確認密碼與帳號（預設 hotelrv）是否正確。")
        return 1
    except Exception as exc:
        print(f"\n❌ 執行失敗：{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

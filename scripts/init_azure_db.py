# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""互動式初始化／重建 Azure Database for PostgreSQL 17（hotel_booking · V3.0 7 實體 8 表）。

使用方式：
    .\\.venv\\Scripts\\python.exe scripts\\init_azure_db.py
    .\\.venv\\Scripts\\python.exe scripts\\init_azure_db.py --rebuild-schema   # V2 -> V3 完整重建
    .\\.venv\\Scripts\\python.exe scripts\\init_azure_db.py --reseed           # 清空資料並重匯 seed
"""
# 載入 argparse 模組，供後面的程式使用。
import argparse
# 載入 getpass 模組，供後面的程式使用。
import getpass
# 載入 os 模組，供後面的程式使用。
import os
# 從 pathlib 匯入這裡要使用的功能：Path。
from pathlib import Path
# 載入 sys 模組，供後面的程式使用。
import sys

# 載入 psycopg 模組，供後面的程式使用。
import psycopg

# 找到專案根目錄，不必依賴使用者執行指令時所在的目錄。
ROOT = Path(__file__).resolve().parent.parent
# SQL 腳本集中放在 database 目錄。
DB_DIR = ROOT / "database"


# 建立 Azure PostgreSQL 的連線。
def connect(host: str, port: int, dbname: str, user: str, password: str, autocommit: bool = False):
    # 將結果回傳給呼叫端：psycopg.connect(。
    return psycopg.connect(
        # 設定 host：host。
        host=host,
        # 設定 port：port。
        port=port,
        # 設定 dbname：dbname。
        dbname=dbname,
        # 設定 user：user。
        user=user,
        # 此區塊暫時不執行其他操作：word=password。
        password=password,
        # 設定資料庫 SSL 的連線方式。
        sslmode="require",
        # 限制建立資料庫連線的等待時間。
        connect_timeout=15,
        # 設定 options："-c timezone=Asia/Taipei"。
        options="-c timezone=Asia/Taipei",
        # 設定 autocommit：autocommit。
        autocommit=autocommit,
    )


# 讀取指定 SQL 檔案並交給資料庫執行。
def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    # 設定 SQL 查詢：path.read_text(encoding="utf-8")。
    sql = path.read_text(encoding="utf-8")
    # 進入受管理的資源／交易區塊，離開時由它處理清理：conn.cursor() as cur。
    with conn.cursor() as cur:
        # 呼叫 cur.execute，執行這一步操作。
        cur.execute(sql)


# 初始化後執行驗證 SQL，確認資料和限制符合預期。
def run_verify(conn: psycopg.Connection) -> None:
    # 設定 SQL 查詢：(DB_DIR / "verify.sql").read_text(encoding="utf-8")。
    sql = (DB_DIR / "verify.sql").read_text(encoding="utf-8")
    # 設定 titles：[。
    titles = [
        # 提供這一步所需的參數、值或運算式："① 資料表與自動主鍵（預期 8 張表）",。
        "① 資料表與自動主鍵（預期 8 張表）",
        # 提供這一步所需的參數、值或運算式："② 約束總覽（PK / FK / UQ / CK）",。
        "② 約束總覽（PK / FK / UQ / CK）",
        # 提供這一步所需的參數、值或運算式："③ 種子資料筆數核對（合計預期 146 筆）",。
        "③ 種子資料筆數核對（合計預期 146 筆）",
        # 提供這一步所需的參數、值或運算式："④ 雙表重疊檢查（訂單×訂單、訂單×房務排程，預期 0 列）",。
        "④ 雙表重疊檢查（訂單×訂單、訂單×房務排程，預期 0 列）",
        # 提供這一步所需的參數、值或運算式："⑤ 進階資料庫物件（索引 / View / 函式 / 程序 / Trigger）",。
        "⑤ 進階資料庫物件（索引 / View / 函式 / 程序 / Trigger）",
        # 提供這一步所需的參數、值或運算式："⑥ 殘留舊版 V2 物件檢查（預期 0 列）",。
        "⑥ 殘留舊版 V2 物件檢查（預期 0 列）",
    ]
    # 進入受管理的資源／交易區塊，離開時由它處理清理：conn.cursor() as cur。
    with conn.cursor() as cur:
        # 呼叫 cur.execute，執行這一步操作。
        cur.execute(sql)
        # 設定 idx：0。
        idx = 0
        # 條件成立時重複執行：True。
        while True:
            title = titles[idx] if idx < len(titles) else f"查詢 #{idx + 1}"
            print(f"\n--- {title} ---")
            # 檢查條件是否成立：cur.description。
            if cur.description:
                # 設定 cols：[d.name for d in cur.description]。
                cols = [d.name for d in cur.description]
                # 查詢並取回所有符合條件的 查詢資料列 資料。
                rows = cur.fetchall()
                print(f"筆數：{len(rows)} | 欄位：{', '.join(cols)}")
                # 逐一處理迴圈中的項目：row in rows[:20]。
                for row in rows[:20]:
                    # 呼叫 print，執行這一步操作。
                    print("  ", row)
                # 檢查條件是否成立：idx == 2。
                if idx == 2:
                    # 逐一處理迴圈中的項目：row in rows。
                    for row in rows:
                        # 檢查條件是否成立：row[-1] is not True。
                        if row[-1] is not True:
                            raise RuntimeError(f"種子筆數不符預期：{row}")
                # 檢查條件是否成立：idx in (3, 5) and len(rows) != 0。
                if idx in (3, 5) and len(rows) != 0:
                    raise RuntimeError(f"檢查失敗（應為 0 列）：{rows}")
            # 檢查條件是否成立：not cur.nextset()。
            if not cur.nextset():
                # 結束這個迴圈。
                break
            # 更新 idx 的累計值或組合值：1。
            idx += 1


# 命令列入口：解析資料庫設定、執行初始化及驗證。
def main() -> int:
    # 設定 parser：argparse.ArgumentParser(description="初始化 Azure PostgreSQL 17 資料庫（V3.0）")。
    parser = argparse.ArgumentParser(description="初始化 Azure PostgreSQL 17 資料庫（V3.0）")
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("--host", default="fju-hotelrv.postgres.database.azure.com")
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("--port", type=int, default=5432)
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("--user", default="hotelrv")
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("--dbname", default="hotel_booking")
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("--rebuild-schema", action="store_true", help="執行 migrate_v2_to_v3.sql 並重建全部 V3 物件")
    # 呼叫 parser.add_argument，執行這一步操作。
    parser.add_argument("--reseed", action="store_true", help="清空 8 張 V3 資料表並重匯最新 seed.sql")
    # 設定 傳入參數：parser.parse_args()。
    args = parser.parse_args()

    # 此區塊暫時不執行其他操作：word = os.environ.get("PGPASSWORD") or getpass.getpass(。
    password = os.environ.get("PGPASSWORD") or getpass.getpass(
        f"請輸入 PostgreSQL 密碼（{args.user}@{args.host}，輸入不會顯示）："
    )
    # 檢查條件是否成立：not password。
    if not password:
        # 呼叫 print，執行這一步操作。
        print("未輸入密碼，已中止。")
        # 將結果回傳給呼叫端：1。
        return 1

    # 嘗試執行這段可能發生錯誤的操作。
    try:
        print(f"[1/4] 以 SSL require 連線至 {args.host}:{args.port}/postgres ...")
        # 進入受管理的資源／交易區塊，離開時由它處理清理：connect(args.host, args.port, "postgres", args.user, password, autocommit=True) as co…。
        with connect(args.host, args.port, "postgres", args.user, password, autocommit=True) as conn:
            # 依參數執行 SQL，取得 exists；SQL 的資料值由參數傳入。
            exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (args.dbname,)).fetchone()
            # 檢查條件是否成立：not exists。
            if not exists:
                # 檢查條件是否成立：not args.dbname.isidentifier()。
                if not args.dbname.isidentifier():
                    raise ValueError(f"不合法的資料庫名稱：{args.dbname}")
                conn.execute(f'CREATE DATABASE "{args.dbname}" WITH ENCODING \'UTF8\' TEMPLATE template0')
                print(f"      已建立資料庫 {args.dbname}（UTF8）。")
            # 前面條件不成立時，執行這個分支。
            else:
                print(f"      資料庫 {args.dbname} 已存在。")

        print(f"[2/4] 切換至 {args.dbname} 套用 V3.0 結構與種子資料 ...")
        # 進入受管理的資源／交易區塊，離開時由它處理清理：connect(args.host, args.port, args.dbname, args.user, password, autocommit=True) as c…。
        with connect(args.host, args.port, args.dbname, args.user, password, autocommit=True) as conn:
            # 依參數執行 SQL，取得 has_v3；SQL 的資料值由參數傳入。
            has_v3 = conn.execute("SELECT to_regclass('public.room_schedules') IS NOT NULL").fetchone()[0]
            # 檢查條件是否成立：args.rebuild_schema or not has_v3。
            if args.rebuild_schema or not has_v3:
                # 呼叫 print，執行這一步操作。
                print("      執行 database/migrate_v2_to_v3.sql（清除舊 V2 結構）...")
                # 呼叫 run_sql_file，執行這一步操作。
                run_sql_file(conn, DB_DIR / "migrate_v2_to_v3.sql")
                # 呼叫 print，執行這一步操作。
                print("      執行 database/schema.sql（建立 7 實體 8 表）...")
                # 呼叫 run_sql_file，執行這一步操作。
                run_sql_file(conn, DB_DIR / "schema.sql")
                # 呼叫 print，執行這一步操作。
                print("      執行 database/seed.sql（匯入 146 筆種子資料）...")
                # 呼叫 run_sql_file，執行這一步操作。
                run_sql_file(conn, DB_DIR / "seed.sql")
            # 前一個條件不成立時，繼續檢查：args.reseed。
            elif args.reseed:
                # 呼叫 print，執行這一步操作。
                print("      --reseed：清空 8 張 V3 資料表並重置編號 ...")
                # 透過資料庫連線執行 SQL 指令。
                conn.execute(
                    # 提供這一步所需的參數、值或運算式："TRUNCATE TABLE public.reviews, public.reservations, public.room_schedules, "。
                    "TRUNCATE TABLE public.reviews, public.reservations, public.room_schedules, "
                    # 提供這一步所需的參數、值或運算式："public.room_type_amenities, public.amenities, public.rooms, public.room_types, "。
                    "public.room_type_amenities, public.amenities, public.rooms, public.room_types, "
                    # 提供這一步所需的參數、值或運算式："public.guests RESTART IDENTITY CASCADE"。
                    "public.guests RESTART IDENTITY CASCADE"
                )
                # 呼叫 run_sql_file，執行這一步操作。
                run_sql_file(conn, DB_DIR / "seed.sql")
            # 前面條件不成立時，執行這個分支。
            else:
                # 依參數執行 SQL，取得 rt_count；SQL 的資料值由參數傳入。
                rt_count = conn.execute("SELECT count(*) FROM public.room_types").fetchone()[0]
                # 檢查條件是否成立：rt_count == 0。
                if rt_count == 0:
                    # 呼叫 run_sql_file，執行這一步操作。
                    run_sql_file(conn, DB_DIR / "seed.sql")
                # 前面條件不成立時，執行這個分支。
                else:
                    print(f"      偵測到已有 V3 結構與 {rt_count} 種房型，保留既有資料。")

            # 呼叫 print，執行這一步操作。
            print("[3/4] 執行冪等進階物件 database/advanced.sql ...")
            # 呼叫 run_sql_file，執行這一步操作。
            run_sql_file(conn, DB_DIR / "advanced.sql")

            # 呼叫 print，執行這一步操作。
            print("[4/4] 執行全套驗證 database/verify.sql ...")
            # 呼叫 run_verify，執行這一步操作。
            run_verify(conn)

        # 呼叫 print，執行這一步操作。
        print("\n✅ AZURE POSTGRESQL 17（V3.0 7 實體 8 表）初始化與驗證全部通過！")
        # 將結果回傳給呼叫端：0。
        return 0
    # 遇到指定例外時執行錯誤處理：Exception as exc。
    except Exception as exc:
        print(f"\n❌ 執行失敗：{exc}")
        # 將結果回傳給呼叫端：1。
        return 1


# 檢查條件是否成立：__name__ == "__main__"。
if __name__ == "__main__":
    # 呼叫 sys.exit，執行這一步操作。
    sys.exit(main())

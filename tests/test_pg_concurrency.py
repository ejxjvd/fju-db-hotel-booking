# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""真實 PostgreSQL 17 整合與併發測試（CI 與本機含 TEST_DATABASE_URL 時執行，零 Mock）。"""
# 從 concurrent.futures 匯入這裡要使用的功能：ThreadPoolExecutor。
from concurrent.futures import ThreadPoolExecutor
# 從 datetime 匯入這裡要使用的功能：timedelta。
from datetime import timedelta
# 載入 os 模組，供後面的程式使用。
import os
# 從 pathlib 匯入這裡要使用的功能：Path。
from pathlib import Path
# 載入 unittest 模組，供後面的程式使用。
import unittest

# 載入 psycopg 模組，供後面的程式使用。
import psycopg

# 從 domain.value_objects 匯入這裡要使用的功能：taipei_today。
from domain.value_objects import taipei_today

# 從專案根目錄定位 database SQL 檔案。
DB_DIR = Path(__file__).resolve().parent.parent / "database"
# 只有提供測試資料庫網址時才執行真實 PostgreSQL 測試。
TEST_DSN = os.environ.get("TEST_DATABASE_URL")


# 使用裝飾器為下面的函式或類別設定行為：@unittest.skipUnless(TEST_DSN, "未設定 TEST_DATABASE_URL（於 CI PostgreSQL 容器或本機實測時啟用）")。
@unittest.skipUnless(TEST_DSN, "未設定 TEST_DATABASE_URL（於 CI PostgreSQL 容器或本機實測時啟用）")
# 使用真正的 PostgreSQL 驗證鎖與資料完整性。
class RealPostgresConcurrencyTests(unittest.TestCase):
    # 使用裝飾器為下面的函式或類別設定行為：@classmethod。
    @classmethod
    # 建立測試所需的共用資料庫環境。
    def setUpClass(cls):
        # 進入受管理的資源／交易區塊，離開時由它處理清理：psycopg.connect(TEST_DSN, autocommit=True) as conn。
        with psycopg.connect(TEST_DSN, autocommit=True) as conn:
            # 逐一處理迴圈中的項目：fname in ("migrate_v2_to_v3.sql", "schema.sql", "seed.sql", "advanced.sql")。
            for fname in ("migrate_v2_to_v3.sql", "schema.sql", "seed.sql", "advanced.sql"):
                # 透過資料庫連線執行 SQL 指令。
                conn.execute((DB_DIR / fname).read_text(encoding="utf-8"))

    # 確認 verify.sql 找不到互相衝突的資料。
    def test_verify_sql_zero_conflicts(self):
        # 進入受管理的資源／交易區塊，離開時由它處理清理：psycopg.connect(TEST_DSN, autocommit=True) as conn。
        with psycopg.connect(TEST_DSN, autocommit=True) as conn:
            # 進入受管理的資源／交易區塊，離開時由它處理清理：conn.cursor() as cur。
            with conn.cursor() as cur:
                # 呼叫 cur.execute，執行這一步操作。
                cur.execute((DB_DIR / "verify.sql").read_text(encoding="utf-8"))
                # 設定 idx：0。
                idx = 0
                # 條件成立時重複執行：True。
                while True:
                    # 檢查條件是否成立：cur.description。
                    if cur.description:
                        # 查詢並取回所有符合條件的 查詢資料列 資料。
                        rows = cur.fetchall()
                        # 檢查條件是否成立：idx == 2。
                        if idx == 2:
                            # 逐一處理迴圈中的項目：r in rows。
                            for r in rows:
                                self.assertTrue(r[-1], f"Seed count mismatch: {r}")
                        # 檢查條件是否成立：idx in (3, 5)。
                        if idx in (3, 5):
                            self.assertEqual(rows, [], f"Unexpected rows at query {idx}: {rows}")
                    # 檢查條件是否成立：not cur.nextset()。
                    if not cur.nextset():
                        # 結束這個迴圈。
                        break
                    # 更新 idx 的累計值或組合值：1。
                    idx += 1

    # 測試兩個交易競爭同一房間時不會重複分配或死鎖。
    def test_cross_table_parent_lock_blocks_overlap_no_deadlock(self):
        # 設定 d_start：taipei_today() + timedelta(days=40)。
        d_start = taipei_today() + timedelta(days=40)
        # 設定 d_mid：d_start + timedelta(days=2)。
        d_mid = d_start + timedelta(days=2)
        # 設定 d_end：d_start + timedelta(days=4)。
        d_end = d_start + timedelta(days=4)

        # 定義 insert_resv 函式，將這段操作封裝起來供其他地方呼叫。
        def insert_resv():
            # 進入受管理的資源／交易區塊，離開時由它處理清理：psycopg.connect(TEST_DSN, autocommit=False) as conn。
            with psycopg.connect(TEST_DSN, autocommit=False) as conn:
                # 嘗試執行這段可能發生錯誤的操作。
                try:
                    # 透過資料庫連線執行 SQL 指令。
                    conn.execute(
                        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                        # 下方 SQL 的各個條件說明（保留原查詢字串）：
                        # SQL：新增資料到指定資料表：INSERT INTO reservations (guest_id, room_id, check_in_date, check_out_date,…。
                        # SQL：列出要新增或比對的實際資料值：VALUES (1, 1, %s, %s, 3600, 'Confirmed', 1)。
                        """
                        INSERT INTO reservations (guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count)
                        VALUES (1, 1, %s, %s, 3600, 'Confirmed', 1)
                        """,
                        # 提供這一步所需的參數、值或運算式：(d_start, d_mid),。
                        (d_start, d_mid),
                    )
                    # 呼叫 conn.commit，執行這一步操作。
                    conn.commit()
                    # 將結果回傳給呼叫端："ok"。
                    return "ok"
                # 遇到指定例外時執行錯誤處理：psycopg.Error as exc。
                except psycopg.Error as exc:
                    # 呼叫 conn.rollback，執行這一步操作。
                    conn.rollback()
                    # 將結果回傳給呼叫端：exc.sqlstate。
                    return exc.sqlstate

        # 定義 insert_sched 函式，將這段操作封裝起來供其他地方呼叫。
        def insert_sched():
            # 進入受管理的資源／交易區塊，離開時由它處理清理：psycopg.connect(TEST_DSN, autocommit=False) as conn。
            with psycopg.connect(TEST_DSN, autocommit=False) as conn:
                # 嘗試執行這段可能發生錯誤的操作。
                try:
                    # 透過資料庫連線執行 SQL 指令。
                    conn.execute(
                        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                        # 下方 SQL 的各個條件說明（保留原查詢字串）：
                        # SQL：新增資料到指定資料表：INSERT INTO room_schedules (room_id, block_type, start_date, end_date, reas…。
                        # SQL：列出要新增或比對的實際資料值：VALUES (1, 'Maintenance', %s, %s, '併發測試')。
                        """
                        INSERT INTO room_schedules (room_id, block_type, start_date, end_date, reason)
                        VALUES (1, 'Maintenance', %s, %s, '併發測試')
                        """,
                        # 提供這一步所需的參數、值或運算式：(d_start + timedelta(days=1), d_end),。
                        (d_start + timedelta(days=1), d_end),
                    )
                    # 呼叫 conn.commit，執行這一步操作。
                    conn.commit()
                    # 將結果回傳給呼叫端："ok"。
                    return "ok"
                # 遇到指定例外時執行錯誤處理：psycopg.Error as exc。
                except psycopg.Error as exc:
                    # 呼叫 conn.rollback，執行這一步操作。
                    conn.rollback()
                    # 將結果回傳給呼叫端：exc.sqlstate。
                    return exc.sqlstate

        # 進入受管理的資源／交易區塊，離開時由它處理清理：ThreadPoolExecutor(max_workers=2) as pool。
        with ThreadPoolExecutor(max_workers=2) as pool:
            # 設定 f1：pool.submit(insert_resv)。
            f1 = pool.submit(insert_resv)
            # 設定 f2：pool.submit(insert_sched)。
            f2 = pool.submit(insert_sched)
            # 設定 res：sorted([f1.result(), f2.result()])。
            res = sorted([f1.result(), f2.result()])

        # 剛好 1 筆成功、1 筆被觸發器以 23P01 拒絕，絕對不可出現 40P01 死鎖！
        # 檢查此測試的預期結果：self.assertEqual(res, ["23P01", "ok"])。
        self.assertEqual(res, ["23P01", "ok"])


# 檢查條件是否成立：__name__ == "__main__"。
if __name__ == "__main__":
    # 呼叫 unittest.main，執行這一步操作。
    unittest.main()

"""真實 PostgreSQL 17 整合與併發測試（CI 與本機含 TEST_DATABASE_URL 時執行，零 Mock）。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from pathlib import Path
import unittest

import psycopg

from domain.value_objects import taipei_today

DB_DIR = Path(__file__).resolve().parent.parent / "database"
TEST_DSN = os.environ.get("TEST_DATABASE_URL")


@unittest.skipUnless(TEST_DSN, "未設定 TEST_DATABASE_URL（於 CI PostgreSQL 容器或本機實測時啟用）")
class RealPostgresConcurrencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with psycopg.connect(TEST_DSN, autocommit=True) as conn:
            for fname in ("migrate_v2_to_v3.sql", "schema.sql", "seed.sql", "advanced.sql"):
                conn.execute((DB_DIR / fname).read_text(encoding="utf-8"))

    def test_verify_sql_zero_conflicts(self):
        with psycopg.connect(TEST_DSN, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute((DB_DIR / "verify.sql").read_text(encoding="utf-8"))
                idx = 0
                while True:
                    if cur.description:
                        rows = cur.fetchall()
                        if idx == 2:
                            for r in rows:
                                self.assertTrue(r[-1], f"Seed count mismatch: {r}")
                        if idx in (3, 5):
                            self.assertEqual(rows, [], f"Unexpected rows at query {idx}: {rows}")
                    if not cur.nextset():
                        break
                    idx += 1

    def test_cross_table_parent_lock_blocks_overlap_no_deadlock(self):
        d_start = taipei_today() + timedelta(days=40)
        d_mid = d_start + timedelta(days=2)
        d_end = d_start + timedelta(days=4)

        def insert_resv():
            with psycopg.connect(TEST_DSN, autocommit=False) as conn:
                try:
                    conn.execute(
                        """
                        INSERT INTO reservations (guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count)
                        VALUES (1, 1, %s, %s, 3600, 'Confirmed', 1)
                        """,
                        (d_start, d_mid),
                    )
                    conn.commit()
                    return "ok"
                except psycopg.Error as exc:
                    conn.rollback()
                    return exc.sqlstate

        def insert_sched():
            with psycopg.connect(TEST_DSN, autocommit=False) as conn:
                try:
                    conn.execute(
                        """
                        INSERT INTO room_schedules (room_id, block_type, start_date, end_date, reason)
                        VALUES (1, 'Maintenance', %s, %s, '併發測試')
                        """,
                        (d_start + timedelta(days=1), d_end),
                    )
                    conn.commit()
                    return "ok"
                except psycopg.Error as exc:
                    conn.rollback()
                    return exc.sqlstate

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(insert_resv)
            f2 = pool.submit(insert_sched)
            res = sorted([f1.result(), f2.result()])

        # 剛好 1 筆成功、1 筆被觸發器以 23P01 拒絕，絕對不可出現 40P01 死鎖！
        self.assertEqual(res, ["23P01", "ok"])


if __name__ == "__main__":
    unittest.main()

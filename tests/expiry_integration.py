"""明確執行才會建立獨立資料庫。一般 unittest 探索不執行整合測試。"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

from db import database, write_database
from expire_pending import expire
from payments import PaymentError, settle
from settings import settings

ROOT = Path(__file__).resolve().parents[1]


class ExpiryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg = settings()
        name = "hb_expiry_" + uuid4().hex
        admin = psycopg.connect(host="localhost", port=cfg["DB_PORT"], dbname="postgres",
                                user=cfg["DB_USER"], password=cfg["DB_PASSWORD"], autocommit=True)
        cls.addClassCleanup(admin.close)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        cls.addClassCleanup(admin.execute, sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        env = patch.dict(os.environ, DB_NAME=name, DB_HOST="localhost")
        env.start()
        cls.addClassCleanup(env.stop)
        with psycopg.connect(host="localhost", port=cfg["DB_PORT"], dbname=name,
                              user=cfg["DB_USER"], password=cfg["DB_PASSWORD"], autocommit=True) as conn:
            for script in ("schema", "seed"):
                conn.execute((ROOT / "database" / (script + ".sql")).read_text("utf8"))
        with database() as conn:
            if conn.info.dbname != name:
                raise RuntimeError("測試庫隔離失敗")
            total = conn.execute("""SELECT (SELECT count(*) FROM room_types) +
                (SELECT count(*) FROM rooms) + (SELECT count(*) FROM guests) +
                (SELECT count(*) FROM reservations) + (SELECT count(*) FROM payments) +
                (SELECT count(*) FROM reviews) AS n""").fetchone()
            if total["n"] != 53:
                raise RuntimeError("種子數量不正確")

    def fixture(self, age, payment=None):
        with write_database() as conn:
            rid = conn.execute("""
                INSERT INTO reservations (guest_id,room_id,check_in_date,check_out_date,
                                           total_price,status,created_at)
                SELECT guest_id,room_id,current_date+100,current_date+101,1800,'Pending',
                       statement_timestamp()-make_interval(mins => %s)
                FROM guests CROSS JOIN rooms WHERE room_number='201' LIMIT 1
                RETURNING reservation_id
            """, (age,)).fetchone()["reservation_id"]
            if payment:
                conn.execute("""INSERT INTO payments
                    (reservation_id,amount,payment_method,payment_status,payment_date)
                    VALUES (%s,1800,'Cash',%s,CASE WHEN %s THEN now() END)""",
                    (rid, payment, payment == "Paid"))
        return rid

    def state(self, rid):
        with database() as conn:
            return tuple(conn.execute("""SELECT status,payment_status FROM reservations
                LEFT JOIN payments USING (reservation_id) WHERE reservation_id=%s""",
                (rid,)).fetchone().values())

    def test_cancel_and_repeat(self):
        stale = self.fixture(31, "Pending")
        no_payment = self.fixture(31)
        paid = self.fixture(31, "Paid")
        fresh = self.fixture(29, "Pending")
        with database() as conn:
            preview, _ = expire(conn)
        self.assertIn(stale, preview)
        self.assertEqual(self.state(stale), ("Pending", "Pending"))
        with write_database() as conn:
            ids, n = expire(conn, True)
        self.assertIn(no_payment, ids)
        self.assertGreaterEqual(n, 1)
        self.assertEqual(self.state(stale), ("Cancelled", "Cancelled"))
        self.assertEqual(self.state(no_payment), ("Cancelled", None))
        self.assertEqual(self.state(paid), ("Pending", "Paid"))
        self.assertEqual(self.state(fresh), ("Pending", "Pending"))
        with write_database() as conn:
            self.assertEqual(expire(conn, True), ([], 0))

    def test_expired_payment_and_rollback(self):
        rid = self.fixture(35, "Pending")
        with self.assertRaises(PaymentError), write_database() as conn:
            settle(conn, rid, "Cash")
        with self.assertRaises(psycopg.errors.DivisionByZero), write_database() as conn:
            expire(conn, True)
            conn.execute("SELECT 1/0")
        self.assertEqual(self.state(rid), ("Pending", "Pending"))

    def test_payment_race(self):
        rid = self.fixture(45, "Pending")

        def cancel():
            with write_database() as conn:
                return rid in expire(conn, True)[0]

        def pay():
            try:
                with write_database() as conn:
                    settle(conn, rid, "Cash")
            except PaymentError as exc:
                return exc.code
            return 200

        with ThreadPoolExecutor(2) as pool:
            with write_database() as conn:
                conn.execute("SELECT 1 FROM reservations WHERE reservation_id=%s FOR UPDATE", (rid,))
                a, b = pool.submit(cancel), pool.submit(pay)
                for _ in range(60):
                    conn.execute("SELECT pg_stat_clear_snapshot()")
                    waiting = conn.execute("""SELECT count(*) AS n FROM pg_locks
                        WHERE NOT granted AND pid IN (SELECT pid FROM pg_stat_activity
                        WHERE datname=current_database())""").fetchone()["n"]
                    if waiting >= 2:
                        break
                    time.sleep(.05)
                self.assertGreaterEqual(waiting, 2)
            self.assertTrue(a.result())
            self.assertEqual(b.result(), 409)
        self.assertEqual(self.state(rid), ("Cancelled", "Cancelled"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

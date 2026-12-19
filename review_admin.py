"""僅從本機終端執行的退房管理與獨立展示工具，不註冊 HTTP 路由。"""
import argparse
from getpass import getpass
from pathlib import Path
from secrets import token_bytes, token_hex

from settings import settings as load_settings
import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent


def complete(conn, rid):
    # 只允許已收足款項的已確認訂單，且台灣當天已到退房日。
    return conn.execute("""
        UPDATE public.reservations AS b SET status = 'Completed'
        WHERE b.reservation_id = %s AND b.status = 'Confirmed'
          AND b.check_out_date <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date
          AND EXISTS (SELECT 1 FROM public.payments p
                      WHERE p.reservation_id = b.reservation_id
                        AND p.payment_status = 'Paid' AND p.amount = b.total_price)
        RETURNING reservation_id, created_at
    """, (rid,)).fetchone()


def sample(conn):
    # 僅能在本工具建立的獨立資料庫補一筆昨天入住、今日退房的展示訂單。
    if not conn.info.dbname.startswith("hb_review_demo_"):
        raise RuntimeError("禁止在非展示庫建立展示訂單")
    for filename in ("schema.sql", "seed.sql"):
        conn.execute((ROOT / "database" / filename).read_text("utf8"))
    with conn.transaction():
        conn.execute("SET LOCAL TIME ZONE 'Asia/Taipei'")
        rid, price = conn.execute("""
            WITH guest AS (
                INSERT INTO public.guests (last_name, first_name, email, phone)
                VALUES ('展示', '旅客', 'review@example.invalid', 'DEMO')
                RETURNING guest_id
            )
            INSERT INTO public.reservations
                (guest_id, room_id, check_in_date, check_out_date, total_price, status, created_at)
            SELECT guest_id, room_id, CURRENT_DATE - 1, CURRENT_DATE, base_price,
                   'Confirmed', CURRENT_DATE - 2
            FROM guest CROSS JOIN public.rooms JOIN public.room_types USING (type_id)
            WHERE current_status = 'Available' ORDER BY room_id LIMIT 1
            RETURNING reservation_id, total_price
        """).fetchone()
        conn.execute("""
            INSERT INTO public.payments (reservation_id, amount, payment_method, payment_status, payment_date)
            VALUES (%s, %s, 'Cash', 'Paid', CURRENT_DATE - 1)
        """, (rid, price))
        return complete(conn, rid)


def demo(settings):
    from app import app
    from reviews import review_code

    name = "hb_review_demo_" + token_hex(12)
    with psycopg.connect(**settings, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with psycopg.connect(**settings, dbname=name, autocommit=True) as conn:
                rid, created = sample(conn)
            app.config.update(DEMO_DATABASE=name, REVIEW_KEY=token_bytes(32),
                              SESSION_COOKIE_NAME="hotel_review_demo")
            with app.app_context():
                print("獨立展示庫，按 Ctrl+C 結束並清除本次展示資料。")
                print("http://127.0.0.1:5001/reviews")
                print("展示訂房編號：", rid, "展示評價碼：", review_code(rid, created))
            app.run(host="127.0.0.1", port=5001, debug=False, use_reloader=False, load_dotenv=False)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def main():
    parser = argparse.ArgumentParser(description="本機住宿管理")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("demo", help="啟動一次性評價展示庫")
    checkout = sub.add_parser("complete", help="確認退房，需 PostgreSQL 管理者認證")
    checkout.add_argument("reservation_id", type=int)
    args = parser.parse_args()
    cfg = load_settings()
    settings = dict(host="localhost", port=cfg["DB_PORT"], connect_timeout=5,
                    user=cfg["DB_USER"], password=cfg["DB_PASSWORD"])
    if args.action == "demo":
        demo(settings)
        return
    # 正式退房必須由本機管理員親自登入，不沿用網站儲存的密碼。
    settings.update(user="postgres", password=getpass("本機 PostgreSQL 管理員密碼："))
    if not settings["password"]:
        raise SystemExit("未提供認證。")
    with psycopg.connect(**settings, dbname=cfg["DB_NAME"]) as conn:
        if not conn.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user").fetchone()[0]:
            raise SystemExit("需要管理員權限。")
        result = complete(conn, args.reservation_id)
    print("已完成退房。" if result else "未更新，請確認訂單、付款狀態與退房日期。")


if __name__ == "__main__":
    try:
        main()
    except psycopg.Error:
        raise SystemExit("資料庫操作未完成，請檢查本機管理員認證及權限。")

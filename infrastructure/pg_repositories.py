"""PostgreSQL Repositories（IDDD Ch. 12 Persistence-Oriented Repositories）。
保留透明、可稽核之原生參數化 psycopg SQL，並全面落實紅隊 P0-1~P0-6 防護。
"""
from decimal import Decimal

from db import database, write_database
from domain.policies import ReservationPolicy, assert_guest_phone_matches
from domain.value_objects import (
    ConflictError,
    DomainError,
    EmailAddress,
    Money,
    PhoneNumber,
    RoomFloor,
    StayPeriod,
    taipei_today,
)

# 雙表半開區間不重疊條件（同時排除有效訂單與清潔／維修排程）
DOUBLE_NO_OVERLAP = """
    NOT EXISTS (
        SELECT 1 FROM public.reservations b
        WHERE b.room_id = r.room_id
          AND b.status <> 'Cancelled'
          AND b.check_in_date < %(departure)s
          AND b.check_out_date > %(arrival)s
    )
    AND NOT EXISTS (
        SELECT 1 FROM public.room_schedules sc
        WHERE sc.room_id = r.room_id
          AND sc.start_date < %(departure)s
          AND sc.end_date > %(arrival)s
    )
"""


def _attach_floor(row: dict | None) -> dict | None:
    if row and "room_number" in row and "floor" not in row:
        row["floor"] = RoomFloor.from_room_number(row["room_number"]).label
    return row


class PostgresRoomCatalogRepo:
    """房型詳情、設施（M:N）、空房搜尋與即時房態查詢 Repository。"""

    def list_room_types_detail(self) -> list[dict]:
        with database() as conn:
            return conn.execute("SELECT * FROM public.v_room_type_detail").fetchall()

    def get_room_type_detail(self, type_id: int) -> dict | None:
        with database() as conn:
            rt = conn.execute(
                "SELECT * FROM public.v_room_type_detail WHERE type_id = %s",
                (type_id,),
            ).fetchone()
            if not rt:
                return None
            reviews = conn.execute(
                """
                SELECT v.rating, v.comment,
                       to_char(v.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD') AS review_date
                FROM public.reviews v
                JOIN public.reservations b USING (reservation_id)
                JOIN public.rooms r USING (room_id)
                WHERE r.type_id = %s
                ORDER BY v.created_at DESC, v.review_id DESC
                """,
                (type_id,),
            ).fetchall()
            upcoming_blocks = conn.execute(
                """
                SELECT r.room_number, sc.block_type,
                       sc.start_date::text AS start_date,
                       sc.end_date::text AS end_date,
                       sc.reason
                FROM public.room_schedules sc
                JOIN public.rooms r USING (room_id)
                WHERE r.type_id = %s
                  AND sc.end_date > (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date
                ORDER BY sc.start_date, r.room_number
                """,
                (type_id,),
            ).fetchall()
            rt["reviews"] = reviews
            rt["upcoming_blocks"] = upcoming_blocks
            return rt

    def search_available_room_types(
        self,
        period: StayPeriod,
        guests: int,
        nightly_budget: Decimal | None = None,
        total_budget: Decimal | None = None,
    ) -> list[dict]:
        with database() as conn:
            return conn.execute(
                """
                SELECT f.type_id, f.type_name, f.description, f.capacity, f.base_price,
                       f.area_sqm, f.bed_config, f.floor_range, f.window_view, f.lighting_note,
                       f.nights, f.total_price, f.available_count, f.available_room_numbers,
                       f.average_rating, f.review_count,
                       d.detailed_intro, d.amenities, d.amenity_names
                FROM public.fn_get_available_rooms(
                    %(arrival)s, %(departure)s, %(guests)s, %(nightly)s, %(total)s
                ) f
                JOIN public.v_room_type_detail d ON d.type_id = f.type_id
                ORDER BY f.base_price, f.type_id
                """,
                {
                    "arrival": period.check_in,
                    "departure": period.check_out,
                    "guests": guests,
                    "nightly": nightly_budget,
                    "total": total_budget,
                },
            ).fetchall()

    def search_available_alternatives(self, period: StayPeriod, guests: int) -> list[dict]:
        """嚴格預算 0 筆時回傳符合人數與日期之全部可訂房型；若仍空再回傳當期全部空房。"""
        rows = self.search_available_room_types(period, guests, None, None)
        if rows:
            return rows
        return self.search_available_room_types(period, 1, None, None)

    def list_available_rooms_for_type(self, type_id: int, period: StayPeriod) -> list[dict]:
        with database() as conn:
            rows = conn.execute(
                """
                SELECT r.room_id, r.room_number, left(r.room_number, 1) || 'F' AS floor
                FROM public.rooms r
                WHERE r.type_id = %(type_id)s
                  AND r.is_active = TRUE
                  AND """ + DOUBLE_NO_OVERLAP + """
                ORDER BY r.room_number
                """,
                {
                    "type_id": type_id,
                    "arrival": period.check_in,
                    "departure": period.check_out,
                },
            ).fetchall()
            return rows

    def get_room_rack(self, period: StayPeriod) -> dict:
        """CQRS 唯讀查詢（Agoda/Booking 風格）：零商業營收，全為旅客友善指標。"""
        params = {"arrival": period.check_in, "departure": period.check_out}
        with database() as conn:
            rack_rows = conn.execute(
                """
                SELECT r.room_id,
                       r.room_number,
                       left(r.room_number, 1) || 'F' AS floor,
                       t.type_id,
                       t.type_name,
                       t.capacity,
                       t.base_price,
                       t.area_sqm,
                       t.window_view,
                       r.is_active,
                       b.reservation_id,
                       b.check_in_date::text AS check_in_date,
                       b.check_out_date::text AS check_out_date,
                       s.block_type,
                       s.start_date::text AS block_start_date,
                       s.end_date::text AS block_end_date,
                       s.reason AS block_reason,
                       CASE
                           WHEN NOT r.is_active THEN 'Inactive'
                           WHEN s.schedule_id IS NOT NULL THEN s.block_type
                           WHEN b.reservation_id IS NOT NULL THEN 'Occupied'
                           ELSE 'Available'
                       END AS effective_status
                FROM public.rooms r
                JOIN public.room_types t ON t.type_id = r.type_id
                LEFT JOIN LATERAL (
                    SELECT sc.schedule_id, sc.block_type, sc.start_date, sc.end_date, sc.reason
                    FROM public.room_schedules sc
                    WHERE sc.room_id = r.room_id
                      AND sc.start_date < %(departure)s
                      AND sc.end_date > %(arrival)s
                    ORDER BY sc.start_date ASC
                    LIMIT 1
                ) s ON TRUE
                LEFT JOIN LATERAL (
                    SELECT res.reservation_id, res.check_in_date, res.check_out_date
                    FROM public.reservations res
                    WHERE res.room_id = r.room_id
                      AND res.status <> 'Cancelled'
                      AND res.check_in_date < %(departure)s
                      AND res.check_out_date > %(arrival)s
                    ORDER BY res.check_in_date ASC
                    LIMIT 1
                ) b ON TRUE
                ORDER BY r.room_number
                """,
                params,
            ).fetchall()

            # 旅客公開聚合指標（COUNT / SUM / MIN / MAX / AVG）— 絕不含商業營收！
            guest_kpis = conn.execute(
                """
                SELECT COUNT(*) AS total_rooms,
                       SUM(t.capacity) AS total_capacity,
                       MIN(t.base_price) AS min_price,
                       MAX(t.base_price) AS max_price,
                       ROUND(AVG(t.base_price), 0) AS avg_price
                FROM public.rooms r
                JOIN public.room_types t ON t.type_id = r.type_id
                WHERE r.is_active = TRUE
                """
            ).fetchone()

            # HAVING 查詢 1：高評價房型排行（至少 3 則評價且平均 >= 4.0）
            top_rated = conn.execute(
                """
                SELECT t.type_id,
                       t.type_name,
                       COUNT(v.review_id) AS review_count,
                       ROUND(AVG(v.rating), 2)::float AS average_rating
                FROM public.room_types t
                JOIN public.rooms r ON r.type_id = t.type_id
                JOIN public.reservations b ON b.room_id = r.room_id
                JOIN public.reviews v ON v.reservation_id = b.reservation_id
                GROUP BY t.type_id, t.type_name
                HAVING COUNT(v.review_id) >= 3 AND AVG(v.rating) >= 4.0
                ORDER BY average_rating DESC, review_count DESC, t.type_id
                """
            ).fetchall()

            # HAVING 查詢 2：所選區間尚有可訂空房之樓層統計
            floors_available = conn.execute(
                """
                WITH status_cte AS (
                    SELECT left(r.room_number, 1) || 'F' AS floor,
                           r.room_id,
                           (
                               r.is_active
                               AND NOT EXISTS (
                                   SELECT 1 FROM public.room_schedules sc
                                   WHERE sc.room_id = r.room_id
                                     AND sc.start_date < %(departure)s
                                     AND sc.end_date > %(arrival)s
                               )
                               AND NOT EXISTS (
                                   SELECT 1 FROM public.reservations b
                                   WHERE b.room_id = r.room_id
                                     AND b.status <> 'Cancelled'
                                     AND b.check_in_date < %(departure)s
                                     AND b.check_out_date > %(arrival)s
                               )
                           ) AS is_available
                    FROM public.rooms r
                )
                SELECT floor,
                       COUNT(*) AS total_rooms,
                       COUNT(*) FILTER (WHERE is_available) AS available_rooms
                FROM status_cte
                GROUP BY floor
                HAVING COUNT(*) FILTER (WHERE is_available) >= 1
                ORDER BY floor
                """,
                params,
            ).fetchall()

        pivot_map: dict[tuple, dict] = {}
        available_total = 0
        available_capacity = 0
        for row in rack_rows:
            if row["effective_status"] == "Available":
                available_total += 1
                available_capacity += int(row["capacity"])
            key = (row["floor"], row["type_id"], row["type_name"], row["base_price"], row["capacity"])
            item = pivot_map.setdefault(
                key,
                {
                    "floor": row["floor"],
                    "type_id": row["type_id"],
                    "type_name": row["type_name"],
                    "base_price": row["base_price"],
                    "capacity": row["capacity"],
                    "total_rooms": 0,
                    "available_rooms": 0,
                    "occupied_rooms": 0,
                    "cleaning_rooms": 0,
                    "maintenance_rooms": 0,
                },
            )
            item["total_rooms"] += 1
            st = row["effective_status"]
            if st == "Available":
                item["available_rooms"] += 1
            elif st == "Occupied":
                item["occupied_rooms"] += 1
            elif st == "Cleaning":
                item["cleaning_rooms"] += 1
            elif st == "Maintenance":
                item["maintenance_rooms"] += 1

        room_pivot = sorted(pivot_map.values(), key=lambda x: (x["floor"], x["base_price"], x["type_id"]))
        bookable = period.check_in >= taipei_today()

        return {
            "period": {
                "check_in": period.check_in.isoformat(),
                "check_out": period.check_out.isoformat(),
                "nights": period.nights,
                "bookable": bookable,
            },
            "summary": {
                "total_rooms": int(guest_kpis["total_rooms"] or 0),
                "available_rooms": available_total,
                "available_capacity": available_capacity,
                "total_capacity": int(guest_kpis["total_capacity"] or 0),
                "min_price": guest_kpis["min_price"] or 0,
                "max_price": guest_kpis["max_price"] or 0,
                "avg_price": guest_kpis["avg_price"] or 0,
            },
            "floors_with_availability": floors_available,
            "top_rated_types": top_rated,
            "room_pivot": room_pivot,
            "room_rack": rack_rows,
        }


class PostgresReservationRepo:
    """訂房建立、鎖房（防改價）、防帳號接管、查單、取消與刪除 Repository。"""

    def _read_type_and_price(self, conn, type_id: int, period: StayPeriod, guests: int) -> dict:
        rt = conn.execute(
            "SELECT type_id, type_name, base_price, capacity FROM public.room_types WHERE type_id = %s",
            (type_id,),
        ).fetchone()
        if not rt or guests > rt["capacity"]:
            raise DomainError("房型不存在或入住人數超過房型容量。")
        total = Money.twd(rt["base_price"] * period.nights).amount
        return dict(rt, total_price=total)

    def _lock_preferred_room(self, conn, type_id: int, preferred_room_id: int, period: StayPeriod) -> dict:
        # 紅隊 P0-2：強制驗證 room_id 屬於指定 type_id，徹底封死低價偷訂總統套房漏洞！
        room = conn.execute(
            """
            SELECT r.room_id, r.room_number, r.type_id, r.is_active
            FROM public.rooms r
            WHERE r.room_id = %s AND r.type_id = %s AND r.is_active = TRUE
            FOR UPDATE OF r
            """,
            (preferred_room_id, type_id),
        ).fetchone()
        if not room:
            raise DomainError("所選房號不存在或不屬於此房型，請重新選擇。")

        ok = conn.execute(
            """
            SELECT 1 FROM public.rooms r
            WHERE r.room_id = %(room_id)s AND """ + DOUBLE_NO_OVERLAP,
            {"room_id": preferred_room_id, "arrival": period.check_in, "departure": period.check_out},
        ).fetchone()
        if not ok:
            alternatives = conn.execute(
                """
                SELECT r.room_id, r.room_number, left(r.room_number, 1) || 'F' AS floor
                FROM public.rooms r
                WHERE r.type_id = %(type_id)s AND r.is_active = TRUE
                  AND """ + DOUBLE_NO_OVERLAP + """
                ORDER BY r.room_number
                """,
                {"type_id": type_id, "arrival": period.check_in, "departure": period.check_out},
            ).fetchall()
            raise ConflictError(
                f"{room['room_number']} 號房於所選日期剛被預訂或排有維護，請改選其他空房。",
                payload={"available_alternatives": alternatives},
            )
        return room

    def _allocate_any_room(self, conn, type_id: int, period: StayPeriod) -> dict | None:
        after = 0
        params = {"type_id": type_id, "arrival": period.check_in, "departure": period.check_out}
        while True:
            candidate = conn.execute(
                """
                SELECT r.room_id, r.room_number
                FROM public.rooms r
                WHERE r.type_id = %(type_id)s AND r.is_active = TRUE
                  AND r.room_id > %(after)s AND """ + DOUBLE_NO_OVERLAP + """
                ORDER BY r.room_id
                LIMIT 1 FOR UPDATE OF r
                """,
                dict(params, after=after),
            ).fetchone()
            if not candidate:
                return None
            after = candidate["room_id"]
            if conn.execute(
                """
                SELECT 1 FROM public.rooms r
                WHERE r.room_id = %(room_id)s AND """ + DOUBLE_NO_OVERLAP,
                dict(params, room_id=after),
            ).fetchone():
                return candidate

    def _upsert_guest_safe(self, conn, guest_info: dict) -> dict:
        email: EmailAddress = guest_info["email"]
        phone: PhoneNumber = guest_info["phone"]
        # 交易級 advisory lock 避免同信箱併發註冊撞唯一約束
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (email.value,))
        existing = conn.execute(
            """
            SELECT guest_id, phone FROM public.guests
            WHERE lower(email) = %s
            ORDER BY guest_id
            LIMIT 1 FOR UPDATE
            """,
            (email.value,),
        ).fetchone()
        if existing:
            # 紅隊 P0-1：嚴禁未認證下單覆寫他人電話（防帳號接管）！
            assert_guest_phone_matches(existing["phone"], phone)
            conn.execute(
                """
                UPDATE public.guests
                SET last_name = %s, first_name = %s
                WHERE guest_id = %s
                """,
                (guest_info["last_name"], guest_info["first_name"], existing["guest_id"]),
            )
            return existing
        return conn.execute(
            """
            INSERT INTO public.guests (last_name, first_name, email, phone)
            VALUES (%s, %s, %s, %s)
            RETURNING guest_id
            """,
            (guest_info["last_name"], guest_info["first_name"], email.value, phone.raw),
        ).fetchone()

    def create_reservation(
        self,
        *,
        type_id: int,
        period: StayPeriod,
        guests: int,
        guest_info: dict,
        preferred_room_id: int | None = None,
    ) -> dict:
        with write_database() as conn:
            room_type = self._read_type_and_price(conn, type_id, period, guests)
            if preferred_room_id is not None:
                assigned = self._lock_preferred_room(conn, type_id, preferred_room_id, period)
            else:
                assigned = self._allocate_any_room(conn, type_id, period)
                if not assigned:
                    raise ConflictError("此房型在所選日期已無空房，請重新搜尋。")
            person = self._upsert_guest_safe(conn, guest_info)
            order = conn.execute(
                """
                INSERT INTO public.reservations
                    (guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count)
                VALUES (%s, %s, %s, %s, %s, 'Confirmed', %s)
                RETURNING reservation_id, status, total_price, created_at
                """,
                (
                    person["guest_id"],
                    assigned["room_id"],
                    period.check_in,
                    period.check_out,
                    room_type["total_price"],
                    guests,
                ),
            ).fetchone()
            return _attach_floor(
                dict(
                    order,
                    type_id=type_id,
                    type_name=room_type["type_name"],
                    room_id=assigned["room_id"],
                    room_number=assigned["room_number"],
                    check_in=period.check_in.isoformat(),
                    check_out=period.check_out.isoformat(),
                    guests=guests,
                    nights=period.nights,
                    base_price=room_type["base_price"],
                )
            )

    def lookup_guest_bookings(
        self,
        phone: PhoneNumber,
        email: EmailAddress | None = None,
        reservation_id: int | None = None,
    ) -> list[dict]:
        today = taipei_today()
        with database() as conn:
            if reservation_id is not None:
                rows = conn.execute(
                    """
                    SELECT b.reservation_id, b.status, b.total_price, b.guest_count,
                           b.check_in_date, b.check_out_date,
                           b.check_in_date::text AS check_in,
                           b.check_out_date::text AS check_out,
                           (b.check_out_date - b.check_in_date) AS nights,
                           r.room_number, left(r.room_number, 1) || 'F' AS floor,
                           t.type_id, t.type_name, t.base_price,
                           (v.review_id IS NOT NULL) AS already_reviewed,
                           to_char(b.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS booked_at,
                           to_char(b.cancelled_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS cancelled_at
                    FROM public.reservations b
                    JOIN public.guests g USING (guest_id)
                    JOIN public.rooms r USING (room_id)
                    JOIN public.room_types t USING (type_id)
                    LEFT JOIN public.reviews v USING (reservation_id)
                    WHERE b.reservation_id = %s
                      AND public.fn_normalize_phone(g.phone) = %s
                    ORDER BY b.check_in_date DESC, b.reservation_id DESC
                    """,
                    (reservation_id, phone.normalized),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT b.reservation_id, b.status, b.total_price, b.guest_count,
                           b.check_in_date, b.check_out_date,
                           b.check_in_date::text AS check_in,
                           b.check_out_date::text AS check_out,
                           (b.check_out_date - b.check_in_date) AS nights,
                           r.room_number, left(r.room_number, 1) || 'F' AS floor,
                           t.type_id, t.type_name, t.base_price,
                           (v.review_id IS NOT NULL) AS already_reviewed,
                           to_char(b.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS booked_at,
                           to_char(b.cancelled_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS cancelled_at
                    FROM public.reservations b
                    JOIN public.guests g USING (guest_id)
                    JOIN public.rooms r USING (room_id)
                    JOIN public.room_types t USING (type_id)
                    LEFT JOIN public.reviews v USING (reservation_id)
                    WHERE lower(g.email) = %s
                      AND public.fn_normalize_phone(g.phone) = %s
                    ORDER BY b.check_in_date DESC, b.reservation_id DESC
                    """,
                    (email.value if email else "", phone.normalized),
                ).fetchall()

        for row in rows:
            ci = row.pop("check_in_date")
            co = row.pop("check_out_date")
            row["can_cancel"] = ReservationPolicy.can_cancel(row["status"], ci, today)
            row["can_delete"] = ReservationPolicy.can_delete_permanently(row["status"])
            can_rev, _ = ReservationPolicy.can_review(row["status"], co, today)
            row["can_review"] = can_rev and not row["already_reviewed"]
        return rows

    def _authorize_locked_order(self, conn, reservation_id: int, phone: PhoneNumber | None, email: EmailAddress | None, session_authorized: bool) -> dict:
        order = conn.execute(
            """
            SELECT b.reservation_id, b.status, b.check_in_date, b.check_out_date,
                   g.email, g.phone
            FROM public.reservations b
            JOIN public.guests g USING (guest_id)
            WHERE b.reservation_id = %s
            FOR UPDATE OF b
            """,
            (reservation_id,),
        ).fetchone()
        if not order:
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=404)
        if session_authorized:
            return order
        if phone is None:
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
        try:
            stored_phone = PhoneNumber.parse(order["phone"])
        except DomainError:
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
        phone_ok = stored_phone == phone
        email_ok = True if email is None else (email.value == (order["email"] or "").strip().lower())
        if not (phone_ok and email_ok):
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
        return order

    def cancel_reservation(
        self,
        reservation_id: int,
        *,
        phone: PhoneNumber | None = None,
        email: EmailAddress | None = None,
        session_authorized: bool = False,
    ) -> dict:
        today = taipei_today()
        with write_database() as conn:
            order = self._authorize_locked_order(conn, reservation_id, phone, email, session_authorized)
            if not ReservationPolicy.can_cancel(order["status"], order["check_in_date"], today):
                raise ConflictError("僅限尚未入住（入住日須晚於今日）之有效訂房才可取消。")
            updated = conn.execute(
                """
                UPDATE public.reservations
                SET status = 'Cancelled', cancelled_at = statement_timestamp()
                WHERE reservation_id = %s
                RETURNING reservation_id, status
                """,
                (reservation_id,),
            ).fetchone()
            return updated

    def delete_reservation(
        self,
        reservation_id: int,
        *,
        phone: PhoneNumber | None = None,
        email: EmailAddress | None = None,
        session_authorized: bool = False,
    ) -> dict:
        with write_database() as conn:
            order = self._authorize_locked_order(conn, reservation_id, phone, email, session_authorized)
            if not ReservationPolicy.can_delete_permanently(order["status"]):
                raise ConflictError("請先取消訂單後，再永久刪除已取消紀錄。")
            deleted = conn.execute(
                "DELETE FROM public.reservations WHERE reservation_id = %s RETURNING reservation_id",
                (reservation_id,),
            ).fetchone()
            return deleted


class PostgresReviewRepo:
    """公開評價彙總、一人多筆待評訂單查詢與多策略提交 Repository。"""

    def summary(self) -> dict:
        with database() as conn:
            rows = conn.execute(
                """
                SELECT t.type_id, t.type_name,
                       COUNT(v.review_id) AS review_count,
                       ROUND(AVG(v.rating), 1)::float AS average_rating
                FROM public.room_types t
                LEFT JOIN public.rooms r USING (type_id)
                LEFT JOIN public.reservations b USING (room_id)
                LEFT JOIN public.reviews v USING (reservation_id)
                GROUP BY t.type_id
                ORDER BY t.base_price, t.type_id
                """
            ).fetchall()
            overall = conn.execute(
                """
                SELECT COUNT(*) AS review_count,
                       ROUND(AVG(rating), 1)::float AS average_rating
                FROM public.reviews
                """
            ).fetchone()
        return {"overall": overall, "room_types": rows}

    def list_public(self, type_id: int | None = None) -> list[dict]:
        with database() as conn:
            return conn.execute(
                """
                SELECT t.type_id, t.type_name, v.rating, v.comment,
                       to_char(v.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD') AS review_date
                FROM public.reviews v
                JOIN public.reservations b USING (reservation_id)
                JOIN public.rooms r USING (room_id)
                JOIN public.room_types t USING (type_id)
                WHERE (%s::integer IS NULL OR t.type_id = %s)
                ORDER BY v.created_at DESC, v.review_id DESC
                """,
                (type_id, type_id),
            ).fetchall()

    def lookup_reviewable(self, phone: PhoneNumber, email: EmailAddress) -> list[dict]:
        """查詢該房客名下所有已完成住宿（30 天內），標記已評／待評供多筆選單挑選。"""
        today = taipei_today()
        with database() as conn:
            rows = conn.execute(
                """
                SELECT b.reservation_id, b.status,
                       b.check_in_date::text AS check_in,
                       b.check_out_date,
                       b.check_out_date::text AS check_out,
                       r.room_number, left(r.room_number, 1) || 'F' AS floor,
                       t.type_name,
                       (v.review_id IS NOT NULL) AS already_reviewed,
                       v.rating AS my_rating
                FROM public.reservations b
                JOIN public.guests g USING (guest_id)
                JOIN public.rooms r USING (room_id)
                JOIN public.room_types t USING (type_id)
                LEFT JOIN public.reviews v USING (reservation_id)
                WHERE lower(g.email) = %s
                  AND public.fn_normalize_phone(g.phone) = %s
                  AND b.status = 'Completed'
                ORDER BY b.check_out_date DESC, b.reservation_id DESC
                """,
                (email.value, phone.normalized),
            ).fetchall()
        results = []
        for row in rows:
            co = row.pop("check_out_date")
            days_since = (today - co).days
            row["expired"] = days_since > 30
            row["can_submit"] = (not row["already_reviewed"]) and (0 <= days_since <= 30)
            results.append(row)
        return results

    def submit_review(
        self,
        *,
        reservation_id: int,
        rating: int,
        comment: str,
        strategy,
        credentials: dict,
        legacy_code_fn,
    ) -> dict:
        today = taipei_today()
        with write_database() as conn:
            order = conn.execute(
                """
                SELECT b.reservation_id, b.created_at, b.status, b.check_out_date,
                       g.email, g.phone
                FROM public.reservations b
                JOIN public.guests g USING (guest_id)
                WHERE b.reservation_id = %s
                FOR UPDATE OF b
                """,
                (reservation_id,),
            ).fetchone()
            if not order:
                raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
            ver = strategy.verify(order, credentials, legacy_code_fn)
            if not ver.ok:
                raise DomainError(ver.reason, http_status=403)
            can_rev, reason = ReservationPolicy.can_review(order["status"], order["check_out_date"], today)
            if not can_rev:
                code = 403 if "30 天" in reason else 409
                raise DomainError(reason, http_status=code)
            inserted = conn.execute(
                """
                INSERT INTO public.reviews (reservation_id, rating, comment, created_at)
                VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (reservation_id) DO NOTHING
                RETURNING review_id
                """,
                (reservation_id, rating, comment),
            ).fetchone()
            if not inserted:
                raise ConflictError("這筆訂房已提交過評價。")
            return inserted

# 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
"""PostgreSQL Repositories（IDDD Ch. 12 Persistence-Oriented Repositories）。
保留透明、可稽核之原生參數化 psycopg SQL，並全面落實紅隊 P0-1~P0-6 防護。
"""
# 從 decimal 匯入這裡要使用的功能：Decimal。
from decimal import Decimal

# 從 db 匯入這裡要使用的功能：database, write_database。
from db import database, write_database
# 從 domain.policies 匯入這裡要使用的功能：ReservationPolicy, assert_guest_phone_matches。
from domain.policies import ReservationPolicy, assert_guest_phone_matches
# 從 domain.value_objects 匯入這裡要使用的功能。
from domain.value_objects import (
    # 提供 ConflictError 這項匯入名稱、參數或資料值。
    ConflictError,
    # 提供 DomainError 這項匯入名稱、參數或資料值。
    DomainError,
    # 提供 EmailAddress 這項匯入名稱、參數或資料值。
    EmailAddress,
    # 提供 Money 這項匯入名稱、參數或資料值。
    Money,
    # 提供 PhoneNumber 這項匯入名稱、參數或資料值。
    PhoneNumber,
    # 提供 RoomFloor 這項匯入名稱、參數或資料值。
    RoomFloor,
    # 提供 StayPeriod 這項匯入名稱、參數或資料值。
    StayPeriod,
    # 提供 taipei_today 這項匯入名稱、參數或資料值。
    taipei_today,
)

# 雙表半開區間不重疊條件（同時排除有效訂單與清潔／維修排程）
# 空房判斷的共用 SQL：只要存在未取消且日期重疊的訂單，就不能分配這間房。
# 下方 SQL 的各個條件說明（保留原查詢字串）：
# SQL：排除存在相符資料的情況，例如重疊訂單或房務排程：NOT EXISTS (。
# SQL：選出查詢需要的欄位或運算結果：SELECT 1 FROM public.reservations b。
# SQL：篩選符合條件的資料列：WHERE b.room_id = r.room_id。
# SQL：排除已取消的訂單，已取消的房間不應繼續占用這段日期。
# SQL：既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
# SQL：既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
# SQL：排除存在相符資料的情況，例如重疊訂單或房務排程：AND NOT EXISTS (。
# SQL：選出查詢需要的欄位或運算結果：SELECT 1 FROM public.room_schedules sc。
# SQL：篩選符合條件的資料列：WHERE sc.room_id = r.room_id。
# SQL：既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
# SQL：既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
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


# 從房號等資料整理樓層，供即時房況畫面使用。
def _attach_floor(row: dict | None) -> dict | None:
    # 檢查條件是否成立：row and "room_number" in row and "floor" not in row。
    if row and "room_number" in row and "floor" not in row:
        # 設定 row["floor"]：RoomFloor.from_room_number(row["room_number"]).label。
        row["floor"] = RoomFloor.from_room_number(row["room_number"]).label
    # 將結果回傳給呼叫端：該筆資料。
    return row


# 所有 SQL 查詢集中在 Repository，前端不直接存取資料庫。
class PostgresRoomCatalogRepo:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """房型詳情、設施（M:N）、空房搜尋與即時房態查詢 Repository。"""

    # 利用房型相關查詢取得清單。
    def list_room_types_detail(self) -> list[dict]:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：database() as conn。
        with database() as conn:
            # 將結果回傳給呼叫端：conn.execute("SELECT * FROM public.v_room_type_detail").fetchall()。
            return conn.execute("SELECT * FROM public.v_room_type_detail").fetchall()

    # 依 ID 查單一房型的詳細資料。
    def get_room_type_detail(self, type_id: int) -> dict | None:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：database() as conn。
        with database() as conn:
            # 依參數執行 SQL，取得 房型資料；SQL 的資料值由參數傳入。
            rt = conn.execute(
                # 提供這一步所需的參數、值或運算式："SELECT * FROM public.v_room_type_detail WHERE type_id = %s",。
                "SELECT * FROM public.v_room_type_detail WHERE type_id = %s",
                # 提供這一步所需的參數、值或運算式：(type_id,),。
                (type_id,),
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
            # 檢查條件是否成立：not rt。
            if not rt:
                # 將結果回傳給呼叫端：None。
                return None
            # 查詢實際的住宿評價。
            reviews = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT v.rating, v.comment,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：to_char(v.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD') AS review_date。
                # SQL：指定資料來源：FROM public.reviews v。
                # SQL：依後面的關聯條件連接資料表：JOIN public.reservations b USING (reservation_id)。
                # SQL：依後面的關聯條件連接資料表：JOIN public.rooms r USING (room_id)。
                # SQL：篩選符合條件的資料列：WHERE r.type_id = %s。
                # SQL：指定結果的排序方式：ORDER BY v.created_at DESC, v.review_id DESC。
                """
                SELECT v.rating, v.comment,
                       to_char(v.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD') AS review_date
                FROM public.reviews v
                JOIN public.reservations b USING (reservation_id)
                JOIN public.rooms r USING (room_id)
                WHERE r.type_id = %s
                ORDER BY v.created_at DESC, v.review_id DESC
                """,
                # 提供這一步所需的參數、值或運算式：(type_id,),。
                (type_id,),
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()
            # 找出指定房型接下來的房況資料。
            upcoming_blocks = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT r.room_number, sc.block_type,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：sc.start_date::text AS start_date,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：sc.end_date::text AS end_date,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：sc.reason。
                # SQL：指定資料來源：FROM public.room_schedules sc。
                # SQL：依後面的關聯條件連接資料表：JOIN public.rooms r USING (room_id)。
                # SQL：篩選符合條件的資料列：WHERE r.type_id = %s。
                # SQL：再加一個必須同時成立的篩選條件：AND sc.end_date > (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date。
                # SQL：指定結果的排序方式：ORDER BY sc.start_date, r.room_number。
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
                # 提供這一步所需的參數、值或運算式：(type_id,),。
                (type_id,),
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()
            # 設定 rt["reviews"]：reviews。
            rt["reviews"] = reviews
            # 設定 rt["upcoming_blocks"]：upcoming_blocks。
            rt["upcoming_blocks"] = upcoming_blocks
            # 將結果回傳給呼叫端：房型資料。
            return rt

    # 依日期、人數和預算查詢可用房型。
    def search_available_room_types(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 定義或提供這項欄位／參數：period: StayPeriod,。
        period: StayPeriod,
        # 定義或提供這項欄位／參數：guests: int,。
        guests: int,
        # 設定 每晚預算上限：None。
        nightly_budget: Decimal | None = None,
        # 設定 總預算：None。
        total_budget: Decimal | None = None,
    # 提供這一步所需的參數、值或運算式：) -> list[dict]:。
    ) -> list[dict]:
        # 透過唯讀連線執行查詢，不修改資料。
        with database() as conn:
            # 將結果回傳給呼叫端：conn.execute(。
            return conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT f.type_id, f.type_name, f.description, f.capacity, f.base_price,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：f.area_sqm, f.bed_config, f.floor_range, f.window_view, f.lighting_note,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：f.nights, f.total_price, f.available_count, f.available_room_numbers,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：f.average_rating, f.review_count,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：d.detailed_intro, d.amenities, d.amenity_names。
                # SQL：指定資料來源：FROM public.fn_get_available_rooms(。
                # SQL：指定此查詢／程序需要的欄位、運算或值：%(arrival)s, %(departure)s, %(guests)s, %(nightly)s, %(total)s。
                # SQL：指定此查詢／程序需要的欄位、運算或值：) f。
                # SQL：依後面的關聯條件連接資料表：JOIN public.v_room_type_detail d ON d.type_id = f.type_id。
                # SQL：指定結果的排序方式：ORDER BY f.base_price, f.type_id。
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
                # 提供這一步所需的參數、值或運算式：{。
                {
                    # 在回傳／設定資料中放入 入住日。
                    "arrival": period.check_in,
                    # 在回傳／設定資料中放入 退房日。
                    "departure": period.check_out,
                    # 在回傳／設定資料中放入 入住人數。
                    "guests": guests,
                    # 在回傳／設定資料中放入 nightly。
                    "nightly": nightly_budget,
                    # 在回傳／設定資料中放入 total。
                    "total": total_budget,
                },
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()

    # 原條件沒有結果時，依規則放寬限制尋找替代房型。
    def search_available_alternatives(self, period: StayPeriod, guests: int) -> list[dict]:
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """嚴格預算 0 筆時回傳符合人數與日期之全部可訂房型；若仍空再回傳當期全部空房。"""
        # 設定 查詢資料列：self.search_available_room_types(period, guests, None, None)。
        rows = self.search_available_room_types(period, guests, None, None)
        # 檢查條件是否成立：查詢資料列。
        if rows:
            # 將結果回傳給呼叫端：查詢資料列。
            return rows
        # 將結果回傳給呼叫端：self.search_available_room_types(period, 1, None, None)。
        return self.search_available_room_types(period, 1, None, None)

    # 依房型查出符合住宿日期的實體空房。
    def list_available_rooms_for_type(self, type_id: int, period: StayPeriod) -> list[dict]:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：database() as conn。
        with database() as conn:
            # 依參數執行 SQL，取得 查詢資料列；SQL 的資料值由參數傳入。
            rows = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT r.room_id, r.room_number, left(r.room_number, 1) || 'F' AS floor。
                # SQL：指定資料來源：FROM public.rooms r。
                # SQL：篩選符合條件的資料列：WHERE r.type_id = %(type_id)s。
                # SQL：再加一個必須同時成立的篩選條件：AND r.is_active = TRUE。
                # SQL：再加一個必須同時成立的篩選條件：AND """。
                """
                SELECT r.room_id, r.room_number, left(r.room_number, 1) || 'F' AS floor
                FROM public.rooms r
                WHERE r.type_id = %(type_id)s
                  AND r.is_active = TRUE
                  AND """ + DOUBLE_NO_OVERLAP + """
                ORDER BY r.room_number
                """,
                # 提供這一步所需的參數、值或運算式：{。
                {
                    # 在回傳／設定資料中放入 房型 ID。
                    "type_id": type_id,
                    # 在回傳／設定資料中放入 入住日。
                    "arrival": period.check_in,
                    # 在回傳／設定資料中放入 退房日。
                    "departure": period.check_out,
                },
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()
            # 將結果回傳給呼叫端：查詢資料列。
            return rows

    # 完整房態需要把實體房間與日期區間一起整理。
    def get_room_rack(self, period: StayPeriod) -> dict:
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """CQRS 唯讀查詢（Agoda/Booking 風格）：零商業營收，全為旅客友善指標。"""
        # 設定 查詢參數：{"arrival": period.check_in, "departure": period.check_out}。
        params = {"arrival": period.check_in, "departure": period.check_out}
        # 進入受管理的資源／交易區塊，離開時由它處理清理：database() as conn。
        with database() as conn:
            # 真正的房態由資料庫中的房間及重疊訂單計算。
            rack_rows = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT r.room_id,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：r.room_number,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：left(r.room_number, 1) || 'F' AS floor,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.type_id,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.type_name,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.capacity,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.base_price,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.area_sqm,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.window_view,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：r.is_active,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：b.reservation_id,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_in_date::text AS check_in_date,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_out_date::text AS check_out_date,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：s.block_type,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：s.start_date::text AS block_start_date,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：s.end_date::text AS block_end_date,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：s.reason AS block_reason,。
                # SQL：依條件決定使用哪個值：CASE。
                # SQL：指定 CASE 的分支條件：WHEN NOT r.is_active THEN 'Inactive'。
                # SQL：指定 CASE 的分支條件：WHEN s.schedule_id IS NOT NULL THEN s.block_type。
                # SQL：指定 CASE 的分支條件：WHEN b.reservation_id IS NOT NULL THEN 'Occupied'。
                # SQL：處理前面條件均不成立的情況：ELSE 'Available'。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：END AS effective_status。
                # SQL：指定資料來源：FROM public.rooms r。
                # SQL：依後面的關聯條件連接資料表：JOIN public.room_types t ON t.type_id = r.type_id。
                # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN LATERAL (。
                # SQL：選出查詢需要的欄位或運算結果：SELECT sc.schedule_id, sc.block_type, sc.start_date, sc.end_date, sc.reason。
                # SQL：指定資料來源：FROM public.room_schedules sc。
                # SQL：篩選符合條件的資料列：WHERE sc.room_id = r.room_id。
                # SQL：既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
                # SQL：既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
                # SQL：指定結果的排序方式：ORDER BY sc.start_date ASC。
                # SQL：限制最多回傳的資料筆數：LIMIT 1。
                # SQL：指定此查詢／程序需要的欄位、運算或值：) s ON TRUE。
                # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN LATERAL (。
                # SQL：選出查詢需要的欄位或運算結果：SELECT res.reservation_id, res.check_in_date, res.check_out_date。
                # SQL：指定資料來源：FROM public.reservations res。
                # SQL：篩選符合條件的資料列：WHERE res.room_id = r.room_id。
                # SQL：排除已取消的訂單，已取消的房間不應繼續占用這段日期。
                # SQL：既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
                # SQL：既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
                # SQL：指定結果的排序方式：ORDER BY res.check_in_date ASC。
                # SQL：限制最多回傳的資料筆數：LIMIT 1。
                # SQL：指定此查詢／程序需要的欄位、運算或值：) b ON TRUE。
                # SQL：指定結果的排序方式：ORDER BY r.room_number。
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
                # 提供 查詢參數 這項匯入名稱、參數或資料值。
                params,
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()

            # 旅客公開聚合指標（COUNT / SUM / MIN / MAX / AVG）— 絕不含商業營收！
            # 彙整房間數、金額和統計數值給管理畫面。
            guest_kpis = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT COUNT(*) AS total_rooms,。
                # SQL：計算聚合結果：SUM(t.capacity) AS total_capacity,。
                # SQL：計算聚合結果：MIN(t.base_price) AS min_price,。
                # SQL：計算聚合結果：MAX(t.base_price) AS max_price,。
                # SQL：計算聚合結果：ROUND(AVG(t.base_price), 0) AS avg_price。
                # SQL：指定資料來源：FROM public.rooms r。
                # SQL：依後面的關聯條件連接資料表：JOIN public.room_types t ON t.type_id = r.type_id。
                # SQL：篩選符合條件的資料列：WHERE r.is_active = TRUE。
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
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()

            # HAVING 查詢 1：高評價房型排行（至少 3 則評價且平均 >= 4.0）
            # 評價相關統計按房型分組，再依條件篩選。
            top_rated = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT t.type_id,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.type_name,。
                # SQL：計算聚合結果：COUNT(v.review_id) AS review_count,。
                # SQL：計算聚合結果：ROUND(AVG(v.rating), 2)::float AS average_rating。
                # SQL：指定資料來源：FROM public.room_types t。
                # SQL：依後面的關聯條件連接資料表：JOIN public.rooms r ON r.type_id = t.type_id。
                # SQL：依後面的關聯條件連接資料表：JOIN public.reservations b ON b.room_id = r.room_id。
                # SQL：依後面的關聯條件連接資料表：JOIN public.reviews v ON v.reservation_id = b.reservation_id。
                # SQL：依指定欄位分組，供聚合函式統計：GROUP BY t.type_id, t.type_name。
                # SQL：分組後篩選符合聚合條件的群組：HAVING COUNT(v.review_id) >= 3 AND AVG(v.rating) >= 4.0。
                # SQL：指定結果的排序方式：ORDER BY average_rating DESC, review_count DESC, t.type_id。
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
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()

            # HAVING 查詢 2：所選區間尚有可訂空房之樓層統計
            # 使用 CTE 分段整理樓層和空房資訊，讓 SQL 較容易閱讀。
            floors_available = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：利用 CTE 拆分查詢，讓後面可引用中間結果：WITH status_cte AS (。
                # SQL：選出查詢需要的欄位或運算結果：SELECT left(r.room_number, 1) || 'F' AS floor,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：r.room_id,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：(。
                # SQL：指定此查詢／程序需要的欄位、運算或值：r.is_active。
                # SQL：排除存在相符資料的情況，例如重疊訂單或房務排程：AND NOT EXISTS (。
                # SQL：選出查詢需要的欄位或運算結果：SELECT 1 FROM public.room_schedules sc。
                # SQL：篩選符合條件的資料列：WHERE sc.room_id = r.room_id。
                # SQL：既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
                # SQL：既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
                # SQL：排除存在相符資料的情況，例如重疊訂單或房務排程：AND NOT EXISTS (。
                # SQL：選出查詢需要的欄位或運算結果：SELECT 1 FROM public.reservations b。
                # SQL：篩選符合條件的資料列：WHERE b.room_id = r.room_id。
                # SQL：排除已取消的訂單，已取消的房間不應繼續占用這段日期。
                # SQL：既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
                # SQL：既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：) AS is_available。
                # SQL：指定資料來源：FROM public.rooms r。
                # SQL：選出查詢需要的欄位或運算結果：SELECT floor,。
                # SQL：計算聚合結果：COUNT(*) AS total_rooms,。
                # SQL：計算聚合結果：COUNT(*) FILTER (WHERE is_available) AS available_rooms。
                # SQL：指定資料來源：FROM status_cte。
                # SQL：依指定欄位分組，供聚合函式統計：GROUP BY floor。
                # SQL：分組後篩選符合聚合條件的群組：HAVING COUNT(*) FILTER (WHERE is_available) >= 1。
                # SQL：指定結果的排序方式：ORDER BY floor。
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
                # 提供 查詢參數 這項匯入名稱、參數或資料值。
                params,
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()

        # 設定 pivot_map：{}。
        pivot_map: dict[tuple, dict] = {}
        # 設定 available_total：0。
        available_total = 0
        # 設定 available_capacity：0。
        available_capacity = 0
        # 將房間依狀態做統計。
        for row in rack_rows:
            # 檢查條件是否成立：row["effective_status"] == "Available"。
            if row["effective_status"] == "Available":
                # 更新 available_total 的累計值或組合值：1。
                available_total += 1
                # 更新 available_capacity 的累計值或組合值：int(row["capacity"])。
                available_capacity += int(row["capacity"])
            # 設定 識別鍵：(row["floor"], row["type_id"], row["type_name"], row["base_price"], row["capacity"])。
            key = (row["floor"], row["type_id"], row["type_name"], row["base_price"], row["capacity"])
            # 設定 item：pivot_map.setdefault(。
            item = pivot_map.setdefault(
                # 提供 識別鍵 這項匯入名稱、參數或資料值。
                key,
                # 提供這一步所需的參數、值或運算式：{。
                {
                    # 在回傳／設定資料中放入 樓層。
                    "floor": row["floor"],
                    # 在回傳／設定資料中放入 房型 ID。
                    "type_id": row["type_id"],
                    # 在回傳／設定資料中放入 房型名稱。
                    "type_name": row["type_name"],
                    # 在回傳／設定資料中放入 每晚房價。
                    "base_price": row["base_price"],
                    # 在回傳／設定資料中放入 可容納人數。
                    "capacity": row["capacity"],
                    # 在回傳／設定資料中放入 total_rooms。
                    "total_rooms": 0,
                    # 在回傳／設定資料中放入 available_rooms。
                    "available_rooms": 0,
                    # 在回傳／設定資料中放入 occupied_rooms。
                    "occupied_rooms": 0,
                    # 在回傳／設定資料中放入 cleaning_rooms。
                    "cleaning_rooms": 0,
                    # 在回傳／設定資料中放入 maintenance_rooms。
                    "maintenance_rooms": 0,
                },
            )
            # 更新 item["total_rooms"] 的累計值或組合值：1。
            item["total_rooms"] += 1
            # 設定 st：row["effective_status"]。
            st = row["effective_status"]
            # 整理交叉表所需的資料格式。
            if st == "Available":
                # 更新 item["available_rooms"] 的累計值或組合值：1。
                item["available_rooms"] += 1
            # 前一個條件不成立時，繼續檢查：st == "Occupied"。
            elif st == "Occupied":
                # 更新 item["occupied_rooms"] 的累計值或組合值：1。
                item["occupied_rooms"] += 1
            # 前一個條件不成立時，繼續檢查：st == "Cleaning"。
            elif st == "Cleaning":
                # 更新 item["cleaning_rooms"] 的累計值或組合值：1。
                item["cleaning_rooms"] += 1
            # 前一個條件不成立時，繼續檢查：st == "Maintenance"。
            elif st == "Maintenance":
                # 更新 item["maintenance_rooms"] 的累計值或組合值：1。
                item["maintenance_rooms"] += 1

        # 設定 room_pivot：sorted(pivot_map.values(), key=lambda x: (x["floor"], x["base_price"], x["type_id"]))。
        room_pivot = sorted(pivot_map.values(), key=lambda x: (x["floor"], x["base_price"], x["type_id"]))
        # 設定 bookable：period.check_in >= taipei_today()。
        bookable = period.check_in >= taipei_today()

        # 將多份查詢結果組成前端可使用的房況資料。
        return {
            # 在回傳／設定資料中放入 period。
            "period": {
                # 在回傳／設定資料中放入 入住日。
                "check_in": period.check_in.isoformat(),
                # 在回傳／設定資料中放入 退房日。
                "check_out": period.check_out.isoformat(),
                # 在回傳／設定資料中放入 住宿晚數。
                "nights": period.nights,
                # 在回傳／設定資料中放入 bookable。
                "bookable": bookable,
            },
            # 在回傳／設定資料中放入 摘要。
            "summary": {
                # 在回傳／設定資料中放入 total_rooms。
                "total_rooms": int(guest_kpis["total_rooms"] or 0),
                # 在回傳／設定資料中放入 available_rooms。
                "available_rooms": available_total,
                # 在回傳／設定資料中放入 available_capacity。
                "available_capacity": available_capacity,
                # 在回傳／設定資料中放入 total_capacity。
                "total_capacity": int(guest_kpis["total_capacity"] or 0),
                # 在回傳／設定資料中放入 min_price。
                "min_price": guest_kpis["min_price"] or 0,
                # 在回傳／設定資料中放入 max_price。
                "max_price": guest_kpis["max_price"] or 0,
                # 在回傳／設定資料中放入 avg_price。
                "avg_price": guest_kpis["avg_price"] or 0,
            },
            # 在回傳／設定資料中放入 floors_with_availability。
            "floors_with_availability": floors_available,
            # 在回傳／設定資料中放入 top_rated_types。
            "top_rated_types": top_rated,
            # 在回傳／設定資料中放入 room_pivot。
            "room_pivot": room_pivot,
            # 在回傳／設定資料中放入 room_rack。
            "room_rack": rack_rows,
        }


# 此 Repository 負責正式訂房及訂單管理。
class PostgresReservationRepo:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """訂房建立、鎖房（防改價）、防帳號接管、查單、取消與刪除 Repository。"""

    # 房價和容量由資料庫重新讀取，不信任前端傳入的金額。
    def _read_type_and_price(self, conn, type_id: int, period: StayPeriod, guests: int) -> dict:
        # 依參數執行 SQL，取得 房型資料；SQL 的資料值由參數傳入。
        rt = conn.execute(
            # 設定 "SELECT type_id, type_name, base_price, capacity FROM public.room_types WHERE type_id：%s"。
            "SELECT type_id, type_name, base_price, capacity FROM public.room_types WHERE type_id = %s",
            # 提供這一步所需的參數、值或運算式：(type_id,),。
            (type_id,),
        # 提供這一步所需的參數、值或運算式：).fetchone()。
        ).fetchone()
        # 檢查條件是否成立：not rt or guests > rt["capacity"]。
        if not rt or guests > rt["capacity"]:
            # 拋出例外，中止目前流程：DomainError("房型不存在或入住人數超過房型容量。")。
            raise DomainError("房型不存在或入住人數超過房型容量。")
        # 設定 total：Money.twd(rt["base_price"] * period.nights).amount。
        total = Money.twd(rt["base_price"] * period.nights).amount
        # 將結果回傳給呼叫端：dict(rt, total_price=total)。
        return dict(rt, total_price=total)

    # 有指定房間時，先嘗試鎖住該房間的資料列。
    def _lock_preferred_room(self, conn, type_id: int, preferred_room_id: int, period: StayPeriod) -> dict:
        # 紅隊 P0-2：強制驗證 room_id 屬於指定 type_id，徹底封死低價偷訂總統套房漏洞！
        # 依參數執行 SQL，取得 房間；SQL 的資料值由參數傳入。
        room = conn.execute(
            # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
            # 下方 SQL 的各個條件說明（保留原查詢字串）：
            # SQL：選出查詢需要的欄位或運算結果：SELECT r.room_id, r.room_number, r.type_id, r.is_active。
            # SQL：指定資料來源：FROM public.rooms r。
            # SQL：篩選符合條件的資料列：WHERE r.room_id = %s AND r.type_id = %s AND r.is_active = TRUE。
            # SQL：取得房間或訂單資料列的排他鎖，其他要鎖相同資料列的交易必須等待；提交或回滾後才釋放。
            """
            SELECT r.room_id, r.room_number, r.type_id, r.is_active
            FROM public.rooms r
            WHERE r.room_id = %s AND r.type_id = %s AND r.is_active = TRUE
            FOR UPDATE OF r
            """,
            # 提供這一步所需的參數、值或運算式：(preferred_room_id, type_id),。
            (preferred_room_id, type_id),
        # 提供這一步所需的參數、值或運算式：).fetchone()。
        ).fetchone()
        # 檢查條件是否成立：not room。
        if not room:
            # 拋出例外，中止目前流程：DomainError("所選房號不存在或不屬於此房型，請重新選擇。")。
            raise DomainError("所選房號不存在或不屬於此房型，請重新選擇。")

        # 取得鎖後必須另做一次空房檢查，讀取最新已提交的訂單。
        ok = conn.execute(
            # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
            # 下方 SQL 的各個條件說明（保留原查詢字串）：
            # SQL：選出查詢需要的欄位或運算結果：SELECT 1 FROM public.rooms r。
            # SQL：篩選符合條件的資料列：WHERE r.room_id = %(room_id)s AND """。
            """
            SELECT 1 FROM public.rooms r
            WHERE r.room_id = %(room_id)s AND """ + DOUBLE_NO_OVERLAP,
            # 提供這一步所需的參數、值或運算式：{"room_id": preferred_room_id, "arrival": period.check_in, "departure": period.check_…。
            {"room_id": preferred_room_id, "arrival": period.check_in, "departure": period.check_out},
        # 提供這一步所需的參數、值或運算式：).fetchone()。
        ).fetchone()
        # 指定房間無法使用時，整理可供選擇的替代房間。
        if not ok:
            # 依參數執行 SQL，取得 alternatives；SQL 的資料值由參數傳入。
            alternatives = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT r.room_id, r.room_number, left(r.room_number, 1) || 'F' AS floor。
                # SQL：指定資料來源：FROM public.rooms r。
                # SQL：篩選符合條件的資料列：WHERE r.type_id = %(type_id)s AND r.is_active = TRUE。
                # SQL：再加一個必須同時成立的篩選條件：AND """。
                """
                SELECT r.room_id, r.room_number, left(r.room_number, 1) || 'F' AS floor
                FROM public.rooms r
                WHERE r.type_id = %(type_id)s AND r.is_active = TRUE
                  AND """ + DOUBLE_NO_OVERLAP + """
                ORDER BY r.room_number
                """,
                # 提供這一步所需的參數、值或運算式：{"type_id": type_id, "arrival": period.check_in, "departure": period.check_out},。
                {"type_id": type_id, "arrival": period.check_in, "departure": period.check_out},
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()
            # 拋出例外，中止目前流程：ConflictError(。
            raise ConflictError(
                f"{room['room_number']} 號房於所選日期剛被預訂或排有維護，請改選其他空房。",
                # 設定 送出資料：{"available_alternatives": alternatives}。
                payload={"available_alternatives": alternatives},
            )
        # 將結果回傳給呼叫端：房間。
        return room

    # 未指定房間時，由後端找出符合條件的候選房間。
    def _allocate_any_room(self, conn, type_id: int, period: StayPeriod) -> dict | None:
        # 設定 after：0。
        after = 0
        # 設定 查詢參數：{"type_id": type_id, "arrival": period.check_in, "departure": period.check_out}。
        params = {"type_id": type_id, "arrival": period.check_in, "departure": period.check_out}
        # 逐一嘗試候選房間；由 SQL 的列鎖處理同時訂房的競爭。
        while True:
            # 依參數執行 SQL，取得 candidate；SQL 的資料值由參數傳入。
            candidate = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT r.room_id, r.room_number。
                # SQL：指定資料來源：FROM public.rooms r。
                # SQL：篩選符合條件的資料列：WHERE r.type_id = %(type_id)s AND r.is_active = TRUE。
                # SQL：再加一個必須同時成立的篩選條件：AND r.room_id > %(after)s AND """。
                """
                SELECT r.room_id, r.room_number
                FROM public.rooms r
                WHERE r.type_id = %(type_id)s AND r.is_active = TRUE
                  AND r.room_id > %(after)s AND """ + DOUBLE_NO_OVERLAP + """
                ORDER BY r.room_id
                LIMIT 1 FOR UPDATE OF r
                """,
                # 呼叫 dict，執行這一步操作。
                dict(params, after=after),
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
            # 檢查條件是否成立：not candidate。
            if not candidate:
                # 將結果回傳給呼叫端：None。
                return None
            # 設定 after：candidate["room_id"]。
            after = candidate["room_id"]
            # 鎖定之後再次檢查區間是否重疊，避免同一房被訂兩次。
            if conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT 1 FROM public.rooms r。
                # SQL：篩選符合條件的資料列：WHERE r.room_id = %(room_id)s AND """。
                """
                SELECT 1 FROM public.rooms r
                WHERE r.room_id = %(room_id)s AND """ + DOUBLE_NO_OVERLAP,
                # 呼叫 dict，執行這一步操作。
                dict(params, room_id=after),
            # 提供這一步所需的參數、值或運算式：).fetchone():。
            ).fetchone():
                # 將結果回傳給呼叫端：candidate。
                return candidate

    # 先找客人是否存在，再視情況建立或更新客人資料。
    def _upsert_guest_safe(self, conn, guest_info: dict) -> dict:
        # 設定 電子郵件：guest_info["email"]。
        email: EmailAddress = guest_info["email"]
        # 設定 電話：guest_info["phone"]。
        phone: PhoneNumber = guest_info["phone"]
        # 交易級 advisory lock 避免同信箱併發註冊撞唯一約束
        # 使用交易層的 advisory lock 避免同一 Email 同時建立客資。
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (email.value,))
        # 依參數執行 SQL，取得 existing；SQL 的資料值由參數傳入。
        existing = conn.execute(
            # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
            # 下方 SQL 的各個條件說明（保留原查詢字串）：
            # SQL：選出查詢需要的欄位或運算結果：SELECT guest_id, phone FROM public.guests。
            # SQL：篩選符合條件的資料列：WHERE lower(email) = %s。
            # SQL：指定結果的排序方式：ORDER BY guest_id。
            # SQL：取得房間或訂單資料列的排他鎖，其他要鎖相同資料列的交易必須等待；提交或回滾後才釋放。
            """
            SELECT guest_id, phone FROM public.guests
            WHERE lower(email) = %s
            ORDER BY guest_id
            LIMIT 1 FOR UPDATE
            """,
            # 提供這一步所需的參數、值或運算式：(email.value,),。
            (email.value,),
        # 提供這一步所需的參數、值或運算式：).fetchone()。
        ).fetchone()
        # 找到既有客人時，依規則處理資料。
        if existing:
            # 紅隊 P0-1：嚴禁未認證下單覆寫他人電話（防帳號接管）！
            # 呼叫 assert_guest_phone_matches，執行這一步操作。
            assert_guest_phone_matches(existing["phone"], phone)
            # 透過資料庫連線執行 SQL 指令。
            conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：更新符合條件的既有資料：UPDATE public.guests。
                # SQL：設定欄位或目前連線的執行環境：SET last_name = %s, first_name = %s。
                # SQL：篩選符合條件的資料列：WHERE guest_id = %s。
                """
                UPDATE public.guests
                SET last_name = %s, first_name = %s
                WHERE guest_id = %s
                """,
                # 提供這一步所需的參數、值或運算式：(guest_info["last_name"], guest_info["first_name"], existing["guest_id"]),。
                (guest_info["last_name"], guest_info["first_name"], existing["guest_id"]),
            )
            # 將結果回傳給呼叫端：existing。
            return existing
        # 新增客人後直接取回資料庫產生的識別資訊。
        return conn.execute(
            # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
            # 下方 SQL 的各個條件說明（保留原查詢字串）：
            # SQL：新增資料到指定資料表：INSERT INTO public.guests (last_name, first_name, email, phone)。
            # SQL：列出要新增或比對的實際資料值：VALUES (%s, %s, %s, %s)。
            # SQL：異動完成時直接回傳指定欄位：RETURNING guest_id。
            """
            INSERT INTO public.guests (last_name, first_name, email, phone)
            VALUES (%s, %s, %s, %s)
            RETURNING guest_id
            """,
            # 提供這一步所需的參數、值或運算式：(guest_info["last_name"], guest_info["first_name"], email.value, phone.raw),。
            (guest_info["last_name"], guest_info["first_name"], email.value, phone.raw),
        # 提供這一步所需的參數、值或運算式：).fetchone()。
        ).fetchone()

    # 正式訂房的所有寫入操作應在同一筆交易內完成。
    def create_reservation(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 提供這一步所需的參數、值或運算式：*,。
        *,
        # 定義或提供這項欄位／參數：type_id: int,。
        type_id: int,
        # 定義或提供這項欄位／參數：period: StayPeriod,。
        period: StayPeriod,
        # 定義或提供這項欄位／參數：guests: int,。
        guests: int,
        # 定義或提供這項欄位／參數：guest_info: dict,。
        guest_info: dict,
        # 設定 preferred_room_id：None。
        preferred_room_id: int | None = None,
    # 提供這一步所需的參數、值或運算式：) -> dict:。
    ) -> dict:
        # 開始寫入交易，任何步驟失敗都不能只留下一半訂單。
        with write_database() as conn:
            # 讀取真實房型資料，確定容量與房價。
            room_type = self._read_type_and_price(conn, type_id, period, guests)
            # 根據有無指定房間，選擇對應的房間鎖定流程。
            if preferred_room_id is not None:
                # 設定 assigned：self._lock_preferred_room(conn, type_id, preferred_room_id, period)。
                assigned = self._lock_preferred_room(conn, type_id, preferred_room_id, period)
            # 前面條件不成立時，執行這個分支。
            else:
                # 設定 assigned：self._allocate_any_room(conn, type_id, period)。
                assigned = self._allocate_any_room(conn, type_id, period)
                # 檢查條件是否成立：not assigned。
                if not assigned:
                    # 拋出例外，中止目前流程：ConflictError("此房型在所選日期已無空房，請重新搜尋。")。
                    raise ConflictError("此房型在所選日期已無空房，請重新搜尋。")
            # 先取得客人 ID，才能建立包含外鍵的訂單。
            person = self._upsert_guest_safe(conn, guest_info)
            # 新增訂單，將客人、房間、日期和金額關聯在一起。
            order = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：新增資料到指定資料表：INSERT INTO public.reservations。
                # SQL：指定此查詢／程序需要的欄位、運算或值：(guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count)。
                # SQL：列出要新增或比對的實際資料值：VALUES (%s, %s, %s, %s, %s, 'Confirmed', %s)。
                # SQL：異動完成時直接回傳指定欄位：RETURNING reservation_id, status, total_price, created_at。
                """
                INSERT INTO public.reservations
                    (guest_id, room_id, check_in_date, check_out_date, total_price, status, guest_count)
                VALUES (%s, %s, %s, %s, %s, 'Confirmed', %s)
                RETURNING reservation_id, status, total_price, created_at
                """,
                # 提供這一步所需的參數、值或運算式：(。
                (
                    # 提供這一步所需的參數、值或運算式：person["guest_id"],。
                    person["guest_id"],
                    # 提供這一步所需的參數、值或運算式：assigned["room_id"],。
                    assigned["room_id"],
                    # 提供這一步所需的參數、值或運算式：period.check_in,。
                    period.check_in,
                    # 提供這一步所需的參數、值或運算式：period.check_out,。
                    period.check_out,
                    # 提供這一步所需的參數、值或運算式：room_type["total_price"],。
                    room_type["total_price"],
                    # 提供 入住人數 這項匯入名稱、參數或資料值。
                    guests,
                ),
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
            # 交易完成後回傳正式訂單資訊。
            return _attach_floor(
                # 呼叫 dict，執行這一步操作。
                dict(
                    # 提供 order 這項匯入名稱、參數或資料值。
                    order,
                    # 設定 房型 ID：房型 ID。
                    type_id=type_id,
                    # 設定 房型名稱：room_type["type_name"]。
                    type_name=room_type["type_name"],
                    # 設定 房間 ID：assigned["room_id"]。
                    room_id=assigned["room_id"],
                    # 設定 房號：assigned["room_number"]。
                    room_number=assigned["room_number"],
                    # 設定 入住日：period.check_in.isoformat()。
                    check_in=period.check_in.isoformat(),
                    # 設定 退房日：period.check_out.isoformat()。
                    check_out=period.check_out.isoformat(),
                    # 設定 入住人數：入住人數。
                    guests=guests,
                    # 設定 住宿晚數：period.nights。
                    nights=period.nights,
                    # 設定 每晚房價：room_type["base_price"]。
                    base_price=room_type["base_price"],
                )
            )

    # 依客人提供的資料查本人訂單。
    def lookup_guest_bookings(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 定義或提供這項欄位／參數：phone: PhoneNumber,。
        phone: PhoneNumber,
        # 設定 電子郵件：None。
        email: EmailAddress | None = None,
        # 設定 訂單 ID：None。
        reservation_id: int | None = None,
    # 提供這一步所需的參數、值或運算式：) -> list[dict]:。
    ) -> list[dict]:
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 使用唯讀連線查詢，不改動訂單。
        with database() as conn:
            # 知道訂單 ID 仍不夠，還要比對電話。
            if reservation_id is not None:
                # 依參數執行 SQL，取得 查詢資料列；SQL 的資料值由參數傳入。
                rows = conn.execute(
                    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                    # 下方 SQL 的各個條件說明（保留原查詢字串）：
                    # SQL：選出查詢需要的欄位或運算結果：SELECT b.reservation_id, b.status, b.total_price, b.guest_count,。
                    # SQL：指定此查詢／程序需要的欄位、運算或值：b.check_in_date, b.check_out_date,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_in_date::text AS check_in,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_out_date::text AS check_out,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：(b.check_out_date - b.check_in_date) AS nights,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：r.room_number, left(r.room_number, 1) || 'F' AS floor,。
                    # SQL：指定此查詢／程序需要的欄位、運算或值：t.type_id, t.type_name, t.base_price,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：(v.review_id IS NOT NULL) AS already_reviewed,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：to_char(b.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS booked_at,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：to_char(b.cancelled_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS cancelled…。
                    # SQL：指定資料來源：FROM public.reservations b。
                    # SQL：依後面的關聯條件連接資料表：JOIN public.guests g USING (guest_id)。
                    # SQL：依後面的關聯條件連接資料表：JOIN public.rooms r USING (room_id)。
                    # SQL：依後面的關聯條件連接資料表：JOIN public.room_types t USING (type_id)。
                    # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN public.reviews v USING (reservation_id)。
                    # SQL：篩選符合條件的資料列：WHERE b.reservation_id = %s。
                    # SQL：再加一個必須同時成立的篩選條件：AND public.fn_normalize_phone(g.phone) = %s。
                    # SQL：指定結果的排序方式：ORDER BY b.check_in_date DESC, b.reservation_id DESC。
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
                    # 提供這一步所需的參數、值或運算式：(reservation_id, phone.normalized),。
                    (reservation_id, phone.normalized),
                # 提供這一步所需的參數、值或運算式：).fetchall()。
                ).fetchall()
            # 也能依 Email 與電話組合查詢訂單。
            else:
                # 依參數執行 SQL，取得 查詢資料列；SQL 的資料值由參數傳入。
                rows = conn.execute(
                    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                    # 下方 SQL 的各個條件說明（保留原查詢字串）：
                    # SQL：選出查詢需要的欄位或運算結果：SELECT b.reservation_id, b.status, b.total_price, b.guest_count,。
                    # SQL：指定此查詢／程序需要的欄位、運算或值：b.check_in_date, b.check_out_date,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_in_date::text AS check_in,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_out_date::text AS check_out,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：(b.check_out_date - b.check_in_date) AS nights,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：r.room_number, left(r.room_number, 1) || 'F' AS floor,。
                    # SQL：指定此查詢／程序需要的欄位、運算或值：t.type_id, t.type_name, t.base_price,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：(v.review_id IS NOT NULL) AS already_reviewed,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：to_char(b.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS booked_at,。
                    # SQL：將此運算或欄位的結果命名，方便後續查詢引用：to_char(b.cancelled_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS cancelled…。
                    # SQL：指定資料來源：FROM public.reservations b。
                    # SQL：依後面的關聯條件連接資料表：JOIN public.guests g USING (guest_id)。
                    # SQL：依後面的關聯條件連接資料表：JOIN public.rooms r USING (room_id)。
                    # SQL：依後面的關聯條件連接資料表：JOIN public.room_types t USING (type_id)。
                    # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN public.reviews v USING (reservation_id)。
                    # SQL：篩選符合條件的資料列：WHERE lower(g.email) = %s。
                    # SQL：再加一個必須同時成立的篩選條件：AND public.fn_normalize_phone(g.phone) = %s。
                    # SQL：指定結果的排序方式：ORDER BY b.check_in_date DESC, b.reservation_id DESC。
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
                    # 提供這一步所需的參數、值或運算式：(email.value if email else "", phone.normalized),。
                    (email.value if email else "", phone.normalized),
                # 提供這一步所需的參數、值或運算式：).fetchall()。
                ).fetchall()

        # 把可取消、可刪除等資格一起回傳前端。
        for row in rows:
            # 設定 ci：row.pop("check_in_date")。
            ci = row.pop("check_in_date")
            # 設定 co：row.pop("check_out_date")。
            co = row.pop("check_out_date")
            # 設定 row["can_cancel"]：ReservationPolicy.can_cancel(row["status"], ci, today)。
            row["can_cancel"] = ReservationPolicy.can_cancel(row["status"], ci, today)
            # 設定 row["can_delete"]：ReservationPolicy.can_delete_permanently(row["status"])。
            row["can_delete"] = ReservationPolicy.can_delete_permanently(row["status"])
            # 設定 can_rev, _：ReservationPolicy.can_review(row["status"], co, today)。
            can_rev, _ = ReservationPolicy.can_review(row["status"], co, today)
            # 設定 row["can_review"]：can_rev and not row["already_reviewed"]。
            row["can_review"] = can_rev and not row["already_reviewed"]
        # 將結果回傳給呼叫端：查詢資料列。
        return rows

    # 先鎖住即將修改的訂單，再做身分與狀態檢查。
    def _authorize_locked_order(self, conn, reservation_id: int, phone: PhoneNumber | None, email: EmailAddress | None, session_authorized: bool) -> dict:
        # 依參數執行 SQL，取得 order；SQL 的資料值由參數傳入。
        order = conn.execute(
            # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
            # 下方 SQL 的各個條件說明（保留原查詢字串）：
            # SQL：選出查詢需要的欄位或運算結果：SELECT b.reservation_id, b.status, b.check_in_date, b.check_out_date,。
            # SQL：指定此查詢／程序需要的欄位、運算或值：g.email, g.phone。
            # SQL：指定資料來源：FROM public.reservations b。
            # SQL：依後面的關聯條件連接資料表：JOIN public.guests g USING (guest_id)。
            # SQL：篩選符合條件的資料列：WHERE b.reservation_id = %s。
            # SQL：取得房間或訂單資料列的排他鎖，其他要鎖相同資料列的交易必須等待；提交或回滾後才釋放。
            """
            SELECT b.reservation_id, b.status, b.check_in_date, b.check_out_date,
                   g.email, g.phone
            FROM public.reservations b
            JOIN public.guests g USING (guest_id)
            WHERE b.reservation_id = %s
            FOR UPDATE OF b
            """,
            # 提供這一步所需的參數、值或運算式：(reservation_id,),。
            (reservation_id,),
        # 提供這一步所需的參數、值或運算式：).fetchone()。
        ).fetchone()
        # 找不到訂單時回傳對應的錯誤。
        if not order:
            # 拋出例外，中止目前流程：DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=404)。
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=404)
        # 已有有效 Session 授權時，可依信任規則操作自己的訂單。
        if session_authorized:
            # 將結果回傳給呼叫端：order。
            return order
        # 沒有 Session 授權時仍須核對電話等身分資料。
        if phone is None:
            # 拋出例外，中止目前流程：DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)。
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
        # 嘗試執行這段可能發生錯誤的操作。
        try:
            # 設定 stored_phone：PhoneNumber.parse(order["phone"])。
            stored_phone = PhoneNumber.parse(order["phone"])
        # 遇到指定例外時執行錯誤處理：DomainError。
        except DomainError:
            # 拋出例外，中止目前流程：DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)。
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
        # 設定 phone_ok：stored_phone == phone。
        phone_ok = stored_phone == phone
        # 設定 email_ok：True if email is None else (email.value == (order["email"] or "").strip().lower())。
        email_ok = True if email is None else (email.value == (order["email"] or "").strip().lower())
        # 核對失敗就拒絕，不執行後續更新。
        if not (phone_ok and email_ok):
            # 拋出例外，中止目前流程：DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)。
            raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
        # 將結果回傳給呼叫端：order。
        return order

    # 取消訂單不代表刪除紀錄。
    def cancel_reservation(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 定義或提供這項欄位／參數：reservation_id: int,。
        reservation_id: int,
        # 提供這一步所需的參數、值或運算式：*,。
        *,
        # 設定 電話：None。
        phone: PhoneNumber | None = None,
        # 設定 電子郵件：None。
        email: EmailAddress | None = None,
        # 設定 session_authorized：False。
        session_authorized: bool = False,
    # 提供這一步所需的參數、值或運算式：) -> dict:。
    ) -> dict:
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 取消也由交易控制，避免其他操作同時更新相同訂單。
        with write_database() as conn:
            # 設定 order：self._authorize_locked_order(conn, reservation_id, phone, email, session_authorized)。
            order = self._authorize_locked_order(conn, reservation_id, phone, email, session_authorized)
            # 依領域政策判斷取消資格。
            if not ReservationPolicy.can_cancel(order["status"], order["check_in_date"], today):
                # 拋出例外，中止目前流程：ConflictError("僅限尚未入住（入住日須晚於今日）之有效訂房才可取消。")。
                raise ConflictError("僅限尚未入住（入住日須晚於今日）之有效訂房才可取消。")
            # 只更新訂單狀態，保留原本的歷史資料。
            updated = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：更新符合條件的既有資料：UPDATE public.reservations。
                # SQL：設定欄位或目前連線的執行環境：SET status = 'Cancelled', cancelled_at = statement_timestamp()。
                # SQL：篩選符合條件的資料列：WHERE reservation_id = %s。
                # SQL：異動完成時直接回傳指定欄位：RETURNING reservation_id, status。
                """
                UPDATE public.reservations
                SET status = 'Cancelled', cancelled_at = statement_timestamp()
                WHERE reservation_id = %s
                RETURNING reservation_id, status
                """,
                # 提供這一步所需的參數、值或運算式：(reservation_id,),。
                (reservation_id,),
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
            # 將結果回傳給呼叫端：updated。
            return updated

    # 刪除訂單是另一項獨立的操作。
    def delete_reservation(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 定義或提供這項欄位／參數：reservation_id: int,。
        reservation_id: int,
        # 提供這一步所需的參數、值或運算式：*,。
        *,
        # 設定 電話：None。
        phone: PhoneNumber | None = None,
        # 設定 電子郵件：None。
        email: EmailAddress | None = None,
        # 設定 session_authorized：False。
        session_authorized: bool = False,
    # 提供這一步所需的參數、值或運算式：) -> dict:。
    ) -> dict:
        # 在交易內取得訂單鎖並確認權限。
        with write_database() as conn:
            # 設定 order：self._authorize_locked_order(conn, reservation_id, phone, email, session_authorized)。
            order = self._authorize_locked_order(conn, reservation_id, phone, email, session_authorized)
            # 狀態符合刪除規則才允許真正刪除。
            if not ReservationPolicy.can_delete_permanently(order["status"]):
                # 拋出例外，中止目前流程：ConflictError("請先取消訂單後，再永久刪除已取消紀錄。")。
                raise ConflictError("請先取消訂單後，再永久刪除已取消紀錄。")
            # 符合條件後才執行 DELETE。
            deleted = conn.execute(
                # 設定 "DELETE FROM public.reservations WHERE reservation_id：%s RETURNING reservation_id"。
                "DELETE FROM public.reservations WHERE reservation_id = %s RETURNING reservation_id",
                # 提供這一步所需的參數、值或運算式：(reservation_id,),。
                (reservation_id,),
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
            # 將結果回傳給呼叫端：deleted。
            return deleted


# 評價 Repository 負責統計、查詢與寫入。
class PostgresReviewRepo:
    # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
    """公開評價彙總、一人多筆待評訂單查詢與多策略提交 Repository。"""

    # 計算公開評價所需的統計值。
    def summary(self) -> dict:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：database() as conn。
        with database() as conn:
            # 依房型集中計算評價資訊。
            rows = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT t.type_id, t.type_name,。
                # SQL：計算聚合結果：COUNT(v.review_id) AS review_count,。
                # SQL：計算聚合結果：ROUND(AVG(v.rating), 1)::float AS average_rating。
                # SQL：指定資料來源：FROM public.room_types t。
                # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN public.rooms r USING (type_id)。
                # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN public.reservations b USING (room_id)。
                # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN public.reviews v USING (reservation_id)。
                # SQL：依指定欄位分組，供聚合函式統計：GROUP BY t.type_id。
                # SQL：指定結果的排序方式：ORDER BY t.base_price, t.type_id。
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
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()
            # 整理整體的評價摘要。
            overall = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT COUNT(*) AS review_count,。
                # SQL：計算聚合結果：ROUND(AVG(rating), 1)::float AS average_rating。
                # SQL：指定資料來源：FROM public.reviews。
                """
                SELECT COUNT(*) AS review_count,
                       ROUND(AVG(rating), 1)::float AS average_rating
                FROM public.reviews
                """
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
        # 將結果回傳給呼叫端：{"overall": overall, "room_types": rows}。
        return {"overall": overall, "room_types": rows}

    # 對外顯示評價時不公開客人敏感身分資料。
    def list_public(self, type_id: int | None = None) -> list[dict]:
        # 進入受管理的資源／交易區塊，離開時由它處理清理：database() as conn。
        with database() as conn:
            # 將結果回傳給呼叫端：conn.execute(。
            return conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT t.type_id, t.type_name, v.rating, v.comment,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：to_char(v.created_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD') AS review_date。
                # SQL：指定資料來源：FROM public.reviews v。
                # SQL：依後面的關聯條件連接資料表：JOIN public.reservations b USING (reservation_id)。
                # SQL：依後面的關聯條件連接資料表：JOIN public.rooms r USING (room_id)。
                # SQL：依後面的關聯條件連接資料表：JOIN public.room_types t USING (type_id)。
                # SQL：篩選符合條件的資料列：WHERE (%s::integer IS NULL OR t.type_id = %s)。
                # SQL：指定結果的排序方式：ORDER BY v.created_at DESC, v.review_id DESC。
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
                # 提供這一步所需的參數、值或運算式：(type_id, type_id),。
                (type_id, type_id),
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()

    # 先查可用來驗證評價資格的訂單。
    def lookup_reviewable(self, phone: PhoneNumber, email: EmailAddress) -> list[dict]:
        # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
        """查詢該房客名下所有已完成住宿（30 天內），標記已評／待評供多筆選單挑選。"""
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 查詢資格本身不修改資料庫。
        with database() as conn:
            # 依參數執行 SQL，取得 查詢資料列；SQL 的資料值由參數傳入。
            rows = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT b.reservation_id, b.status,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_in_date::text AS check_in,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：b.check_out_date,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：b.check_out_date::text AS check_out,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：r.room_number, left(r.room_number, 1) || 'F' AS floor,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：t.type_name,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：(v.review_id IS NOT NULL) AS already_reviewed,。
                # SQL：將此運算或欄位的結果命名，方便後續查詢引用：v.rating AS my_rating。
                # SQL：指定資料來源：FROM public.reservations b。
                # SQL：依後面的關聯條件連接資料表：JOIN public.guests g USING (guest_id)。
                # SQL：依後面的關聯條件連接資料表：JOIN public.rooms r USING (room_id)。
                # SQL：依後面的關聯條件連接資料表：JOIN public.room_types t USING (type_id)。
                # SQL：關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN public.reviews v USING (reservation_id)。
                # SQL：篩選符合條件的資料列：WHERE lower(g.email) = %s。
                # SQL：再加一個必須同時成立的篩選條件：AND public.fn_normalize_phone(g.phone) = %s。
                # SQL：再加一個必須同時成立的篩選條件：AND b.status = 'Completed'。
                # SQL：指定結果的排序方式：ORDER BY b.check_out_date DESC, b.reservation_id DESC。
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
                # 提供這一步所需的參數、值或運算式：(email.value, phone.normalized),。
                (email.value, phone.normalized),
            # 提供這一步所需的參數、值或運算式：).fetchall()。
            ).fetchall()
        # 依訂單狀態和日期判定是否能留言。
        results = []
        # 逐一處理迴圈中的項目：row in rows。
        for row in rows:
            # 設定 co：row.pop("check_out_date")。
            co = row.pop("check_out_date")
            # 設定 days_since：(today - co).days。
            days_since = (today - co).days
            # 設定 row["expired"]：days_since > 30。
            row["expired"] = days_since > 30
            # 設定 row["can_submit"]：(not row["already_reviewed"]) and (0 <= days_since <= 30)。
            row["can_submit"] = (not row["already_reviewed"]) and (0 <= days_since <= 30)
            # 將這筆資料加入清單：results.append(row)。
            results.append(row)
        # 將結果回傳給呼叫端：results。
        return results

    # 正式寫入評價時，再做一次資格檢查。
    def submit_review(
        # 提供 目前物件 這項匯入名稱、參數或資料值。
        self,
        # 提供這一步所需的參數、值或運算式：*,。
        *,
        # 定義或提供這項欄位／參數：reservation_id: int,。
        reservation_id: int,
        # 定義或提供這項欄位／參數：rating: int,。
        rating: int,
        # 定義或提供這項欄位／參數：comment: str,。
        comment: str,
        # 提供 strategy 這項匯入名稱、參數或資料值。
        strategy,
        # 定義或提供這項欄位／參數：credentials: dict,。
        credentials: dict,
    # 提供這一步所需的參數、值或運算式：) -> dict:。
    ) -> dict:
        # 設定 今天日期：taipei_today()。
        today = taipei_today()
        # 開始評價寫入交易。
        with write_database() as conn:
            # 鎖住相關訂單，避免其他請求同時改變它的狀態。
            order = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：選出查詢需要的欄位或運算結果：SELECT b.reservation_id, b.created_at, b.status, b.check_out_date,。
                # SQL：指定此查詢／程序需要的欄位、運算或值：g.email, g.phone。
                # SQL：指定資料來源：FROM public.reservations b。
                # SQL：依後面的關聯條件連接資料表：JOIN public.guests g USING (guest_id)。
                # SQL：篩選符合條件的資料列：WHERE b.reservation_id = %s。
                # SQL：取得房間或訂單資料列的排他鎖，其他要鎖相同資料列的交易必須等待；提交或回滾後才釋放。
                """
                SELECT b.reservation_id, b.created_at, b.status, b.check_out_date,
                       g.email, g.phone
                FROM public.reservations b
                JOIN public.guests g USING (guest_id)
                WHERE b.reservation_id = %s
                FOR UPDATE OF b
                """,
                # 提供這一步所需的參數、值或運算式：(reservation_id,),。
                (reservation_id,),
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
            # 找不到相關訂單則不允許評價。
            if not order:
                # 拋出例外，中止目前流程：DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)。
                raise DomainError("找不到相符的訂房紀錄或驗證資訊不正確。", http_status=403)
            # 再次驗證客人身分及權限。
            ver = strategy.verify(order, credentials)
            # 檢查條件是否成立：not ver.ok。
            if not ver.ok:
                # 拋出例外，中止目前流程：DomainError(ver.reason, http_status=403)。
                raise DomainError(ver.reason, http_status=403)
            # 檢查住宿是否達到可評價狀態。
            can_rev, reason = ReservationPolicy.can_review(order["status"], order["check_out_date"], today)
            # 檢查條件是否成立：not can_rev。
            if not can_rev:
                # 設定 code：403 if "30 天" in reason else 409。
                code = 403 if "30 天" in reason else 409
                # 拋出例外，中止目前流程：DomainError(reason, http_status=code)。
                raise DomainError(reason, http_status=code)
            # 新增評價並處理重複資料衝突。
            inserted = conn.execute(
                # 這段是多行字串（可能是文件說明、SQL 或提示詞），保留原字串以免改變程式行為。
                # 下方 SQL 的各個條件說明（保留原查詢字串）：
                # SQL：新增資料到指定資料表：INSERT INTO public.reviews (reservation_id, rating, comment, created_at)。
                # SQL：列出要新增或比對的實際資料值：VALUES (%s, %s, %s, CURRENT_TIMESTAMP)。
                # SQL：指定新增資料遇到唯一值衝突時的處理方式：ON CONFLICT (reservation_id) DO NOTHING。
                # SQL：異動完成時直接回傳指定欄位：RETURNING review_id。
                """
                INSERT INTO public.reviews (reservation_id, rating, comment, created_at)
                VALUES (%s, %s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (reservation_id) DO NOTHING
                RETURNING review_id
                """,
                # 提供這一步所需的參數、值或運算式：(reservation_id, rating, comment),。
                (reservation_id, rating, comment),
            # 提供這一步所需的參數、值或運算式：).fetchone()。
            ).fetchone()
            # 同一訂單不能無限制地留下重複評價。
            if not inserted:
                # 拋出例外，中止目前流程：ConflictError("這筆訂房已提交過評價。")。
                raise ConflictError("這筆訂房已提交過評價。")
            # 將結果回傳給呼叫端：inserted。
            return inserted

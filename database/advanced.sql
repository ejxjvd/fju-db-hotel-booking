-- ============================================================================
-- 豪華訂房系統 V3.0 進階資料庫物件腳本（database/advanced.sql）
-- 相容版本：PostgreSQL 16 / 17 / 18（含 Azure Database for PostgreSQL）
-- 執行順序：schema.sql → seed.sql → advanced.sql → verify.sql
-- 設計重點：冪等可重複執行（Idempotent），涵蓋：
--   1. Phone 正規化函數索引 & Email 不分大小寫唯一函數索引
--   2. 複合部分索引（reservations & room_schedules 區間最佳化）
--   3. 雙跨表父鎖防死鎖 Trigger（統一先鎖 rooms.room_id FOR UPDATE）
--   4. 旅客友善公開 View（零商業營收：v_room_type_detail / v_room_rack_snapshot）
--   5. 空房判定函式 fn_get_available_rooms 與無 payments 依賴之雙 Stored Procedure
-- ============================================================================
BEGIN;

-- ----------------------------------------------------------------------------
-- 1. 電話正規化函式（供索引、查單與評價身分驗證共用）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.fn_normalize_phone(p_raw TEXT)
RETURNS TEXT
LANGUAGE sql
IMMUTABLE
STRICT
AS $$
    SELECT regexp_replace(
        regexp_replace(coalesce(p_raw, ''), '[^0-9]', '', 'g'),
        '^8869', '09'
    );
$$;

-- ----------------------------------------------------------------------------
-- 2. 索引最佳化（含函數唯一索引與複合部分索引）
-- ----------------------------------------------------------------------------
DO $$
BEGIN
    IF EXISTS (
        SELECT lower(email) FROM public.guests GROUP BY lower(email) HAVING COUNT(*) > 1
    ) THEN
        RAISE NOTICE '偵測到 guests 表有不分大小寫之重複 email，略過建立 idx_guests_email_lower_unique。';
    ELSE
        CREATE UNIQUE INDEX IF NOT EXISTS idx_guests_email_lower_unique
            ON public.guests (lower(email));
    END IF;
END;
$$;

CREATE INDEX IF NOT EXISTS idx_guests_phone_norm
    ON public.guests (public.fn_normalize_phone(phone));

CREATE INDEX IF NOT EXISTS idx_reservations_room_dates
    ON public.reservations (room_id, check_in_date, check_out_date)
    WHERE status <> 'Cancelled';

CREATE INDEX IF NOT EXISTS idx_room_schedules_room_dates
    ON public.room_schedules (room_id, start_date, end_date);

CREATE INDEX IF NOT EXISTS idx_reservations_guest_id
    ON public.reservations (guest_id);

CREATE INDEX IF NOT EXISTS idx_rooms_type_active
    ON public.rooms (type_id, is_active);

-- ----------------------------------------------------------------------------
-- 3. 公開檢視表（View）：零商業營收，專注旅客房型詳情與即時房態
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW public.v_room_type_detail AS
WITH amenity_agg AS (
    SELECT rta.type_id,
           json_agg(
               json_build_object(
                   'amenity_id', a.amenity_id,
                   'name', a.name,
                   'category', a.category,
                   'description', a.description
               ) ORDER BY a.category, a.amenity_id
           ) AS amenities,
           string_agg(a.name, '、' ORDER BY a.category, a.amenity_id) AS amenity_names
    FROM public.room_type_amenities rta
    JOIN public.amenities a ON a.amenity_id = rta.amenity_id
    GROUP BY rta.type_id
),
review_agg AS (
    SELECT r.type_id,
           COUNT(v.review_id) AS review_count,
           ROUND(AVG(v.rating), 1)::double precision AS average_rating
    FROM public.reviews v
    JOIN public.reservations b ON b.reservation_id = v.reservation_id
    JOIN public.rooms r ON r.room_id = b.room_id
    GROUP BY r.type_id
),
room_agg AS (
    SELECT type_id,
           COUNT(*) FILTER (WHERE is_active) AS total_rooms
    FROM public.rooms
    GROUP BY type_id
)
SELECT t.type_id,
       t.type_name,
       t.description,
       t.base_price,
       t.capacity,
       t.area_sqm,
       t.bed_config,
       t.floor_range,
       t.window_view,
       t.lighting_note,
       t.detailed_intro,
       COALESCE(rm.total_rooms, 0) AS total_rooms,
       COALESCE(am.amenities, '[]'::json) AS amenities,
       COALESCE(am.amenity_names, '') AS amenity_names,
       COALESCE(rv.review_count, 0) AS review_count,
       rv.average_rating
FROM public.room_types t
LEFT JOIN room_agg rm ON rm.type_id = t.type_id
LEFT JOIN amenity_agg am ON am.type_id = t.type_id
LEFT JOIN review_agg rv ON rv.type_id = t.type_id
ORDER BY t.base_price, t.type_id;

CREATE OR REPLACE VIEW public.v_room_rack_snapshot AS
WITH today_tz AS (
    SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date AS d
)
SELECT r.room_id,
       r.room_number,
       left(r.room_number, 1) || 'F' AS floor,
       t.type_id,
       t.type_name,
       t.capacity,
       t.base_price,
       r.is_active,
       CASE
           WHEN NOT r.is_active THEN 'Inactive'
           WHEN s.schedule_id IS NOT NULL THEN s.block_type
           WHEN b.reservation_id IS NOT NULL THEN 'Occupied'
           ELSE 'Available'
       END AS effective_status,
       b.reservation_id,
       b.check_in_date,
       b.check_out_date,
       s.schedule_id,
       s.start_date AS block_start_date,
       s.end_date AS block_end_date,
       s.reason AS block_reason
FROM public.rooms r
JOIN public.room_types t ON t.type_id = r.type_id
CROSS JOIN today_tz
LEFT JOIN LATERAL (
    SELECT sc.schedule_id, sc.block_type, sc.start_date, sc.end_date, sc.reason
    FROM public.room_schedules sc
    WHERE sc.room_id = r.room_id
      AND sc.start_date <= today_tz.d
      AND sc.end_date > today_tz.d
    ORDER BY sc.start_date DESC
    LIMIT 1
) s ON TRUE
LEFT JOIN LATERAL (
    SELECT res.reservation_id, res.check_in_date, res.check_out_date
    FROM public.reservations res
    WHERE res.room_id = r.room_id
      AND res.status <> 'Cancelled'
      AND res.check_in_date <= today_tz.d
      AND res.check_out_date > today_tz.d
    ORDER BY res.check_in_date DESC
    LIMIT 1
) b ON TRUE
ORDER BY r.room_number;

-- ----------------------------------------------------------------------------
-- 4. FUNCTION：整合 reservations + room_schedules 雙表半開區間空房判定
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.fn_get_available_rooms(
    p_check_in DATE,
    p_check_out DATE,
    p_guests INTEGER,
    p_nightly_budget NUMERIC DEFAULT NULL,
    p_total_budget NUMERIC DEFAULT NULL
)
RETURNS TABLE (
    type_id INTEGER,
    type_name TEXT,
    description TEXT,
    capacity INTEGER,
    base_price NUMERIC(12, 2),
    area_sqm INTEGER,
    bed_config TEXT,
    floor_range TEXT,
    window_view TEXT,
    lighting_note TEXT,
    nights INTEGER,
    total_price NUMERIC(14, 2),
    available_count BIGINT,
    available_room_numbers TEXT,
    average_rating DOUBLE PRECISION,
    review_count BIGINT
)
LANGUAGE sql
STABLE
AS $$
    WITH scores AS (
        SELECT r.type_id,
               ROUND(AVG(v.rating), 1)::double precision AS average_rating,
               COUNT(v.review_id) AS review_count
        FROM public.reviews v
        JOIN public.reservations b ON b.reservation_id = v.reservation_id
        JOIN public.rooms r ON r.room_id = b.room_id
        GROUP BY r.type_id
    )
    SELECT t.type_id,
           t.type_name,
           t.description,
           t.capacity,
           t.base_price,
           t.area_sqm,
           t.bed_config,
           t.floor_range,
           t.window_view,
           t.lighting_note,
           (p_check_out - p_check_in)::integer AS nights,
           (t.base_price * (p_check_out - p_check_in))::numeric(14, 2) AS total_price,
           COUNT(r.room_id) AS available_count,
           STRING_AGG(r.room_number, ', ' ORDER BY r.room_number) AS available_room_numbers,
           s.average_rating,
           COALESCE(s.review_count, 0) AS review_count
    FROM public.room_types t
    JOIN public.rooms r ON r.type_id = t.type_id
    LEFT JOIN scores s ON s.type_id = t.type_id
    WHERE p_check_out > p_check_in
      AND p_guests > 0
      AND r.is_active = TRUE
      AND t.capacity >= p_guests
      AND (p_nightly_budget IS NULL OR t.base_price <= p_nightly_budget)
      AND (p_total_budget IS NULL OR t.base_price * (p_check_out - p_check_in) <= p_total_budget)
      AND NOT EXISTS (
          SELECT 1 FROM public.reservations b
          WHERE b.room_id = r.room_id
            AND b.status <> 'Cancelled'
            AND b.check_in_date < p_check_out
            AND b.check_out_date > p_check_in
      )
      AND NOT EXISTS (
          SELECT 1 FROM public.room_schedules sc
          WHERE sc.room_id = r.room_id
            AND sc.start_date < p_check_out
            AND sc.end_date > p_check_in
      )
    GROUP BY t.type_id, t.type_name, t.description, t.capacity, t.base_price,
             t.area_sqm, t.bed_config, t.floor_range, t.window_view, t.lighting_note,
             s.average_rating, s.review_count
    ORDER BY t.base_price, t.type_id;
$$;

-- ----------------------------------------------------------------------------
-- 5. STORED PROCEDURES：現場付款預約制（零 payments 依賴）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE public.sp_cancel_expired_reservations(
    p_hold_minutes INTEGER DEFAULT 30
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_hold_minutes IS NULL OR p_hold_minutes <= 0 THEN
        RAISE EXCEPTION 'p_hold_minutes 必須為正整數';
    END IF;

    UPDATE public.reservations
    SET status = 'Cancelled',
        cancelled_at = statement_timestamp()
    WHERE status = 'Pending'
      AND created_at < statement_timestamp() - make_interval(mins => p_hold_minutes);
END;
$$;

CREATE OR REPLACE PROCEDURE public.sp_complete_past_reservations()
LANGUAGE plpgsql
AS $$
BEGIN
    UPDATE public.reservations
    SET status = 'Completed'
    WHERE status = 'Confirmed'
      AND check_out_date <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date;
END;
$$;

-- ----------------------------------------------------------------------------
-- 6. 雙跨表父鎖防死鎖 Trigger（統一先鎖 rooms.room_id FOR UPDATE）
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.fn_prevent_reservation_conflict()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.status <> 'Cancelled' THEN
        -- 關鍵：一律先鎖定父表 rooms 列，避免與 room_schedules 併發寫入產生 40P01 死鎖
        PERFORM 1 FROM public.rooms WHERE room_id = NEW.room_id FOR UPDATE;

        IF EXISTS (
            SELECT 1 FROM public.reservations b
            WHERE b.room_id = NEW.room_id
              AND b.status <> 'Cancelled'
              AND b.reservation_id IS DISTINCT FROM NEW.reservation_id
              AND b.check_in_date < NEW.check_out_date
              AND b.check_out_date > NEW.check_in_date
        ) THEN
            RAISE EXCEPTION 'ROOM_OVERLAP: 客房 % 於 % 至 % 已有有效訂房，禁止重複訂房。',
                NEW.room_id, NEW.check_in_date, NEW.check_out_date
                USING ERRCODE = '23P01';
        END IF;

        IF EXISTS (
            SELECT 1 FROM public.room_schedules sc
            WHERE sc.room_id = NEW.room_id
              AND sc.start_date < NEW.check_out_date
              AND sc.end_date > NEW.check_in_date
        ) THEN
            RAISE EXCEPTION 'ROOM_BLOCKED: 客房 % 於 % 至 % 排有清潔或維修排程，無法訂房。',
                NEW.room_id, NEW.check_in_date, NEW.check_out_date
                USING ERRCODE = '23P01';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_reservations_no_overlap ON public.reservations;
CREATE TRIGGER trg_reservations_no_overlap
    BEFORE INSERT OR UPDATE OF room_id, check_in_date, check_out_date, status
    ON public.reservations
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_prevent_reservation_conflict();

CREATE OR REPLACE FUNCTION public.fn_prevent_schedule_conflict()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    -- 與 reservations Trigger 採相同父表鎖序（rooms -> check both tables），根除死鎖
    PERFORM 1 FROM public.rooms WHERE room_id = NEW.room_id FOR UPDATE;

    IF EXISTS (
        SELECT 1 FROM public.room_schedules sc
        WHERE sc.room_id = NEW.room_id
          AND sc.schedule_id IS DISTINCT FROM NEW.schedule_id
          AND sc.start_date < NEW.end_date
          AND sc.end_date > NEW.start_date
    ) THEN
        RAISE EXCEPTION 'SCHEDULE_OVERLAP: 客房 % 於 % 至 % 已有其他排程。',
            NEW.room_id, NEW.start_date, NEW.end_date
            USING ERRCODE = '23P01';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.reservations b
        WHERE b.room_id = NEW.room_id
          AND b.status <> 'Cancelled'
          AND b.check_in_date < NEW.end_date
          AND b.check_out_date > NEW.start_date
    ) THEN
        RAISE EXCEPTION 'SCHEDULE_CONFLICTS_RESERVATION: 客房 % 於 % 至 % 已有有效訂房，不可安排清潔或維修。',
            NEW.room_id, NEW.start_date, NEW.end_date
            USING ERRCODE = '23P01';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_room_schedules_no_overlap ON public.room_schedules;
CREATE TRIGGER trg_room_schedules_no_overlap
    BEFORE INSERT OR UPDATE OF room_id, start_date, end_date, block_type
    ON public.room_schedules
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_prevent_schedule_conflict();

CREATE OR REPLACE FUNCTION public.fn_touch_reservation_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_reservations_touch_updated_at ON public.reservations;
CREATE TRIGGER trg_reservations_touch_updated_at
    BEFORE UPDATE ON public.reservations
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_touch_reservation_updated_at();

COMMIT;

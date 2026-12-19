-- ============================================================================
-- 豪華訂房系統 V2.0（Hotel Booking System）進階資料庫物件腳本（database/advanced.sql）
-- 相容版本：PostgreSQL 16 / 17 / 18（含 Azure Database for PostgreSQL）
-- 執行順序：schema.sql → seed.sql → advanced.sql → verify.sql
-- 設計重點：可重複執行（Idempotent），涵蓋：
--   1. ALTER TABLE（guest_count、updated_at、4 個值域 CHECK、lower(email) 唯一索引）
--   2. CREATE INDEX（複合部分索引優化空房間區間查詢 + 外鍵索引）
--   3. CREATE VIEW（即時房況總覽 View + 房型營收分析 View）
--   4. CREATE FUNCTION / PROCEDURE（空房間判定函式 + 無競態逾期取消程序）
--   5. CREATE TRIGGER（先鎖 parent room 再檢查之防重疊觸發器 + updated_at 自動更新）
-- ============================================================================

BEGIN;

-- ----------------------------------------------------------------------------
-- 1. ALTER TABLE：結構演進與值域完整性強化
-- ----------------------------------------------------------------------------
ALTER TABLE public.reservations
    ADD COLUMN IF NOT EXISTS guest_count INTEGER NOT NULL DEFAULT 1;

ALTER TABLE public.reservations
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.reservations'::regclass
          AND conname = 'reservations_guest_count_positive'
    ) THEN
        ALTER TABLE public.reservations
            ADD CONSTRAINT reservations_guest_count_positive CHECK (guest_count > 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.rooms'::regclass
          AND conname = 'rooms_status_valid'
    ) THEN
        ALTER TABLE public.rooms
            ADD CONSTRAINT rooms_status_valid
            CHECK (current_status IN ('Available', 'Cleaning', 'Maintenance'));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.reservations'::regclass
          AND conname = 'reservations_status_valid'
    ) THEN
        ALTER TABLE public.reservations
            ADD CONSTRAINT reservations_status_valid
            CHECK (status IN ('Pending', 'Confirmed', 'Completed', 'Cancelled'));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.payments'::regclass
          AND conname = 'payments_method_valid'
    ) THEN
        ALTER TABLE public.payments
            ADD CONSTRAINT payments_method_valid
            CHECK (payment_method IN ('CreditCard', 'BankTransfer', 'Cash'));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.payments'::regclass
          AND conname = 'payments_status_valid'
    ) THEN
        ALTER TABLE public.payments
            ADD CONSTRAINT payments_status_valid
            CHECK (payment_status IN ('Pending', 'Paid', 'Cancelled'));
    END IF;
END;
$$;

-- 不分大小寫之 Email 唯一函數索引（解決不同大小寫繞過重複註冊問題）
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

-- ----------------------------------------------------------------------------
-- 2. CREATE INDEX：索引最佳化（4 個針對性索引）
-- ----------------------------------------------------------------------------
-- 複合部分索引：空房間判定僅關心非 Cancelled 訂單，排除已取消列可縮小索引體積。
CREATE INDEX IF NOT EXISTS idx_reservations_room_dates
    ON public.reservations (room_id, check_in_date, check_out_date)
    WHERE status <> 'Cancelled';

CREATE INDEX IF NOT EXISTS idx_reservations_guest_id
    ON public.reservations (guest_id);

CREATE INDEX IF NOT EXISTS idx_payments_reservation_id
    ON public.payments (reservation_id);

CREATE INDEX IF NOT EXISTS idx_rooms_type_status
    ON public.rooms (type_id, current_status);

-- ----------------------------------------------------------------------------
-- 3. CREATE VIEW：即時房況總覽與自動化商業營收報表
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW public.v_available_rooms_summary AS
WITH review_stats AS (
    SELECT r.type_id,
           COUNT(v.review_id) AS review_count,
           ROUND(AVG(v.rating), 1)::float AS average_rating
    FROM public.reviews v
    JOIN public.reservations b ON b.reservation_id = v.reservation_id
    JOIN public.rooms r ON r.room_id = b.room_id
    GROUP BY r.type_id
)
SELECT t.type_id,
       t.type_name,
       t.base_price,
       t.capacity,
       COUNT(r.room_id) AS total_rooms,
       COUNT(r.room_id) FILTER (WHERE r.current_status = 'Available') AS available_status_rooms,
       COUNT(r.room_id) FILTER (WHERE r.current_status = 'Cleaning') AS cleaning_rooms,
       COUNT(r.room_id) FILTER (WHERE r.current_status = 'Maintenance') AS maintenance_rooms,
       COALESCE(rs.review_count, 0) AS review_count,
       rs.average_rating
FROM public.room_types t
LEFT JOIN public.rooms r ON r.type_id = t.type_id
LEFT JOIN review_stats rs ON rs.type_id = t.type_id
GROUP BY t.type_id, t.type_name, t.base_price, t.capacity, rs.review_count, rs.average_rating
ORDER BY t.base_price, t.type_id;

-- 房型營收統計 View：先以 CTE paid_totals 彙總付款避免 Fan-out 扇出放大
CREATE OR REPLACE VIEW public.v_room_type_revenue AS
WITH paid_totals AS (
    SELECT p.reservation_id,
           SUM(p.amount) FILTER (WHERE p.payment_status = 'Paid') AS paid_amount
    FROM public.payments p
    GROUP BY p.reservation_id
),
review_stats AS (
    SELECT r.type_id,
           COUNT(v.review_id) AS review_count,
           ROUND(AVG(v.rating), 1)::float AS average_rating
    FROM public.reviews v
    JOIN public.reservations b ON b.reservation_id = v.reservation_id
    JOIN public.rooms r ON r.room_id = b.room_id
    GROUP BY r.type_id
)
SELECT t.type_id,
       t.type_name,
       t.base_price,
       t.capacity,
       COUNT(b.reservation_id) AS booking_count,
       COALESCE(SUM(b.total_price), 0)::numeric(14, 2) AS total_revenue,
       ROUND(AVG(b.total_price), 2)::numeric(14, 2) AS avg_order_amount,
       COALESCE(MAX(b.total_price), 0)::numeric(14, 2) AS max_order_amount,
       COALESCE(MIN(b.total_price), 0)::numeric(14, 2) AS min_order_amount,
       COALESCE(SUM(pt.paid_amount), 0)::numeric(14, 2) AS paid_revenue,
       COALESCE(rs.review_count, 0) AS review_count,
       rs.average_rating
FROM public.room_types t
LEFT JOIN public.rooms r ON r.type_id = t.type_id
LEFT JOIN public.reservations b
       ON b.room_id = r.room_id AND b.status <> 'Cancelled'
LEFT JOIN paid_totals pt ON pt.reservation_id = b.reservation_id
LEFT JOIN review_stats rs ON rs.type_id = t.type_id
GROUP BY t.type_id, t.type_name, t.base_price, t.capacity, rs.review_count, rs.average_rating
ORDER BY total_revenue DESC, t.base_price, t.type_id;

-- ----------------------------------------------------------------------------
-- 4. FUNCTION & STORED PROCEDURE：空房間判定函式與無競態逾期取消程序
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
      AND r.current_status = 'Available'
      AND t.capacity >= p_guests
      AND (p_nightly_budget IS NULL OR t.base_price <= p_nightly_budget)
      AND (p_total_budget IS NULL OR t.base_price * (p_check_out - p_check_in) <= p_total_budget)
      AND NOT EXISTS (
          SELECT 1
          FROM public.reservations b
          WHERE b.room_id = r.room_id
            AND b.status <> 'Cancelled'
            AND b.check_in_date < p_check_out
            AND b.check_out_date > p_check_in
      )
    GROUP BY t.type_id, t.type_name, t.description, t.capacity, t.base_price,
             s.average_rating, s.review_count
    ORDER BY t.base_price, t.type_id;
$$;

-- 修正競態：取得訂單鎖後，再以 FOR UPDATE 重查 payments 是否已於等鎖期間變為 Paid
CREATE OR REPLACE PROCEDURE public.sp_cancel_expired_reservations(
    p_hold_minutes INTEGER DEFAULT 30
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_rec RECORD;
    v_has_paid BOOLEAN;
BEGIN
    IF p_hold_minutes IS NULL OR p_hold_minutes <= 0 THEN
        RAISE EXCEPTION 'p_hold_minutes 必須為正整數';
    END IF;

    FOR v_rec IN
        SELECT b.reservation_id
        FROM public.reservations b
        WHERE b.status = 'Pending'
          AND b.created_at < statement_timestamp() - make_interval(mins => p_hold_minutes)
        ORDER BY b.reservation_id
        FOR UPDATE OF b
    LOOP
        -- 鎖定並重檢該訂單的所有付款紀錄，避免與 payments.settle() 同時收款衝突
        PERFORM 1
        FROM public.payments p
        WHERE p.reservation_id = v_rec.reservation_id
        FOR UPDATE;

        SELECT EXISTS (
            SELECT 1
            FROM public.payments p
            WHERE p.reservation_id = v_rec.reservation_id
              AND p.payment_status = 'Paid'
        ) INTO v_has_paid;

        IF NOT v_has_paid THEN
            UPDATE public.reservations
            SET status = 'Cancelled'
            WHERE reservation_id = v_rec.reservation_id
              AND status = 'Pending';

            UPDATE public.payments
            SET payment_status = 'Cancelled'
            WHERE reservation_id = v_rec.reservation_id
              AND payment_status = 'Pending';
        END IF;
    END LOOP;
END;
$$;

-- ----------------------------------------------------------------------------
-- 5. CREATE TRIGGER：MVCC 安全防重疊（先鎖 parent room）+ 更新時間稽核
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.fn_prevent_overlapping_reservations()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.status <> 'Cancelled' THEN
        -- 關鍵修復：在檢查重疊前先對父表 rooms 列加排他鎖，
        -- 確保即使繞過應用程式直接並發 INSERT，MVCC READ COMMITTED 下同房寫入仍會序列化！
        PERFORM 1 FROM public.rooms WHERE room_id = NEW.room_id FOR UPDATE;

        IF EXISTS (
            SELECT 1
            FROM public.reservations b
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
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_reservations_no_overlap ON public.reservations;
CREATE TRIGGER trg_reservations_no_overlap
    BEFORE INSERT OR UPDATE OF room_id, check_in_date, check_out_date, status
    ON public.reservations
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_prevent_overlapping_reservations();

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

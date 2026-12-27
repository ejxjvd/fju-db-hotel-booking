-- ============================================================================
-- 進階資料庫物件腳本（database/advanced.sql）
-- 相容版本：PostgreSQL 17 含 Azure Database for PostgreSQL）
-- 執行順序：schema.sql → seed.sql → advanced.sql → verify.sql
-- 設計重點：冪等可重複執行（Idempotent），涵蓋：
--   1. Phone 正規化函數索引 & Email 不分大小寫唯一函數索引
--   2. 複合部分索引（reservations & room_schedules 區間最佳化）
--   3. 雙跨表父鎖防死鎖 Trigger（統一先鎖 rooms.room_id FOR UPDATE）
--   4. 旅客友善公開 View（零商業營收：v_room_type_detail / v_room_rack_snapshot）
--   5. 空房判定函式 fn_get_available_rooms 與無 payments 依賴之雙 Stored Procedure
-- ============================================================================
-- 把這次的物件建立放在同一筆交易，避免只更新了一部分。
BEGIN;

-- ----------------------------------------------------------------------------
-- 1. 電話正規化函式（供索引、查單與評價身分驗證共用）
-- ----------------------------------------------------------------------------
-- 建立可重複呼叫的資料庫函式／程序：public.fn_normalize_phone。
CREATE OR REPLACE FUNCTION public.fn_normalize_phone(p_raw TEXT)
-- 定義 RETURNS 欄位，型別為 TEXT。
RETURNS TEXT
-- 指定這段函式實作使用的語言
LANGUAGE sql
-- IMMUTABLE 表示相同輸入會得到相同結果，這個函式才能用在函數索引上；STRICT 代表 NULL 輸入直接回傳 NULL。
IMMUTABLE
-- 任一參數為 NULL 時直接回傳 NULL：STRICT。
STRICT
-- 指定此查詢／程序需要的欄位、運算或值：AS $$。
AS $$
    -- 先移除空白、括號、連字號等非數字，再把台灣手機的 8869 開頭轉回 09。
    SELECT regexp_replace(
        regexp_replace(coalesce(p_raw, ''), '[^0-9]', '', 'g'),
        '^8869', '09'
    );
$$;

-- ----------------------------------------------------------------------------
-- 2. 索引最佳化（含函數唯一索引與複合部分索引）
-- ----------------------------------------------------------------------------
DO $$
-- 開始這一段交易或程序區塊：BEGIN。
BEGIN
    -- 先檢查忽略大小寫後有沒有重複 Email，避免建唯一索引時直接失敗。
    IF EXISTS (
        -- 選出查詢需要的欄位或運算結果：SELECT lower(email) FROM public.guests GROUP BY lower(email) HAVING COUNT(*…。
        SELECT lower(email) FROM public.guests GROUP BY lower(email) HAVING COUNT(*) > 1
    ) THEN
        -- 已經有衝突時只提示，這次不建立該唯一索引。
        RAISE NOTICE '偵測到 guests 表有不分大小寫之重複 email，略過建立 idx_guests_email_lower_unique。';
    -- 處理前面條件均不成立的情況：ELSE。
    ELSE
        -- 用 lower(email) 建唯一索引，讓大小寫不同但內容相同的信箱不能重複。
        CREATE UNIQUE INDEX IF NOT EXISTS idx_guests_email_lower_unique
            -- 指定關聯或索引使用的條件：ON public.guests (lower(email));。
            ON public.guests (lower(email));
    END IF;
END;
$$;

-- 索引存的是整理過的電話號碼，查單時可用相同格式加速比對。
CREATE INDEX IF NOT EXISTS idx_guests_phone_norm
    ON public.guests (public.fn_normalize_phone(phone));

-- 這是部分複合索引：先依房間，再依入住、退房日期找有效訂單；已取消的訂單不放進索引。
CREATE INDEX IF NOT EXISTS idx_reservations_room_dates
    ON public.reservations (room_id, check_in_date, check_out_date)
    -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
    WHERE status <> 'Cancelled';

-- 維修與清潔也會擋住房間，所以排程日期同樣需要索引。
CREATE INDEX IF NOT EXISTS idx_room_schedules_room_dates
    ON public.room_schedules (room_id, start_date, end_date);

-- 用房客 ID 查歷史訂單時，就不用每次都從頭找。
CREATE INDEX IF NOT EXISTS idx_reservations_guest_id
    ON public.reservations (guest_id);

-- 依房型找啟用中的實體房間時，可以利用這個複合索引。
CREATE INDEX IF NOT EXISTS idx_rooms_type_active
    ON public.rooms (type_id, is_active);

-- ----------------------------------------------------------------------------
-- 3. 公開檢視表（View）：零商業營收，專注旅客房型詳情與即時房態
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW public.v_room_type_detail AS
-- CTE 先分別整理設施、評價和房間數，避免多對多 JOIN 把評價或房間數重複計算。
WITH amenity_agg AS (
    -- 選出查詢需要的欄位或運算結果：SELECT rta.type_id,。
    SELECT rta.type_id,
           -- 把每種房型的多筆設施整理成 JSON 陣列，方便前端和 AI 直接拿來使用。
           json_agg(
               json_build_object(
                   'amenity_id', a.amenity_id,
                   'name', a.name,
                   'category', a.category,
                   'description', a.description
               ) ORDER BY a.category, a.amenity_id
           -- 將此運算或欄位的結果命名，方便後續查詢引用：) AS amenities,。
           ) AS amenities,
           -- 另外做成一串設施名稱，方便畫面顯示與文字比對。
           string_agg(a.name, '、' ORDER BY a.category, a.amenity_id) AS amenity_names
    -- 指定資料來源：FROM public.room_type_amenities rta。
    FROM public.room_type_amenities rta
    -- 依後面的關聯條件連接資料表：JOIN public.amenities a ON a.amenity_id = rta.amenity_id。
    JOIN public.amenities a ON a.amenity_id = rta.amenity_id
    -- 依指定欄位分組，供聚合函式統計：GROUP BY rta.type_id。
    GROUP BY rta.type_id
),
review_agg AS (
    -- 經由評價 → 訂單 → 實體房間找回房型，算出該房型的評價數和平均分數。
    SELECT r.type_id,
           -- 計算聚合結果：COUNT(v.review_id) AS review_count,。
           COUNT(v.review_id) AS review_count,
           -- 計算聚合結果：ROUND(AVG(v.rating), 1)::double precision AS average_rating。
           ROUND(AVG(v.rating), 1)::double precision AS average_rating
    -- 指定資料來源：FROM public.reviews v。
    FROM public.reviews v
    -- 依後面的關聯條件連接資料表：JOIN public.reservations b ON b.reservation_id = v.reservation_id。
    JOIN public.reservations b ON b.reservation_id = v.reservation_id
    -- 依後面的關聯條件連接資料表：JOIN public.rooms r ON r.room_id = b.room_id。
    JOIN public.rooms r ON r.room_id = b.room_id
    -- 依指定欄位分組，供聚合函式統計：GROUP BY r.type_id。
    GROUP BY r.type_id
),
room_agg AS (
    -- 選出查詢需要的欄位或運算結果：SELECT type_id,。
    SELECT type_id,
           -- 只計算啟用中的客房數量，不代表指定日期的空房數。
           COUNT(*) FILTER (WHERE is_active) AS total_rooms
    -- 指定資料來源：FROM public.rooms。
    FROM public.rooms
    -- 依指定欄位分組，供聚合函式統計：GROUP BY type_id。
    GROUP BY type_id
)
-- 選出查詢需要的欄位或運算結果：SELECT t.type_id,。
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
       -- COALESCE 把沒有資料的數量、設施轉成 0、空陣列或空字串；平均評分沒有資料時仍保留 NULL。
       COALESCE(rm.total_rooms, 0) AS total_rooms,
       -- 將此運算或欄位的結果命名，方便後續查詢引用：COALESCE(am.amenities, '[]'::json) AS amenities,。
       COALESCE(am.amenities, '[]'::json) AS amenities,
       -- 將此運算或欄位的結果命名，方便後續查詢引用：COALESCE(am.amenity_names, '') AS amenity_names,。
       COALESCE(am.amenity_names, '') AS amenity_names,
       -- 將此運算或欄位的結果命名，方便後續查詢引用：COALESCE(rv.review_count, 0) AS review_count,。
       COALESCE(rv.review_count, 0) AS review_count,
       rv.average_rating
-- LEFT JOIN 保留尚未有設備、房間或評價記錄的房型，避免房型直接消失。
FROM public.room_types t
-- 關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN room_agg rm ON rm.type_id = t.type_id。
LEFT JOIN room_agg rm ON rm.type_id = t.type_id
-- 關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN amenity_agg am ON am.type_id = t.type_id。
LEFT JOIN amenity_agg am ON am.type_id = t.type_id
-- 關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN review_agg rv ON rv.type_id = t.type_id。
LEFT JOIN review_agg rv ON rv.type_id = t.type_id
-- 指定結果的排序方式：ORDER BY t.base_price, t.type_id;。
ORDER BY t.base_price, t.type_id;

-- 建立檢視表，封裝共用查詢：public.v_room_rack_snapshot。
CREATE OR REPLACE VIEW public.v_room_rack_snapshot AS
-- 先取得台北當天日期，後面的房態都以這一天為準。
WITH today_tz AS (
    -- 選出查詢需要的欄位或運算結果：SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date AS d。
    SELECT (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date AS d
)
-- 選出查詢需要的欄位或運算結果：SELECT r.room_id,。
SELECT r.room_id,
       r.room_number,
       -- 由房號第一個字元組出樓層，例如 401 就是 4F。
       left(r.room_number, 1) || 'F' AS floor,
       t.type_id,
       t.type_name,
       t.capacity,
       t.base_price,
       r.is_active,
       -- 依優先順序判斷房態：停用 > 清潔或維修 > 有效住宿訂單 > 空房。
       CASE
           -- 指定 CASE 的分支條件：WHEN NOT r.is_active THEN 'Inactive'。
           WHEN NOT r.is_active THEN 'Inactive'
           -- 指定 CASE 的分支條件：WHEN s.schedule_id IS NOT NULL THEN s.block_type。
           WHEN s.schedule_id IS NOT NULL THEN s.block_type
           -- 指定 CASE 的分支條件：WHEN b.reservation_id IS NOT NULL THEN 'Occupied'。
           WHEN b.reservation_id IS NOT NULL THEN 'Occupied'
           -- 處理前面條件均不成立的情況：ELSE 'Available'。
           ELSE 'Available'
       -- 將此運算或欄位的結果命名，方便後續查詢引用：END AS effective_status,。
       END AS effective_status,
       b.reservation_id,
       b.check_in_date,
       b.check_out_date,
       s.schedule_id,
       s.start_date AS block_start_date,
       s.end_date AS block_end_date,
       s.reason AS block_reason
-- 指定資料來源：FROM public.rooms r。
FROM public.rooms r
-- 依後面的關聯條件連接資料表：JOIN public.room_types t ON t.type_id = r.type_id。
JOIN public.room_types t ON t.type_id = r.type_id
-- 關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：CROSS JOIN today_tz。
CROSS JOIN today_tz
-- LATERAL 讓子查詢可以使用外層當前這間房的 room_id。
LEFT JOIN LATERAL (
    SELECT sc.schedule_id, sc.block_type, sc.start_date, sc.end_date, sc.reason
    -- 指定資料來源：FROM public.room_schedules sc。
    FROM public.room_schedules sc
    -- 篩選符合條件的資料列：WHERE sc.room_id = r.room_id。
    WHERE sc.room_id = r.room_id
      -- 起始日包含、結束日不包含；排程結束當天就不再算封鎖。
      AND sc.start_date <= today_tz.d
      -- 再加一個必須同時成立的篩選條件：AND sc.end_date > today_tz.d。
      AND sc.end_date > today_tz.d
    -- 若有多筆符合的排程，取開始日期最近的一筆顯示。
    ORDER BY sc.start_date DESC
    -- 限制最多回傳的資料筆數：LIMIT 1。
    LIMIT 1
) s ON TRUE
-- 再查今天是否有未取消的訂單涵蓋這間房。
LEFT JOIN LATERAL (
    SELECT res.reservation_id, res.check_in_date, res.check_out_date
    -- 指定資料來源：FROM public.reservations res。
    FROM public.reservations res
    -- 篩選符合條件的資料列：WHERE res.room_id = r.room_id。
    WHERE res.room_id = r.room_id
      -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
      AND res.status <> 'Cancelled'
      -- 入住當天算住宿中，退房當天不算。
      AND res.check_in_date <= today_tz.d
      -- 再加一個必須同時成立的篩選條件：AND res.check_out_date > today_tz.d。
      AND res.check_out_date > today_tz.d
    -- 指定結果的排序方式：ORDER BY res.check_in_date DESC。
    ORDER BY res.check_in_date DESC
    -- 限制最多回傳的資料筆數：LIMIT 1。
    LIMIT 1
) b ON TRUE
-- 指定結果的排序方式：ORDER BY r.room_number;。
ORDER BY r.room_number;

-- ----------------------------------------------------------------------------
-- 4. FUNCTION：整合 reservations + room_schedules 雙表半開區間空房判定
-- ----------------------------------------------------------------------------
-- 呼叫這個函式時傳入入住日、退房日、人數和選填預算，就會回傳可訂房型。
CREATE OR REPLACE FUNCTION public.fn_get_available_rooms(
    p_check_in DATE,
    p_check_out DATE,
    p_guests INTEGER,
    p_nightly_budget NUMERIC DEFAULT NULL,
    p_total_budget NUMERIC DEFAULT NULL
)
-- 把回傳的欄位與型別定義好，後端可以直接像查資料表一樣使用函式結果。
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
-- 指定這段函式實作使用的語言：LANGUAGE sql。
LANGUAGE sql
STABLE
AS $$
    -- 先把各房型評價加總，避免後面和空房 JOIN 時重複計算。
    WITH scores AS (
        -- 選出查詢需要的欄位或運算結果：SELECT r.type_id,。
        SELECT r.type_id,
               -- 計算聚合結果：ROUND(AVG(v.rating), 1)::double precision AS average_rating,。
               ROUND(AVG(v.rating), 1)::double precision AS average_rating,
               -- 計算聚合結果：COUNT(v.review_id) AS review_count。
               COUNT(v.review_id) AS review_count
        -- 指定資料來源：FROM public.reviews v。
        FROM public.reviews v
        -- 依後面的關聯條件連接資料表：JOIN public.reservations b ON b.reservation_id = v.reservation_id。
        JOIN public.reservations b ON b.reservation_id = v.reservation_id
        -- 依後面的關聯條件連接資料表：JOIN public.rooms r ON r.room_id = b.room_id。
        JOIN public.rooms r ON r.room_id = b.room_id
        -- 依指定欄位分組，供聚合函式統計：GROUP BY r.type_id。
        GROUP BY r.type_id
    )
    -- 選出查詢需要的欄位或運算結果：SELECT t.type_id,。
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
           -- 退房日減入住日就是住宿晚數；每晚房價乘晚數就是總價。
           (p_check_out - p_check_in)::integer AS nights,
           -- 這一列是種子／查詢用的資料值，依上方指定的欄位順序對應。
           (t.base_price * (p_check_out - p_check_in))::numeric(14, 2) AS total_price,
           -- 只數通過下方所有篩選條件的實體客房，並把房號串起來。
           COUNT(r.room_id) AS available_count,
           -- 計算聚合結果：STRING_AGG(r.room_number, ', ' ORDER BY r.room_number) AS available_room_numbers,。
           STRING_AGG(r.room_number, ', ' ORDER BY r.room_number) AS available_room_numbers,
           s.average_rating,
           -- 將此運算或欄位的結果命名，方便後續查詢引用：COALESCE(s.review_count, 0) AS review_count。
           COALESCE(s.review_count, 0) AS review_count
    -- 指定資料來源：FROM public.room_types t。
    FROM public.room_types t
    -- 依後面的關聯條件連接資料表：JOIN public.rooms r ON r.type_id = t.type_id。
    JOIN public.rooms r ON r.type_id = t.type_id
    -- 關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN scores s ON s.type_id = t.type_id。
    LEFT JOIN scores s ON s.type_id = t.type_id
    -- 先確認日期正確、人數大於零、房間啟用，而且房型容納得下。
    WHERE p_check_out > p_check_in
      -- 再加一個必須同時成立的篩選條件：AND p_guests > 0。
      AND p_guests > 0
      -- 再加一個必須同時成立的篩選條件：AND r.is_active = TRUE。
      AND r.is_active = TRUE
      -- 再加一個必須同時成立的篩選條件：AND t.capacity >= p_guests。
      AND t.capacity >= p_guests
      -- 預算沒填（NULL）就不限制；有填才檢查每晚或整趟總價。
      AND (p_nightly_budget IS NULL OR t.base_price <= p_nightly_budget)
      -- 再加一個必須同時成立的篩選條件：AND (p_total_budget IS NULL OR t.base_price * (p_check_out - p_check_in) <=…。
      AND (p_total_budget IS NULL OR t.base_price * (p_check_out - p_check_in) <= p_total_budget)
      -- 第一個 NOT EXISTS：只要找得到同房、未取消且日期重疊的訂單，這間房就不能出現在空房結果。
      AND NOT EXISTS (
          SELECT 1 FROM public.reservations b
          -- 篩選符合條件的資料列：WHERE b.room_id = r.room_id。
          WHERE b.room_id = r.room_id
            -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
            AND b.status <> 'Cancelled'
            -- 兩段日期重疊的判斷是「舊入住 < 新退房」且「舊退房 > 新入住」；等於邊界不算重疊。
            AND b.check_in_date < p_check_out
            -- 再加一個必須同時成立的篩選條件：AND b.check_out_date > p_check_in。
            AND b.check_out_date > p_check_in
      )
      -- 第二個 NOT EXISTS：再排除有清潔或維修排程與住宿日期重疊的房間。
      AND NOT EXISTS (
          SELECT 1 FROM public.room_schedules sc
          -- 篩選符合條件的資料列：WHERE sc.room_id = r.room_id。
          WHERE sc.room_id = r.room_id
            -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
            AND sc.start_date < p_check_out
            -- 再加一個必須同時成立的篩選條件：AND sc.end_date > p_check_in。
            AND sc.end_date > p_check_in
      )
    -- 將剩下的空房依房型分組，一個房型回傳一筆結果，並依價格排序。
    GROUP BY t.type_id, t.type_name, t.description, t.capacity, t.base_price,
             t.area_sqm, t.bed_config, t.floor_range, t.window_view, t.lighting_note,
             s.average_rating, s.review_count
    -- 指定結果的排序方式：ORDER BY t.base_price, t.type_id;。
    ORDER BY t.base_price, t.type_id;
$$;

-- ----------------------------------------------------------------------------
-- 5. STORED PROCEDURES：現場付款預約制（零 payments 依賴）
-- ----------------------------------------------------------------------------
-- 建立可重複呼叫的資料庫函式／程序：public.sp_cancel_expired_reservations。
CREATE OR REPLACE PROCEDURE public.sp_cancel_expired_reservations(
    p_hold_minutes INTEGER DEFAULT 30
)
-- 指定這段函式實作使用的語言：LANGUAGE plpgsql。
LANGUAGE plpgsql
AS $$
-- 開始這一段交易或程序區塊：BEGIN。
BEGIN
    -- 保留時間必須是有效正整數，否則拒絕執行。
    IF p_hold_minutes IS NULL OR p_hold_minutes <= 0 THEN
        -- 由資料庫提出提示或例外訊息：RAISE EXCEPTION 'p_hold_minutes 必須為正整數';。
        RAISE EXCEPTION 'p_hold_minutes 必須為正整數';
    END IF;

    -- 只把建立時間超過指定分鐘數的 Pending 訂單取消，不會誤取消 Confirmed 訂單。
    UPDATE public.reservations
    -- 設定欄位或目前連線的執行環境：SET status = 'Cancelled',。
    SET status = 'Cancelled',
        -- 指定此查詢／程序需要的欄位、運算或值：cancelled_at = statement_timestamp()。
        cancelled_at = statement_timestamp()
    -- 篩選符合條件的資料列：WHERE status = 'Pending'。
    WHERE status = 'Pending'
      -- 再加一個必須同時成立的篩選條件：AND created_at < statement_timestamp() - make_interval(mins => p_hold_minut…。
      AND created_at < statement_timestamp() - make_interval(mins => p_hold_minutes);
END;
$$;

-- 建立可重複呼叫的資料庫函式／程序：public.sp_complete_past_reservations。
CREATE OR REPLACE PROCEDURE public.sp_complete_past_reservations()
-- 指定這段函式實作使用的語言：LANGUAGE plpgsql。
LANGUAGE plpgsql
AS $$
-- 開始這一段交易或程序區塊：BEGIN。
BEGIN
    -- 已確認的訂單如果退房日期已到，就更新為 Completed。
    UPDATE public.reservations
    -- 設定欄位或目前連線的執行環境：SET status = 'Completed'。
    SET status = 'Completed'
    -- 篩選符合條件的資料列：WHERE status = 'Confirmed'。
    WHERE status = 'Confirmed'
      -- 再加一個必須同時成立的篩選條件：AND check_out_date <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date;。
      AND check_out_date <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date;
END;
$$;

-- ----------------------------------------------------------------------------
-- 6. 雙跨表父鎖防死鎖 Trigger（統一先鎖 rooms.room_id FOR UPDATE）
-- ----------------------------------------------------------------------------
-- 建立可重複呼叫的資料庫函式／程序：public.fn_prevent_reservation_conflict。
CREATE OR REPLACE FUNCTION public.fn_prevent_reservation_conflict()
-- 指定函式回傳的資料型別：RETURNS TRIGGER。
RETURNS TRIGGER
-- 指定這段函式實作使用的語言：LANGUAGE plpgsql。
LANGUAGE plpgsql
AS $$
-- 開始這一段交易或程序區塊：BEGIN。
BEGIN
    -- 取消的訂單不佔房，因此不用執行後面的房間衝突檢查。
    IF NEW.status <> 'Cancelled' THEN
        -- 關鍵：一律先鎖定父表 rooms 列，避免與 room_schedules 併發寫入產生 40P01 死鎖
        -- 取得房間或訂單資料列的排他鎖，其他要鎖相同資料列的交易必須等待；提交或回滾後才釋放。
        PERFORM 1 FROM public.rooms WHERE room_id = NEW.room_id FOR UPDATE;

        -- 拿到房間鎖後，再確認有沒有其他有效訂單與這次的日期重疊。
        IF EXISTS (
            SELECT 1 FROM public.reservations b
            -- 篩選符合條件的資料列：WHERE b.room_id = NEW.room_id。
            WHERE b.room_id = NEW.room_id
              -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
              AND b.status <> 'Cancelled'
              -- 更新既有訂單時要排除自己，才不會跟自己的原紀錄發生假衝突。
              AND b.reservation_id IS DISTINCT FROM NEW.reservation_id
              -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
              AND b.check_in_date < NEW.check_out_date
              -- 既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
              AND b.check_out_date > NEW.check_in_date
        ) THEN
            -- 有衝突就拋出 SQLSTATE 23P01，讓這次寫入失敗，而不是讓兩筆訂單都成立。
            RAISE EXCEPTION 'ROOM_OVERLAP: 客房 % 於 % 至 % 已有有效訂房，禁止重複訂房。',
                NEW.room_id, NEW.check_in_date, NEW.check_out_date
                USING ERRCODE = '23P01';
        END IF;

        -- 有空房還不夠，也要確認這段期間沒有房務封鎖。
        IF EXISTS (
            SELECT 1 FROM public.room_schedules sc
            -- 篩選符合條件的資料列：WHERE sc.room_id = NEW.room_id。
            WHERE sc.room_id = NEW.room_id
              -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
              AND sc.start_date < NEW.check_out_date
              -- 既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
              AND sc.end_date > NEW.check_in_date
        ) THEN
            -- 由資料庫提出提示或例外訊息：RAISE EXCEPTION 'ROOM_BLOCKED: 客房 % 於 % 至 % 排有清潔或維修排程，無法訂房。',。
            RAISE EXCEPTION 'ROOM_BLOCKED: 客房 % 於 % 至 % 排有清潔或維修排程，無法訂房。',
                NEW.room_id, NEW.check_in_date, NEW.check_out_date
                USING ERRCODE = '23P01';
        END IF;
    END IF;
    -- 沒有衝突時才把 NEW（這次要寫入的紀錄）交回資料庫繼續處理。
    RETURN NEW;
END;
$$;

-- 先移除同名舊 Trigger，再掛上新版；新增或更新指定欄位前會自動做衝突檢查。
DROP TRIGGER IF EXISTS trg_reservations_no_overlap ON public.reservations;
-- 建立觸發器，自動在指定資料異動時執行檢查：trg_reservations_no_overlap。
CREATE TRIGGER trg_reservations_no_overlap
    BEFORE INSERT OR UPDATE OF room_id, check_in_date, check_out_date, status
    -- 指定關聯或索引使用的條件：ON public.reservations。
    ON public.reservations
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_prevent_reservation_conflict();

-- 建立可重複呼叫的資料庫函式／程序：public.fn_prevent_schedule_conflict。
CREATE OR REPLACE FUNCTION public.fn_prevent_schedule_conflict()
-- 指定函式回傳的資料型別：RETURNS TRIGGER。
RETURNS TRIGGER
-- 指定這段函式實作使用的語言：LANGUAGE plpgsql。
LANGUAGE plpgsql
AS $$
-- 開始這一段交易或程序區塊：BEGIN。
BEGIN
    -- 與 reservations Trigger 採相同父表鎖序（rooms -> check both tables），根除死鎖
    -- 取得房間或訂單資料列的排他鎖，其他要鎖相同資料列的交易必須等待；提交或回滾後才釋放。
    PERFORM 1 FROM public.rooms WHERE room_id = NEW.room_id FOR UPDATE;

    -- 新增或調整房務排程，也要檢查同房間的其他排程是否重疊。
    IF EXISTS (
        SELECT 1 FROM public.room_schedules sc
        -- 篩選符合條件的資料列：WHERE sc.room_id = NEW.room_id。
        WHERE sc.room_id = NEW.room_id
          -- 排除正在更新的排程本身，不然修改原排程時會誤判自己。
          AND sc.schedule_id IS DISTINCT FROM NEW.schedule_id
          -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
          AND sc.start_date < NEW.end_date
          -- 既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
          AND sc.end_date > NEW.start_date
    ) THEN
        -- 由資料庫提出提示或例外訊息：RAISE EXCEPTION 'SCHEDULE_OVERLAP: 客房 % 於 % 至 % 已有其他排程。',。
        RAISE EXCEPTION 'SCHEDULE_OVERLAP: 客房 % 於 % 至 % 已有其他排程。',
            NEW.room_id, NEW.start_date, NEW.end_date
            USING ERRCODE = '23P01';
    END IF;

    -- 若房間已經有有效訂單，不能在相同日期安排清潔或維修。
    IF EXISTS (
        SELECT 1 FROM public.reservations b
        -- 篩選符合條件的資料列：WHERE b.room_id = NEW.room_id。
        WHERE b.room_id = NEW.room_id
          -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
          AND b.status <> 'Cancelled'
          -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
          AND b.check_in_date < NEW.end_date
          -- 既有訂單／排程的結束日晚於新查詢的開始日，是半開區間重疊的另一個條件；同日交接不算重疊。
          AND b.check_out_date > NEW.start_date
    ) THEN
        -- 由資料庫提出提示或例外訊息：RAISE EXCEPTION 'SCHEDULE_CONFLICTS_RESERVATION: 客房 % 於 % 至 % 已有有效訂房，不可安排清潔…。
        RAISE EXCEPTION 'SCHEDULE_CONFLICTS_RESERVATION: 客房 % 於 % 至 % 已有有效訂房，不可安排清潔或維修。',
            NEW.room_id, NEW.start_date, NEW.end_date
            USING ERRCODE = '23P01';
    END IF;
    -- 回傳程序執行結果：RETURN NEW;。
    RETURN NEW;
END;
$$;

-- 每次新增或修改房務排程時，都自動執行上方的檢查函式。
DROP TRIGGER IF EXISTS trg_room_schedules_no_overlap ON public.room_schedules;
-- 建立觸發器，自動在指定資料異動時執行檢查：trg_room_schedules_no_overlap。
CREATE TRIGGER trg_room_schedules_no_overlap
    BEFORE INSERT OR UPDATE OF room_id, start_date, end_date, block_type
    -- 指定關聯或索引使用的條件：ON public.room_schedules。
    ON public.room_schedules
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_prevent_schedule_conflict();

-- 建立可重複呼叫的資料庫函式／程序：public.fn_touch_reservation_updated_at。
CREATE OR REPLACE FUNCTION public.fn_touch_reservation_updated_at()
-- 指定函式回傳的資料型別：RETURNS TRIGGER。
RETURNS TRIGGER
-- 指定這段函式實作使用的語言：LANGUAGE plpgsql。
LANGUAGE plpgsql
AS $$
-- 開始這一段交易或程序區塊：BEGIN。
BEGIN
    -- 訂單被更新時由資料庫自動刷新 updated_at，不需要前端另外傳一個時間。
    NEW.updated_at := CURRENT_TIMESTAMP;
    -- 回傳程序執行結果：RETURN NEW;。
    RETURN NEW;
END;
$$;

-- 移除指定的資料庫物件：DROP TRIGGER IF EXISTS trg_reservations_touch_updated_at ON public.reservat…。
DROP TRIGGER IF EXISTS trg_reservations_touch_updated_at ON public.reservations;
-- 建立觸發器，自動在指定資料異動時執行檢查：trg_reservations_touch_updated_at。
CREATE TRIGGER trg_reservations_touch_updated_at
    BEFORE UPDATE ON public.reservations
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_touch_reservation_updated_at();

-- 所有進階物件成功建立後，提交交易。
COMMIT;

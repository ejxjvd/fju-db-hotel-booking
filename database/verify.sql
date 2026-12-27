-- 豪華訂房系統 V3.0 唯讀驗證腳本（7 實體 8 表 · 雙跨表觸發器 · 零 payments）
-- ① 八張資料表與自動主鍵核對
-- 先列出預期的八張表，再到 information_schema 核對實際存在的表與欄位。
WITH expected(tbl) AS (
    -- 列出要新增或比對的實際資料值：VALUES ('room_types'),('amenities'),('room_type_amenities'),('rooms'),。
    VALUES ('room_types'),('amenities'),('room_type_amenities'),('rooms'),
           -- 這一列是種子／查詢用的資料值，依上方指定的欄位順序對應。
           ('room_schedules'),('guests'),('reservations'),('reviews')
)
-- 選出查詢需要的欄位或運算結果：SELECT e.tbl AS "資料表", t.table_name IS NOT NULL AS "存在",。
SELECT e.tbl AS "資料表", t.table_name IS NOT NULL AS "存在",
       -- 找出自動編號的欄位，並統計每張表有幾個欄位。
       string_agg(c.column_name, ', ' ORDER BY c.ordinal_position)
           -- 指定此查詢／程序需要的欄位、運算或值：FILTER (WHERE c.is_identity = 'YES') AS "自動編號",。
           FILTER (WHERE c.is_identity = 'YES') AS "自動編號",
       -- 計算聚合結果：count(c.column_name) AS "欄位數"。
       count(c.column_name) AS "欄位數"
-- 指定資料來源：FROM expected e。
FROM expected e
-- 用 LEFT JOIN 才能把不存在的預期資料表也列出來，方便排查漏建。
LEFT JOIN information_schema.tables t
  -- 指定關聯或索引使用的條件：ON t.table_schema = 'public' AND t.table_name = e.tbl AND t.table_type = 'B…。
  ON t.table_schema = 'public' AND t.table_name = e.tbl AND t.table_type = 'BASE TABLE'
-- 關聯其他資料表；LEFT JOIN 會保留左表未配對的資料：LEFT JOIN information_schema.columns c。
LEFT JOIN information_schema.columns c
  -- 指定關聯或索引使用的條件：ON c.table_schema = t.table_schema AND c.table_name = t.table_name。
  ON c.table_schema = t.table_schema AND c.table_name = t.table_name
-- 依指定欄位分組，供聚合函式統計：GROUP BY e.tbl, t.table_name ORDER BY e.tbl;。
GROUP BY e.tbl, t.table_name ORDER BY e.tbl;

-- ② 約束數量總覽（主鍵 8、外鍵 7、唯一 3、檢查 8）
-- 選出查詢需要的欄位或運算結果：SELECT c.contype AS "代碼",。
SELECT c.contype AS "代碼",
       -- 依條件決定使用哪個值：CASE c.contype WHEN 'p' THEN '主鍵' WHEN 'f' THEN '外鍵'。
       CASE c.contype WHEN 'p' THEN '主鍵' WHEN 'f' THEN '外鍵'
                      -- 指定 CASE 的分支條件：WHEN 'u' THEN '唯一' WHEN 'c' THEN '檢查' END AS "類別",。
                      WHEN 'u' THEN '唯一' WHEN 'c' THEN '檢查' END AS "類別",
       -- 計算聚合結果：count(*) AS "數量",。
       count(*) AS "數量",
       -- bool_and 只有在該類別每個約束都已驗證時才回傳 TRUE。
       bool_and(c.convalidated) AS "全數已驗證"
-- 指定資料來源：FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid。
FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid
-- 篩選符合條件的資料列：WHERE t.relnamespace = 'public'::regnamespace。
WHERE t.relnamespace = 'public'::regnamespace
  -- 再加一個必須同時成立的篩選條件：AND t.relname IN ('room_types','amenities','room_type_amenities','rooms',。
  AND t.relname IN ('room_types','amenities','room_type_amenities','rooms',
                    -- 指定此查詢／程序需要的欄位、運算或值：'room_schedules','guests','reservations','reviews')。
                    'room_schedules','guests','reservations','reviews')
  -- 再加一個必須同時成立的篩選條件：AND c.contype IN ('p','f','u','c')。
  AND c.contype IN ('p','f','u','c')
-- 依指定欄位分組，供聚合函式統計：GROUP BY c.contype ORDER BY c.contype;。
GROUP BY c.contype ORDER BY c.contype;

-- ③ 種子資料筆數核對（合計 148 筆）
-- 用 UNION ALL 把每張表的實際筆數與預期筆數合在一起。
WITH counts(tbl, all_rows, expected) AS (
    -- 選出查詢需要的欄位或運算結果：SELECT 'room_types', count(*), 5 FROM public.room_types。
    SELECT 'room_types', count(*), 5 FROM public.room_types
    -- 計算聚合結果：UNION ALL SELECT 'amenities', count(*), 12 FROM public.amenities。
    UNION ALL SELECT 'amenities', count(*), 12 FROM public.amenities
    -- 計算聚合結果：UNION ALL SELECT 'room_type_amenities', count(*), 32 FROM public.room_type_amenities。
    UNION ALL SELECT 'room_type_amenities', count(*), 32 FROM public.room_type_amenities
    -- 計算聚合結果：UNION ALL SELECT 'rooms', count(*), 14 FROM public.rooms。
    UNION ALL SELECT 'rooms', count(*), 14 FROM public.rooms
    -- 計算聚合結果：UNION ALL SELECT 'room_schedules', count(*), 6 FROM public.room_schedules。
    UNION ALL SELECT 'room_schedules', count(*), 6 FROM public.room_schedules
    -- 計算聚合結果：UNION ALL SELECT 'guests', count(*), 25 FROM public.guests。
    UNION ALL SELECT 'guests', count(*), 25 FROM public.guests
    -- 計算聚合結果：UNION ALL SELECT 'reservations', count(*), 32 FROM public.reservations。
    UNION ALL SELECT 'reservations', count(*), 32 FROM public.reservations
    -- 計算聚合結果：UNION ALL SELECT 'reviews', count(*), 22 FROM public.reviews。
    UNION ALL SELECT 'reviews', count(*), 22 FROM public.reviews
)
-- 若正式使用後有新增訂單或評價，筆數不一定等於種子資料；這裡主要供初始匯入核對。
SELECT tbl AS "資料表", all_rows AS "實際", expected AS "預期",
       -- 指定此查詢／程序需要的欄位、運算或值：all_rows = expected AS "符合" FROM counts;。
       all_rows = expected AS "符合" FROM counts;

-- ④ 雙表重疊檢核（訂單×訂單、訂單×房務排程）預期皆 0 列
-- 把同一間房的兩筆訂單拿來比對，ID 大小限制避免自己比自己或同一組出現兩次。
SELECT 'reservation_overlap' AS "類型", r.room_number, a.reservation_id AS "紀錄一", b.reservation_id AS "紀錄二"
-- 指定資料來源：FROM public.reservations a JOIN public.reservations b。
FROM public.reservations a JOIN public.reservations b
  -- 指定關聯或索引使用的條件：ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id。
  ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id
-- 依後面的關聯條件連接資料表：JOIN public.rooms r ON r.room_id = a.room_id。
JOIN public.rooms r ON r.room_id = a.room_id
-- 排除取消訂單，兩個日期條件同時成立就代表住宿區間有交集。
WHERE a.status <> 'Cancelled' AND b.status <> 'Cancelled'
  -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
  AND a.check_in_date < b.check_out_date AND b.check_in_date < a.check_out_date
-- 指定此查詢／程序需要的欄位、運算或值：UNION ALL。
UNION ALL
-- 再檢查有效訂單是否撞到房務排程；兩類衝突都應該查不到資料。
SELECT 'schedule_conflict', r.room_number, b.reservation_id, sc.schedule_id
-- 指定資料來源：FROM public.reservations b JOIN public.room_schedules sc ON sc.room_id = b.…。
FROM public.reservations b JOIN public.room_schedules sc ON sc.room_id = b.room_id
-- 依後面的關聯條件連接資料表：JOIN public.rooms r ON r.room_id = b.room_id。
JOIN public.rooms r ON r.room_id = b.room_id
-- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
WHERE b.status <> 'Cancelled'
  -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
  AND b.check_in_date < sc.end_date AND sc.start_date < b.check_out_date;

-- ⑤ 確認進階物件存在（索引、View、函式/程序、Trigger）
-- 從系統目錄及 information_schema 找出預期的索引、View、函式與 Trigger。
SELECT 'index' AS "物件類型", indexname AS "名稱"
-- 指定資料來源：FROM pg_indexes。
FROM pg_indexes
-- 篩選符合條件的資料列：WHERE schemaname = 'public'。
WHERE schemaname = 'public'
  -- 再加一個必須同時成立的篩選條件：AND indexname IN (。
  AND indexname IN (
      -- 指定此查詢／程序需要的欄位、運算或值：'idx_guests_email_lower_unique','idx_guests_phone_norm',。
      'idx_guests_email_lower_unique','idx_guests_phone_norm',
      -- 指定此查詢／程序需要的欄位、運算或值：'idx_reservations_room_dates','idx_room_schedules_room_dates',。
      'idx_reservations_room_dates','idx_room_schedules_room_dates',
      -- 指定此查詢／程序需要的欄位、運算或值：'idx_reservations_guest_id','idx_rooms_type_active'。
      'idx_reservations_guest_id','idx_rooms_type_active'
  )
-- UNION ALL 將各類物件的名稱合在同一個結果，方便一次核對。
UNION ALL
-- 選出查詢需要的欄位或運算結果：SELECT 'view', table_name FROM information_schema.views。
SELECT 'view', table_name FROM information_schema.views
-- 篩選符合條件的資料列：WHERE table_schema = 'public'。
WHERE table_schema = 'public'
  -- 再加一個必須同時成立的篩選條件：AND table_name IN ('v_room_type_detail','v_room_rack_snapshot')。
  AND table_name IN ('v_room_type_detail','v_room_rack_snapshot')
-- 指定此查詢／程序需要的欄位、運算或值：UNION ALL。
UNION ALL
-- routine 包含函式與預存程序，不等於資料表。
SELECT 'routine', routine_name FROM information_schema.routines
-- 篩選符合條件的資料列：WHERE routine_schema = 'public'。
WHERE routine_schema = 'public'
  -- 再加一個必須同時成立的篩選條件：AND routine_name IN (。
  AND routine_name IN (
      -- 指定此查詢／程序需要的欄位、運算或值：'fn_normalize_phone','fn_get_available_rooms',。
      'fn_normalize_phone','fn_get_available_rooms',
      -- 指定此查詢／程序需要的欄位、運算或值：'sp_cancel_expired_reservations','sp_complete_past_reservations',。
      'sp_cancel_expired_reservations','sp_complete_past_reservations',
      -- 指定此查詢／程序需要的欄位、運算或值：'fn_prevent_reservation_conflict','fn_prevent_schedule_conflict',。
      'fn_prevent_reservation_conflict','fn_prevent_schedule_conflict',
      -- 指定此查詢／程序需要的欄位、運算或值：'fn_touch_reservation_updated_at'。
      'fn_touch_reservation_updated_at'
  )
-- 指定此查詢／程序需要的欄位、運算或值：UNION ALL。
UNION ALL
-- 確認自動檢查衝突與更新時間的 Trigger 有建立。information_schema 可能依事件列出同一個 Trigger 多次。
SELECT 'trigger', trigger_name FROM information_schema.triggers
-- 篩選符合條件的資料列：WHERE trigger_schema = 'public'。
WHERE trigger_schema = 'public'
  -- 再加一個必須同時成立的篩選條件：AND trigger_name IN (。
  AND trigger_name IN (
      -- 指定此查詢／程序需要的欄位、運算或值：'trg_reservations_no_overlap','trg_room_schedules_no_overlap',。
      'trg_reservations_no_overlap','trg_room_schedules_no_overlap',
      -- 指定此查詢／程序需要的欄位、運算或值：'trg_reservations_touch_updated_at'。
      'trg_reservations_touch_updated_at'
  )
-- 指定結果的排序方式：ORDER BY 1, 2;。
ORDER BY 1, 2;

-- ⑥ 確認舊 V2 物件 payments 與 v_room_type_revenue 已徹底移除（預期 0 列）
-- 新版已移除原本的付款及營收物件，這裡只查是否還有舊物件殘留，不會刪除資料。
SELECT table_name AS "殘留舊物件"
-- 指定資料來源：FROM information_schema.tables。
FROM information_schema.tables
-- 篩選符合條件的資料列：WHERE table_schema = 'public'。
WHERE table_schema = 'public'
  -- 再加一個必須同時成立的篩選條件：AND table_name IN ('payments', 'v_room_type_revenue', 'v_available_rooms_su…。
  AND table_name IN ('payments', 'v_room_type_revenue', 'v_available_rooms_summary');

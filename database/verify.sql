-- 豪華訂房系統 V3.0 唯讀驗證腳本（7 實體 8 表 · 雙跨表觸發器 · 零 payments）
-- ① 八張資料表與自動主鍵核對
WITH expected(tbl) AS (
    VALUES ('room_types'),('amenities'),('room_type_amenities'),('rooms'),
           ('room_schedules'),('guests'),('reservations'),('reviews')
)
SELECT e.tbl AS "資料表", t.table_name IS NOT NULL AS "存在",
       string_agg(c.column_name, ', ' ORDER BY c.ordinal_position)
           FILTER (WHERE c.is_identity = 'YES') AS "自動編號",
       count(c.column_name) AS "欄位數"
FROM expected e
LEFT JOIN information_schema.tables t
  ON t.table_schema = 'public' AND t.table_name = e.tbl AND t.table_type = 'BASE TABLE'
LEFT JOIN information_schema.columns c
  ON c.table_schema = t.table_schema AND c.table_name = t.table_name
GROUP BY e.tbl, t.table_name ORDER BY e.tbl;

-- ② 約束數量總覽（主鍵 8、外鍵 7、唯一 3、檢查 8）
SELECT c.contype AS "代碼",
       CASE c.contype WHEN 'p' THEN '主鍵' WHEN 'f' THEN '外鍵'
                      WHEN 'u' THEN '唯一' WHEN 'c' THEN '檢查' END AS "類別",
       count(*) AS "數量",
       bool_and(c.convalidated) AS "全數已驗證"
FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid
WHERE t.relnamespace = 'public'::regnamespace
  AND t.relname IN ('room_types','amenities','room_type_amenities','rooms',
                    'room_schedules','guests','reservations','reviews')
  AND c.contype IN ('p','f','u','c')
GROUP BY c.contype ORDER BY c.contype;

-- ③ 種子資料筆數核對（合計 146 筆）
WITH counts(tbl, all_rows, expected) AS (
    SELECT 'room_types', count(*), 5 FROM public.room_types
    UNION ALL SELECT 'amenities', count(*), 12 FROM public.amenities
    UNION ALL SELECT 'room_type_amenities', count(*), 32 FROM public.room_type_amenities
    UNION ALL SELECT 'rooms', count(*), 14 FROM public.rooms
    UNION ALL SELECT 'room_schedules', count(*), 6 FROM public.room_schedules
    UNION ALL SELECT 'guests', count(*), 25 FROM public.guests
    UNION ALL SELECT 'reservations', count(*), 30 FROM public.reservations
    UNION ALL SELECT 'reviews', count(*), 22 FROM public.reviews
)
SELECT tbl AS "資料表", all_rows AS "實際", expected AS "預期",
       all_rows = expected AS "符合" FROM counts;

-- ④ 雙表重疊檢核（訂單×訂單、訂單×房務排程）預期皆 0 列
SELECT 'reservation_overlap' AS "類型", r.room_number, a.reservation_id AS "紀錄一", b.reservation_id AS "紀錄二"
FROM public.reservations a JOIN public.reservations b
  ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id
JOIN public.rooms r ON r.room_id = a.room_id
WHERE a.status <> 'Cancelled' AND b.status <> 'Cancelled'
  AND a.check_in_date < b.check_out_date AND b.check_in_date < a.check_out_date
UNION ALL
SELECT 'schedule_conflict', r.room_number, b.reservation_id, sc.schedule_id
FROM public.reservations b JOIN public.room_schedules sc ON sc.room_id = b.room_id
JOIN public.rooms r ON r.room_id = b.room_id
WHERE b.status <> 'Cancelled'
  AND b.check_in_date < sc.end_date AND sc.start_date < b.check_out_date;

-- ⑤ 確認進階物件存在（索引、View、函式/程序、Trigger）
SELECT 'index' AS "物件類型", indexname AS "名稱"
FROM pg_indexes
WHERE schemaname = 'public'
  AND indexname IN (
      'idx_guests_email_lower_unique','idx_guests_phone_norm',
      'idx_reservations_room_dates','idx_room_schedules_room_dates',
      'idx_reservations_guest_id','idx_rooms_type_active'
  )
UNION ALL
SELECT 'view', table_name FROM information_schema.views
WHERE table_schema = 'public'
  AND table_name IN ('v_room_type_detail','v_room_rack_snapshot')
UNION ALL
SELECT 'routine', routine_name FROM information_schema.routines
WHERE routine_schema = 'public'
  AND routine_name IN (
      'fn_normalize_phone','fn_get_available_rooms',
      'sp_cancel_expired_reservations','sp_complete_past_reservations',
      'fn_prevent_reservation_conflict','fn_prevent_schedule_conflict',
      'fn_touch_reservation_updated_at'
  )
UNION ALL
SELECT 'trigger', trigger_name FROM information_schema.triggers
WHERE trigger_schema = 'public'
  AND trigger_name IN (
      'trg_reservations_no_overlap','trg_room_schedules_no_overlap',
      'trg_reservations_touch_updated_at'
  )
ORDER BY 1, 2;

-- ⑥ 確認舊 V2 物件 payments 與 v_room_type_revenue 已徹底移除（預期 0 列）
SELECT table_name AS "殘留舊物件"
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name IN ('payments', 'v_room_type_revenue', 'v_available_rooms_summary');

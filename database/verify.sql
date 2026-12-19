-- 在 hotel_booking 執行。全部查詢唯讀，可在 pgAdmin 分段選取查看各結果。
-- ① 六張公開資料表、欄位限制與自動主鍵。每列應有一個自動主鍵。
WITH expected(tbl) AS (VALUES ('room_types'),('rooms'),('guests'),('reservations'),('payments'),('reviews'))
SELECT e.tbl AS "資料表", t.table_name IS NOT NULL AS "存在",
       string_agg(c.column_name, ', ' ORDER BY c.ordinal_position)
           FILTER (WHERE c.is_identity = 'YES') AS "自動編號",
       string_agg(c.column_name, ', ' ORDER BY c.ordinal_position)
           FILTER (WHERE c.is_nullable = 'NO') AS "不可為空欄位"
FROM expected e
LEFT JOIN information_schema.tables t
  ON t.table_schema = 'public' AND t.table_name = e.tbl AND t.table_type = 'BASE TABLE'
LEFT JOIN information_schema.columns c
  ON c.table_schema = t.table_schema AND c.table_name = t.table_name
GROUP BY e.tbl, t.table_name ORDER BY e.tbl;

-- ② 檢視實際定義與驗證狀態。預期主鍵 6、外鍵 5、唯一 2、檢查 6。
SELECT t.relname AS "資料表", c.conname AS "約束名稱",
       CASE c.contype WHEN 'p' THEN '主鍵' WHEN 'f' THEN '外鍵'
                      WHEN 'u' THEN '唯一' WHEN 'c' THEN '檢查' END AS "類別",
       count(*) OVER (PARTITION BY c.contype) AS "此類總數",
       pg_get_constraintdef(c.oid) AS "定義", c.convalidated AS "已驗證"
FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid
WHERE t.relnamespace = 'public'::regnamespace
  AND t.relname IN ('room_types','rooms','guests','reservations','payments','reviews')
  AND c.contype IN ('p','f','u','c')
ORDER BY c.contype, t.relname, c.conname;

-- ③ 比對全表與本批筆數。以指定房型、房號及專用信箱辨識測試資料。
WITH g AS (SELECT guest_id FROM public.guests WHERE email LIKE 'hb4-%@example.invalid'),
b AS (SELECT reservation_id FROM public.reservations JOIN g USING (guest_id)),
counts(tbl, all_rows, batch_rows, expected) AS (
    SELECT 'room_types', count(*), count(*) FILTER (WHERE type_name IN
        ('標準單人房','豪華雙人房','尊爵雙人房','豪華四人房','總統套房')), 5 FROM public.room_types
    UNION ALL SELECT 'rooms', count(*), count(*) FILTER (WHERE room_number IN
        ('201','202','203','301','302','303','401','402','403','501','502','503','601','602')), 14 FROM public.rooms
    UNION ALL SELECT 'guests', count(*), (SELECT count(*) FROM g), 25 FROM public.guests
    UNION ALL SELECT 'reservations', count(*), (SELECT count(*) FROM b), 28 FROM public.reservations
    UNION ALL SELECT 'payments', count(*), count(*) FILTER (WHERE reservation_id IN (SELECT reservation_id FROM b)), 27 FROM public.payments
    UNION ALL SELECT 'reviews', count(*), count(*) FILTER (WHERE reservation_id IN (SELECT reservation_id FROM b)), 22 FROM public.reviews
)
SELECT tbl AS "資料表", all_rows AS "全表", batch_rows AS "本批", expected AS "預期",
       batch_rows = expected AS "符合" FROM counts;

-- ④ 核對各房型、房價、容量與房況，房間數依序應為 3、3、3、3、2。
SELECT t.type_name, t.base_price, t.capacity, count(r.room_id) AS "房間數",
       string_agg(r.room_number || ' ' || r.current_status, '、' ORDER BY r.room_number) AS "房況"
FROM public.room_types t LEFT JOIN public.rooms r USING (type_id)
GROUP BY t.type_id ORDER BY t.base_price;

-- ⑤ 比對所有有效訂單，同房間退房日可接下一筆入住日。預期零列。
SELECT r.room_number, a.reservation_id AS "訂單一", b.reservation_id AS "訂單二"
FROM public.reservations a JOIN public.reservations b
  ON a.room_id = b.room_id AND a.reservation_id < b.reservation_id
JOIN public.rooms r ON r.room_id = a.room_id
WHERE a.status <> 'Cancelled' AND b.status <> 'Cancelled'
  AND a.check_in_date < b.check_out_date AND b.check_in_date < a.check_out_date;

-- ⑥ 六表聯查，預期二十八列。先彙總付款避免重複計算；待付金額不計入實收。
WITH pay AS (
    SELECT reservation_id, count(*) AS entries, sum(amount) AS billed,
           sum(amount) FILTER (WHERE payment_status = 'Paid') AS paid,
           string_agg(payment_method || '/' || payment_status, ', ' ORDER BY payment_id) AS details,
           bool_and((payment_status = 'Paid' AND payment_date IS NOT NULL)
                 OR (payment_status = 'Pending' AND payment_date IS NULL)) AS dates_ok
    FROM public.payments GROUP BY reservation_id
)
SELECT b.reservation_id, g.last_name || g.first_name AS "房客", r.room_number, t.type_name,
       b.check_in_date, b.check_out_date, b.check_out_date - b.check_in_date AS "晚數",
       b.status, t.base_price, b.total_price, p.details, coalesce(p.paid,0) AS "實收",
       v.rating, v.comment,
       (b.check_out_date > b.check_in_date AND
        b.total_price = (b.check_out_date - b.check_in_date) * t.base_price) AS "房價正確",
       CASE WHEN b.status = 'Cancelled' THEN p.entries IS NULL
            ELSE coalesce(p.entries = 1 AND p.dates_ok AND p.billed = b.total_price
                AND CASE WHEN b.status = 'Pending' THEN p.paid IS NULL
                         ELSE p.paid = b.total_price END, false) END AS "付款正確",
       CASE WHEN b.status = 'Completed' THEN v.review_id IS NOT NULL
            AND v.rating BETWEEN 1 AND 5 AND v.created_at >= b.check_out_date
            AND v.created_at <= CURRENT_TIMESTAMP
            ELSE v.review_id IS NULL END AS "評價正確"
FROM public.reservations b
JOIN public.guests g USING (guest_id)
JOIN public.rooms r USING (room_id)
JOIN public.room_types t USING (type_id)
LEFT JOIN pay p USING (reservation_id)
LEFT JOIN public.reviews v USING (reservation_id)
WHERE g.email LIKE 'hb4-%@example.invalid'
ORDER BY b.check_in_date;

-- ⑦ 驗證進階資料庫物件（執行 advanced.sql 後檢查：索引、View、函式/程序、Trigger）
SELECT 'index' AS "物件類型", indexname AS "名稱"
FROM pg_indexes
WHERE schemaname = 'public'
  AND indexname IN (
      'idx_reservations_room_dates',
      'idx_reservations_guest_id',
      'idx_payments_reservation_id',
      'idx_rooms_type_status'
  )
UNION ALL
SELECT 'view', table_name
FROM information_schema.views
WHERE table_schema = 'public'
  AND table_name IN ('v_available_rooms_summary', 'v_room_type_revenue')
UNION ALL
SELECT 'routine', routine_name
FROM information_schema.routines
WHERE routine_schema = 'public'
  AND routine_name IN (
      'fn_get_available_rooms',
      'sp_cancel_expired_reservations',
      'fn_prevent_overlapping_reservations',
      'fn_touch_reservation_updated_at'
  )
UNION ALL
SELECT 'trigger', trigger_name
FROM information_schema.triggers
WHERE trigger_schema = 'public'
  AND trigger_name IN (
      'trg_reservations_no_overlap',
      'trg_reservations_touch_updated_at'
  )
ORDER BY 1, 2;
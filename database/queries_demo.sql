-- ============================================================================
-- 豪華訂房網站（Hotel Booking System）課堂 Demo 與評分查詢展示腳本
-- 涵蓋：3+ JOIN、COUNT/AVG/SUM/MAX/MIN、GROUP BY + HAVING、VIEW、
--       空房間判定函式、EXPLAIN ANALYZE 索引效能比較、安全 DELETE 交易示範
-- 執行前提：已完成 schema.sql → seed.sql → advanced.sql
-- ============================================================================

-- 1. 六表 JOIN 綜合明細查詢（reservations + guests + rooms + room_types + payments + reviews）
SELECT b.reservation_id,
       g.last_name || g.first_name AS guest_name,
       t.type_name,
       r.room_number,
       b.check_in_date,
       b.check_out_date,
       b.total_price,
       b.status,
       p.payment_status,
       v.rating
FROM public.reservations b
JOIN public.guests g ON g.guest_id = b.guest_id
JOIN public.rooms r ON r.room_id = b.room_id
JOIN public.room_types t ON t.type_id = r.type_id
LEFT JOIN public.payments p ON p.reservation_id = b.reservation_id
LEFT JOIN public.reviews v ON v.reservation_id = b.reservation_id
ORDER BY b.reservation_id;

-- 2. 五種聚合函式總覽（COUNT, SUM, AVG, MAX, MIN）
SELECT COUNT(*) AS active_orders,
       SUM(total_price) AS total_revenue,
       ROUND(AVG(total_price), 2) AS avg_order_amount,
       MAX(total_price) AS max_order_amount,
       MIN(total_price) AS min_order_amount
FROM public.reservations
WHERE status <> 'Cancelled';

-- 3. GROUP BY + HAVING 查詢 ①：營收達 5,000 元以上之房型分析
SELECT t.type_name,
       COUNT(b.reservation_id) AS booking_count,
       SUM(b.total_price) AS total_revenue,
       ROUND(AVG(b.total_price), 2) AS avg_order_amount,
       MAX(b.total_price) AS max_order_amount,
       MIN(b.total_price) AS min_order_amount
FROM public.room_types t
JOIN public.rooms r ON r.type_id = t.type_id
JOIN public.reservations b ON b.room_id = r.room_id
WHERE b.status <> 'Cancelled'
GROUP BY t.type_id, t.type_name
HAVING COUNT(b.reservation_id) >= 1
   AND SUM(b.total_price) >= 5000
ORDER BY total_revenue DESC;

-- 4. GROUP BY + HAVING 查詢 ②：平均評分達 4.0 星（含）以上之高評價房型
SELECT t.type_id,
       t.type_name,
       COUNT(v.review_id) AS review_count,
       ROUND(AVG(v.rating), 2) AS average_rating
FROM public.room_types t
JOIN public.rooms r ON r.type_id = t.type_id
JOIN public.reservations b ON b.room_id = r.room_id
JOIN public.reviews v ON v.reservation_id = b.reservation_id
GROUP BY t.type_id, t.type_name
HAVING COUNT(v.review_id) >= 1
   AND AVG(v.rating) >= 4.0
ORDER BY average_rating DESC, review_count DESC;

-- 5. GROUP BY + HAVING 查詢 ③：有效訂房至少 1 筆且累計金額 >= 3,000 元之活躍房客
SELECT g.guest_id,
       g.last_name || g.first_name AS guest_name,
       COUNT(b.reservation_id) AS order_count,
       SUM(b.total_price) AS total_spent
FROM public.guests g
JOIN public.reservations b ON b.guest_id = g.guest_id
WHERE b.status <> 'Cancelled'
GROUP BY g.guest_id, g.last_name, g.first_name
HAVING COUNT(b.reservation_id) >= 1
   AND SUM(b.total_price) >= 3000
ORDER BY total_spent DESC;

-- 6. 查詢兩張 VIEW（即時空房總覽 + 房型營收報表）
SELECT * FROM public.v_available_rooms_summary;
SELECT * FROM public.v_room_type_revenue;

-- 7. 呼叫「空房間判定函式」（查詢明天入住 2 晚、2 人、每晚上限 NT$ 3,500）
SELECT *
FROM public.fn_get_available_rooms(
    CURRENT_DATE + 1,
    CURRENT_DATE + 3,
    2,
    3500,
    NULL
);

-- 8. 索引效能分析（EXPLAIN ANALYZE — 供報告 Chapter 5 實驗數據記錄）
-- 註：若資料列數少（如 53 筆種子），PostgreSQL 可能選擇 Seq Scan；
--     可搭配 SET enable_seqscan = off; 觀察 Partial Index `idx_reservations_room_dates` 之命中。
EXPLAIN (ANALYZE, BUFFERS)
SELECT r.room_id, r.room_number
FROM public.rooms r
WHERE r.current_status = 'Available'
  AND NOT EXISTS (
      SELECT 1
      FROM public.reservations b
      WHERE b.room_id = r.room_id
        AND b.status <> 'Cancelled'
        AND b.check_in_date < CURRENT_DATE + 15
        AND b.check_out_date > CURRENT_DATE + 10
  );

-- 9. 安全交易示範：DELETE 已取消訂單（外層使用 ROLLBACK 不破壞種子資料）
BEGIN;
DELETE FROM public.reservations
WHERE status = 'Cancelled'
RETURNING reservation_id, room_id, status;
ROLLBACK;

-- 豪華訂房系統 V3.0（Option A）課堂展示查詢集（涵蓋 CRUD、多表 JOIN、5 種聚合函數與 2 組 HAVING，零商業營收）
SET search_path = public;
SET TIME ZONE 'Asia/Taipei';

-- ① 房型詳情與多對多設施彙總（4 表 JOIN + 聚合）
SELECT t.type_name, t.base_price, t.area_sqm, t.window_view, t.lighting_note,
       COUNT(DISTINCT r.room_id) FILTER (WHERE r.is_active) AS active_rooms,
       STRING_AGG(DISTINCT a.name, '、') AS amenities
FROM room_types t
LEFT JOIN rooms r ON r.type_id = t.type_id
LEFT JOIN room_type_amenities rta ON rta.type_id = t.type_id
LEFT JOIN amenities a ON a.amenity_id = rta.amenity_id
GROUP BY t.type_id
ORDER BY t.base_price;

-- ② 查詢指定日期區間之空房（整合 reservations 與 room_schedules 雙表半開區間）
SELECT * FROM fn_get_available_rooms(
    (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date + 1,
    (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date + 3,
    2,
    NULL,
    NULL
);

-- ③ 旅客公開價格與容量統計（COUNT / SUM / MIN / MAX / AVG）
SELECT COUNT(*) AS active_room_count,
       SUM(t.capacity) AS total_guest_capacity,
       MIN(t.base_price) AS min_nightly_price,
       MAX(t.base_price) AS max_nightly_price,
       ROUND(AVG(t.base_price), 0) AS avg_nightly_price
FROM rooms r
JOIN room_types t ON t.type_id = r.type_id
WHERE r.is_active = TRUE;

-- ④ HAVING 查詢 1：高評價房型排行（至少 3 則評價且平均 >= 4.0 星）
SELECT t.type_name,
       COUNT(v.review_id) AS review_count,
       ROUND(AVG(v.rating), 2) AS avg_rating
FROM room_types t
JOIN rooms r ON r.type_id = t.type_id
JOIN reservations b ON b.room_id = r.room_id
JOIN reviews v ON v.reservation_id = b.reservation_id
GROUP BY t.type_id, t.type_name
HAVING COUNT(v.review_id) >= 3 AND AVG(v.rating) >= 4.0
ORDER BY avg_rating DESC, review_count DESC;

-- ⑤ HAVING 查詢 2：當日尚有可訂空房之樓層統計
SELECT floor,
       COUNT(*) AS total_rooms,
       COUNT(*) FILTER (WHERE effective_status = 'Available') AS available_rooms
FROM v_room_rack_snapshot
GROUP BY floor
HAVING COUNT(*) FILTER (WHERE effective_status = 'Available') >= 1
ORDER BY floor;

-- ⑥ 今日即時房態快照（含清潔／維修排程區間）
SELECT floor, room_number, type_name, base_price, effective_status,
       check_in_date, check_out_date, block_start_date, block_end_date, block_reason
FROM v_room_rack_snapshot
ORDER BY room_number;

-- ⑦ 驗證「房客 01」名下所有訂單（含已評／待評已完成與未來可取消訂單）
SELECT b.reservation_id, r.room_number, t.type_name,
       b.check_in_date, b.check_out_date, b.status,
       (v.review_id IS NOT NULL) AS already_reviewed
FROM guests g
JOIN reservations b ON b.guest_id = g.guest_id
JOIN rooms r ON r.room_id = b.room_id
JOIN room_types t ON t.type_id = r.type_id
LEFT JOIN reviews v ON v.reservation_id = b.reservation_id
WHERE fn_normalize_phone(g.phone) = fn_normalize_phone('+886 900-000-001')
ORDER BY b.check_in_date DESC;

-- ⑧ 執行計畫檢視（驗證部分複合索引語法與資料量）
EXPLAIN SELECT 1 FROM reservations
WHERE room_id = 1 AND status <> 'Cancelled'
  AND check_in_date < CURRENT_DATE + 10 AND check_out_date > CURRENT_DATE + 8;

-- 豪華訂房系統 V3.0（Option A）課堂展示查詢集（涵蓋 CRUD、多表 JOIN、5 種聚合函數與 2 組 HAVING，零商業營收）
-- 固定使用 public schema 與台北時區，避免 Demo 因環境差異出現不同日期。
SET search_path = public;
SET TIME ZONE 'Asia/Taipei';

-- ① 房型詳情與多對多設施彙總（4 表 JOIN + 聚合）
SELECT t.type_name, t.base_price, t.area_sqm, t.window_view, t.lighting_note,
       -- 同一房間可能因多項設施被 JOIN 出多筆，所以用 DISTINCT 避免重複計算。
       COUNT(DISTINCT r.room_id) FILTER (WHERE r.is_active) AS active_rooms,
       STRING_AGG(DISTINCT a.name, '、') AS amenities
-- LEFT JOIN 即使房型沒有房間或設施，仍保留房型本身。
FROM room_types t
LEFT JOIN rooms r ON r.type_id = t.type_id
LEFT JOIN room_type_amenities rta ON rta.type_id = t.type_id
LEFT JOIN amenities a ON a.amenity_id = rta.amenity_id
-- 依房型彙總後才會得到每種房型一列，最後依房價排序。
GROUP BY t.type_id
ORDER BY t.base_price;

-- ② 查詢指定日期區間之空房（整合 reservations 與 room_schedules 雙表半開區間）
-- 直接呼叫資料庫的空房函式，傳入明天入住、大後天退房（共兩晚）。
SELECT * FROM fn_get_available_rooms(
    (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date + 1,
    (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Taipei')::date + 3,
    -- 參數依序是人數、每晚預算、總預算；兩個 NULL 表示不限制價格。
    2,
    NULL,
    NULL
);

-- ③ 旅客公開價格與容量統計（COUNT / SUM / MIN / MAX / AVG）
-- 這裡的統計以啟用中的實體客房為單位，包含房數、總容量和房價分布。
SELECT COUNT(*) AS active_room_count,
       SUM(t.capacity) AS total_guest_capacity,
       MIN(t.base_price) AS min_nightly_price,
       MAX(t.base_price) AS max_nightly_price,
       -- AVG 是對每間客房對應的房價取平均，不是對不同房型各算一次。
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
-- 先依房型分組計算星數，再由 HAVING 篩選分組後的統計結果。
GROUP BY t.type_id, t.type_name
HAVING COUNT(v.review_id) >= 3 AND AVG(v.rating) >= 4.0
-- 平均星數高的先顯示；同分時評價數較多的排在前面。
ORDER BY avg_rating DESC, review_count DESC;

-- ⑤ HAVING 查詢 2：當日尚有可訂空房之樓層統計
SELECT floor,
       COUNT(*) AS total_rooms,
       -- FILTER 只計算房態為 Available 的房間，總房數則包含該樓層的所有房間。
       COUNT(*) FILTER (WHERE effective_status = 'Available') AS available_rooms
FROM v_room_rack_snapshot
GROUP BY floor
-- HAVING 排除完全沒有空房的樓層。
HAVING COUNT(*) FILTER (WHERE effective_status = 'Available') >= 1
ORDER BY floor;

-- ⑥ 今日即時房態快照（含清潔／維修排程區間）
-- 直接讀房態 View，不必在展示查詢重寫訂單與房務日期判斷。
SELECT floor, room_number, type_name, base_price, effective_status,
       check_in_date, check_out_date, block_start_date, block_end_date, block_reason
FROM v_room_rack_snapshot
ORDER BY room_number;

-- ⑦ 驗證「房客 01」名下所有訂單（含已評／待評已完成與未來可取消訂單）
SELECT b.reservation_id, r.room_number, t.type_name,
       b.check_in_date, b.check_out_date, b.status,
       -- 是否已評價可由 review_id 是否存在判斷。
       (v.review_id IS NOT NULL) AS already_reviewed
FROM guests g
JOIN reservations b ON b.guest_id = g.guest_id
JOIN rooms r ON r.room_id = b.room_id
JOIN room_types t ON t.type_id = r.type_id
-- LEFT JOIN 保留尚未評價的訂單；電話先統一格式再比對。
LEFT JOIN reviews v ON v.reservation_id = b.reservation_id
WHERE fn_normalize_phone(g.phone) = fn_normalize_phone('+886 900-000-001')
ORDER BY b.check_in_date DESC;

-- ⑧ 執行計畫檢視（驗證部分複合索引語法與資料量）
-- EXPLAIN 只顯示預計採用的執行計畫，不會實際執行查詢或量測時間。
EXPLAIN SELECT 1 FROM reservations
WHERE room_id = 1 AND status <> 'Cancelled'
  AND check_in_date < CURRENT_DATE + 10 AND check_out_date > CURRENT_DATE + 8;

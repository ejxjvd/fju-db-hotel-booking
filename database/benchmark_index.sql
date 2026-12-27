-- ============================================================================
-- 可重現之複合部分索引效能基準測試（database/benchmark_index.sql）
-- 用途：於獨立測試庫生成 10,000 筆模擬訂單（含 25% Cancelled），
--       比較未建立房號／日期查詢索引與建立部分複合索引後的差異。
-- 注意：整份腳本在獨立暫存表內執行並於最後自動 DROP，不會污染正式資料。
-- ============================================================================

-- 用 TEMP TABLE 建獨立測試表，避免把模擬訂單混入網站正式資料。
CREATE TEMP TABLE bench_reservations (
    -- 這個主鍵本身有索引，但第一階段沒有測試用的房號／日期索引。
    reservation_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_id INTEGER NOT NULL,
    check_in_date DATE NOT NULL,
    check_out_date DATE NOT NULL,
    status TEXT NOT NULL
);

-- 產生 10,000 筆歷史訂單（分布在 14 間房、約 25% 為 Cancelled）
INSERT INTO bench_reservations (room_id, check_in_date, check_out_date, status)
-- 用取餘數把訂單分散到 14 間房，入住日分布在 1000 天內。
SELECT (g % 14) + 1 AS room_id,
       DATE '2024-01-01' + ((g * 3) % 1000) AS check_in_date,
       -- 每筆模擬訂單固定住兩晚，每 4 筆就安排 1 筆已取消的訂單。
       DATE '2024-01-01' + ((g * 3) % 1000) + 2 AS check_out_date,
       CASE WHEN g % 4 = 0 THEN 'Cancelled' ELSE 'Confirmed' END AS status
-- generate_series 一次產生 1 到 10000，省去手動寫一萬筆 INSERT。
FROM generate_series(1, 10000) AS g;

-- 更新統計資訊，讓 PostgreSQL 的查詢規劃器知道資料分布。
ANALYZE bench_reservations;

-- 對照組 1：尚未建立房號／日期的查詢索引（觀察是否使用 Seq Scan）
-- ANALYZE 會實際跑查詢並顯示耗時，BUFFERS 則顯示資料頁讀取／命中狀況。
EXPLAIN (ANALYZE, BUFFERS)
SELECT 1 FROM bench_reservations b
-- 兩次查詢都找同一間房、同一段日期內未取消且有重疊的訂單，才能公平比較。
WHERE b.room_id = 3
  AND b.status <> 'Cancelled'
  AND b.check_in_date < DATE '2025-06-15'
  AND b.check_out_date > DATE '2025-06-10';

-- 建立部分複合索引（排除 25% Cancelled 列）
-- 索引先依 room_id，再依入住／退房日排序；WHERE 讓取消的訂單不進索引，減少索引大小。
CREATE INDEX bench_idx_room_dates_partial
    ON bench_reservations (room_id, check_in_date, check_out_date)
    WHERE status <> 'Cancelled';

-- 新索引建立後再次更新統計資訊，再跑完全相同的查詢。
ANALYZE bench_reservations;

-- 對照組 2：啟用部分複合索引
-- 看執行計畫是否選用新索引，並和第一次的時間、Buffers 比較；不保證規劃器一定會選索引。
EXPLAIN (ANALYZE, BUFFERS)
SELECT 1 FROM bench_reservations b
WHERE b.room_id = 3
  AND b.status <> 'Cancelled'
  AND b.check_in_date < DATE '2025-06-15'
  AND b.check_out_date > DATE '2025-06-10';

-- 檢視表大小與部分索引大小（Bytes / KB）
-- 將表本體及這個部分索引的大小轉成容易閱讀的單位。
SELECT pg_size_pretty(pg_relation_size('bench_reservations')) AS table_size,
       pg_size_pretty(pg_relation_size('bench_idx_room_dates_partial')) AS partial_index_size;

-- 測試完成就刪除暫存表，索引也會一起移除。
DROP TABLE bench_reservations;

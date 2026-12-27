-- ============================================================================
-- 可重現之複合部分索引效能基準測試（database/benchmark_index.sql）
-- 用途：於獨立測試庫生成 10,000 筆模擬訂單（含 25% Cancelled），
--       比較無索引（Seq Scan）與部分複合索引 idx_reservations_room_dates 之差異。
-- 注意：整份腳本在獨立暫存表內執行並於最後自動 DROP，不會污染正式資料。
-- (這為測試訂單指令，並非實作內容)
-- ============================================================================

-- 用 TEMP TABLE 建獨立測試表，避免把模擬訂單混入網站正式資料。
CREATE TEMP TABLE bench_reservations (
    -- 這個主鍵本身有索引，但第一階段沒有測試用的房號／日期索引。
    reservation_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- 定義 房間 ID 欄位，型別為 INTEGER，不可留空。
    room_id INTEGER NOT NULL,
    -- 定義 入住日 欄位，型別為 DATE，不可留空。
    check_in_date DATE NOT NULL,
    -- 定義 退房日 欄位，型別為 DATE，不可留空。
    check_out_date DATE NOT NULL,
    -- 定義 狀態 欄位，型別為 TEXT，不可留空。
    status TEXT NOT NULL
);

-- 產生 10,000 筆歷史訂單（分布在 14 間房、約 25% 為 Cancelled）
-- 新增資料到指定資料表：INSERT INTO bench_reservations (room_id, check_in_date, check_out_date, sta…。
INSERT INTO bench_reservations (room_id, check_in_date, check_out_date, status)
-- 用取餘數把訂單分散到 14 間房，入住日分布在 1000 天內。
SELECT (g % 14) + 1 AS room_id,
       -- 將此運算或欄位的結果命名，方便後續查詢引用：DATE '2024-01-01' + ((g * 3) % 1000) AS check_in_date,。
       DATE '2024-01-01' + ((g * 3) % 1000) AS check_in_date,
       -- 每筆模擬訂單固定住兩晚，每 4 筆就安排 1 筆已取消的訂單。
       DATE '2024-01-01' + ((g * 3) % 1000) + 2 AS check_out_date,
       -- 依條件決定使用哪個值：CASE WHEN g % 4 = 0 THEN 'Cancelled' ELSE 'Confirmed' END AS status。
       CASE WHEN g % 4 = 0 THEN 'Cancelled' ELSE 'Confirmed' END AS status
-- generate_series 一次產生 1 到 10000，省去手動寫一萬筆 INSERT。
FROM generate_series(1, 10000) AS g;

-- 更新統計資訊，讓 PostgreSQL 的查詢規劃器知道資料分布。
ANALYZE bench_reservations;

-- 對照組 1：無索引（Seq Scan）
-- 顯示資料庫執行計畫，用來觀察查詢與索引：EXPLAIN (ANALYZE, BUFFERS)。
EXPLAIN (ANALYZE, BUFFERS)
-- 選出查詢需要的欄位或運算結果：SELECT 1 FROM bench_reservations b。
SELECT 1 FROM bench_reservations b
-- 兩次查詢都找同一間房、同一段日期內未取消且有重疊的訂單，才能公平比較。
WHERE b.room_id = 3
  -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
  AND b.status <> 'Cancelled'
  -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
  AND b.check_in_date < DATE '2025-06-15'
  -- 再加一個必須同時成立的篩選條件：AND b.check_out_date > DATE '2025-06-10';。
  AND b.check_out_date > DATE '2025-06-10';

-- 建立部分複合索引（排除 25% Cancelled 列）
-- 索引先依 room_id，再依入住／退房日排序；WHERE 讓取消的訂單不進索引，減少索引大小。
CREATE INDEX bench_idx_room_dates_partial
    -- 指定關聯或索引使用的條件：ON bench_reservations (room_id, check_in_date, check_out_date)。
    ON bench_reservations (room_id, check_in_date, check_out_date)
    -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
    WHERE status <> 'Cancelled';

-- 新索引建立後再次更新統計資訊，再跑完全相同的查詢。
ANALYZE bench_reservations;

-- 對照組 2：啟用部分複合索引
-- 看執行計畫是否選用新索引，並和第一次的時間、Buffers 比較；不保證規劃器一定會選索引。
EXPLAIN (ANALYZE, BUFFERS)
-- 選出查詢需要的欄位或運算結果：SELECT 1 FROM bench_reservations b。
SELECT 1 FROM bench_reservations b
-- 篩選符合條件的資料列：WHERE b.room_id = 3。
WHERE b.room_id = 3
  -- 排除已取消的訂單，已取消的房間不應繼續占用這段日期。
  AND b.status <> 'Cancelled'
  -- 既有訂單／排程的開始日早於新查詢的結束日，是半開區間重疊的第一個條件。
  AND b.check_in_date < DATE '2025-06-15'
  -- 再加一個必須同時成立的篩選條件：AND b.check_out_date > DATE '2025-06-10';。
  AND b.check_out_date > DATE '2025-06-10';

-- 檢視表大小與部分索引大小（Bytes / KB）
-- 將表本體及這個部分索引的大小轉成容易閱讀的單位。
SELECT pg_size_pretty(pg_relation_size('bench_reservations')) AS table_size,
       -- 將此運算或欄位的結果命名，方便後續查詢引用：pg_size_pretty(pg_relation_size('bench_idx_room_dates_partial')) AS partial_index_siz…。
       pg_size_pretty(pg_relation_size('bench_idx_room_dates_partial')) AS partial_index_size;

-- 測試完成就刪除暫存表，索引也會一起移除。
DROP TABLE bench_reservations;

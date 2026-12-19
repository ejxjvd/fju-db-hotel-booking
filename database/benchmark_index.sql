-- ============================================================================
-- 可重現之複合部分索引效能基準測試（database/benchmark_index.sql）
-- 用途：於獨立測試庫生成 10,000 筆模擬訂單（含 25% Cancelled），
--       比較無索引（Seq Scan）與部分複合索引 idx_reservations_room_dates 之差異。
-- 注意：整份腳本在獨立暫存表內執行並於最後自動 DROP，不會污染正式資料。
-- ============================================================================

CREATE TEMP TABLE bench_reservations (
    reservation_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_id INTEGER NOT NULL,
    check_in_date DATE NOT NULL,
    check_out_date DATE NOT NULL,
    status TEXT NOT NULL
);

-- 產生 10,000 筆歷史訂單（分布在 14 間房、約 25% 為 Cancelled）
INSERT INTO bench_reservations (room_id, check_in_date, check_out_date, status)
SELECT (g % 14) + 1 AS room_id,
       DATE '2024-01-01' + ((g * 3) % 1000) AS check_in_date,
       DATE '2024-01-01' + ((g * 3) % 1000) + 2 AS check_out_date,
       CASE WHEN g % 4 = 0 THEN 'Cancelled' ELSE 'Confirmed' END AS status
FROM generate_series(1, 10000) AS g;

ANALYZE bench_reservations;

-- 對照組 1：無索引（Seq Scan）
EXPLAIN (ANALYZE, BUFFERS)
SELECT 1 FROM bench_reservations b
WHERE b.room_id = 3
  AND b.status <> 'Cancelled'
  AND b.check_in_date < DATE '2025-06-15'
  AND b.check_out_date > DATE '2025-06-10';

-- 建立部分複合索引（排除 25% Cancelled 列）
CREATE INDEX bench_idx_room_dates_partial
    ON bench_reservations (room_id, check_in_date, check_out_date)
    WHERE status <> 'Cancelled';

ANALYZE bench_reservations;

-- 對照組 2：啟用部分複合索引
EXPLAIN (ANALYZE, BUFFERS)
SELECT 1 FROM bench_reservations b
WHERE b.room_id = 3
  AND b.status <> 'Cancelled'
  AND b.check_in_date < DATE '2025-06-15'
  AND b.check_out_date > DATE '2025-06-10';

-- 檢視表大小與部分索引大小（Bytes / KB）
SELECT pg_size_pretty(pg_relation_size('bench_reservations')) AS table_size,
       pg_size_pretty(pg_relation_size('bench_idx_room_dates_partial')) AS partial_index_size;

DROP TABLE bench_reservations;

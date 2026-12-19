# PostgreSQL 17 資料庫設計文件

相容 **PostgreSQL 16 / 17 / 18**（正式雲端部署採用 **Azure Database for PostgreSQL Flexible Server 17**，`SSL require`）。依序執行：`database/schema.sql` → `database/seed.sql` → `database/advanced.sql` → `database/verify.sql`。

## 1. 課本標準 E-R Diagram 與 Schema Diagram

本專案嚴格區分 **概念層（E-R Diagram）** 與 **邏輯層（Relational Schema Diagram）**，完全對齊 **Silberschatz, Korth & Sudarshan, *Database System Concepts* 6th Ed.**：

- **E-R Diagram**（Ch. 7 · Slides 7.17, 7.21–7.26, 7.66–7.67）：`report/assets/fig1_er_diagram.png`、`report/ER_Diagram.drawio`
  - 6 個實體集、5 個菱形關係集、**31 個非冗餘屬性**。依 **Ch. 7.4** 移除全部 5 個冗餘屬性（`rooms.type_id`、`reservations.guest_id`、`reservations.room_id`、`payments.reservation_id`、`reviews.reservation_id`）。
  - 單線箭頭 `→` 表示「一」、無線頭表示「多」、雙線 `══` 表示「完全參與（Total Participation）」。
  - `has_review`：`reservations ← ◇ ══► reviews`（`reviews` 端同時具有 `NOT NULL` 完全參與雙線與 `UNIQUE` 至多一筆箭頭）。
- **Relational Schema Diagram**（Ch. 2 Fig. 2.8 · Ch. 7.6 轉換還原）：`report/assets/fig2_schema_diagram.png`、`report/Schema_Diagram.drawio`
  - 6 張關聯表、**完整 36 欄**、**5 條正交 FK→PK 箭頭**（零交叉，僅標示主鍵底線與外鍵箭頭；其餘約束列於下方資料字典）。

## 2. 資料字典（6 表、36 欄、121 筆動態種子）

PK 皆為 `INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY`；未標 `?` 皆為 `NOT NULL`；`M` = `NUMERIC(12,2)`、`T` = `TIMESTAMPTZ`。

| 資料表 | 種子 | 欄位（含 `advanced.sql` 演進欄位 `*`） |
| --- | ---: | --- |
| `room_types` | 5 | `type_id` PK, `type_name`, `description`?, `base_price` M, `capacity` INT |
| `rooms` | 14 | `room_id` PK, `room_number` UQ, `type_id` FK→`room_types`, `current_status` |
| `guests` | 10 | `guest_id` PK, `first_name`, `last_name`, `email` (`lower(email)` 唯一索引), `phone`, `identification_number`? |
| `reservations` | 10 | `reservation_id` PK, `guest_id` FK→`guests`, `room_id` FK→`rooms`, `check_in_date` DATE, `check_out_date` DATE, `total_price` M, `status`, `guest_count`* INT DEFAULT 1, `created_at` T, `updated_at`* T |
| `payments` | 9 | `payment_id` PK, `reservation_id` FK→`reservations`, `amount` M, `payment_method`, `payment_status`, `payment_date` T? |
| `reviews` | 5 | `review_id` PK, `reservation_id` UQ FK→`reservations`, `rating` SMALLINT, `comment`?, `created_at` T |

**約束總計**：6 個 PK、5 個 FK、2 個 UNIQUE（`rooms.room_number`、`reviews.reservation_id`）、1 個函數唯一索引（`idx_guests_email_lower_unique`）、**11 個 CHECK**（`schema.sql` 6 個 + `advanced.sql` 5 個：`guest_count > 0` 與 4 個狀態／方式值域 CHECK）。

> 註：依方案 B，前端已移除線上假模擬付款頁，但 `payments` 表完整保留作為帳務紀錄與 `/analytics` 實收營收分析來源。

## 3. 進階物件（`database/advanced.sql`）與空房間判定

- **4 組效能索引**（另加 `idx_guests_email_lower_unique`）：`idx_reservations_room_dates`（部分複合索引 `WHERE status <> 'Cancelled'`）、`idx_reservations_guest_id`、`idx_payments_reservation_id`、`idx_rooms_type_status`。
- **2 張檢視表**：`v_available_rooms_summary`、`v_room_type_revenue`（`paid_totals` + `review_stats` CTE 預先聚合防 Fan-out）。
- **空房間判定**：採半開區間 `[check_in_date, check_out_date)`，`check_in_date < requested_end AND check_out_date > requested_start` 判為重疊（退房日可接同日入住），封裝於 `fn_get_available_rooms()`。
- **防超賣與併發控制**：應用層採 `SELECT ... FOR UPDATE OF r` + 二次 `NOT EXISTS`（避免 PostgreSQL `READ COMMITTED` 下 `EvalPlanQual` 不重評子查詢盲點）；DB 層 `trg_reservations_no_overlap` 先執行 `PERFORM 1 FROM public.rooms WHERE room_id = NEW.room_id FOR UPDATE;` 序列化直插檢查並回傳 `23P01`。
- **逾期取消**：`sp_cancel_expired_reservations` 與 `expire_pending.py` 皆採 `reservations → payments` 一致鎖序，重檢 `payment_status = 'Paid'` 消除競態。

## 4. 索引效能基準（選配實機量測）

可於測試環境執行 `database/benchmark_index.sql`（暫存表 10,000 筆訂單、25% 取消率）取得真實 `EXPLAIN (ANALYZE, BUFFERS)` 執行計畫與耗時數據。

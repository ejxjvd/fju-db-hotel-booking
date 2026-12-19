# 已知限制與邊界說明（V2.0 / 方案 B）

| 項目 | 現況與後續建議 |
| --- | --- |
| **線上假付款已下架（方案 B）** | 未串接真實第三方金流前，依嚴謹 Demo 原則已停用 `/payment` 與 `POST /api/payments`（回 `404`）；`payments` 表僅供歷史帳務與 `/analytics` 統計。 |
| **多程序狀態不共享** | `Idempotency-Key` 與 AI 限流表存於程序記憶體；雲端部署採 Gunicorn `--workers=1 --threads=4`，水平擴充前應改用 Redis 或 DB 表。 |
| **房況無維護區間** | `rooms.current_status`（`Cleaning`/`Maintenance`）會排除全部日期，未來可擴充 `room_blocks(room_id, start_date, end_date)`。 |
| **逾期 Pending 釋放** | `sp_cancel_expired_reservations` 與 `expire_pending.py` 已實作無競態取消邏輯，目前尚未掛載自動排程 Cron。 |
| **Regex 詞法解析邊界** | Layer 1 零原始文字隔離確保 Groq 看不到數學題，但極端隱喻或拆分詞彙可能降低條件抽取召回率。 |
| **實機 `EXPLAIN ANALYZE` 基準** | 報告中的 536 / 2,679 列（~94.6%）係均勻分布理論估算（非實測毫秒），實機數據可執行 `database/benchmark_index.sql` 取得。 |
| **真實雲端冒煙驗收** | 本機 18/18 離線測試已完成；待匯入 Azure PG 17 與上傳 `release.zip` 後執行 `scripts/smoke_test_live.py` 完成真實 E2E 驗收。 |
| **測試與正式組員名單** | 正式報告與簡報待使用者補入其餘 3 位真實隊友姓名／學號、Demo 影片與海報。 |

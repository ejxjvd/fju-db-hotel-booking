# 組員工作分配與口試必考 12 題準備稿（V3.0 Option A）

## 一、組員工作分配表

| 組員 | 學號 | 負責模組 | 具體交付成果 | 人工完成／審核部分 |
|---|---|---|---|---|
| 林庭聖（組長） | `412261755` | 架構整合與雲端部署 | Option A 務實六角架構、Azure PostgreSQL 17、App Service、報告 V3 & 簡報 V4、Live Demo | 雲端權限設定、SSL 安全驗證、環境變數保管、回退標籤與最終驗收 |
| 資料庫設計成員 | `請填寫` | 資料庫設計與正規化 | 7 強實體 E-R 圖、8 表 Schema 圖、1NF→BCNF / Heath 證明、`schema.sql`、`seed.sql`（148 筆）、`advanced.sql` | 逐頁核對 Silberschatz ch2/ch7 圖例、移除假 `payments` 與寫死 `current_status` |
| 後端併發與資安成員 | `請填寫` | 交易安全與紅隊加固 | 雙跨表父鎖觸發器、`_lock_preferred_room` 防改價、`_upsert_guest_safe` 409、Default-Deny CSRF、限流器 | 實測併發防死鎖（23P01）、跨午夜 `Asia/Taipei` 時區、紅隊 7 P0 + 5 P1 修復 |
| AI 與測試成員 | `請填寫` | AI ACL 與自動化驗證 | `GroqConciergeAdapter`、三層防離題與數字驗證器、GoF Strategy 評價、18+2+11 測試與冒煙腳本 | 驗證高透光/窗戶語意推薦、混合注入 0-Token 攔截、AI 使用透明報告 |

---

## 二、教授口試高頻防禦問答（12 題標準回答）

### Q1：E-R 圖為何沒有 `rooms.type_id` 與 `reservations.guest_id`？
- 依 **Silberschatz 6th Ed. Ch. 7.4**（Removing Redundant Attributes），強實體集不可重複擺放已由關係菱形表達之外鍵屬性；因此概念層僅呈現 **43 個非冗餘屬性**。這 7 個 FK 屬性會在邏輯層 Schema Diagram（Ch. 7.6 轉換）時才還原繪製（50 − 7 = 43）。

### Q2：E-R 圖上的 `0..*` 與 `1..1` 為何標在該側？
- 嚴格遵循 **`ch7.pdf` p.7.27**（Alternative Notation for Cardinality Limits）：`l..h` 標註於「**參與該關係的實體端**」（如 `instructor 0..* — advisor — 1..1 student`），與 UML 相反。下限 `1` 對應雙線（Total Participation），上限 `1` 對應箭頭（To-One）。

### Q3：為什麼不另建 `available_rooms` 資料表？
- 「空房間」並非靜態實體，而是對任意查詢半開區間 `[check_in, check_out)` 由 `rooms` 扣除重疊之 `reservations` 與 `room_schedules` 即時運算的**衍生狀態（Derived State）**。強行建表會造成更新異常與無限未來日期膨脹，違背 3NF。

### Q4：移除 `payments` 後如何仍符合課程「≥ 6 張表」規定？
- V3.0 採誠實工程原則移除假金流 `payments`，改行台灣旅宿常見「現場付款預約制（Pay-at-Hotel）」，並新增具備真實價值的 `amenities`（12）、`room_type_amenities`（32）與 `room_schedules`（6），升為 **7 強實體集 / 8 張正規化關聯表 / 50 欄位**，且每張表皆有真實業務功能。

### Q5：`amenities` 為什麼不直接用 PostgreSQL `TEXT[]` 陣列？
- 陣列欄位違反 1NF 原子性，無法建立標準 FK 參照完整性與跨房型設施分類統計。採獨立橋接表 `room_type_amenities(type_id, amenity_id)`（複合主鍵 + 2 條 FK）完全符合課本 Ch. 7.6.2 多對多轉換規則。

### Q6：`reservations.total_price` 是否違反 3NF？
- **否！** `total_price` 係記錄「下單當下成交總價」的**時態價格快照（Temporal Price Snapshot）**。未來 `room_types.base_price` 調漲時，歷史訂單金額絕不可隨之變動，因此不構成遞移相依。

### Q7：同時新增訂房與維修排程，如何防跨表死鎖（`40P01`）與幻寫？
- `trg_reservations_no_overlap` 與 `trg_room_schedules_no_overlap` 兩個觸發器第一行皆統一執行：
  ```sql
  PERFORM 1 FROM public.rooms WHERE room_id = NEW.room_id FOR UPDATE;
  ```
- 統一鎖序（Lock Ordering Protocol）強制序列化寫入；後取得鎖者進入 `IF EXISTS` 時看到已提交快照，立即拋出標準 SQLSTATE `23P01`（`exclusion_violation`）。

### Q8：應用層已經 `FOR UPDATE` 鎖房了，為何還要補執行第二次 `NOT EXISTS`？
- PostgreSQL 預設 `READ COMMITTED` 的 `EvalPlanQual` 機制在等待鎖釋放後，**只會重評主表條件**，不會自動重評 `NOT EXISTS` 子查詢內其他交易剛提交的新訂單；因此取得鎖後必須再執行一次 `DOUBLE_NO_OVERLAP` 防止幻讀。

### Q9：如何證明 AI 推薦不是寫死關鍵字或假 AI？
- Azure 線上冒煙測試實測「請問有沒有高透光房型」（2,155 ms）與「請問有沒有房間窗戶」（1,391 ms）均實際呼叫 Groq API（`openai/gpt-oss-120b`），且我們將 `room_types` 詳細規格與 `amenities` 結構化注入模型，產生差異化的真實推薦與自然語意理由。

### Q10：攻擊者竄改 POST 參數把 601 套房改成 NT$ 1,800 會怎樣？
- `PostgresReservationRepo._lock_preferred_room` 強制執行 `WHERE r.room_id = %s AND r.type_id = %s AND r.is_active = TRUE`；實機冒煙測試已驗證立即回傳 **HTTP 400** 拒絕。

### Q11：為何不用手機末 4 碼查單或評價？
- 末 4 碼僅 10,000 種組合，極易遭自動化腳本窮舉竊取房客個資。系統強制驗證**完整正規化手機（7–15 碼）**，搭配 Per-IP 滑動視窗限流（10 次 / 300 秒）與 GoF Strategy 雙模式驗證（已移除舊版 32 碼評價碼，並內建一鍵實測範例帳號與 3 筆未評已完成住宿）。

### Q12：為什麼保留原生 psycopg SQL 而不換成 SQLAlchemy ORM？
- 本專題屬資料庫系統核心課程，依 Vaughn Vernon《IDDD》Ch. 12 `Persistence-Oriented Repository` 刻意保留透明可稽核的參數化 SQL，讓老師可直接檢驗 `FOR UPDATE`、`LATERAL JOIN`、`HAVING`、Expression Index 與 Partial Index。

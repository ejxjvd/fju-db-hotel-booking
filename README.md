# 飯店訂房系統 V3.0（Option A — Pragmatic Hexagonal Lite DDD + Azure + Groq AI）

輔仁大學資訊工程學系「資料庫系統概論」期末專題（獨立升級版專案 `fju-db-hotel-booking`；原 `HotelBooking_V1.0-RC.zip` 與學長舊簡報完整保留未動）。

- **Live Demo (Azure)**：https://fju-hotelrv-e4gvg5d2cphhdyc2.japaneast-01.azurewebsites.net
- **Demo 測試帳號**：手機 `0900-000-001` ／ Email `hb4-01@example.invalid`（含 1 筆已評完成 `201`、1 筆待評完成 `203`、1 筆未來可取消 `401`）

## 核心特色（V3.0 Option A）

1. **7 強實體集 / 8 張 3NF/BCNF 正規化關聯表 / 50 欄位 / 148 筆種子資料**
   - 主動移除無真實金流之 `payments` 表，改採「**現場付款預約制（Pay-at-Hotel）**」。
   - 新增設施字典 `amenities`、M:N 橋接表 `room_type_amenities`（雙欄複合主鍵）與日期區間排程 `room_schedules`（取代寫死之 `rooms.current_status`）。
   - 嚴格遵循 **Silberschatz, Korth & Sudarshan 6th Ed.** 繪製雙圖：
     - **E-R Diagram**（`ch7.pdf` p.7.16, 7.22–7.27, 7.34：7 強實體集、6 關係集、43 非冗餘屬性、`l..h` 標於參與實體端）：`report/assets/fig1_er_diagram_v3.png` & `report/ER_Diagram_V3.drawio`
     - **Relational Schema Diagram**（`ch2.pdf` p.2.8：8 關聯表、50 欄位、7 條零交叉 FK→PK 正交箭頭）：`report/assets/fig2_schema_diagram_v3.png` & `report/Schema_Diagram_V3.drawio`
2. **務實六角架構 DDD（參考《Implementing Domain-Driven Design》）與 GoF 設計模式**
   - `domain/`（零外部依賴）：不可變 Value Objects（`StayPeriod` / `GuestName` / `PhoneNumber` / `EmailAddress` / `Money` / `RoomFloor`）、`ReservationPolicy` 嚴格 AND 取消規則、GoF `ReviewVerificationStrategy` 雙模式評價（已移除舊版評價碼）、`HotelDomainGuardrailSpec` 與 Layer 3 數字驗證器。
   - `application/`：Use Case 編排、CQRS 唯讀房態查詢與本地語意降級加權。
   - `infrastructure/`：`PostgresRoomCatalogRepo` / `PostgresReservationRepo`（原生參數化 psycopg SQL、advisory lock + 409 防接管、`AND r.type_id = %s` 防改價）、`GroqConciergeAdapter` ACL 防腐層。
   - `presentation/`：全域 Default-Deny CSRF、安全標頭（`no-store` / `DENY` / `nosniff`）與 `SlidingWindowRateLimiter`。
3. **雙跨表父鎖防死鎖觸發器（`database/advanced.sql`）**
   - `trg_reservations_no_overlap` 與 `trg_room_schedules_no_overlap` 統一先鎖 `public.rooms(room_id) FOR UPDATE`，消除併發幻寫與 `40P01` 死鎖，衝突拋出標準 SQLSTATE `23P01`。
   - `fn_get_available_rooms()` 雙重 `NOT EXISTS` 整合有效訂單與清潔/維修排程，並命中複合部分索引 `idx_reservations_room_dates` 與 `idx_room_schedules_room_dates`。
4. **完整解決 11 項實機缺陷 & 紅隊 7 P0 + 5 P1 資安加固**
   - `/rooms` 與 `/rooms/<id>` 豐富房型詳情內頁（窗景、採光、坪數、床型、設施與評論，同步餵入 AI）。
   - `/availability` 旅客版零營收即時房態儀表板（`/analytics` → 302、`/api/analytics` → 410），全館合計與每房卡皆可一鍵「立即下訂此房」。
   - `/booking` 預選顯示樓層與房號（如 `4F · 401 號房`）與同房型切換下拉選單。
   - `/my-bookings` 自助查單與入住日前取消釋放房間。
   - `/reviews` 雙模式評價（手機+Email 挑選多筆 / 訂房編號+完整手機；已移除舊版評價碼，內建「一鍵帶入實測範例帳號」按鈕與 3 筆未評已完成住宿）。
   - `/ai-booking` 串接 Groq API（`openai/gpt-oss-120b`，`max_completion_tokens=1500`，自動備援 `llama-3.1-8b-instant`），`<guest_query>` 定界隔離與 0-Token 硬性攔截離題與混合注入。
5. **最新交付文件（`report/` — 第 15 組正式版，零雜物、含 QR Code）**
   - **期末書面報告（嚴格依期中報告範本，11 頁）**：`report/資料庫專題_期末報告_V4.docx` & `.pdf`
   - **15 分鐘精煉簡報（12 頁，標楷體 + Times New Roman，純淨無字框 ER/Schema＋獨立可編輯圖例/附註＋作弊模式備忘稿）**：`report/HotelBooking_Presentation_V6_15min.pptx` & `.pdf`
   - **口試準備與分工稿**：`report/Team_Division_and_Oral_QA.md`

## 快速驗證指令

```powershell
# 執行離線紅綠單元測試（18 passed, 2 skipped）
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_*.py" -v

# 對 Azure 正式站執行 9 組 11 項線上冒煙測試
.\.venv\Scripts\python.exe scripts\smoke_test_live.py

# 重建 V3 課本標準雙圖
.\.venv\Scripts\python.exe "C:\Users\qaref\.gemini\antigravity\brain\fc3c848b-4156-4b11-8d58-7aed7ce0561a\scratch\build_textbook_diagrams_v3.py"
```

> 回退保護標籤：`v2.0-pre-v3-stable`（commit `50d9217`）。本專案依指示僅做本機 commit 與 Azure 部署，未推送至 GitHub。

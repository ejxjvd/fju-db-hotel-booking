# 組員工作分配與口試必考 6 題準備稿

## 一、組員工作分配表（請填入實際姓名與學號）

| 組員 | 學號 | 負責模組 | 具體交付成果 | 人工完成／審核部分 |
|---|---|---|---|---|
| 組員 A（組長） | `請填寫` | 雲端部署與架構整合 | Azure PostgreSQL 17、App Service、GitHub Actions CI/CD、GitHub Pages | 雲端權限設定、SSL 安全驗證、環境變數保管、最終合併測試 |
| 組員 B | `請填寫` | 資料庫設計與進階 SQL | 6 表 ER 圖、1NF→3NF 正規化、`schema.sql`、`advanced.sql`、`queries_demo.sql` | 決定半開區間防超賣規則、設計部分索引／View／Trigger、執行 `EXPLAIN ANALYZE` |
| 組員 C | `請填寫` | 後端 API 與交易安全 | Flask 路由、訂房鎖房（`FOR UPDATE`）、模擬付款、`DELETE` API、`/analytics` | 驗證競爭條件不超賣、CSRF 與 Session 授權、房客 Email 去重邏輯 |
| 組員 D | `請填寫` | AI 推薦介面與文件簡報 | `/ai-booking` 直接訂房頁、Groq API 串接、雙層防離題、報告／簡報／Demo 錄影 | 設計「解釋一元二次方程式」等離題攔截測試、撰寫 AI Usage Report 與口試 QA |

---

## 二、教師特別要求：口試必考 6 題標準回答

### Q1：ER Diagram 為何如此設計？
- 我們將上一屆學長只有 4 張表的設計擴充為 **6 張核心表**：`room_types`、`rooms`、`guests`、`reservations`、`payments`、`reviews`。
- 拆分 `room_types` 與 `rooms`（1:N）避免每間房重複儲存價格與容量；獨立 `guests` 表並設 `email UNIQUE` 避免重訂重複儲存個資。
- 新增 `payments`（1:N，支援待付／重試／稽核紀錄）與 `reviews`（1:0..1，以 `reservation_id UNIQUE` 保證每筆完成住宿的訂單最多一則評價）。
- `reservations.total_price` 採**價格快照（Snapshot）**設計，即使未來 `room_types.base_price` 調整，歷史訂單成交金額仍不會被篡改。

### Q2：資料表如何正規化？（1NF → 2NF → 3NF）
- **1NF**：所有欄位皆為原子值（不可再分的純量型別），不存逗號分隔的房號或評論陣列；每表皆有自動識別主鍵 `GENERATED ALWAYS AS IDENTITY`。
- **2NF**：所有資料表均採用單一欄位代理主鍵（無複合主鍵），因此不存在非鍵屬性對主鍵之「部分相依」。
- **3NF**：消除了「遞移相依」——原本若將房型名稱、容納人數、基準房價塞進 `rooms`，會造成 `room_id → type_id → {type_name, base_price, capacity}` 的遞移相依；拆成 `room_types` 與 `rooms` 後即消除更新異常。同理將房客姓名電話獨立為 `guests`，將付款明細與評價獨立為 `payments`、`reviews`。
- *受控反正規化說明*：`reservations.total_price` 雖可由晚數×房價推導，但為歷史交易稽核之「價格快照」，屬商業系統必備的故意冗餘，而非正規化錯誤。

### Q3：SQL JOIN 如何運作？
- **INNER JOIN**：如 `reservations JOIN rooms USING (room_id) JOIN room_types USING (type_id)`，用於取得每筆有效訂單對應的房號與房型規格，只回傳兩表皆匹配成功的資料列。
- **LEFT JOIN**：如 `room_types LEFT JOIN rooms LEFT JOIN reservations LEFT JOIN reviews`，用於評價統計與營收總覽，確保「尚未有訂單或評價」的房型仍會保留在結果中（並使用 `COUNT(v.review_id)` 而非 `COUNT(*)`，避免無評價被誤算成 1 則）。
- **避免扇出放大（Fan-out）**：在 `recommendations.py` 與 `v_room_type_revenue` 中，我們先用 CTE（`WITH scores AS (...)`、`WITH paid_totals AS (...)`）將評價與付款各自按房型／訂單聚合後再 `LEFT JOIN`，避免多筆評價或多筆付款讓可訂房數與營收重複加總。

### Q4：Index 為何建立？
- 我們在 `database/advanced.sql` 建立了 4 個針對性索引，最重要的核心索引是**複合部分索引（Partial Composite Index）**：
  ```sql
  CREATE INDEX idx_reservations_room_dates
      ON public.reservations (room_id, check_in_date, check_out_date)
      WHERE status <> 'Cancelled';
  ```
- **建立原因**：每次執行空房間判定（`NOT EXISTS`）與防超賣觸發器檢查時，都要依 `room_id` 過濾非 `Cancelled` 訂單並比對日期區間重疊。加上 `WHERE status <> 'Cancelled'` 可排除歷史取消紀錄、縮小索引體積並降低寫入成本；另外建立 `idx_reservations_guest_id`、`idx_payments_reservation_id`、`idx_rooms_type_status` 加速外鍵關聯 `JOIN` 與房況篩選。
- 在 53 筆小量種子下 PostgreSQL 查詢最佳化器可能仍選 Seq Scan（因整表讀進一頁記憶體更快）；在報告 Chapter 5 中我們也說明了搭配 `SET enable_seqscan = off;` 與大量訂單資料下透過 `EXPLAIN (ANALYZE, BUFFERS)` 驗證索引命中差異的方法。

### Q5：AI 在專題中扮演何種角色？
- 系統採用「**AI 輔助排序與推薦，資料庫掌控所有事實**」的架構，提供獨立的 `/ai-booking` 直接訂房介面（串接 **Groq API 免費高速推論**，並相容 GitHub Models / Gemini / OpenAI）。
- **資料真實性保護**：AI 不得自由編造房價、空房數或 SQL；所有候選房型皆先由 PostgreSQL 篩選，AI 只能從資料庫提供的候選 `type_id` 與允許的推薦理由代碼中選擇，並於收到回應後二次查詢資料庫核對未異動才顯示。
- **雙層硬性防離題（Hard Guardrail）**：為防止使用者把訂房平台當成通用聊天機器人，我們在 Layer 1（後端規則 Gatekeeper，呼叫 LLM 前直接攔截）與 Layer 2（System Prompt + JSON Schema 驗證 `is_relevant == true`）雙層攔截所有非訂房問題（如「解釋一元二次方程式」），直接回傳 HTTP 400 拒絕訊息。

### Q6：哪些工作由團隊完成而非 AI 完成？
- **需求與規定稽核**：組員人工比對 `syllabus_Database_v2(7).pdf` 與學長舊簡報，識別出缺漏項目（`ALTER TABLE`/`INDEX`/`VIEW`/`Trigger`/`HAVING`/`DELETE`、禁用 `ngrok`、需獨立 AI 直接訂房介面）。
- **雲端基礎設施與安全設定**：組員親自申請並啟用 Azure for Students 與 GitHub Student Developer Pack，手動建立 `fju-hotelrv` PostgreSQL 17（`Standard_B1ms` 免費額度）與 App Service（`F1` 免費層），並自行保管資料庫密碼、Session 金鑰與 Groq API Key（絕不寫入程式碼庫）。
- **設計決策與測試驗收**：決定採用半開區間 `[check_in, check_out)` 定義空房間、決定 `DELETE` 僅允許刪除未付款訂單、設計雙層離題攔截測試案例（如「解釋一元二次方程式」）、並於本機與 Azure 實機執行驗證與錄製 Demo 影片。

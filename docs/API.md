# Flask API 規格（V2.0 / 方案 B）

正式網址：`https://fju-hotelrv-e4gvg5d2cphhdyc2.japaneast-01.azurewebsites.net`（本機預設 `http://127.0.0.1:5000`）。

## 頁面路由

| 方法與路徑 | 用途 |
| --- | --- |
| `GET /` | 首頁、房型介紹與空房查詢 |
| `GET /booking` | 傳統確認訂房頁（成功後可取消刪除未付款訂單；不跳轉假付款頁） |
| `GET /ai-booking` | 獨立 AI 智慧推薦與同頁直接訂房介面（含「解釋一元二次方程式」一鍵測試按鈕） |
| `GET /recommend` | 原推薦查詢頁 |
| `GET /analytics` | 房型營收報表、高評價排行與即時空房試算器 |
| `GET /reviews` | 住宿評價列表與提交（需評價碼） |
| `GET /payment`、`POST /api/payments` | **已依方案 B 停用（回傳 `404`）**，避免放置未串真實金流之假付款功能 |

## 共用安全規則

- 所有寫入 API（`POST` / `DELETE`）皆須攜帶同瀏覽器簽章 Session Cookie 與 `X-CSRF-Token` 標頭（取自頁面 `data-csrf`），否則回 `403`。
- `POST /api/reservations` 另支援 `Idempotency-Key`（32 位小寫十六進位）防重複提交（同程序 30 分鐘）。
- 資料庫未連線或暫時不可用時回 `503`；請求過大回 `413`。

## 主要 API 端點

| 方法與路徑 | 功能與資料來源 | 主要回應碼 |
| --- | --- | --- |
| `GET /api/health` | `SELECT 1` 資料庫連線健康檢查 | `200` / `503` |
| `GET /api/room-types` | 列出所有房型與價格規格（`room_types`） | `200` |
| `GET /api/rooms/search?check_in&check_out&guests&budget?` | 空房間查詢（優先呼叫 `fn_get_available_rooms()`） | `200` / `400` |
| `POST /api/recommend` | 三層防離題＋Groq API 推薦（`check_in`, `check_out`, `text`） | `200` / `400` (`rejected_off_topic`) / `429` |
| `POST /api/reservations` | 交易式鎖房建立訂單（`FOR UPDATE OF r` + 二次 `NOT EXISTS`，持久化 `guest_count`） | `201` / `400` / `409` |
| `DELETE /api/reservations/<id>` | 安全刪除 `Pending` / `Cancelled` 且無 `Paid` 付款紀錄之訂單（Session + CSRF） | `200` / `403` / `404` / `409` |
| `GET /api/analytics` | 讀取 `v_room_type_revenue`（`WHERE booking_count >= 1`）、`v_available_rooms_summary` 與整體 KPI | `200` |
| `GET /api/reviews` / `GET /api/reviews/summary` / `POST /api/reviews` | 匿名評價查詢、統計與憑評價碼新增 | `200` / `201` / `400` / `409` |

## AI 環境變數

使用 OpenAI 相容介面（預設 **Groq API**）：`LLM_API_KEY`、`LLM_BASE_URL=https://api.groq.com/openai/v1`、`LLM_MODEL=llama-3.3-70b-versatile`（亦支援零改碼切換 GitHub Models / Gemini / OpenAI）。留空金鑰時自動採一般條件推薦，Layer 1 防離題攔截仍全程啟用。

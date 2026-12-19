# Azure + GitHub 雲端正式部署指南

本專題採用合規的 **Client-Server 雲端架構**（完全不使用任何本機穿透通道工具），並透過 **Azure for Students** 與 **GitHub Actions** 完成自動化部署。

## 1. 雲端資源清單（全免費學生額度配置）

| 元件 | 服務名稱 / 位址 | 區域 | 規格與費用 |
|---|---|---|---|
| **資料庫 (RDBMS)** | `fju-hotelrv.postgres.database.azure.com`（Azure Database for PostgreSQL Flexible Server 17） | `Japan East` | `Standard_B1ms`（1 vCore, 2 GiB RAM）+ 32 GiB SSD、高可用性停用（學生方案每月 750 小時免費） |
| **網站主機 (Server)** | `https://fju-hotelrv-e4gvg5d2cphhdyc2.japaneast-01.azurewebsites.net`（Azure App Service, Linux / Python 3.12） | `Japan East` | 基本 `B1`（Demo 期間啟用「一律開啟」24 小時常駐，由學生 US$100 點數折抵；平時可切回免費 `F1`） |
| **程式碼與 CI/CD** | `https://github.com/ejxjvd/fju-db-hotel-booking` | GitHub | GitHub Actions 自動部署 |
| **計畫專屬 Web** | `https://ejxjvd.github.io/fju-db-hotel-booking/` | GitHub Pages | 集中展示 Demo、簡報、報告與 ER 圖 |
| **AI 推薦服務** | Groq API（`https://api.groq.com/openai/v1`） | Cloud | 免費層，亦可改換 GitHub Models / Gemini / Azure OpenAI |

## 2. 初始化 Azure PostgreSQL 17 資料庫

1. 於 Azure Portal 的 `fju-hotelrv` PostgreSQL 伺服器 **「網路（Networking）」** 確認：
   - 已勾選「允許來自 Azure 內的任何 Azure 服務可公用存取此伺服器」
   - 已新增管理電腦的用戶端 IP 位址（勿開放 `0.0.0.0 - 255.255.255.255`）。
2. 開啟本機 **pgAdmin 4**，新增伺服器連線：
   - Host：`fju-hotelrv.postgres.database.azure.com`
   - Port：`5432`
   - Username：`hotelrv`（建立時自訂的管理員帳號）
   - SSL mode：`Require`
3. 建立空資料庫：
   ```sql
   CREATE DATABASE hotel_booking WITH ENCODING 'UTF8' TEMPLATE template0;
   ```
4. 切換到 `hotel_booking`，依序開啟並執行：
   1. `database/schema.sql`（建立 6 張資料表與 6 個 CHECK 約束）
   2. `database/seed.sql`（載入 121 筆乾淨動態日期虛構資料，含 22 則真實評價）
   3. `database/advanced.sql`（`ALTER TABLE`、4 個索引、2 張 View、空房函式、逾期取消程序、2 個 Trigger）
   4. `database/verify.sql`（全套驗證，相容 PostgreSQL 16 / 17 / 18）

### 建議：建立網站專用低權限資料庫角色 `hotel_web`

```sql
CREATE ROLE hotel_web LOGIN PASSWORD '<請於本機設定專屬強密碼>';
GRANT CONNECT ON DATABASE hotel_booking TO hotel_web;
GRANT USAGE ON SCHEMA public TO hotel_web;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO hotel_web;
GRANT INSERT ON public.guests, public.reservations, public.payments, public.reviews TO hotel_web;
GRANT UPDATE ON public.guests, public.reservations, public.payments, public.rooms TO hotel_web;
GRANT DELETE ON public.payments, public.reservations TO hotel_web;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO hotel_web;
GRANT EXECUTE ON FUNCTION public.fn_get_available_rooms(DATE, DATE, INTEGER, NUMERIC, NUMERIC) TO hotel_web;
```

## 3. 設定 Azure App Service 啟動命令與環境變數

### 3.1 啟動命令（Startup Command）
前往 Azure Portal → `fju-hotelrv` Web App → **設定 → 組態 → 一般設定 → 啟動命令**：

```bash
gunicorn --bind=0.0.0.0:8000 --workers=1 --threads=4 --timeout 60 app:app
```

> 採單程序多執行緒（`--workers=1 --threads=4`），確保程序內 `Idempotency-Key` 防重送表與 AI 限流佇列狀態一致。

### 3.2 環境變數（絕對不要提交到 GitHub！）
前往 Azure Portal → `fju-hotelrv` Web App → **設定 → 環境變數 → 應用程式設定**：

| 變數名稱 | 值 |
|---|---|
| `DB_HOST` | `fju-hotelrv.postgres.database.azure.com` |
| `DB_PORT` | `5432` |
| `DB_NAME` | `hotel_booking` |
| `DB_USER` | `hotel_web`（或管理員帳號） |
| `DB_PASSWORD` | `<自行保管，勿寫入程式或報告>` |
| `DB_SSLMODE` | `require` |
| `SESSION_COOKIE_SECURE` | `true` |
| `SESSION_SECRET_KEY` | `<64 字元隨機十六進位字串>` |
| `REVIEW_SIGNING_KEY` | `<64 字元隨機十六進位字串>` |
| `LLM_API_KEY` | `<Groq API Key: gsk_...>` |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` |
| `LLM_MODEL` | `openai/gpt-oss-120b` |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | `true`（部署時自動執行 `pip install`） |

> **切換其他 AI 服務（零改碼）**：
> - **GitHub Models**：`LLM_BASE_URL=https://models.github.ai/inference`、`LLM_MODEL=openai/gpt-4o-mini`
> - **Google Gemini**：`LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`、`LLM_MODEL=gemini-2.5-flash`
> - **OpenAI**：`LLM_BASE_URL=https://api.openai.com/v1`、`LLM_MODEL=gpt-4o-mini`

## 4. 透過 GitHub Actions 自動部署

1. 將本專案推送至 `https://github.com/ejxjvd/fju-db-hotel-booking`（確認 `.env` 已被 `.gitignore` 排除）。
2. 於 Azure Portal → `fju-hotelrv` Web App → **部署中心（Deployment Center）**：
   - 來源選 **GitHub**，授權帳號 `ejxjvd`
   - Repository 選 `fju-db-hotel-booking`，分支選 `main`
   - Azure 會自動產生發行設定檔 Secret 並使用 `.github/workflows/azure-deploy.yml` 完成建置與部署。
3. **開啟 GitHub Pages（計畫專屬 Web）**：
   - Repo → `Settings → Pages` → Source 選 `Deploy from a branch` → 選擇 `main` 的 `/docs/site`（或複製 `docs/site/index.html` 至 `docs/`）。

## 5. 上線後驗收清單

1. 開啟 `/api/health` 確認回傳 `{"status": "ok"}`。
2. 開啟 `/ai-booking` 測試：
   - 正常需求：「兩個人，每晚預算 3000 元」→ 顯示推薦卡片 → 點「直接在此訂房」完成下單。
   - 離題攔截：「解釋一元二次方程式」→ 立即顯示紅色硬性拒答訊息。
3. 前往 `/ai-booking` 或 `/booking` 完成訂房後，直接測試「取消並刪除此筆訂單」（`DELETE`）是否正常釋放房間（本系統已依方案 B 移除前端假模擬付款）。
4. 開啟 `/analytics` 確認房型營收報表（`COUNT`/`SUM`/`AVG`/`MAX`/`MIN`、`GROUP BY`、`HAVING`）與即時空房試算器正常運作。

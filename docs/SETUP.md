# 本機安裝與開發指南（Windows）

若要直接部署至 Azure 雲端，請參閱 [DEPLOYMENT.md](DEPLOYMENT.md)。

## 1. 環境需求
- **Python 3.12+**（建議與 Azure App Service 相同的 `3.12`；亦相容 `3.14`）
- **PostgreSQL 16 / 17 / 18**（雲端採用 Azure Database for PostgreSQL Flexible Server 17）
- **pgAdmin 4**（選配，亦可使用 `scripts/init_azure_db.py`）

## 2. 建立虛擬環境與安裝套件

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

## 3. 初始化資料庫（依序 4 支腳本）

建立空庫 `hotel_booking`（UTF8）後，依序執行：
1. `database/schema.sql`（6 張表、6 個 CHECK）
2. `database/seed.sql`（121 筆動態日期種子資料，含 22 則評價）
3. `database/advanced.sql`（`guest_count`、`updated_at`、5 個 CHECK、4+1 索引、2 張 View、函式、SP、2 個 Trigger）
4. `database/verify.sql`（全套唯讀驗證，相容 PG 16 / 17 / 18）

## 4. 設定 `.env`（勿提交至 Git）

```powershell
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print('SESSION_SECRET_KEY =', secrets.token_hex(32)); print('REVIEW_SIGNING_KEY =', secrets.token_hex(32))"
```

- 本機設定：`DB_HOST=localhost`、`DB_SSLMODE=prefer`、`SESSION_COOKIE_SECURE=false`。
- AI 服務（預設 **Groq API**）：`LLM_API_KEY=<gsk_...>`、`LLM_BASE_URL=https://api.groq.com/openai/v1`、`LLM_MODEL=openai/gpt-oss-120b`（留空金鑰時改走一般條件推薦，防離題攔截仍啟用）。

## 5. 啟動與測試

```powershell
.\start.bat
# 或執行離線單元測試（預期 24/24 OK）
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

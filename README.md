# 飯店訂房系統 V2.0（Hotel Booking System — Azure + Groq AI）

輔仁大學資訊工程學系「資料庫系統概論」期末專題（獨立升級版專案 `fju-db-hotel-booking`；原 `HotelBooking_V1.0-RC.zip` 與學長舊簡報完整保留未動）。

## 核心特色

1. **Azure + GitHub 合規雲端部署（零本機穿透通道）**
   - 資料庫：Azure Database for PostgreSQL Flexible Server 17（`fju-hotelrv.postgres.database.azure.com`，Japan East，學生免費額度 `Standard_B1ms` + `SSL require`）。
   - 網站：Azure App Service Linux Python 3.12（`https://fju-hotelrv-e4gvg5d2cphhdyc2.japaneast-01.azurewebsites.net`，Demo 期間升級 `B1` 啟用「一律開啟」常駐啟動，Gunicorn `1w × 4t` + `ProxyFix`）。
   - CI/CD 與計畫官網：GitHub Actions（`.github/workflows/azure-deploy.yml`）＋ GitHub Pages（`docs/site/index.html`）。
2. **課本標準雙圖與完整 SQL 進階物件**
   - 嚴格依 **Silberschatz, Korth & Sudarshan 6th Ed.** 繪製雙圖：
     - **E-R Diagram**（Ch. 7，31 個非冗餘屬性、5 個菱形關係集、箭頭與完全參與雙線，依 Ch. 7.4 移除冗餘屬性）：`report/assets/fig1_er_diagram.png` & `report/ER_Diagram.drawio`
     - **Relational Schema Diagram**（Ch. 2 Fig. 2.8，完整 36 欄＋5 條零交叉 FK→PK 正交箭頭）：`report/assets/fig2_schema_diagram.png` & `report/Schema_Diagram.drawio`
   - `database/advanced.sql`（冪等、相容 PG 16 / 17 / 18）：`ALTER TABLE`（`guest_count`、`updated_at`、5 個 CHECK 含 4 值域與 `guest_count > 0`、`idx_guests_email_lower_unique`）、4 組索引（含部分複合索引 `idx_reservations_room_dates`）、2 張 View、空房間函式 `fn_get_available_rooms`、無競態逾期取消程序 `sp_cancel_expired_reservations`、2 個 Trigger（先鎖 `rooms` 父列防 MVCC 競態）。
   - 完整支援安全刪除 **`DELETE /api/reservations/<id>`**（Session + CSRF + 拒絕刪除 `Confirmed / Completed / Paid` 訂單）。
3. **方案 B（移除假線上付款）＋ 獨立 `/ai-booking` 三層防離題**
   - 依嚴謹 Demo 原則移除前端假模擬付款與 `/payment`、`POST /api/payments` 路由（均回 `404`）；保留 `payments` 表作為帳務紀錄與營收報表來源。
   - 預設串接 **Groq API**（`https://api.groq.com/openai/v1`，模型 `openai/gpt-oss-120b`；已自動對應舊 `llama-3.3-70b-versatile`），相容 GitHub Models / Gemini / OpenAI；Layer 1 0 Token 攔截「解釋一元二次方程式」且原始中文絕不送入 LLM，Layer 2 JSON Mode + Pydantic `strict=True`，Layer 3 DB 二次重查。
4. **交付文件（`report/`）**
   - 簡報（22 頁含獨立 ER 與 Schema 頁與講者備忘稿）：`report/HotelBooking_Presentation_V3.pptx` & `.pdf`
   - 書面報告（7 章 7 圖 6 表，IEEE 雙欄 PDF）：`report/HotelBooking_Final_Report_V2.docx` & `.pdf`
   - 口試準備稿：`report/Team_Division_and_Oral_QA.md`

## 快速指令

```powershell
# 初始化 Azure PostgreSQL 17（互動式輸入密碼，不存檔）
.\.venv\Scripts\python.exe scripts\init_azure_db.py

# 執行 24 項離線單元測試
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v

# 對已部署 Azure 網址執行線上冒煙測試
python scripts\smoke_test_live.py
```

詳細部署與環境變數說明請見 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)；資料庫設計細節見 [docs/DATABASE.md](docs/DATABASE.md)。

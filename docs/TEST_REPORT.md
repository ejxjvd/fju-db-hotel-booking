# 測試與驗證報告（V2.0 / 方案 B）

## 1. 已實測：離線自動化單元測試（18 / 18 PASS）

執行環境：`fju-db-hotel-booking\.venv`（Flask TestClient + Mock DB / Mock LLM）：

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
# Ran 18 tests in 0.103s — OK
```

| 測試檔案 | 涵蓋測試數 | 驗證重點 |
| --- | :---: | --- |
| `tests/test_recommendations.py` | 12 | Layer 1 硬性拒答「解釋一元二次方程式」（0 Token）、混雜句拒答、人數／日期解析、Layer 2 `is_relevant` 與 Groq `json_object` + Pydantic strict 驗證、Layer 3 DB 重查防幻覺、逾時降級、`/ai-booking` 渲染 |
| `tests/test_delete_and_analytics.py` | 6 | `DELETE /api/reservations/<id>` 之 CSRF 403、Session 授權 403、未付款刪除 200、拒絕刪除 `Confirmed/Paid` 409、`/analytics` 頁面與 API、`GET /payment` 與 `POST /api/payments` 停用回 `404` |
| **合計** | **18 / 18** | **全數通過（OK）** |

## 2. 資料庫腳本與課本圖表稽核

- `database/schema.sql` + `database/advanced.sql`：**6 張表、36 個欄位、5 個 FK、2 個 UNIQUE、1 個 `lower(email)` 函數唯一索引、11 個 CHECK**（6 + 5）。
- **Silberschatz 6th Ed. 雙圖盲審（Phase A Round 2）**：5/5（100%）`PASS`、平均 **95.4 / 100**（`fig1_er_diagram.png` 31 非冗餘屬性、`fig2_schema_diagram.png` 36 欄與 5 條零交叉 FK→PK 箭頭）。

## 3. 待實機執行：Azure 雲端冒煙測試

完成 Azure PostgreSQL 17 初始化（`scripts/init_azure_db.py`）與上傳 `release.zip` 後，執行：

```powershell
python scripts\smoke_test_live.py
```

驗證真實 Azure PostgreSQL 17（SSL `require`）、真實 Groq API、方案 B `404` 下架、真實訂房寫入與 `DELETE` 清除，以及 `/analytics` 降序報表。

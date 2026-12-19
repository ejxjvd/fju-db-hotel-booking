# 組員接手清單

此包為 V1.0 Release Candidate。只共享程式與 53 筆虛構種子的重建腳本。請勿同步開發機整個資料夾、原始資料庫或三筆來源待確認的資料。

## 收件與分工

1. 收件人在 ZIP 所在目錄開 PowerShell，執行下列指令。與交付人另行提供的 SHA-256 比對一致後才解壓。
```powershell
Get-FileHash .\HotelBooking_V1.0-RC.zip -Algorithm SHA256
```
2. 解壓到新目錄，依 [SETUP](SETUP.md) 建立個人環境、六張表與 53 筆種子。先驗證筆數，再使用虛構客人跑五項流程。
3. 開發者核對 [API](API.md) 及 [資料庫](DATABASE.md)，測試者記錄新電腦版本與結果，架設者另依 [部署](DEPLOYMENT.md) 處理權限。各自產生金鑰，禁止共用 .env。版本未正式封存。
4. 資料庫修改先經組內討論並附腳本。不要用整庫匯出替代種子。需要清理測試時另建空庫，勿刪除原庫。

## Google Drive 建議分類

- 01_版本交付 放原始 RC ZIP、校驗檔與日期，限制編輯權限。
- 02_文件與報告 放課程報告、ER 圖及簡報。
- 03_測試紀錄 放去識別化的結果及截圖。
- 04_交接與分工 放待辦、驗收與聯絡分工。

僅邀請組員，勿開放知道連結即可存取。不要放憑證、個資、備份或已啟動過的專案副本。

## GitHub 私人庫準備

由負責人建立空白 Private Repository，不產生初始 README。從**全新解壓**的程式根目錄執行 PowerShell，勿從開發機父目錄加入檔案。

```powershell
git init -b main
git check-ignore .env .venv/Scripts/python.exe instance/review.key backups/example.dump
git add -- .
git status --short
git diff --cached --stat
git diff --cached --check
git diff --cached
```

核對 .env.example 為空白憑證、三份 SQL 都在、無私人設定、快取、備份與私人金鑰。發現疑慮先停止。確認遠端為組內私人庫後，以下由負責人日後手動執行。

```powershell
git commit -m "飯店訂房系統 V1.0 Release Candidate"
$repo = Read-Host '輸入空白私人庫的 HTTPS 網址'
git remote add origin $repo
git remote -v
if ((Read-Host '確認為組內 Private 後輸入 PUSH') -ceq 'PUSH') { git push -u origin main }
```

在 Settings → Collaborators 邀請組員，各自以分支與 Pull Request 合併。勿將存取權杖放進網址。誤傳憑證時立即撤銷並更換，再處理提交歷史。

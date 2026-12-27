@echo off
setlocal
chcp 65001 >nul
REM 切換到此批次檔所在目錄，避免找不到相對路徑。
pushd "%~dp0" || exit /b 1
REM 設定 Python 使用 UTF-8。
set "PYTHONUTF8=1"
REM 設定本機 Flask 綁定的位址。
set "FLASK_RUN_HOST=127.0.0.1"
REM 設定 Flask 的連接埠。
set "FLASK_RUN_PORT=5000"
REM 關閉 Flask 偵錯模式。
set "FLASK_DEBUG=0"
REM 先檢查 Python 虛擬環境是否存在。
if not exist ".venv\Scripts\python.exe" (
  REM 顯示訊息給執行批次檔的使用者。
  echo 找不到 .venv，請依 docs\SETUP.md 建立虛擬環境並安裝套件。
  REM 執行本機啟動流程：goto fail。
  goto fail
)
REM 確認本機有實際使用的 .env 設定。
if not exist ".env" (
  REM 顯示訊息給執行批次檔的使用者。
  echo 找不到 .env，請複製 .env.example 為 .env 並填入本機設定。
  REM 執行本機啟動流程：goto fail。
  goto fail
)
REM 啟動前先檢查資料庫連線設定及 app 能不能匯入。
".venv\Scripts\python.exe" -B -c "from settings import settings; c=settings(); all(c.get(k) for k in ('DB_HOST','DB_PORT','DB_NAME','DB_USER','DB_PASSWORD')) or exit(1); import app" >nul 2>&1
REM 執行本機啟動流程：if errorlevel 1 。
if errorlevel 1 (
  REM 顯示訊息給執行批次檔的使用者。
  echo 請檢查 .env 的資料庫設定、簽章金鑰格式及 requirements.txt 套件。
  REM 執行本機啟動流程：goto fail。
  goto fail
)
REM 使用虛擬環境的 Python 啟動網站。
echo 飯店訂房系統 http://127.0.0.1:5000/  按 Ctrl+C 停止。
REM 執行本機啟動流程：".venv\Scripts\python.exe" -B app.py。
".venv\Scripts\python.exe" -B app.py
REM 如果啟動命令失敗，顯示錯誤及處理方法。
if errorlevel 1 (
  REM 顯示訊息給執行批次檔的使用者。
  echo 啟動失敗，請確認 5000 連接埠未被占用，並檢查安裝設定。
  REM 執行本機啟動流程：goto fail。
  goto fail
)
REM 執行本機啟動流程：popd。
popd
REM 執行本機啟動流程：exit /b 0。
exit /b 0
:fail
REM 執行本機啟動流程：pause。
pause
REM 執行本機啟動流程：popd。
popd
REM 執行本機啟動流程：exit /b 1。
exit /b 1

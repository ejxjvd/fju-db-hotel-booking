@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "FLASK_RUN_HOST=127.0.0.1"
set "FLASK_RUN_PORT=5000"
set "FLASK_DEBUG=0"
if not exist ".venv\Scripts\python.exe" (
  echo 找不到 .venv，請依 docs\SETUP.md 建立虛擬環境並安裝套件。
  goto fail
)
if not exist ".env" (
  echo 找不到 .env，請複製 .env.example 為 .env 並填入本機設定。
  goto fail
)
".venv\Scripts\python.exe" -B -c "from settings import settings; c=settings(); all(c.get(k) for k in ('DB_HOST','DB_PORT','DB_NAME','DB_USER','DB_PASSWORD')) or exit(1); import app" >nul 2>&1
if errorlevel 1 (
  echo 請檢查 .env 的資料庫設定、簽章金鑰格式及 requirements.txt 套件。
  goto fail
)
echo 飯店訂房系統 http://127.0.0.1:5000/  按 Ctrl+C 停止。
".venv\Scripts\python.exe" -B app.py
if errorlevel 1 (
  echo 啟動失敗，請確認 5000 連接埠未被占用，並檢查安裝設定。
  goto fail
)
popd
exit /b 0
:fail
pause
popd
exit /b 1

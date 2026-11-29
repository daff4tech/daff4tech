@echo off
setlocal
cd /d "%~dp0\.."

echo ==================================================
echo   AI Animation Studio - Zero-Cost 1-Click Launcher
echo ==================================================

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.11+ tidak ditemukan. Silakan install dari https://www.python.org/downloads/
  pause
  exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js 20+ tidak ditemukan. Silakan install dari https://nodejs.org/
  pause
  exit /b 1
)

if not exist ".venv" (
  echo [1/4] Membuat Python virtual environment...
  python -m venv .venv
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\pip.exe install -r backend\requirements.txt
)

if not exist "frontend\node_modules" (
  echo [2/4] Menginstall dependensi frontend...
  pushd frontend
  call npm install
  popd
)

if not exist "frontend\dist\index.html" (
  echo [3/4] Membangun antarmuka Studio UI...
  pushd frontend
  call npm run build
  popd
)

echo [4/4] Menjalankan AI Animation Studio pada http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
.venv\Scripts\uvicorn.exe backend.app.main:app --host 0.0.0.0 --port 8000

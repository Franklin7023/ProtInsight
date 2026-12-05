@echo off
setlocal
cd /d "%~dp0"

where uv >nul 2>&1
if errorlevel 1 (
    echo ERROR: uv was not found. Install Python 3.12+ and uv first.
    pause
    exit /b 1
)
where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo ERROR: npm was not found. Install Node.js 24+ first.
    pause
    exit /b 1
)
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 24 ? 0 : 1)" >nul 2>&1
if errorlevel 1 (
    echo ERROR: ProtInsight requires Node.js 24 or later.
    pause
    exit /b 1
)

echo Checking backend dependencies...
pushd "%~dp0backend"
call uv sync --locked
if errorlevel 1 (
    popd
    echo ERROR: Backend dependency installation failed.
    pause
    exit /b 1
)
popd

if not exist "%~dp0frontend\node_modules\.bin\vite.cmd" (
    echo Installing frontend dependencies...
    pushd "%~dp0frontend"
    call npm.cmd ci
    if errorlevel 1 (
        popd
        echo ERROR: Frontend dependency installation failed.
        pause
        exit /b 1
    )
    popd
)

start "ProtInsight Backend" /D "%~dp0backend" cmd /k "uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000"
start "ProtInsight Frontend" /D "%~dp0frontend" cmd /k "npm.cmd run dev"

echo Waiting for the website to start...
powershell -NoProfile -Command "$deadline = (Get-Date).AddSeconds(60); do { try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5173/' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Seconds 1 } while ((Get-Date) -lt $deadline); exit 1"
if errorlevel 1 (
    echo ERROR: Website did not start within 60 seconds. Check the server windows.
    pause
    exit /b 1
)
start "" "http://127.0.0.1:5173/"
exit /b 0

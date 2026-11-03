@echo off
setlocal
title Hisaab Backend

set "PATH=%USERPROFILE%\.local\bin;%PATH%"
cd /d "%~dp0backend"

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 'http://127.0.0.1:8000/health'; if($r.StatusCode -eq 200 -and $r.Content -match 'Personal Finance API'){exit 0} } catch {}; exit 1"
if not errorlevel 1 (
    echo Hisaab API is already running on http://127.0.0.1:8000.
    exit /b 0
)

where uv >nul 2>nul
if errorlevel 1 (
    echo ERROR: uv was not found.
    echo Install uv from https://docs.astral.sh/uv/ and try again.
    pause
    exit /b 1
)

if not exist ".env" if not exist "..\.env" (
    echo WARNING: no backend\.env or project .env was found.
    echo The built-in defaults will be used.
    echo.
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating or repairing the backend environment in the moved project folder...
    uv sync --locked
    if errorlevel 1 (
        echo ERROR: uv sync failed.
        pause
        exit /b 1
    )
)

echo Starting Hisaab API on http://127.0.0.1:8000 ...
echo Press Ctrl+C to stop.
echo.
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

echo.
echo Backend stopped.
pause

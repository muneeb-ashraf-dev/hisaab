@echo off
setlocal
title Hisaab Launcher

echo Starting Hisaab...
start "Hisaab Backend" cmd /k ""%~dp0start-backend.bat""
echo Waiting for the API to start...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ready=$false; for($i=0;$i -lt 30;$i++){ try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 'http://127.0.0.1:8000/health'; if($r.StatusCode -eq 200){$ready=$true;break} } catch {}; Start-Sleep -Seconds 1 }; if(-not $ready){exit 1}"
if errorlevel 1 (
    echo ERROR: the API did not become ready. Check the Hisaab Backend window for details.
    pause
    exit /b 1
)
start "Hisaab Frontend" cmd /k ""%~dp0start-frontend.bat""
echo Waiting for the web app to start...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ready=$false; for($i=0;$i -lt 60;$i++){ try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 'http://localhost:3000'; if($r.StatusCode -ge 200 -and $r.StatusCode -lt 500){$ready=$true;break} } catch {}; Start-Sleep -Seconds 1 }; if(-not $ready){exit 1}"
if errorlevel 1 (
    echo ERROR: the web app did not become ready. Check the Hisaab Frontend window for details.
    pause
    exit /b 1
)
start "" "http://localhost:3000"

endlocal

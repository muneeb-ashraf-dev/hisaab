@echo off
setlocal
title Stop Hisaab Servers

echo Stopping Hisaab servers on ports 3000 and 8000...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ports = 3000,8000; foreach ($port in $ports) { $processIds = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique; foreach ($processId in $processIds) { if ($processId -gt 0) { Write-Host ('Stopping process ' + $processId + ' on port ' + $port); & taskkill.exe /PID $processId /T /F | Out-Null } } }; Write-Host 'Done.'"

endlocal

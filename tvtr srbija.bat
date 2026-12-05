@echo off
setlocal
cd /d "%~dp0"

set "TARGET_URL=http://localhost:8080/?galaxy=srbija&theme=srbija"
set "HEALTH_URL=http://localhost:8080/health"

powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-WebRequest -Uri '%HEALTH_URL%' -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; exit 1"
if %ERRORLEVEL% EQU 0 goto OPEN_BROWSER

echo Pokrecem TVTR visualizer server u pozadini...
start "TVTR Server" /B powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0pokreni_3d_mapu.ps1" -NoBrowser

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ok = $false; for ($i = 0; $i -lt 100; $i++) { try { $r = Invoke-WebRequest -Uri '%HEALTH_URL%' -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop; if ($r.StatusCode -eq 200) { $ok = $true; break } } catch {}; Start-Sleep -Milliseconds 300 }; if ($ok) { exit 0 } else { exit 1 }"
if %ERRORLEVEL% NEQ 0 (
    echo [GRESKA] Server na http://localhost:8080 nije odgovorio na vreme. Proverite logs\server_stderr.log
    pause
    exit /b 1
)

:OPEN_BROWSER
start "" "%TARGET_URL%"
exit /b 0

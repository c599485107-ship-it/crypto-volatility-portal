@echo off
setlocal
set PORT=8765
set KILLED=0

for /f "tokens=5" %%a in ('netstat -ano -p tcp ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
    if not errorlevel 1 (
        echo [OK] Stopped CryptoVolPortal PID %%a on port %PORT%.
        set KILLED=1
    )
)

if "%KILLED%"=="0" (
    echo [INFO] No process listening on port %PORT%.
)
timeout /t 2 >nul
exit /b 0

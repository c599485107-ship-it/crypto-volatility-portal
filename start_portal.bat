@echo off
setlocal enabledelayedexpansion
set PORT=8765
set URL=http://127.0.0.1:%PORT%/

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python runtime not found in PATH.
    pause
    exit /b 1
)

set RUNNING=0
for /f "tokens=*" %%a in ('netstat -ano -p tcp ^| findstr ":%PORT% " ^| findstr "LISTENING"') do set RUNNING=1
if "%RUNNING%"=="1" (
    echo [OK] CryptoVolPortal is already running on %URL%
    start "" "%URL%"
    timeout /t 2 >nul
    exit /b 0
)

echo [INFO] Starting CryptoVolPortal in background...
powershell -NoProfile -Command "Start-Process -FilePath 'python' -ArgumentList '\"%~dp0server.py\"' -WorkingDirectory '%~dp0' -WindowStyle Hidden"

set READY=0
for /l %%i in (1,1,20) do (
    if "!READY!"=="0" (
        for /f "tokens=*" %%a in ('netstat -ano -p tcp ^| findstr ":%PORT% " ^| findstr "LISTENING"') do set READY=1
        if "!READY!"=="0" timeout /t 1 >nul
    )
)

if "%READY%"=="1" (
    echo [OK] CryptoVolPortal is running in background at %URL%
    start "" "%URL%"
    timeout /t 2 >nul
    exit /b 0
) else (
    echo [ERROR] Server failed to bind port %PORT% within 20 seconds.
    pause
    exit /b 1
)

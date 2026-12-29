@echo off
REM ============================================================
REM Launches QA Job Radar & CV Doctor Review Dashboard in Browser
REM ============================================================
chcp 65001 >nul
cd /d "d:\job_scanner"

echo ========================================================
echo   Starting QA Job Radar + CV Doctor Dashboard...
echo ========================================================
echo.

REM Check if server is already responding on port 5000
powershell -Command "Test-NetConnection -ComputerName 127.0.0.1 -Port 5000 -InformationLevel Quiet" 2>nul | findstr /i "true" >nul
if %ERRORLEVEL% equ 0 (
    echo [OK] Dashboard server is already running on http://127.0.0.1:5000
    start "" "http://127.0.0.1:5000"
    exit /b 0
)

echo Starting local dashboard server in background...
start "QA Job Dashboard Server" /min ".venv\Scripts\python.exe" server.py

powershell -Command "Start-Sleep -Seconds 2"
echo [OK] Opening http://127.0.0.1:5000 in your browser...
start "" "http://127.0.0.1:5000"

echo.
echo Dashboard is active. You can close this window.

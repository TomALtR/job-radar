@echo off
REM ============================================================
REM Interactive manual runner: scans jobs and opens dashboard
REM ============================================================
chcp 65001 >nul
cd /d "d:\job_scanner"

echo ========================================================
echo   Scanning Jobs for Thong Hoang Trinh (Junior/Mid QE)
echo ========================================================
echo.

".venv\Scripts\python.exe" main.py

echo.
echo Launching Interactive Review Dashboard + CV Doctor...

REM Check if server is already responding on port 5000
powershell -Command "Test-NetConnection -ComputerName 127.0.0.1 -Port 5000 -InformationLevel Quiet" 2>nul | findstr /i "true" >nul
if %ERRORLEVEL% equ 0 (
    start "" "http://127.0.0.1:5000"
) else (
    start "QA Job Dashboard Server" /min ".venv\Scripts\python.exe" server.py
    powershell -Command "Start-Sleep -Seconds 2"
    start "" "http://127.0.0.1:5000"
)

echo.
echo [OK] Scan complete and Dashboard is open in your browser!
echo Closing this console window in 3 seconds...
powershell -Command "Start-Sleep -Seconds 3"

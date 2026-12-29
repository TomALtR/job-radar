@echo off
REM ============================================================
REM Daily Job Scanner runner for Windows Task Scheduler
REM ============================================================
cd /d "d:\job_scanner"

if not exist ".venv\Scripts\python.exe" (
    echo Python virtual environment not found in d:\job_scanner\.venv!
    pause
    exit /b 1
)

".venv\Scripts\python.exe" main.py >> "logs\daily_runner.log" 2>&1
exit /b %ERRORLEVEL%

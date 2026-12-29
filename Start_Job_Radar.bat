@echo off
REM ============================================================
REM 1-Click Standalone Launcher: QA Job Radar Web + Cloudflare Tunnel
REM Runs completely without Antigravity. Safe to close window after launch.
REM ============================================================
chcp 65001 >nul
cd /d "d:\job_scanner"

if not exist ".venv\Scripts\python.exe" (
    echo [ERR] Khong tim thay Python venv tai d:\job_scanner\.venv
    pause
    exit /b 1
)

".venv\Scripts\python.exe" "scripts\start_web_tunnel.py" %*
echo.
pause

@echo off
REM ============================================================
REM Cleanly stops QA Job Radar Web Server (port 5000) & Cloudflare Tunnel
REM ============================================================
chcp 65001 >nul
echo Stopping Cloudflare Tunnel...
taskkill /F /IM cloudflared.exe >nul 2>&1

echo Stopping QA Job Radar server on port 5000...
powershell -NoProfile -Command "$conns = Get-NetTCPConnection -LocalPort 5000 -State Listen -ErrorAction SilentlyContinue; foreach ($c in $conns) { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }"

if exist "d:\job_scanner\logs\tunnel_url.txt" del /f /q "d:\job_scanner\logs\tunnel_url.txt" >nul 2>&1
echo [OK] Da tat QA Job Radar va Cloudflare Tunnel.
timeout /t 2 >nul

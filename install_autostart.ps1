# ============================================================
# Registers QA Job Radar Web + Cloudflare Tunnel to auto-start
# silently on Windows logon (NO Antigravity required).
# Uses Startup folder shortcut (.vbs) — works without Admin/UAC.
# ============================================================

$ErrorActionPreference = "Stop"
$StartupDir = [Environment]::GetFolderPath("Startup")
$VbsPath = Join-Path $StartupDir "QA_Job_Radar_AutoStart.vbs"

$VbsContent = @'
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "d:\job_scanner"
WshShell.Run """d:\job_scanner\.venv\Scripts\pythonw.exe"" ""d:\job_scanner\scripts\start_web_tunnel.py"" --no-browser", 0, False
'@

Set-Content -Path $VbsPath -Value $VbsContent -Encoding ASCII
Write-Host "[OK] Da cai tu dong chay ngam khi mo may Windows:" -ForegroundColor Green
Write-Host "     $VbsPath" -ForegroundColor Cyan
Write-Host "     (De tat tu dong chay: chi can xoa file .vbs nay)" -ForegroundColor Gray

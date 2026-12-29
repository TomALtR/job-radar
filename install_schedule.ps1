# ============================================================
# Windows Task Scheduler installer for Daily QA Job Scanner
# Registers DailyQAJobScanner to run every day at 08:00 AM
# ============================================================

$TaskName = "DailyQAJobScanner"
$ScriptDir = "d:\job_scanner"
$BatPath = "$ScriptDir\run_daily.bat"

Write-Host "Registering task '$TaskName'..." -ForegroundColor Cyan

if (-not (Test-Path $BatPath)) {
    Write-Error "Runner script not found at: $BatPath"
    exit 1
}

# 1. Action
$Action = New-ScheduledTaskAction -Execute "$BatPath" -WorkingDirectory "$ScriptDir"

# 2. Trigger: Daily at 8:00 AM
$Trigger = New-ScheduledTaskTrigger -Daily -At "08:00"

# 3. Settings: Run as soon as possible if missed (e.g. PC was asleep/off)
$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 20)

# 4. Register or overwrite task
try {
    # Check if existing task exists
    $Existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($Existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed previous task registration." -ForegroundColor Yellow
    }

    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Description "Daily automated scan for Junior/Mid QA automation and QE jobs tailored for Thong Hoang Trinh" | Out-Null

    Write-Host "Successfully registered '$TaskName'!" -ForegroundColor Green
    Write-Host "Next run scheduled for:" ((Get-ScheduledTask -TaskName $TaskName).Triggers[0].StartBoundary) -ForegroundColor Green
    Write-Host "Setting 'StartWhenAvailable' is ON (runs automatically if PC was off/asleep at 8:00 AM)." -ForegroundColor Gray
} catch {
    Write-Error "Failed to register scheduled task: $_"
    exit 1
}

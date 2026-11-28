# Register the Windows Task Scheduler entry that runs the AI-Daily routine
# headlessly each weekday morning. Idempotent — re-running replaces the task.
#
# Companion to setup_scheduled_task.ps1 (which registers the 10:00 auto-OPEN
# task). This one registers the 07:30 GENERATOR task. Order of operations:
#
#   07:30 UK Mon-Fri — "AI-Daily Generator" runs run_ai_daily.ps1
#                       (invokes claude -p, writes archive/<date>/*)
#   10:00 UK Mon-Fri — "AI-Daily Auto-Open" runs open_today_digest.ps1
#                       (opens archive/<date>/digest.html in browser)
#
# Manual test FIRST (before registering):
#   powershell -ExecutionPolicy Bypass -File run_ai_daily.ps1
#   Then verify archive/<today>/digest.html exists.
#
# To remove the task later:
#   Unregister-ScheduledTask -TaskName "AI-Daily Generator" -Confirm:$false

$taskName    = "AI-Daily Generator"
$description = "Runs claude -p to generate today's AI-Daily archive at 07:30 UK weekdays. See AI-Daily/scripts/run_ai_daily.ps1."
$scriptPath  = "C:\Users\SidSingh\alt-data\AI-Daily\scripts\run_ai_daily.ps1"

if (-not (Test-Path $scriptPath)) {
    Write-Error "Wrapper script not found: $scriptPath"
    exit 1
}

# Idempotent: remove existing task with the same name
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Output "Removed existing task: $taskName"
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`""

$trigger = New-ScheduledTaskTrigger `
    -Weekly `
    -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday `
    -At 07:30am

# 2 hours: today's run was ~10 min, but Tier-1 source slowness or model
# congestion could realistically push to 30-60 min. 2hr is a safety ceiling.
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)

# Interactive logon — matches the existing AI-Daily Auto-Open task pattern.
# Requires Sid to be logged in at 07:30; if she's not, StartWhenAvailable
# catches up on next logon.
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName $taskName `
    -Description $description `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal | Out-Null

Write-Output "Registered task: $taskName"
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State, @{N='NextRun';E={(Get-ScheduledTaskInfo $_).NextRunTime}}

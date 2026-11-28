# Register Windows Task Scheduler entry for the AI-Daily auto-open.
# Runs Mon-Fri at 10:00 local time, opens today's archive/<date>/digest.html.
#
# Run once with elevated permissions if needed:
#   powershell -ExecutionPolicy Bypass -File setup_scheduled_task.ps1
#
# To remove: Unregister-ScheduledTask -TaskName "AI-Daily Auto-Open" -Confirm:$false

$taskName    = "AI-Daily Auto-Open"
$description = "Opens today's AI-Daily digest HTML at 10:00 UK weekdays."
$scriptPath  = "C:\Users\SidSingh\alt-data\AI-Daily\scripts\open_today_digest.ps1"

if (-not (Test-Path $scriptPath)) {
    Write-Error "Script not found: $scriptPath"
    exit 1
}

# Remove existing task with the same name (idempotent re-runs)
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Output "Removed existing task: $taskName"
}

$action  = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`""

$trigger = New-ScheduledTaskTrigger `
    -Weekly `
    -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday `
    -At 10:00am

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable:$false `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 2)

$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask `
    -TaskName $taskName `
    -Description $description `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal | Out-Null

Write-Output "Registered task: $taskName"
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State, @{N='NextRun';E={(Get-ScheduledTaskInfo $_).NextRunTime}}

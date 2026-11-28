# Register the Windows Task Scheduler entry that runs the daily podcast pipeline
# (scan + distill + rebuild brief) headlessly. Idempotent -- re-running replaces the task.
# Mirrors AI-Daily/scripts/setup_ai_daily_task.ps1.
#
# Runs DAILY (podcasts publish on weekends too), at 10:00 UK local time -- well after the
# 07:30 AI-Daily generator, so the two headless claude runs do not overlap.
#
# Manual test FIRST (before registering):
#   powershell -ExecutionPolicy Bypass -File run_podcast_daily.ps1
#   Then check _briefs/distilled_index.html + run_podcast_daily.log.
#
# To remove later:
#   Unregister-ScheduledTask -TaskName "Podcast Daily Distill" -Confirm:$false

$taskName    = "Podcast Daily Distill"
$description = "Daily: scan podcast feeds, background-transcribe, then claude -p distills ready transcripts into takeaways + snippets and rebuilds the brief. See Podcasts/_pipeline/run_podcast_daily.ps1."
$scriptPath  = "C:\Users\SidSingh\alt-data\Podcasts\_pipeline\run_podcast_daily.ps1"

if (-not (Test-Path $scriptPath)) { Write-Error "Wrapper not found: $scriptPath"; exit 1 }

$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    Write-Output "Removed existing task: $taskName"
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$scriptPath`""

$trigger = New-ScheduledTaskTrigger -Daily -At 10:00am

$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 3)

# Interactive logon -- matches the AI-Daily tasks (needs Sid logged in; StartWhenAvailable
# catches up on next logon if not). The pipeline is Windows-local (whisper/ffmpeg/files here).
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

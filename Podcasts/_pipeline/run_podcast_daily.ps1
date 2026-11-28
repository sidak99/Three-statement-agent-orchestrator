# Runs the daily podcast pipeline headlessly, mirroring AI-Daily/scripts/run_ai_daily.ps1.
#
#   1. scan_and_brief.py  -- MECHANICAL: scan feeds, download + background-transcribe new
#      episodes, render the day's brief. (No LLM needed; safe in a cron.)
#   2. claude -p ...       -- DISTILLATION: a headless agent reads each transcript that is
#      ready-but-not-distilled and authors takeaways + verbatim snippets, renders them, and
#      rebuilds the brief. Capped per run so runtime stays bounded; the backlog drains over days.
#
# Because transcription is async (15-40 min/episode), an episode published today is usually
# distilled on the NEXT day's run -- the distiller processes whatever is READY now. This is
# eventually-consistent by design (see Podcasts/README.md).
#
# Invoked by the "Podcast Daily Distill" scheduled task (see setup_podcast_task.ps1).
# Keep this file ASCII-only (Windows PowerShell 5.1 decodes a no-BOM file as ANSI).
#
# Manual test:
#   powershell -ExecutionPolicy Bypass -File C:\Users\SidSingh\alt-data\Podcasts\_pipeline\run_podcast_daily.ps1
#
# Exit codes: 0 ok (claude completed); 2 claude timed out/failed; 1 claude CLI not found.

$ErrorActionPreference = "Continue"
$pipeDir    = $PSScriptRoot
$logFile    = Join-Path $pipeDir "run_podcast_daily.log"
$workingDir = "C:\Users\SidSingh\alt-data"
$date       = (Get-Date).ToString("yyyy-MM-dd")
$pyExe      = "python"

$TimeoutMin   = 150   # ceiling for the distillation attempt (reading several transcripts)
$MaxEpisodes  = 4     # cap episodes distilled per run; backlog drains over subsequent days

function Log($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $logFile -Value "$ts  $msg"
}

Set-Location $workingDir
Log "START date=$date pwd=$workingDir"

# ---- Step 1: mechanical scan + (async) transcription + brief ---------------
Log "STEP1 scan_and_brief.py"
$scan = & $pyExe (Join-Path $pipeDir "scan_and_brief.py") --no-open 2>&1 | Out-String
Add-Content -Path $logFile -Value "----- scan_and_brief output -----"
Add-Content -Path $logFile -Value $scan
Add-Content -Path $logFile -Value "----- end scan output -----"

# Count pending (ready-but-undistilled) before the agent runs, for the progress gate.
$pendBefore = (& $pyExe (Join-Path $pipeDir "distill.py") pending 2>&1 | Select-String -Pattern '^\d+ transcript').ToString()
Log "PENDING-BEFORE $pendBefore"

# ---- Resolve claude.exe (CLI) ----------------------------------------------
$claudeExe = (Get-Command claude -ErrorAction SilentlyContinue).Source
if (-not $claudeExe) {
    $candidates = @(
        "$env:USERPROFILE\.local\bin\claude.exe",
        "$env:LOCALAPPDATA\Programs\claude\claude.exe",
        "$env:LOCALAPPDATA\Programs\claude-code\claude.exe",
        "$env:APPDATA\npm\claude.cmd",
        "$env:USERPROFILE\.npm-global\claude.cmd"
    )
    $claudeExe = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $claudeExe) { Log "FAIL claude CLI not found"; exit 1 }
Log "USING claude=$claudeExe"

# ---- Step 2: headless agent distillation -----------------------------------
$prompt = @"
Today's date is $date. Run the daily podcast DISTILLATION in C:\Users\SidSingh\alt-data. You are the scheduled distiller; do this work directly now.

Steps:
1. Run: python Podcasts\_pipeline\distill.py pending
   (lists transcripts that are transcribed but NOT yet distilled; writes _state\distill_queue.json)
2. For AT MOST the $MaxEpisodes most-recent pending episodes: read the FULL transcript at its transcript_path
   with the Read tool, start to finish. Then author a payload JSON matching the schema in the
   Podcasts\_pipeline\distill.py docstring -- an overview, 6-9 key takeaways, 5-8 VERBATIM snippets
   (each with the speaker inferred from context), themes, and numbers. Save it to a temp .json and run:
       python Podcasts\_pipeline\distill.py render "<show>" "<slug>" "<payload.json>"
3. After all are done, run: python Podcasts\_pipeline\rebuild_brief.py --no-open

SOURCE-SUMMARY DISCIPLINE:
- Facts only. No opinions, no bull/bear, no ticker read-throughs, no relative-time language (absolute dates only).
- Snippets are VERBATIM from the transcript; fix only obvious ASR artifacts, never paraphrase or invent.
- Whisper does not diarize: infer host vs guest from context; flag genuine uncertainty in the methodology, do not guess.
- Verify-or-omit any post-cutoff name/number/product; do not 'confirm' a garbled ASR figure.

HARD RULES:
- Do NOT use the Workflow tool (its review gate hangs a headless -p run).
- Do NOT spawn Agent subagents to read transcripts (token blowout) -- read them directly.
- Do NOT save podcast content to auto-memory.
- Distill at most $MaxEpisodes episodes this run even if more are pending (the rest drain on later days).

When finished, reply only with the slug(s) distilled and the brief path.
"@

Log "STEP2 claude distill (timeout=${TimeoutMin}m, cap=$MaxEpisodes, skip-permissions)"
$before = @(Get-Process claude -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$job = Start-Job -ScriptBlock {
    param($exe, $pr, $wd)
    Set-Location $wd
    & $exe -p $pr --dangerously-skip-permissions 2>&1 | Out-String
} -ArgumentList $claudeExe, $prompt, $workingDir

Start-Sleep -Seconds 6
$after     = @(Get-Process claude -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$childPids = @($after | Where-Object { $before -notcontains $_ })
if ($childPids.Count) { Log "child claude PID(s)=$($childPids -join ',')" }

$ok = $false
if (Wait-Job $job -Timeout ($TimeoutMin * 60)) {
    $out = Receive-Job $job
    Remove-Job $job -ErrorAction SilentlyContinue
    Add-Content -Path $logFile -Value "----- claude output -----"
    Add-Content -Path $logFile -Value $out
    Add-Content -Path $logFile -Value "----- end claude output -----"
    $ok = $true
    Log "CLAUDE distill completed"
} else {
    Log "TIMEOUT after ${TimeoutMin}m - killing child claude PID(s): $($childPids -join ',')"
    foreach ($cpid in $childPids) { cmd /c "taskkill /PID $cpid /T /F" 2>$null | Out-Null }
    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force -ErrorAction SilentlyContinue
}

$pendAfter = (& $pyExe (Join-Path $pipeDir "distill.py") pending 2>&1 | Select-String -Pattern '^\d+ transcript').ToString()
Log "PENDING-AFTER $pendAfter"

if ($ok) { Log "OK date=$date"; exit 0 } else { Log "FAIL distill did not complete"; exit 2 }

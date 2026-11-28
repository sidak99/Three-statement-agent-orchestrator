# Runs Claude Code in non-interactive (print) mode to execute the AI-Daily routine
# and produce archive/<today>/digest.html. Invoked by the "AI-Daily Generator"
# scheduled task at 07:30 UK weekdays.
#
# HARDENED 2026-06-02 after a silent failure: the 06-02 run hung on an interactive
# approval gate ("review dynamic workflow"), produced NO digest, and the 10:00 opener
# silently showed yesterday's file. Three hardening layers were added:
#   (A) --dangerously-skip-permissions  -> headless claude never blocks on a permission
#       prompt. The prompt also FORBIDS the Workflow tool (its review gate cannot be
#       self-approved in -p mode and is what hung the run).
#   (B) Timeout watchdog + child-PID kill -> a hung run is killed (no orphan claude.exe)
#       and logged TIMEOUT instead of hanging forever with no completion line.
#   (C) Freshness gate (check_digest_freshness.py) is the REAL success test: success =
#       a digest that exists, is dated today, and differs from yesterday -- not merely
#       "the process exited". One automatic retry on failure/timeout.
#
# NOTE: keep this file ASCII-only. The scheduled task runs Windows PowerShell 5.1, which
# decodes a no-BOM file as ANSI; non-ASCII bytes (em-dashes etc.) corrupt tokenization.
#
# Manual test (run from a terminal):
#   powershell -ExecutionPolicy Bypass -File C:\Users\SidSingh\alt-data\AI-Daily\scripts\run_ai_daily.ps1
#
# Exit codes:
#   0 - fresh digest produced (passed check_digest_freshness.py)
#   2 - no fresh digest after all attempts (missing / wrong-date / duplicate / timeout)
#   1 - claude CLI not found

$ErrorActionPreference = "Continue"
$logFile      = Join-Path $PSScriptRoot "run_ai_daily.log"
$freshChecker = Join-Path $PSScriptRoot "check_digest_freshness.py"
$attrChecker  = Join-Path $PSScriptRoot "check_entity_attributions.py"
$workingDir   = "C:\Users\SidSingh\alt-data"
$date         = (Get-Date).ToString("yyyy-MM-dd")
$archiveDir   = Join-Path $workingDir ("AI-Daily\archive\" + $date)
$archivePath  = Join-Path $archiveDir "digest.html"

$TimeoutMin     = 110   # hard ceiling per attempt (75-95 min is normal)
$MaxAttempts    = 3     # was 2; a transient 401 burned both attempts on 2026-06-22
$AuthBackoffSec = 90    # on a 401/auth failure, wait this long before retrying so the
                        # OAuth token can refresh. Two retries 20s apart both 401'd on
                        # 2026-06-22; a ~90s pause lets the credential refresh complete.

function Log($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $logFile -Value "$ts  $msg"
}

Log "START date=$date pwd=$workingDir"

# Resolve claude.exe (CLI). Try PATH first; fall back to common install paths.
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
if (-not $claudeExe) {
    Log "FAIL claude CLI not found in PATH or common install paths"
    exit 1
}
Log "USING claude=$claudeExe"

# Self-contained prompt. NOTE the hard rules -- Workflow is banned because its review
# gate hangs headless runs; the 24h / 72h-on-Monday window is stated explicitly.
$prompt = @"
Today's date is $date. Read and execute the workflow in C:\Users\SidSingh\alt-data\.claude\commands\ai_daily.md for date $date. Save outputs to C:\Users\SidSingh\alt-data\AI-Daily\archive\$date\.

HARD RULES:
- YOU ARE THE SCHEDULED GENERATOR. This session IS the 'AI-Daily Generator' run. Any generator-looking claude.exe PID you see in the process list, and the 'child claude PID(s)=NNNN' line in run_ai_daily.log, refer to YOUR OWN process. Skip the command's Step-0 'generation in progress' wait entirely; do NOT wait for or monitor a digest from another run (none exists), and do NOT taskkill/Stop-Process ANY claude PID (on 2026-06-03 attempt 1 waited on itself 108 min and attempt 2 killed its own PID). Generate the digest directly, yourself, now.
- Do NOT use the Workflow tool. Its "review dynamic workflow" approval gate cannot be self-approved in -p mode and will hang this run. Do all fetch/rank/summarize work directly with WebFetch / WebSearch (and the general-purpose Agent fan-out the command describes).
- Cover ALL the routine's sources over the last 24 hours. If today is a Monday, use a 72-hour window to span the weekend.
- A light news day is fine: do NOT pad to 10 items. Ship what clears the bar with an explicit note. The digest item set MUST differ from the previous day's -- never reproduce yesterday's digest.
- Do not save daily content to auto-memory.

When finished, reply only with the paths of the files written.
"@

Set-Location $workingDir

$success  = $false
$attempt  = 0
$authFail = $false
while ($attempt -lt $MaxAttempts -and -not $success) {
    $attempt++
    # If the previous attempt failed on authentication, pause before retrying so the
    # credential/OAuth token has time to refresh -- back-to-back retries 20s apart both
    # returned "401 Invalid authentication credentials" on 2026-06-22.
    if ($authFail) {
        Log "AUTH-BACKOFF waiting ${AuthBackoffSec}s before attempt $attempt (previous attempt failed auth)"
        Start-Sleep -Seconds $AuthBackoffSec
        $authFail = $false
    }
    Log "ATTEMPT $attempt/$MaxAttempts (timeout=${TimeoutMin}m, skip-permissions)"

    # Snapshot existing claude PIDs so we can pin (and kill) ONLY the child this attempt spawns.
    $before = @(Get-Process claude -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)

    $job = Start-Job -ScriptBlock {
        param($exe, $pr, $wd)
        Set-Location $wd
        & $exe -p $pr --dangerously-skip-permissions 2>&1 | Out-String
    } -ArgumentList $claudeExe, $prompt, $workingDir

    # Brief wait to let the child claude.exe spawn, then identify the new PID(s).
    Start-Sleep -Seconds 6
    $after     = @(Get-Process claude -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
    $childPids = @($after | Where-Object { $before -notcontains $_ })
    if ($childPids.Count) { Log "child claude PID(s)=$($childPids -join ',')" }

    if (Wait-Job $job -Timeout ($TimeoutMin * 60)) {
        $out = Receive-Job $job
        Remove-Job $job -ErrorAction SilentlyContinue
        Log "CLAUDE attempt $attempt completed"
        Add-Content -Path $logFile -Value "----- claude output (attempt $attempt) -----"
        Add-Content -Path $logFile -Value $out
        Add-Content -Path $logFile -Value "----- end claude output -----"
        # Detect an authentication failure so the next attempt waits for a token refresh
        # instead of retrying instantly (and 401'ing again).
        if ($out -match '(?i)(401|invalid authentication credentials|failed to authenticate|authentication_error)') {
            $authFail = $true
            Log "AUTH-FAIL detected in attempt $attempt output (will back off before retry)"
        }
    } else {
        Log "TIMEOUT attempt $attempt after ${TimeoutMin}m - killing child claude PID(s): $($childPids -join ',')"
        foreach ($cpid in $childPids) {
            # Kill ONLY this attempt's child tree -- never a blanket Stop-Process on all claude/EXCEL.
            cmd /c "taskkill /PID $cpid /T /F" 2>$null | Out-Null
        }
        Stop-Job $job -ErrorAction SilentlyContinue
        Remove-Job $job -Force -ErrorAction SilentlyContinue
    }

    # The REAL success test: did we get a fresh, today-dated, non-duplicate digest?
    if (Test-Path $freshChecker) {
        $reason = & python $freshChecker --date $date 2>&1 | Out-String
        $fresh  = $LASTEXITCODE
        Log ("FRESH-GATE attempt $attempt code=$fresh " + ($reason.Trim()))
        if ($fresh -eq 0) {
            $success = $true
            # Entity-attribution gate: a verified jurisdiction/role contradiction (exit 7)
            # fails the run like a stale digest -- better no auto-opened digest than one with
            # a wrong attribution (e.g. "UK PM Carney"). REVIEW items (exit 0) are logged only.
            if (Test-Path $attrChecker) {
                $attrReason = & python $attrChecker --date $date 2>&1 | Out-String
                $attr = $LASTEXITCODE
                Log ("ATTR-GATE attempt $attempt code=$attr " + ($attrReason.Trim()))
                if ($attr -eq 7) { $success = $false }
            }
        }
    } elseif (Test-Path $archivePath) {
        # Fallback if checker missing: at least require the html to exist.
        $success = $true
        Log "FRESH-GATE skipped (checker missing); digest.html present"
    }

    if (-not $success -and $attempt -lt $MaxAttempts) { Log "retrying (attempt $attempt failed gate)" }
}

if ($success) {
    $size = (Get-Item $archivePath).Length
    Log "OK digest at $archivePath ($size bytes) attempts=$attempt"
    exit 0
} else {
    Log "FAIL no fresh digest after $attempt attempt(s) at $archivePath"
    exit 2
}

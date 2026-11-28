# Opens today's AI-Daily digest in the default browser.
# Triggered by the "AI-Daily Auto-Open" scheduled task at 10:00 UK weekdays.
#
# HARDENED 2026-06-02. The OLD behavior silently fell back to the most-recent archive
# folder when today's digest was missing -- so a generation failure looked exactly like a
# successful refresh (the 06-02 bug: it opened 06-01's file, which is why "today" was
# identical to "yesterday"). NEW behavior:
#   1. Run the mechanical freshness gate (check_digest_freshness.py) on today's digest.
#   2. FRESH  -> open today's digest.html.
#   3. NOT FRESH (missing / wrong-date / duplicate-of-yesterday) -> do NOT open the stale
#      file as if it were today's. Instead: (a) kick the AI-Daily Generator task to
#      self-heal (produce today's digest), and (b) open an honest "not ready yet" page
#      that states the reason + that a fresh run was started. Yesterday's digest is offered
#      only as a clearly-labelled link, never silently shown as today's.
#
# NOTE: keep this file ASCII-only (Windows PowerShell 5.1 decodes a no-BOM file as ANSI).
# Log: AI-Daily/scripts/open_today_digest.log

$ErrorActionPreference = "SilentlyContinue"

$root         = Split-Path -Parent $PSScriptRoot   # ...\AI-Daily
$today        = (Get-Date).ToString("yyyy-MM-dd")
$todayPath    = Join-Path $root ("archive\" + $today + "\digest.html")
$logPath      = Join-Path $PSScriptRoot "open_today_digest.log"
$runLogPath   = Join-Path $PSScriptRoot "run_ai_daily.log"
$freshChecker = Join-Path $PSScriptRoot "check_digest_freshness.py"
$now          = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")

function Log($msg) { Add-Content -Path $logPath -Value "$now  $msg" }

# Open-once guards so the extra re-check triggers (10:20/10:45/11:30) never spam tabs:
#   opened flag      -> today's FRESH digest was already opened; all later runs are no-ops.
#   placeholder flag -> the not-ready page was shown once; later runs still re-check and
#                       WILL open the real digest the moment the self-heal finishes.
$openedFlag      = Join-Path $PSScriptRoot ("opened_" + $today + ".flag")
$placeholderFlag = Join-Path $PSScriptRoot ("placeholder_" + $today + ".flag")

if (Test-Path $openedFlag) {
    Log "ALREADY-OPENED today's fresh digest; re-check trigger no-op"
    exit 0
}

# --- Freshness gate ----------------------------------------------------------------
$reason = ""
$fresh  = $null
if (Test-Path $freshChecker) {
    $reason = (& python $freshChecker --date $today 2>&1 | Out-String).Trim()
    $fresh  = $LASTEXITCODE
} elseif (Test-Path $todayPath) {
    $fresh  = 0   # degrade gracefully if checker is unavailable
    $reason = "checker missing; digest.html present"
}

if ($fresh -eq 0) {
    Log "OPEN $todayPath ($reason)"
    Start-Process $todayPath
    Set-Content -Path $openedFlag -Value $now -Encoding ASCII
    exit 0
}

# --- NOT fresh: self-heal + honest page (never show stale as today's) ---------------
Log "STALE today's digest not fresh (code=$fresh): $reason"

# (a) Kick the hardened Generator to produce today's digest (async; 75-95 min).
$kicked = $false
try {
    Start-ScheduledTask -TaskName "AI-Daily Generator" -ErrorAction Stop
    $kicked = $true
    Log "SELF-HEAL triggered 'AI-Daily Generator' to regenerate $today"
} catch {
    Log "SELF-HEAL could not start 'AI-Daily Generator': $($_.Exception.Message)"
}

# Most-recent prior digest -- offered as a LABELLED link only, not shown as today's.
$prior = Get-ChildItem -Path (Join-Path $root "archive") -Directory |
         Where-Object { $_.Name -lt $today -and (Test-Path (Join-Path $_.FullName "digest.html")) } |
         Sort-Object Name -Descending | Select-Object -First 1
$priorBlock = ""
if ($prior) {
    $priorPath = Join-Path $prior.FullName "digest.html"
    $priorLink = "file:///" + ($priorPath -replace '\\','/')
    $priorBlock = "<p>Last good digest (NOT today's): <a href=""$priorLink"">$($prior.Name)</a></p>"
}

# Tail of the generator log for context (HTML-encoded for safe embedding).
$logTail = ""
if (Test-Path $runLogPath) { $logTail = (Get-Content $runLogPath -Tail 20 | Out-String) }
Add-Type -AssemblyName System.Web -ErrorAction SilentlyContinue
try   { $logTailEnc = [System.Web.HttpUtility]::HtmlEncode($logTail) }
catch { $logTailEnc = ($logTail -replace '&','&amp;' -replace '<','&lt;' -replace '>','&gt;') }

if ($kicked) {
    $kickedMsg = "A fresh generation was just started automatically - reopen this in about 75 minutes and today's digest should be here."
} else {
    $kickedMsg = "Automatic regeneration could NOT be started (see log below). Run it manually: <code>powershell -ExecutionPolicy Bypass -File AI-Daily\scripts\run_ai_daily.ps1</code>"
}

$pendingPath = Join-Path $env:TEMP ("ai_daily_pending_" + $today + ".html")
$html = @"
<!doctype html><html><head><meta charset="utf-8"><title>AI-Daily $today - not ready</title>
<style>
 body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#1a1a1a;color:#eee;margin:0;padding:40px;}
 .banner{background:#7a1f1f;border:1px solid #c0392b;border-radius:8px;padding:24px 28px;max-width:880px;margin:0 auto;}
 h1{margin:0 0 8px;font-size:22px;color:#ffb4b4;}
 .reason{font-family:Consolas,monospace;background:#000;padding:10px 14px;border-radius:6px;color:#ff9a9a;display:inline-block;margin:6px 0 16px;}
 p{line-height:1.5;} code{background:#000;padding:2px 6px;border-radius:4px;color:#9ad;}
 pre{background:#000;color:#9c9;padding:14px;border-radius:6px;overflow:auto;font-size:12px;max-width:880px;margin:16px auto 0;}
 a{color:#7db8ff;}
</style></head><body>
<div class="banner">
 <h1>&#9888; AI-Daily for $today is NOT ready</h1>
 <p>Today's digest did not pass the freshness gate, so this page is shown instead of a stale one
    -- you are <strong>not</strong> looking at yesterday's digest mislabelled as today's.</p>
 <div class="reason">$reason</div>
 <p>$kickedMsg</p>
 $priorBlock
</div>
<pre>$logTailEnc</pre>
</body></html>
"@
# Only surface the not-ready page once per day -- later re-check triggers stay silent and
# wait for the self-heal, then open the real digest (handled by the FRESH branch above).
if (Test-Path $placeholderFlag) {
    Log "NOT-FRESH again ($reason); placeholder already shown today -- waiting for self-heal, no tab"
    exit 0
}
Set-Content -Path $pendingPath -Value $html -Encoding UTF8
Log "OPEN honest-not-ready page $pendingPath (regen kicked=$kicked)"
Start-Process $pendingPath
Set-Content -Path $placeholderFlag -Value $now -Encoding ASCII
exit 0

---
description: Refresh the GitHub public push-velocity tracker — pull the latest daily PushEvent metrics from the free ClickHouse GH Archive playground, regenerate the self-contained Chart.js dashboard, verify it, and open it. Incremental by default; pass --full to rebuild the whole 2024->today series. Tracks the impact of Copilot's 1-June-2026 usage-based pricing on developer push velocity.
---

The user wants the GitHub push-velocity dashboard refreshed and opened. Project
dir: `C:\Users\SidSingh\alt-data\github-velocity\`. The data source is the FREE
ClickHouse public SQL playground (the full GH Archive, `default.github_events`)
— no auth, no GCP billing, no downloads; queries are sent over HTTP and only
small aggregated rows come back. Requires network access.

Full design + every caveat live in the dashboard's §5 Methodology section and in
the script docstrings (`fetch_github_velocity.py`, `build_dashboard.py`).

## Inputs / flags

- `/github_pushes_tracker` (no args) -> **incremental**: re-pulls the trailing
  ~4 days (in case the prior run caught a partial day), upserts into
  `data/daily_velocity.csv`, rebuilds + verifies + opens. Fast (~10-20s).
- `/github_pushes_tracker --full` -> rebuild the entire window from 2024-01-01
  (the year-over-year base) through today. Use if the CSV is missing/corrupt or
  you suspect a backfill gap. Slightly slower (one larger query).

## Steps

Drive with the **PowerShell tool** and native `C:\...` paths, run from the
canonical Alt-Data tree (the EDR rule in CLAUDE.md: all Python runs from
`C:\Users\SidSingh\alt-data`, never a worktree/sibling dir).

### 1. Fetch the latest data

Incremental (default):
```
Set-Location C:\Users\SidSingh\alt-data
python github-velocity\fetch_github_velocity.py
```
Full rebuild (only with `--full`):
```
python github-velocity\fetch_github_velocity.py --full
```
Read the printed `range ... .. <max>` line — confirm `<max>` is today (the feed
is hourly-fresh). The last day is intentionally partial and is flagged/excluded
downstream. If the query errors (network / playground down), report it and stop;
do NOT fabricate or reuse a stale dashboard.

### 2. Rebuild the dashboard

```
python github-velocity\build_dashboard.py
```
Note the printed clean-window YoY and within-2026 May->June lines — those are
the headline read for the report.

### 3. Verify the output (mandatory — do not claim "done" without this)

Per `feedback_no_readiness_claim_without_running_checks`:

a. **Config + tie-out audit** (must be clean):
```
python tools\audit_html_viz.py github-velocity\github_velocity_dashboard.html
```
Quote the CHECK-1 / CHECK-2 summary. CHECK-1 must show no flags.

b. **Render check.** Serve over HTTP (the browser blocks `file:`) and confirm
   every canvas painted with no real console error:
```
Start-Process python -ArgumentList '-m','http.server','8731','--bind','127.0.0.1' -WorkingDirectory C:\Users\SidSingh\alt-data\github-velocity -WindowStyle Hidden
```
   Then with the Playwright MCP: navigate to
   `http://127.0.0.1:8731/github_velocity_dashboard.html`, evaluate that
   `Chart.getChart()` is live for ids `c1,cyoy,c3,c4` and each canvas has
   painted pixels. A `favicon.ico` 404 is the only benign console error.
   Stop ONLY that server afterwards (find its PID via
   `netstat -ano | Select-String 127.0.0.1:8731` -> `Stop-Process -Id <pid>`);
   never blanket `Stop-Process python` (kills the user's other Python/Excel).
   **If the Playwright profile is locked** by another session, fall back to the
   structural check: parse the inline `const D = {...}`, assert each chart's
   series lengths equal the labels length, the break/event marker indices map to
   `2025-05-23` / `2026-06-01`, and no `NaN`/`undefined` leaked into `D`.

### 4. Open + report

```
Start-Process C:\Users\SidSingh\alt-data\github-velocity\github_velocity_dashboard.html
```
Report: the data date range, the clean-window YoY growth of the 7-day-average
(human and total) and whether it bends at 1 June, and the within-2026
May->June change. Lead with the **no-slowdown / slowdown** read on Copilot's
usage-based pricing. ALWAYS state the two framing caveats so the number is not
over-read: (1) the metric is **push actions, not commits** (one push bundles
~3-5 commits; commit-size fields are zero for 2026 on this feed); (2) the
**23-May-2025 collection break** (uniform ~33% feed step) means only the
post-break regime is comparable.

## Hard rules

- **No Outlook / no external send.** Distribution is local-open only; if asked
  to share, give the file path.
- **Never `Stop-Process python` / `EXCEL` blanket** — kill only the specific
  http.server PID you started (see Step 3b).
- **Push actions != commits, and the metric is a proxy** — report it as such;
  push velocity is suggestive of developer activity, not a causal measure of the
  pricing change (see dashboard §5).
- **Verify before claiming done** — Step 3 is not optional.
- The weekly Friday-10:00-UK scheduled job (if registered) calls this same
  fetch+build; this command is the on-demand / recovery counterpart.

## Why this command exists

The tracker is a recurring two-step pipeline (ClickHouse aggregation query ->
self-contained Chart.js HTML) with a few sharp edges: the headline metric is
push actions rather than commits (2026 commit fields are empty), a structural
collection break on 23 May 2025 contaminates naive year-over-year comparisons,
and the browser blocks `file:` so the render check needs a local HTTP server.
This command makes the refresh one invocation with the data-freshness check, the
audit + render gate, and the mandatory framing caveats baked in.

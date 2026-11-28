---
description: Refresh the GitHub Copilot individual-subscription tracker (Edison e-receipt panel) — re-pull adds/churn/active/funnel + the panel-wide control from Snowflake, regenerate the self-contained Chart.js dashboard, verify it, and open it. Tracks the May-2026 collapse in new paid Copilot subscribers around the 1-June usage-based-pricing change. Pass --build-only to rebuild from cached data with no Snowflake re-query.
---

The user wants the GitHub Copilot subscription dashboard refreshed and opened.
Project dir: `C:\Users\SidSingh\alt-data\edison\subscriptions\copilot\`. The data
source is the **Edison US subscription e-receipt panel** in Snowflake
(`CLAUDE_DATA_HUB.YIPITDATA.EDISON_SUBSCRIPTION_US_V1_VIEW` + `..._USER_..`), read
via `query_snowflake.call_sql` (keypair JWT). Requires the Snowflake connection
(see CLAUDE.md "Snowflake Connection Guide").

The methodology — fixed panel, free-vs-paid split, receipt-cadence **survival**
churn (GitHub sends no `sub_status=3`; uses the monthly `sub_status=2` "renewed" +
`end_date` paid-through lapse), lag-adjusted partial-period flagging — is the
canonical Edison subscription skill: `edison/skills/subscription-analysis.md`
(read it before changing any query logic). The "what each series means" detail
lives in the dashboard's Methodology footer and the script docstrings
(`analyze.py`, `build_dashboard.py`).

## Inputs / flags

- `/copilot_subs_tracker` (no args) -> **full refresh**: re-run every Snowflake
  query (`analyze.py` is not incremental — it rebuilds the whole Jan-2025 ->
  current-month series each run), then rebuild + verify + open. Uses Snowflake
  credits.
- `/copilot_subs_tracker --build-only` -> **no Snowflake**: rebuild the dashboard
  from the cached `copilot_may_drop_results.json`, then verify + open. Use for
  presentation/layout changes or session recovery when the data is already
  same-day fresh. Fast, zero credits.

## Steps

Drive with the **PowerShell tool** and native `C:\...` paths, run from the
canonical Alt-Data tree (the EDR rule in CLAUDE.md: all Python runs from
`C:\Users\SidSingh\alt-data`, never a worktree/sibling dir). `Set-Location
C:\Users\SidSingh\alt-data` first — PowerShell cwd can drift between calls.

### 1. Refresh the data (skip on `--build-only`)

```
Set-Location C:\Users\SidSingh\alt-data
python edison\subscriptions\copilot\analyze.py
```
Read the printed `gross / active / churn / net / control` tails. Sanity-check:
the current month is **partial** (under-ingested — gross will be low and is
flagged downstream); the most recent 1-2 churn months are **provisional**
(survival lag overstates magnitude, sign is solid). If a query errors
(Snowflake auth / network), report it and stop — do NOT fabricate or present a
stale dashboard (`feedback_always_truthful`). To re-auth see the CLAUDE.md
Snowflake guide.

### 2. Rebuild the dashboard

```
python edison\subscriptions\copilot\build_dashboard.py
```
Note the printed byte count (clean write). The headline read is the latest
full month's new-paid-adds MoM change and whether net adds have turned negative.

### 3. Verify the output (mandatory — do not claim "done" without this)

Per `feedback_no_readiness_claim_without_running_checks`:

a. **Config + tie-out audit** (CLAUDE.md hard gate for chart+table HTML — must
   be clean):
```
python tools\audit_html_viz.py edison\subscriptions\copilot\copilot_may_drop_dashboard.html
```
Quote the CHECK-1 / CHECK-2 summary. CHECK-1 must show no flags; CHECK-2 no drift.

b. **Render check.** Serve over HTTP (the browser blocks `file:`) and confirm
   every canvas painted with no real console error:
```
Start-Process python -ArgumentList '-m','http.server','8754','--bind','127.0.0.1' -WorkingDirectory C:\Users\SidSingh\alt-data\edison\subscriptions\copilot -WindowStyle Hidden
```
   Then with the Playwright MCP: navigate to
   `http://127.0.0.1:8754/copilot_may_drop_dashboard.html`, wait ~2s for the
   chart animation, and confirm all four canvases (`c1`, `c4` control, `c3`
   flows, `c2` funnel) painted (a full-page screenshot with non-blank chart
   areas, or `Chart.getChart()` live per id). A `favicon.ico` 404 is the only
   benign console error. Stop ONLY that server afterwards (find its PID via
   `netstat -ano | Select-String 127.0.0.1:8754` -> `Stop-Process -Id <pid>`);
   never blanket `Stop-Process python` (kills the user's other Python/Excel —
   `feedback_no_stop_process_excel`).

### 4. Open + report

```
Start-Process C:\Users\SidSingh\alt-data\edison\subscriptions\copilot\copilot_may_drop_dashboard.html
```
Report: the data month range, the latest full month's new-paid-adds MoM change,
net adds sign, and the active-base trajectory. **Lead with the read on the
1-June usage-pricing change** (anticipation effect: adds collapsed pre-effective-
date). ALWAYS state the framing caveats so the signal is not over-read:
(1) **individual subscriptions only, NOT enterprise seats** (the bulk of Copilot
revenue — Edison does not capture enterprise); (2) **small panel** (~50-94
adds/mo, ~800-1,150 active -> noisy); (3) the latest month is **partial** and the
last 1-2 churn months **provisional**; (4) the break is **Copilot-specific** —
the Chart 4 control (panel-wide new-paid, indexed) holds flat while Copilot
collapses, ruling out a panel/ingestion/seasonality artifact.

## Hard rules

- **No Outlook / no external send.** Distribution is local-open only; if asked to
  share, give the file path.
- **Never `Stop-Process python` / `EXCEL` blanket** — kill only the specific
  http.server PID you started (Step 3b).
- **Count-based, not spend.** This tracks subscriber *counts*. Before any
  *spend*-trajectory claim, switch to service-period allocation (billing-date
  spend is volatile — annual-prepay spikes); say so rather than read the count
  dashboard as revenue.
- **Verify before claiming done** — Step 3 is not optional.
- Snowflake-dependent: in a headless/cron context the keypair must be present;
  if auth fails, stop and report (do not present stale output).

## Why this command exists

The tracker is a two-step pipeline (Edison Snowflake aggregation -> self-contained
Chart.js HTML) with sharp edges: GitHub emits no `sub_status=3` cancel (churn
needs the `end_date`-lapse survival method), `sub_status=1` conflates free-plan
emails with paid (must filter `order_total_amount>0`), the panel is small/noisy,
and the current month is always partial. This command makes the refresh one
invocation with the data-freshness check, the audit + render gate, and the
mandatory framing caveats (enterprise-exclusion, partial month, Copilot-specific
control) baked in. Sibling trackers on the same Copilot-pricing question:
`/github_pushes_tracker` (public push velocity), and the Spendhound vendor-spend
EDA (`spendhound/github-copilot-analysis/`). Generic methodology for any Edison
subscription event study: `edison/skills/subscription-analysis.md`.

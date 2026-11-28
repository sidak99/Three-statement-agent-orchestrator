# Stage 4 VA scrape skill — agent-driven workflow

Companion to `stage4_va_post_process.py`. The post-processor takes JSON; this
document defines how an agent uses Playwright MCP to **produce** that JSON.

## Inputs
- Ticker (e.g. `HUBS`)
- Exchange suffix (e.g. `US`, `CH`, `SM`, `LN`) — from `Identity.exchange`
- Last reported period (e.g. `Q1 FY26`) — for forecast period selection

## Prerequisites
- Playwright MCP has persistent profile configured (`--user-data-dir C:\Users\SidSingh\.playwright-mcp-profile`)
- First-time setup: user logs into VA manually; cookies persist
- Subsequent sessions: cookie auto-applies; no manual login needed unless cookie expired

## Schedule URLs

| Schedule | URL pattern | Metrics captured |
|---|---|---|
| `SCH/KV` | `https://insights.visiblealpha.com/mex/<TICKER>_<EXCH>/SCH/KV` | revenue, adj_op_income (mapped to adj_ebit), adj_ni, eps, fcf, ticker-KPIs |
| `NMV/IS` | `https://insights.visiblealpha.com/mex/<TICKER>_<EXCH>/NMV/IS` | gross_profit, adj_ebitda (and adj_ebit cross-check) |

Exchange suffixes seen so far:
- US (most US-listed tickers): HUBS, MNDY, ETSY, WWW, KTB, SPOT_US (ADR)
- CH (Swiss-listed): ONON_CH (preferred for native CHF currency)
- SM (Spanish/EU): PUIG_SM

## Agent procedure (per ticker, per schedule)

1. **Navigate** to schedule URL via `mcp__playwright__browser_navigate`
2. **Wait** for table to render (`browser_wait_for` with text like "FY 2026")
3. **Verify login**: if redirected to `/login` or `/verify`, run the EMAIL/PASSWORD VA login flow (NOT SSO):
   - **Do NOT click "Sign In with SSO".** Sid does not use SSO — the SSO button leads to an org-email → external IdP/MFA dead end the agent cannot complete. Use the email + password form on the main `/login` page.
   - Credentials are in **`Login/Login_info.xlsx`** (read with openpyxl: VA email + password).
   - Fill email + password → Sign In; then call **`Earnings-grid/va_login_helper.py --since <click_ts> --wait 120`** to fetch the fresh 2FA code (from email) and complete 2FA.
   - If `/account-locked` appears, STOP — do not retry; report and proceed with cached/anchor consensus, leaving gaps `n/a`.
   - Cookie persists via the profile for subsequent sessions.
   - (Full login + 2FA recovery detail: `.claude/commands/earnings_grid.md` step 1 + `Earnings-grid/earnings-grid-va-instructions.md`.)
4. **Expand forecast FY columns**: click each `#fy2026`, `#fy2027`, `#fy2028` etc. column header. Each FY is independent toggle — repeat per schedule.
5. **Scrape numeric cells** via `browser_snapshot` (returns DOM tree) or `browser_evaluate` (JS DOM walk). Cells grouped by Y position correspond to one row (metric); cells within row are by column (period).
6. **Map period labels** observed in column headers (e.g., `Q1-2026`, `FY 2026`) → orchestrator's expected format (`Q1 FY26`, `FY26`).
7. **Apply Custom Consensus** if needed (post-print): `report_date - 1` snapshot for the focal Q.

## JSON output schema (consumed by `stage4_va_post_process.py`)

```json
{
  "ticker": "HUBS",
  "snapshot_date": "2026-05-26",
  "schedules": ["SCH/KV", "NMV/IS"],
  "broker_panel_note": "Real VA panel pulled 2026-05-26 — 24 contributors visible (MS, Piper, RCORB).",
  "values": [
    {"metric": "revenue", "period": "Q1 FY26", "value": 881.0},
    {"metric": "revenue", "period": "Q2 FY26", "value": 897.7},
    {"metric": "revenue", "period": "Q3 FY26", "value": 941.7},
    {"metric": "revenue", "period": "Q4 FY26", "value": 984.1},
    {"metric": "revenue", "period": "FY26", "value": 3704.6},
    {"metric": "revenue", "period": "FY27", "value": 4281.0},
    {"metric": "gross_profit", "period": "Q2 FY26", "value": 763.4},
    {"metric": "adj_ebit", "period": "Q2 FY26", "value": 173.6},
    {"metric": "adj_ebitda", "period": "Q2 FY26", "value": 211.5},
    {"metric": "adj_ni", "period": "Q2 FY26", "value": 154.5},
    {"metric": "eps", "period": "Q2 FY26", "value": 3.01},
    {"metric": "fcf", "period": "Q2 FY26", "value": 151.6}
    /* ... repeat for all (metric × period) combos VA covers ... */
  ],
  "kpi_values": [
    {"kpi": "total_customers_k", "period": "Q2 FY26", "value": 307.9},
    {"kpi": "arpu_k", "period": "Q2 FY26", "value": 11.7},
    {"kpi": "nrr_pct", "period": "Q2 FY26", "value": 1.0353}
  ]
}
```

## Standard metric mapping (VA name → orchestrator name)

| VA schedule label | Orchestrator metric |
|---|---|
| "Revenue - Operating" | `revenue` |
| "Operating profit/(loss) - Operating" | `adj_ebit` |
| "Net income - Operating" | `adj_ni` |
| "EPS - Diluted - Operating" | `eps` |
| "Free cash flow - Operating" | `fcf` |
| "Gross profit/(loss) - Operating" | `gross_profit` |
| "EBITDA - Operating" | `adj_ebitda` |

## Coverage targets (per-ticker minimum for VALIDATED)

- All 7 standard metrics × at least Q+1 through Q+4 of current FY + FY+1 through FY+5 annually
- = 7 × (4 quarterly + 5 annual) = **63 cells minimum** in `values`
- Plus ticker-specific KPIs (typically 20-50 cells in `kpi_values`)

If VA hasn't refreshed the focal quarter (still shows "Consensus" tag), capture directly.
Otherwise apply Custom Consensus snapshot at `report_date - 1`.

## Workflow with `stage4_va_post_process.py`

```
# Step 1 — agent drives Playwright MCP through the schedule URLs
#   (see procedure above)
# Step 2 — agent writes the JSON to <TICKER>_va_scrape.json
# Step 3 — invoke the post-processor:
python stage4_va_post_process.py HUBS --input HUBS_va_scrape.json --last-reported "Q1 FY26"
# → emits HUBS_stage4_consensus_trace.md + HUBS_stage4_consensus_snippet.py
# → analyst pastes snippet into <ticker>_draft_config.py
```

## Sanity checks (post-load)

Per [[feedback-va-consensus-not-optional]] + [[feedback-cons-per-col-coverage]]:

1. Standard metric coverage = per-col, not "at least one." If any forecast col is missing for revenue / EBITDA / EBIT / NI / EPS / FCF / GP, re-scrape.
2. FY26 cons revenue should be within ±3-5% of mgmt FY26 guide (per [[feedback-base-case-consensus-anchor]]). Material gap → check for stale broker stubs (per [[feedback-fy30-31-cons-staleness]]).
3. Q4 EPS cells may show non-physical share counts in cons feed (FY annual EPS / Q4 mapping artifact). Auto-graded COSMETIC in audit_va_consensus_delta.

## Limitations / known gaps

- **VA coverage absence**: some smaller-cap tickers have no VA panel. Skip Stage 4; mark methodology brief.
- **VA partial coverage**: some metrics may be missing for some periods. Surface gap in trace report.
- **Cookie expiry**: VA cookies expire periodically. If navigate fails with login redirect, run login flow.
- **Page DOM changes**: VA periodically refreshes UI. Brittle scraping logic may break — analyst re-grounds scrape selectors as needed.

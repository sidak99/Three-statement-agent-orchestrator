---
description: Build the catalyst calendar — derive Cleveland CC cadence from on-disk notes, refresh earnings.py if stale, rebuild catalyst_calendar.xlsx + weekly_preview.html under catalyst-calendar/<RUN_DATE>/. OUTLOOK-FREE.
---

The user wants a fresh catalyst calendar workbook for the next ~100 days. The pipeline lives in `catalyst-calendar/<latest-dated-folder>/` and is **fully Outlook-free** (CLAUDE.md hard rule — Sid 2026-05-29). Methodology + operational learnings: `catalyst-calendar/catalyst-calendar.md`.

**NO OUTLOOK.** Do not run or author anything that touches `Outlook.Application` / win32com Outlook, the inbox, or the Outlook calendar. Cleveland CC cadence comes from the on-disk note archive (`Finance/<TICKER>/cleveland/<TICKER>_<YYYY-MM-DD>.html|pdf`), never an inbox scan. There is no email send and no calendar push.

## Inputs

Parse args (any order, combinable):

- `/catalyst_calendar` → **build** (default): fs Cleveland scan → build xlsx + preview.
- `/catalyst_calendar <YYYY-MM-DD>` → use that date as the run-folder name instead of today. Useful for backfilling.
- `/catalyst_calendar extend <TICKER>` → add a new ticker to the watchlist (touches `tickers.py` only — `aliases_for_regex()` propagates everywhere else). Then run the build.

## Steps

### 1. Orient (read these before doing anything)

- `catalyst-calendar/catalyst-calendar.md` — methodology + operational learnings (cadence-projection rule: cluster within 7d, need >=3 clusters to project a cadence, median gap, floor 7d; date-uncertain `(date approx)` convention; alt-data applicability matrix; broker-conference roster).
- `catalyst-calendar/<most-recent-dated-folder>/tickers.py` — coverage universe (single source of truth; aliases + flags drive every downstream module).
- `catalyst-calendar/<most-recent-dated-folder>/earnings.py` — confirmed + approx earnings dates inside the window.

### 2. Stage the run folder

- Determine `RUN_DATE` — arg-supplied date or today (PowerShell `Get-Date -Format yyyy-MM-dd`).
- Find the most recent dated folder under `catalyst-calendar/` (holds the live scripts). Call this `SRC`.
- Create `catalyst-calendar/<RUN_DATE>/` (call this `DST`). If `DST` already exists with non-empty content, **ask the user** before overwriting.
- Copy these files from `SRC` to `DST`: `tickers.py`, `earnings.py`, `scan_cleveland.py`, `build_calendar.py`, `check_earnings_staleness.py`, `run_weekly.py`. (`build_calendar.py` imports `check_earnings_staleness` — copy it or the build errors.)
- Do NOT copy `cleveland_scan.json`, `catalyst_calendar.xlsx`, `weekly_preview.html`, or `__pycache__/` — those are outputs and will be regenerated.
- There are no Outlook scripts to copy (`send_email.py` / `add_to_outlook_calendar.py` / `run_weekly.bat` were removed under the no-Outlook rule).

### 3. Audit `earnings.py` for staleness

Skim `DST/earnings.py`:
- Drop / roll-forward any entry whose `date` is in the past (advance to the next quarter, or remove if outside the new window).
- For each entry with `status="approx"` landing inside the next 14 days, surface it to the user and recommend WebFetch-verifying against the company's IR page before the run.
- Update the window comment at the top of `earnings.py`.

Don't auto-modify confirmed dates without explicit user direction.

### 4. Run the pipeline

```powershell
python "C:\Users\SidSingh\alt-data\catalyst-calendar\<RUN_DATE>\scan_cleveland.py"   # fs scan -> cleveland_scan.json
python "C:\Users\SidSingh\alt-data\catalyst-calendar\<RUN_DATE>\build_calendar.py"   # xlsx + weekly_preview.html
```

(or `python ...\run_weekly.py` which chains the two and writes a run log). Running script paths directly works regardless of cwd — Python puts the script's dir on `sys.path[0]` so `from tickers import ...` resolves to the `DST` copy.

**Earnings staleness GATE (mechanical):** `build_calendar.py` runs `check_earnings_staleness.run_gate()` at startup and `sys.exit(2)` (refuses to build) if any entry is past-dated or is an `approx` landing within 14 days. To clear a block: IR-verify the flagged entries and set `status="confirmed"` (or correct/roll the date). Deliberate override: `CATALYST_ALLOW_STALE=1` (past) / `CATALYST_ACK_APPROX=1` (approx-in-window) — both print a loud notice. Run it standalone any time: `python check_earnings_staleness.py [--within N] [--today YYYY-MM-DD]`.

### 5. Verify outputs

After the run, confirm these exist in `DST`:
- `cleveland_scan.json` — on-disk Cleveland-notes scan (per-ticker note counts printed to console)
- `catalyst_calendar.xlsx` — Calendar sheet + per-ticker sheets + MACRO + Methodology
- `weekly_preview.html` — standalone styled HTML preview

Open the xlsx in the user's default app:
```powershell
Start-Process "C:\Users\SidSingh\alt-data\catalyst-calendar\<RUN_DATE>\catalyst_calendar.xlsx"
```

### 6. Report to the user (<=200 words)

Cover:
- # rows added by source: earnings / alt-data / conferences / macro
- Tickers with 0 on-disk Cleveland notes, or 1-2 (no cadence projected — needs >=3 dated notes)
- Any `status="approx"` earnings entries flagged for IR re-verification
- Path to the workbook

## Anti-patterns

- ❌ **Any Outlook use** — win32com Outlook, inbox scan, email send, calendar push. Hard prohibition (CLAUDE.md). Do not add `scan_cleveland.py` (or anything) to `.claude/outlook_allowed_scripts.txt` for Outlook access.
- ❌ Editing scripts in the previous dated folder. Always copy to a fresh `<RUN_DATE>/` so the historical snapshot stays frozen.
- ❌ Projecting a Cleveland cadence from <3 dated notes. Two notes is a single gap, not a cadence — `_project_dates` returns `[]` below 3 clusters. Preserve that; don't lower the threshold to manufacture rows.
- ❌ Synthesizing Cleveland rows for tickers with 0 on-disk notes. Omit, don't fabricate.
- ❌ `Path.write_text()` without `encoding="utf-8"`. Windows defaults to cp1252 and crashes on em-dash / emoji.
- ❌ Non-ASCII in `print()` statements. Console stays ASCII (`->` not the arrow); unicode only in files written to disk.
- ❌ Setting `StartTimeZone` on all-day conference events — N/A now (no calendar push), but kept as a note in case a non-Outlook ICS export is ever added.

## Why this command exists

The catalyst calendar makes the pipeline session-independent: any session can rebuild the calendar ad-hoc (mid-week refresh, backfilling, testing after a `tickers.py` extension). It is fully filesystem-based and Outlook-free — Cleveland cadence is derived from the on-disk note archive, and the workbook + HTML preview are the deliverables (no email, no calendar push).

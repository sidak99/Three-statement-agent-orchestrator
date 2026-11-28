---
description: Build a new pre-print earnings tracker (Visible Alpha consensus grid) for a ticker's upcoming quarter — copies the prior-quarter sheet as frozen reference, adds a pre-print sheet (Bogey + Init Guide + Pre-report Consensus + Actual TBD), drives VA autonomously for consensus, runs the integrity gate.
---

The user wants a **pre-print earnings tracker** built for a ticker's next (not-yet-reported) fiscal quarter — the Excel consensus grid used to frame the print: analyst bogey vs. street consensus vs. company guidance, with `Actual − Consensus` / `Actual − Guide` formula columns that resolve on print day.

**This command builds NEW pre-print trackers and drives Visible Alpha autonomously.** Two companion files are the source of truth — read them, don't re-derive their rules:

- **`Earnings-grid/earnings-grid-va-instructions.md`** — ALL conventions: VA navigation + login + 2FA recovery, margin-as-formula rules, pp-diff formats, Bogey columns, FY-guide labeling (Init vs Updated), multi-sheet pattern, FX-reporter guidance extraction, the `tracker_check.py` integrity gate, per-ticker quirks (ONON CHF, etc.). **Read this in full at step 0.**
- **`Earnings-grid/va_login_helper.py`** + **`Earnings-grid/tracker_check.py`** — the helper scripts the build calls.

The canonical templates: `Finance/HUBS/1Q26/` (SaaS), `Finance/ONON/1Q26/` (margin-formula + non-USD reporter), `Finance/EBAY/2Q26/` (multi-sheet pre-print, no FY guide), `Finance/MDB/1Q27/` + `Finance/SNOW/1Q27/` (most recent builds — copy their `build_tracker.py` structure).

## Steps

### 0. Read the conventions doc + VA memories

Read `Earnings-grid/earnings-grid-va-instructions.md` in full. Re-read the VA memories before any browser work: `feedback_va_search_not_url`, `feedback_va_login_check_first`, `feedback_va_login_since_anchor`, `feedback_playwright_va_recovery`, `feedback_va_login_helper` patterns.

### 1. Parse args + resolve focal/prior quarter

`/earnings_grid <TICKER> [focal-quarter]` — e.g. `/earnings_grid CRM` or `/earnings_grid CRM 2Q26`.

- `ROOT = C:\Users\SidSingh\alt-data\Finance\<TICKER>\`
- If no quarter passed: determine the **next unreported** fiscal quarter from the IR site (step 2). The prior quarter is the most recent reported one (its tracker is the source sheet).
- Confirm the resolved focal quarter label (e.g. `1Q27` folder, "Q1 FY27" display) and the prior-quarter folder with Glob before building.
- **If no prior tracker exists for this ticker (first-time build):** there's no source sheet to copy. Tell the user, then build a single-sheet workbook fresh off the closest sector template's `build_tracker.py` — SaaS names → copy `Finance/MDB/1Q27/` or `Finance/SNOW/1Q27/` structure; consumer/non-USD → `Finance/ONON/1Q26/`. Adapt `METRICS`, period labels, guide dicts, and `VA_CONSENSUS` to the ticker. The multi-sheet "freeze prior quarter" pattern (step 3) is skipped; everything else (Bogey columns, margin formulas, integrity gate) is identical. (Done this way for ESTC Q4 FY26, 2026-05-27 — first ESTC tracker, built off the MDB SaaS structure.)
- **Year-end / Q4 pre-print** differs from Q1/Q2/Q3: the print issues the FIRST guide for the next fiscal year, so include both the closing FY (Init + Updated-TBD) AND the next FY (Consensus now, Guide-TBD) as period blocks — the next-FY cons-vs-guide is the key forward signal. (ESTC Q4 FY26 used Q4 FY26 / Q1 FY27 / FY26 / FY27.)

### 2. Read the IR site → focal quarter, print date, initial guide

Find the company IR site (`investor.<company>.com` / `ir.<company>.com` / WebSearch `"<ticker> investor relations latest earnings guidance"`). From the **most recent** press release:

- Confirm which quarter just reported (= prior quarter) and which is next (= focal).
- Pull the **focal-quarter initial guide** and the **FY initial guide** as they stand going into the focal print (this is the `FY_INITIAL_GUIDE` / focal-Q `Init Guide` per the doc's *FY guide labeling* rule — for a pre-print tracker the most-recent prior-quarter release IS the in-market baseline).
- For FX reporters, extract BOTH the c/c rate AND the spot-implied absolute floor (doc's *FX-reporter guidance* rule — this is a recurring miss).
- Cross-check the print date against the latest 8-K on EDGAR.

### 3. Set up the multi-sheet workbook (copy prior quarter, freeze it)

Per the doc's *Building a pre-print tracker alongside the prior quarter* pattern. **(Skip this whole step for a first-time ticker — see step 1; build a single fresh sheet instead.)**

- Create `Finance/<TICKER>/<focal-Q>/` if absent.
- Copy the prior-quarter `build_tracker.py` as the starting point for the focal one; adapt `METRICS`, period labels, and the data dicts. Copy the prior xlsx so the prior sheet is frozen as `"<prior-Q> (reported)"`, and create the focal sheet at `index=0` with `wb.active = 0` (critical — `tracker_check.py` reads `wb.active`).
- Include `Bogey` as the leftmost sub-column of every period block. Match the period set to the focal quarter (pre-Q1 → Q1/Q2/FY; pre-Q3 → Q3/Q4/FY). Drop FY guide columns for quarter-ahead-only guiders (eBay pattern).

### 4. Drive Visible Alpha autonomously for consensus

Follow the doc's *Computer-use tool flow* + *Pulling pre-print consensus the right way* exactly:

1. **Check login state first** — navigate `https://insights.visiblealpha.com/home`; if redirected to `/login` or `/verify`, run the login flow (creds from `Login/Login_info.xlsx`, then `va_login_helper.py --since <click_ts> --wait 120` for the 2FA code). If `/account-locked` appears, STOP — do not retry; report and proceed with cached snapshot leaving gaps as `n/a`.
2. **Search-bar navigation**, never `/mex/<TICKER>` URL construction (unreliable for foreign/dual listings).
3. **Expand the focal FY column** (`#fy<YYYY>` click) before reading so Q-ahead + FY cons come in one scrape. Re-apply per schedule.
4. **Read all three panes:** Key Values (`SCH/KV`), EBITDA (`NMV/EBITDA`, row `EBITDA - Operating`), and Income Statement (`NMV/IS`) for the absolute-$ gross profit / op income / EBITDA lines. Use the doc's fallback hierarchy (IS → KV → REC) and the missing-metric decision tree — **never leave a metric `n/a` if VA has it on another tab.** **Read grid values via the doc's *Reading the VA data grid — DOM extraction beats screenshots* method** (anchor on a known row like Total revenue; do NOT screenshot-scroll — the FY-expand toggles and auto-scrolls).
5. If the focal quarter already printed and the column shows "VA Actuals", use **Custom Consensus** with date = `report_date − 1`.
6. On any Playwright hang: `browser_evaluate(() => ({url: location.href}))` first, diagnose, change strategy — never blind-retry (doc's *Playwright recovery* hard rule).

### 5. Wire VA values into the data dicts (never code comments)

Per the doc's *Hard rule for VA data extraction*: every value read off a VA pane goes into a Python dict (`VA_CONSENSUS`, `q1_pre_consensus`, `q2_guide`, `fy_initial_guide`, etc.), keyed on the metric `src_key`, flowing into `put_value_or_formula`. Margins resolve **value-first / formula-fallback** via `margin_cell_content` (doc §7): hardcoded fraction when guided/reported directly (SNOW op-margin), else same-column `=num/den` formula (`MARGIN_FORMULA_SRC`); always stored as a fraction, pp-diffs `×100`. "At least X" floor guides encode `low=high=X`. Absolute-$ rows required for gross profit + adj op income + adj EBITDA.

**Formatting — import the shared module, never re-derive (doc §6).** All number formats + formula builders come from `Earnings-grid/tracker_format.py` (`number_format_for`, `margin_formula`, `diff_formula`, `prep_input_cell`). Do NOT paste an inline `nf = '0.0"%"'` / `NUM_FMT = ...` block — that is exactly how MDB regressed. Rules: TRUE Excel accounting formats (no `$` on `$M`, `$` on per-share); margins are **fractions** formatted `0.0%` (never x100 + `0.0"%"` hack); **one value format per metric row** applied uniformly to bogey / all guide / cons / actual; **pre-format every bogey AND TBD cell** with `prep_input_cell(cell, val_nf)` so later-typed numbers render consistently.

### 6. Build + integrity gates (HARD)

```
python Finance/<TICKER>/<focal-Q>/build_tracker.py
```

`build_tracker.py` MUST call BOTH `check_no_empty_data_columns` AND `check_format_consistency` after `wb.save` (doc's *Build-time sanity check*). For pre-print sheets pass the `allow_empty={(focal-Q,"Actual"), (next-Q,"Guide Low/Mid/High"), ...}` whitelist to the empty-column check. If either gate fails, fix it and rebuild — do not proceed past a FAIL:
- empty-column FAIL → a value is parked in a comment or a dict is unwired.
- format FAIL → a value column isn't using `number_format_for` / `prep_input_cell` (look for `[fmt]`/`[pct]`/`[ppdiff]`/`[chgdiff]` tags).

### 7. Verify + report

- Run `python Finance/<TICKER>/<focal-Q>/verify.py` for the terminal summary (build the `(period, sub_label) → col` map off rows 3 & 4 — don't let `cell_at(label)` match the first occurrence).
- **Stamp the VA-freshness manifest** (Phase H loop-closure — a tracker build IS a VA pull): `python Builders/3-statement/check_va_freshness.py <TICKER> --record --pulled-at <YYYY-MM-DD of the pull> --last-reported "<focal prior reported Q>"`. This keeps `va_pull_manifest.json` current so `check_va_freshness` / validate_ticker G9 read a true timestamp instead of a hand-maintained one.
- Open the workbook: `Start-Process "Finance\<TICKER>\<focal-Q>\<TICKER>_<focal-Q>_earnings_tracker.xlsx"`.
- Report to Sid: focal/prior quarter confirmed, print date, VA panes scraped + any metric genuinely absent from all tabs, FX-reporter dual-guide if applicable, integrity-check PASS, file path.

## Hard rules (cross-ref `feedback_always_truthful`, `feedback_no_unauthorized_shortcuts`)

- ❌ **Never leave a metric `n/a` if VA has it on another tab.** Check KV → NMV/IS → NMV/EBITDA → NMV/REC → segment/KPI schedules before declaring genuinely absent.
- ❌ **Never park VA numbers in code comments.** They must flow into a data dict → `put_value_or_formula`. The integrity gate catches this; don't bypass it.
- ❌ **Never blind-retry a failing Playwright call.** `browser_evaluate` to diagnose, change host/path/strategy, then retry. Canonical host: `insights.visiblealpha.com`.
- ❌ **Never skip the `tracker_check.py` gates** (`check_no_empty_data_columns` AND `check_format_consistency`) or whitelist a column that genuinely has data.
- ❌ **Never assume an earlier VA session is still alive** — always re-check login state.
- ❌ **FX reporters:** never treat "c/c reiterated" as "reported floor unchanged" — re-extract the spot-implied absolute every print.
- ❌ **Margins:** derived margins are FORMULAS (`=num/den`); a directly-guided margin % is HARDCODED (value-first — see doc §7 `margin_cell_content`). Either way stored as a fraction (`0.642`), formatted `0.0%` (never x100 + the `0.0"%"` hack).
- ❌ **Never paste an inline number-format block** — import formats + formula builders from `Earnings-grid/tracker_format.py` (doc §6). Pre-format every bogey AND TBD cell so hand-filled values render in the row's format, not `General`.

## Anti-patterns

- ❌ Editing the prior-quarter file to add the focal quarter — build a NEW multi-sheet workbook; the prior sheet stays frozen.
- ❌ Forgetting `wb.active = 0` after `create_sheet(..., index=0)` — the integrity check then validates the wrong (frozen) sheet.
- ❌ Constructing `/mex/<TICKER>/SCH/KV` URLs directly — use search-bar nav.
- ❌ Putting the year-initial Q4 guide in `Init` for a pre-print tracker — the most recent quarterly guide is the in-market baseline (doc's FY-guide-labeling rule).
- ❌ Using Zacks/news headline consensus instead of VA broker-aggregated cons (can differ 50%+ on EPS).
- ❌ Duplicating the conventions into this command — they live in `earnings-grid-va-instructions.md`; keep that the single source of truth.

# Quarterly Actuals Update Skill — 3-Statement Orchestrator

**Purpose:** When a covered ticker reports a new quarter (Q1 / Q2 / Q3 / Q4), update the EXISTING trust-≥0.85 3-statement model with the printed actuals + new guidance + refreshed VA consensus — **without rebuilding the model from `<ticker>_config.py` + Canalyst.**

**Critical learning (SNOW Q1 FY27, 2026-05-28):** A full rebuild via `build_3statement_model.py` regenerates the workbook from scratch off config + Canalyst. This loses:
- The trust-≥0.85 wiring (formulas + audit-closed FAILs from prior session)
- The hist data that was working
- The Build tab driver formulas that were CP1-approved
- Any hand-resolved methodology drift

The full rebuild path is for the FIRST build of a ticker, or after a major architectural change. For routine quarterly updates, **slot the actuals into the existing target column directly, in place.**

**Companion skill: when Q4 of an FY prints, run `forecast_rollover_skill.md` AFTER the quarterly update** — it adds 4 new forecast quarters + 1 new annual FY col at the end to keep a constant 6-FY / 24-Q forecast window.

---

## Inputs the analyst supplies

| Input | Description |
|---|---|
| `<TICKER>` | e.g. SNOW, HUBS, ETSY, ONON |
| `<QUARTER>` | One of Q1 / Q2 / Q3 / Q4 |
| `<FY>` | Fiscal year, e.g. FY27 (= fiscal 2027) |
| Press release | 8-K with full IS + BS + CF tables; for Q4 also the 10-K with audited FY annual figures |
| Earnings call transcript | from FactSet CallStreet / equivalent |
| Investor presentation | optional but useful |
| Post-print VA consensus | scraped via Playwright MCP (see `stage4_va_scrape_skill.md`) |
| /earnings_grid tracker | analyst-curated `<TICKER>_<Q><FY>_earnings_tracker.xlsx` (often has bogey + actuals analyst filled in) |

---

## Column-mapping cheat sheet (auto-derive at session start)

Before any edits, READ the Model tab's row-3 col headers to compute the col indices for THIS update. Don't hard-code letters.

```python
import openpyxl
from openpyxl.utils import get_column_letter
wb = openpyxl.load_workbook(MODEL, data_only=True)
ws = wb['Model']
TARGET_LABEL = f'Q{N}-{FY_NUMERIC}'  # e.g. 'Q1-2027' or 'Q1-2027E' (forecast E suffix)
target_col = None
for c in range(2, 200):
    v = ws.cell(row=3, column=c).value
    if v and TARGET_LABEL in str(v):
        target_col = c
        break
# previous_quarter_col = target_col - 1 (typically; verify if FY-end col offsets)
# fy_annual_col = find FY-annual label in row 3 (e.g. 'FY2027E')
```

Conceptual map (typical SNOW-style monthly):
- **target_col**: the col with `Q<N>-<FY>E` label about to become hist actual
- **prev_q_col** = target_col − 1 (the last reported hist quarter before this print)
- **prev_yr_q_col** = target_col − 4 (same quarter 1 year ago — used for Y/Y formulas)
- **fy_annual_col**: located in the annual section (col `BH`-`BR` range in SNOW template); find by row-3 label `FY<FY>E`

For SNOW Q1 FY27 example (used throughout this doc): target_col = AE (col 31). prev_q_col = AD (Q4 FY26). prev_yr_q_col = AA (Q1 FY26). fy_annual_col = BM (FY27).

---

## When to use this skill

Trigger: covered ticker reports a quarter that's currently the FIRST FORECAST col in the existing config.

Do NOT use this skill for:
- First-time build of a ticker (use `/build_ticker` orchestrator)
- After a config-architecture change (e.g., new sector module, row map change)
- After a methodology drift that materially changes how forecast curves are computed

Do USE this skill for:
- Q1 / Q2 / Q3 prints — single-quarter slot-in
- Q4 prints — quarterly slot-in + **FY annual hand-input** (additional step Y described below), then trigger `forecast_rollover_skill.md`

---

## Step-by-step procedure

### Step 1: Extract Q<N> FY<YY> actuals from press release + transcript

Build a structured dict / JSON capturing every line item from the PR tables. Source priority:
1. PR financial tables (most accurate, machine-readable from IR site via WebFetch)
2. PR-disclosed KPIs (customer count, NRR, RPO, cRPO, etc.)
3. Transcript (CFO guide commentary, additional metrics not in PR)
4. Investor presentation (extends investor-day metrics, historical trajectories)

Save as `_q<N>_<FY>_extracted.json` in the `<TICKER>/<Q><FY>/` folder. Include:
- `q_actuals_income_statement_$K` — every IS line (rev/COGS/opex/tax/EPS/shares)
- `q_actuals_non_gaap_$K` — full NG bridge (SBC/amort/impairment/acq add-backs + tax effect)
- `q_actuals_balance_sheet_$K` — full BS at period-end
- `q_actuals_cash_flow_$K` — every CF line for the quarter
- `q_kpis` — customer cohorts, NRR, RPO, cRPO, AI-product accounts, etc.
- `q_guide_next` (next-quarter guide) + `q_guide_updated_FY` (revised FY guide if mgmt updated)
- `guidance_philosophy_management_quotes` — exact quotes for re-calibration

### Step 2: Cross-check vs /earnings_grid tracker (if analyst filled it in)

Read `<TICKER>_<Q><FY>_earnings_tracker.xlsx`. Analysts sometimes:
- Fill in actuals from sources you don't have (e.g., cRPO not in PR text)
- Add internal bogey numbers
- Catch metrics you missed

Update extracted JSON with cross-check findings.

### Step 3: Inviolable rules (NO REBUILD, NO CANALYST EDIT)

**Do NOT modify:**
- `<ticker>_config.py` BUILD curves (cogs/sm/rd/ga/sbc/fcf_margin/revenue_yy etc.) — a slot-in does NOT re-tune the forecast
- Canalyst .xlsx file (hand-editing Canalyst risks formula-cache corruption — see Pitfall #2)

**You MUST modify (the slot-in PUTS THE ACTUAL → it OWNS the hist/forecast boundary; 2026-06-03 fix, Sid):**
- `<ticker>_config.py` TimeAxis — ADVANCE the boundary by the just-slotted quarter so the CONFIG matches the
  WORKBOOK (the slot-in flips the first-forecast col to hist per Steps 0d/0e, so the config must agree):
  - `last_reported_period` → the slotted quarter (e.g. 'Q1 FY27'). **The slot-in OWNS this advance** — it is
    what makes the quarter ACTUAL. (Old rule left it stale → SNOW + GTLB both shipped with last_reported='Q4
    FY26' while their workbooks held Q1-FY27 actuals = config-behind-workbook inconsistency + the maintained-
    fragility. Do NOT repeat — advance it here.)
  - `hist_periods_kept` += 1; `forecast_periods` -= 1 (one col moved forecast→hist; the col COUNT is unchanged
    — no insert, the boundary just moves). Drop the slotted quarter from `_FCST`. Keep `len(_FCST) ==
    forecast_periods`. (The annual `forecast_rollover_skill` later RE-EXTENDS the window +4Q/+1FY via col-insert;
    the slot-in only MOVES the boundary, it does not extend.)
- `<ticker>_config.py` `TimeAxis.manual_workbook_edits` — **MUST SET (mandatory):** even with last_reported
  advanced, the one-time Canalyst source + config do NOT reproduce the slotted actual, so a `build_ticker` /
  `validate_ticker` G1 rebuild would WIPE it. Set `manual_workbook_edits='Q<X> FY<YY> actuals hand-slotted
  <date>; DO NOT rebuild'`; verify `python detect_maintained_model.py <TICKER>` → MAINTAINED. (GTLB 2026-06-03
  shipped without it → rebuild-exposed until caught by hand. Never ship a slot-in without it.)
- `<ticker>_config.py` CONSENSUS values (post-print VA scrape) + GUIDANCE values (new Q+1 guide + updated FY).
- `<TICKER>_methodology.md` (post-update doc refresh)

### Step 4: Hand-input Q<N> actuals to Model tab target_col (full IS + BS + CF + display rows)

Open the existing `<TICKER>_Model.xlsx`. Overwrite cells in target_col for these rows:

**Income statement — replace formulas with literal values:**
- `r232` Total revenue
- `r233` GAAP COGS
- `r235` GAAP S&M
- `r237` GAAP R&D
- `r238` GAAP G&A
- `r244` Non-op income bundle (= int inc + int exp + other)
- `r247` GAAP tax provision
- `r252` WAB shares (GAAP basic)
- `r253` WAD shares (non-GAAP diluted)
- Display rows for `Adj EBIT`, `Adj EBITDA`, `Adj NI`, `Adj EPS`, `GAAP EPS` (override formulas with actuals)

**Non-GAAP bridge add-back rows (CRITICAL — easy to miss; see Pitfall #0):**

The Model holds last-period add-back values flat into the new target_col by default. These MUST be overwritten with current quarter's actuals from the PR's NG reconciliation:
- `r66` Amortization of acquired intangibles (jumps after acquisitions; e.g. SNOW Q1 FY27 = $40.6M after Observe close)
- `r67` Restructuring charges (usually near zero ongoing)
- `r68` Asset impairment (e.g. SNOW Q1 FY27 = $17.65M from ongoing office exits)
- `r69` Acquisition-related adjustments
- `r159` Total IS SBC (operating-line — **NOT CF SBC**; for SNOW Q1 FY27 = $433.657M op vs $402.470M CF; the diff is capitalized SBC)

Without these add-back updates, Adj EPS will show ~28% LOW (e.g., SNOW Q1 FY27 model shows $0.28 vs reported $0.39).

**Balance sheet — replace with literal as-of-quarter-end values:**

**CRITICAL: balance the BS to total equity from the PR, not just sum-of-components** (see Pitfall #0b).

Procedure:
1. Pull ALL BS line items from PR table (assets, liabilities, equity)
2. Plug literal values directly into the row_map'd Model rows
3. For APIC (typically `r287`): **back-solve as the residual** = `total_equity_from_PR - common - treasury - AOCI - NCI - retained_earnings`
4. Do NOT try to derive APIC from raw operating SBC + options + ESPP - tax — that misses RSU vesting fair-value uplift above SBC expense (e.g. SNOW Q1 FY27 missed ~$250M via this approach)

**Watch for double-count traps (see Pitfall #0c):**
- Restricted cash: if PR's "Cash and equivalents" excludes restricted but the CF "Ending cash" includes it, the row_map likely separates restricted on `r260` AND includes it in "Other assets" (`r272`). Avoid double-count: `r272 = Def comm NC + Other assets - restricted cash` (matches row_map's subtraction logic).

Row list (refer to your ticker's row_map for exact mappings):
- `r259` Cash (BS cash, excluding restricted)
- `r260` Restricted cash (= CF ending cash − BS cash if not separately disclosed)
- `r261` ST investments
- `r262` AR
- `r264` Def commissions current
- `r265` Prepaid + other current
- `r267` PPE; `r268` Op lease ROU; `r269` Goodwill; `r270` Intangibles; `r271` LT investments
- `r272` Other NC bundle (Def comm NC + Other assets − restricted if double-counted)
- `r275` AP; `r276` Accrued; `r279` Def rev cur; `r280` Convertible notes
- `r282` Op lease cur; `r283` Other liab bundle (Op lease LT + Def rev LT + Other)
- `r286` Common stock
- `r287` APIC — **back-solve as residual**
- `r288` Retained earnings (= prior + Q-period GAAP NI)
- `r289` Treasury (= prior + Q-period stock repurchases)
- `r290` AOCI (= prior + Q-period OCI / FX effect)
- `r292` NCI
- `r293` Total L+E (formula — should auto-tie to PR)
- `r294` BS Check (formula — should = 0 after fix)

**Cash flow — balance every subtotal to PR (Pitfall #0):**

Pull every line from PR's CF table. Verify `CFO + CFI + CFF + FX = Net change in cash` AND `ending cash matches PR`. The Model's CF often BUNDLES PR lines (e.g., `r303` = sum of [non-cash op lease + amort def commissions + accretion + strategic-inv L + amort debt + impairment + other]; `r306` = prepaid + def commissions changes). Sum from PR items + document bundle in code comments.

Row list:
- `r297` Net income (= IS r249)
- `r298` D&A; `r299` Provision doubtful; `r300` SBC CF basis; `r301` Excess tax benefits; `r302` Deferred income tax
- `r303` Other non-cash bundle
- `r305` AR change (sign convention: positive = AR decreased = cash inflow)
- `r306` Prepaid + def commissions; `r307` AP; `r308` Accrued + op lease; `r309` Def rev
- `r310` CFO (formula — tie to PR)
- `r311` Capex; `r312` Acquisitions; `r313` Net investments; `r314-317` Capitalized software / intangibles / other
- `r318` CFI (formula — tie to PR)
- `r325` Stock issuance (= options + ESPP); `r327` Taxes paid net share settle; `r329` Repurchases; `r331` Other CFF
- `r332` CFF (formula — tie to PR)
- `r333` FX; `r334` Net change; `r335` Beg cash; `r336` End cash (= BS cash + restricted)

Use openpyxl to overwrite cells — formulas replaced with literal numbers.

### Step 5: Hand-input Q<N> KPIs to Build tab target_col

Build tab structure varies by sector. For SaaS / consumption:
- `r5` Customer count (cohort driver)
- `r15` Total revenue (Build's NRR bridge output) — overrides formula with actual
- NRR row (e.g., `r13`/`r17`/`r344` depending on template version)
- RPO row + cRPO row
- Customers >$1M / >$10M cohorts; Forbes G2000
- Sector-specific AI/AR/cohort metrics

For consumer brand / retailers: cohort-by-segment, WAD/ARPU per segment, store count, etc.

For BIRK/ONON style hybrid: segment-level rev + DTC/wholesale mix.

### Step 6: Update Cons rows in the Model tab

The Cons display rows show consensus values that audit_va_consensus_delta compares against. Update with post-print VA scrape:
- Quarterly Q<N+1>/Q<N+2>/Q<N+3>/Q<N+4> cons in the next 4 forecast cols (derived from FY annual cons − Q<N> actual − Q<N+1> mgmt guide if VA grid hides quarterly post-print)
- Annual FY cons in fy_annual_col (full set of metrics: revenue, gross_profit, adj_ebit, adj_ebitda, adj_ni, eps, fcf)
- Out-year annual cons in fy_annual_col+1..+5 (next 5 forecast FYs)

Find Cons rows by scanning col A for "Consensus" label — typical layout: r17 (Revenue), r35 (GP), r77 (Adj EBITDA), r98 (Adj EBIT), r130 (Adj NI).

### Step 7: Update Guidance rows in the Model tab

Update:
- target_col: keep the guide entries from when this quarter was forecast (becomes hist track-record)
- next_q_col: add new mgmt guide (rev range + NG OM)
- fy_annual_col: REPLACE with raised/updated FY guide (revenue + GM + NG OM + adj FCF mgn)

Find Guidance rows by scanning col A for "Guidance" label — typical layout: r20/r21 (Revenue low/high), r101/r102 (Adj op income low/high), r194 (Adj FCF mid).

### Step 7b: Make target_col LOOK and BEHAVE like hist (Sid 2026-05-28)

After hand-input, target_col is functionally hist but VISUALLY still styled as forecast. Fix:

**A. Period header label** — row 3 of every sheet. The formula appends "E" for forecast; replace with literal hist label:
```python
ws.cell(row=3, column=target_col, value=f'Q{N}-{FY_NUMERIC}')  # e.g. 'Q1-2027' (no E)
```
Do this for every sheet (Model, Build, Summary, DCF, Scenarios).

**B. Build tab — extend hist-formula pattern from prev_q_col to target_col.** Some Build cells use FORMULAS to compute derived metrics from hist data; those formulas should extend, not stay as stale forecast literals.

Example: `r8 Q/Q growth` row in Build:
- prev_q_col (hist): `=IFERROR(AD7/AC7-1,"")` — formula computing actual Q/Q growth from r7 customer count
- target_col before update: `0.05` literal (was the old forecast input)
- target_col after update: `=IFERROR(AE7/AD7-1,"")` — same formula pattern; computes actual Q/Q growth

Inspect EVERY Build row at prev_q_col vs target_col — if prev_q is a formula and target is a literal, change target to match the formula pattern (referencing target/prev instead of prev/prev-1).

For rows that are hist-data INPUTS (e.g., customer count, NRR display, revenue actual, KPI cohorts), target_col stays as LITERAL hand-input. Pattern consistent with prev_q's literal hist value.

**C. Cell formatting copy (prev_q_col → target_col) via Excel COM PasteSpecial.**

Forecast cols often differ visually from hist (row-3 fill: gray vs light-blue; sometimes italic). After hand-input, target_col still has FORECAST formatting. Copy hist formatting:

```python
import win32com.client, pythoncom
xl = win32com.client.DispatchEx('Excel.Application')
xl.Visible = False; xl.DisplayAlerts = False
book = xl.Workbooks.Open(str(MODEL), UpdateLinks=0)
xlPasteFormats = -4122
prev_col_letter = get_column_letter(target_col - 1)
target_col_letter = get_column_letter(target_col)
for sheet_name in ['Model', 'Build', 'Summary', 'DCF', 'Scenarios']:
    sht = book.Worksheets(sheet_name)
    used_rows = sht.UsedRange.Rows.Count
    src = sht.Range(f"{prev_col_letter}3:{prev_col_letter}{used_rows}")
    dst = sht.Range(f"{target_col_letter}3:{target_col_letter}{used_rows}")
    src.Copy()
    dst.PasteSpecial(Paste=xlPasteFormats)
    xl.CutCopyMode = False
xl.CalculateFullRebuild(); book.Save(); book.Close(SaveChanges=False); xl.Quit()
```

PasteSpecial xlPasteFormats copies only formatting (font, fill, border, number format), NOT values or formulas. Values/formulas you just hand-input are preserved.

**D. Visual check (per Sid 2026-05-28 "Should do a visual check").**

Programmatic AD vs AE format-compare via openpyxl:
```python
for r in sample_rows:
    prev_style = (ws.cell(r, target_col-1).font.italic,
                  ws.cell(r, target_col-1).fill.fgColor.rgb,
                  ws.cell(r, target_col-1).font.color.rgb,
                  ws.cell(r, target_col-1).number_format)
    target_style = (ws.cell(r, target_col).font.italic, ...)
    assert prev_style == target_style, f"r{r} formatting differs: {prev_style} vs {target_style}"
```

Then OPEN the file in Excel (without hiding) and visually scroll target_col:
- Row 3 header should show `Q<N>-<FY>` in same fill as adjacent hist col (no "E" suffix; gray not light blue)
- Numbers should appear with same font/color/format as adjacent hist col
- Spot-check that values don't have italic / forecast-styling markers

### Step Y (Q4 ONLY): Hand-input audited FY annual to fy_annual_col

After Q4 quarterly hand-input lands, the FY annual col (fy_annual_col) — which was a forecast col — becomes hist. Hand-input audited 10-K cumulative annual values directly to fy_annual_col for these rows:

**IS — match 10-K's audited annual (may differ slightly from sum-of-quarterlies due to NG reconciliation rounding / audit adjustments):**
- `r232` Total revenue (audited FY)
- `r233-r242` IS lines (audited FY)
- `r249` GAAP NI (audited FY)
- `r129` Adj EPS diluted (audited FY)

**BS — period-end balance is THE SAME as Q4 quarterly value:**
- `r259-r293` — the 10-K BS as of FY-end should match Q4 BS values. Some templates have FY annual cols showing the same FY-end balances; verify and either hand-input (literal) or let formulas auto-sum.

**CF — audited annual cumulative (may differ slightly from sum-of-quarterlies):**
- `r297-r336` — cumulative annual CF lines from 10-K
- Sanity: `CFO + CFI + CFF + FX = Net change in cash` annually; ending cash should match Q4 BS cash + restricted

**NG bridge add-backs annual cumulative:**
- `r66-r69` — sum of 4 quarterly add-back values from each quarter's NG reconciliation (or audited 10-K NG bridge)
- `r159` Total IS SBC annual cumulative

**Build tab annual cols:**
- `r5` Customer count FY-end (same as Q4 cust count)
- `r15` Revenue annual (cumulative)
- KPI rows (NRR, RPO, etc.) — most are period-end metrics, so same as Q4 quarterly

**Period header literal:** `ws.cell(row=3, column=fy_annual_col, value=f'FY{FY_NUMERIC}')` (no "E").

**Format match prev FY annual col** via Excel COM PasteSpecial.

### Step 8: Excel COM recalc

Use the existing `_temp_recalc_<ticker>.py` pattern (in `outlook_allowed_scripts.txt` allowlist). The Model file is small enough (~1MB) and self-contained — COM recalc finishes in 30-60 sec. Avoid recalcing the Canalyst file (multi-MB, multi-sheet formula chains hang the COM call).

### Step 9: MANDATORY audit suite (per Sid 2026-05-28 — NOT optional)

Per Sid 2026-05-28: every quarterly slot-in MUST pass the audit suite before marking complete. Failure here without fix = the slot-in is NOT done. These are mechanical gates that catch regressions the analyst's eye would miss.

Run in order (ALL mandatory, NOT optional):

1. **`audit_errors.py <model_path>`** — scan for #REF!/#DIV/0!/#VALUE! across all tabs.

2. **`audit_va_consensus_delta.py <TICKER>`** — forecast vs new cons. Expected: should land within mgmt guide + half-beat band for the new FY. Forecast cols Q<N+1>-Q<N+4> + FY are computed by the existing curves off the new target_col hist.

3. **`audit_model_comprehensive.py <TICKER>`** — integrity (BS/CF check ties). With proper APIC residual + restricted cash handling per Pitfalls #0b + #0c, BS Check should be 0 everywhere.

4. **`audit_archetype_compliance.py <TICKER>`** — verify guide raise + beat band consistent with archetype (serial_beat_raiser / in_line / aggressive).

5. **`audit_dcf_scenarios.py <TICKER>`** ← **NEW MANDATORY GATE (Sid 2026-05-28)**. Enforces:
   - **G1**: Gordon Growth weight ≤ 0.05 for high-growth tickers exiting explicit window growing >10% Y/Y (SNOW/NVDA/MDB/etc). Otherwise pure exit-multiple TV.
   - **G2**: DCF Exit Multiple weight cell MATCHES `config.DCF.exit_multiple_weight`. If config says 1.0 but DCF G50 = 0.5, FAIL.
   - **G3**: Scenarios Bull/Base/Bear show DIFFERENT revenue + FCF. If identical, FAIL (catches `(1+0)` regression).
   - **G4**: Bear DCF $/sh NOT absurdly below current stock (e.g., <50%). If Bear $8.79 vs stock $177.60 = FAIL (catches Gordon-Growth-pathology on high-growth tickers).

6. **`audit_data_coverage.py <TICKER>`** — INPUT data coverage (quarterly cons for current FY, etc.).

7. **`audit_methodology_freshness.py <TICKER>`** — methodology.md vs config.py / workbook timestamps.

Expected fails (legitimate; from slot-in pattern — these are OK to leave):
- `L r159 SBC hardcoded` at target_col — by design (hand-input literal IS SBC)
- `M r329 not formula` at target_col — by design (hand-input literal treasury)
- `M2 revenue r232 not Build-driven` at target_col — by design (hand-input revenue actual)

NOT-OK fails (must fix before claiming slot-in done):
- `A1 BS Check` non-zero — equity bridge incomplete; back-solve APIC per Pitfall #0b
- `audit_dcf_scenarios G1-G4` — fix per Pitfall #0i
- `audit_archetype_compliance` non-trivial FAIL — recalibrate forecast curves per [[feedback-track-record-before-tune]]
- `audit_va_consensus_delta` revenue near-term off cons by >5% — forecast curves were calibrated to OLD anchor; recalibrate
- `audit_data_coverage` MISSING cons for current-FY quarterly — re-scrape VA

### Step 9b: Programmatic config-vs-model verification (Sid 2026-05-28 — Pitfall #0g/#0h/#0i)

After audit suite passes, ALSO run programmatic verification that every config.SCENARIOS field is reflected in the Scenarios tab:

```python
import openpyxl
from config_examples import <ticker>_config as cfg

wb = openpyxl.load_workbook(MODEL)
ws = wb['Scenarios']

# G3a check: rev_delta_pct applied to Bull/Bear
base_rev = ws.cell(15, 3).value
bull_rev = ws.cell(32, 3).value
bear_rev = ws.cell(49, 3).value
expected_bull = base_rev * (1 + cfg.SCENARIOS.bull.revenue_delta_pct)
expected_bear = base_rev * (1 + cfg.SCENARIOS.bear.revenue_delta_pct)
assert abs(bull_rev - expected_bull) / expected_bull < 0.001, f'Bull rev mismatch: {bull_rev} vs {expected_bull}'
assert abs(bear_rev - expected_bear) / expected_bear < 0.001, f'Bear rev mismatch'

# G3b check: assumption_overrides applied (if defined in config)
if 'fcf_margin' in cfg.SCENARIOS.bull.assumption_overrides:
    bull_curve = cfg.SCENARIOS.bull.assumption_overrides['fcf_margin']
    # Bull r33 cols C-H should reflect time-varying delta vs Base curve
    # (Not constant flat delta — that's a regression)
    deltas = [ws.cell(33, c).value - ws.cell(16, c).value for c in range(3, 9)]
    if len(set(round(d, 4) for d in deltas)) == 1:
        print('WARN: Bull FCF deltas are flat — assumption_overrides curve not applied')

# G2 check: DCF Exit Multiple weight matches config
ws_dcf = wb['DCF']
dcf_weight = ws_dcf.cell(50, 7).value
config_weight = cfg.DCF.exit_multiple_weight
assert abs(dcf_weight - config_weight) < 0.01, f'DCF G50={dcf_weight} but config={config_weight}'

# G1 check: For high-growth tickers, Gordon weight is ~0 / Exit weight is ~1.0
if cfg.DCF.exit_multiple_weight >= 0.95:  # high-growth: pure exit
    # Verify Scenarios K16/K33/K50 are Exit Multiple formulas (NOT Gordon)
    # Gordon formula pattern: contains 'K15-K15)' or '(DCF!$C$15-K15)'
    # Exit pattern: contains 'DCF!$G$42'
    for tv_cell in [(16, 11), (33, 11), (50, 11)]:
        formula = ws.cell(*tv_cell).value
        assert 'DCF!$G$42' in str(formula) or 'EBITDA' in str(formula).upper(), \
               f'Scenarios K{tv_cell[0]} still uses Gordon TV: {formula}'

print('Config-vs-model verification PASSED')
```

If any assertion fails, fix per the appropriate Pitfall (#0h for scenarios, #0i for DCF) before marking slot-in done.

### Step 10: Adversarial critique (G12) — ONLY required at Q4 print

**Sid 2026-05-28 cadence decision:** adversarial critique runs ONLY at Q4 print (the major re-validation event), NOT every quarter. Rationale: critique is 30-60 min per iteration and Q1/Q2/Q3 slot-ins are too frequent for full re-trust scoring. Mechanical audits (Step 9) catch the regressions that critique would catch (Bull/Bear differentiation, Gordon Growth weighting, BS Check ties, etc.).

**Quarterly cadence:**
- **Q1 / Q2 / Q3 slot-in**: Step 9 mandatory audit suite (G1-G7 + G3-G4 scenarios audit). No critique required if all gates pass. If a gate fails and can't be fixed by analyst in-session, then spawn critique as escalation.
- **Q4 slot-in + rollover**: full critique mandatory per [[g12-critique-gate]]. Save to `critiques/<TICKER>_<TODAY>.md`. Required:
  - Trust score ≥0.85
  - 0 hard FAILs uncountered
  - Plateau handling: if trust score plateaus 2 iters, find a NEW lever (per [[never-give-up-at-plateau]])

This balances rigor (mechanical audits catch the structural stuff every quarter) with practicality (full trust re-scoring only at the annual event when rollover happens anyway).

### Step 11: Update `<TICKER>_RESUME.md` / methodology.md

Document:
- Q<N> FY<YY> actuals slotted (note key beats vs cons)
- New guidance levels captured
- Cons refreshed (note brokers post-print vs pre-print)
- Forecast curve calibration: held vs adjusted
- Critique result + trust score
- Remaining open items

### Step 12 (Q4 ONLY): Run forecast_rollover_skill.md

After Q4 quarterly + FY annual hand-input are complete, the forecast window has shrunk by 1 quarter (last forecast = Q4 FY<YY+5> instead of FY<YY+6>). Run `forecast_rollover_skill.md` to add Q1-Q4 FY<YY+6> + FY<YY+6> annual cols at the end, restoring the 24-Q / 6-FY forecast window.

---

## Common pitfalls (UNIVERSAL — apply to any quarter / any ticker)

0. **DON'T forget the Non-GAAP bridge add-back rows.** The Model holds last-period values flat into the target col by default. If you only hand-input IS / BS / CF cells without touching `r66-r69` (NG add-backs) + `r159` (IS SBC), Adj EPS will land ~28% LOW (e.g., SNOW Q1 FY27 model shows $0.28 vs reported $0.39). The NG bridge add-backs MUST be overwritten with PR's actual non-GAAP reconciliation values.

0b. **DO balance the BS to the PR's ending equity, not just to operating bridges.** A naive bridge `prior_APIC + Q-period_SBC_expense + options + ESPP - tax_withholding` will UNDER-state APIC by hundreds of millions on a normal quarter for high-SBC names. The miss is RSU vesting fair-value uplift above SBC expense + other share-plan accruals. Plug APIC = `total_equity_from_PR - common - treasury - AOCI - NCI - retained_earnings` to make BS Check tie.

0c. **DO watch the restricted cash double-count.** If the row_map has `r272 = Def comm NC + Other assets - restricted cash` (because "Other assets" in PR includes restricted), don't hand-input the full bundle into r272 AND populate r260 separately — you'll double-count by the restricted cash amount. Sample fix: `r272 = Def comm NC + Other assets - restricted` (per row_map subtraction logic).

0d. **DO make the new hist col LOOK like hist.** After hand-input, the col still has forecast formatting (E-suffix header, light-blue fill, possibly italic). Per Sid 2026-05-28: "Formatting needs to be consistent. Should do a visual check." Fix via (a) literal `Q<N>-<FY>` header (no E), (b) Excel COM PasteSpecial xlPasteFormats to copy prev_col formatting onto target_col, (c) programmatic prev-vs-target style comparison to verify match, (d) visual scroll-through in Excel.

0e. **DO extend Build tab formula patterns from prev_col to target_col.** Per Sid 2026-05-28: "Move the [prev quarter] formular to the [target quarter] tab since [target] is reported now." If a Build cell at prev_col uses a FORMULA computing from hist data (e.g., `r8 Q/Q growth = =IFERROR(AD7/AC7-1,"")`), target_col should use the SAME formula pattern (`=IFERROR(AE7/AD7-1,"")`). Inspect every Build row at prev vs target; if prev is a formula and target is a literal, change target to match.

0f. **DO update FY annual col + run forecast_rollover_skill when Q4 prints.** Q4 closes out the FY — the FY annual col transitions from forecast to hist. Hand-input audited 10-K annual figures (NOT auto-sum from quarterly, since audit adjustments may apply). Then run rollover skill to add a new forecast year at the end.

0g. **DO verify formatting of EVERY inserted cell vs the col's hist pattern** (Sid 2026-05-28 — multiple format misses caught at SNOW Q1 FY27 update). Three failure modes seen:

  **Mode A — Guidance rows inherit forecast-period default format that's WRONG for guidance values.** E.g., r20/r21 Model AF col (Q2 FY27 Guidance Revenue low/high): the AF cell at row 20 was originally a forecast PERCENTAGE cell (op-margin guide display) with format `0.0%`. When I hand-input `1474` (Q2 product rev guide in $M), it displayed as `147400.0%` because format wasn't reset. Same for r101/r102 (Adj OI guide): format `General` instead of orange-italic `#,##0.0`. **Fix: copy format from the same-row prev_col cell which has correct guide formatting** (orange `FFFFC000` font + italic + `#,##0.0`).

  **Mode B — KPI rows have inconsistent format vs other similar KPI rows.** E.g., Build r29 Forbes G2000: format `General` with no font color, while sibling KPI rows r26/r28/r30 (Customers >$1M / >$10M / ARPU) use blue `FF0000FF` font + `#,##0` thousands separator. **Fix: copy format from the closest sibling KPI row (same conceptual category).**

  **Mode C — Forecast input rows left as STALE forecast defaults instead of slot-in actuals.** E.g., Build AE51 "Yield on cash (% per quarter)" = 0.01 (1% forecast default) when actual Q1 yield = $41.145M int inc / $4,387M cash+inv = **0.94% per quarter**. Build AE52 "Option exercise proceeds ($M/qtr)" = 10 ($10M forecast) when Q1 actual = $6.579M. **Fix: every forecast-input row in Build's Capital Allocation section must be reviewed for slot-in. Compute the actual value from the just-printed quarter's reported data.**

  **Programmatic format-check procedure (run after every slot-in):**
  ```python
  # For every populated cell in target_col, compare format to prev_col same row
  sample_rows = [...]  # the rows you wrote to
  for r in sample_rows:
      def style(c):
          return (c.font.italic,
                  c.font.color.rgb if c.font.color else None,
                  c.fill.fgColor.rgb if c.fill.fgColor else None,
                  c.number_format)
      prev_s = style(ws.cell(r, target_col-1))
      tgt_s = style(ws.cell(r, target_col))
      if prev_s != tgt_s:
          print(f'r{r} format mismatch: prev={prev_s} target={tgt_s}')
  ```
  Then either (a) hand-fix each mismatch via `copy_format(src, dst)` helper, or (b) use Excel COM `Range.PasteSpecial(xlPasteFormats)` for full-col format copy. **Plus: open in Excel and visually scroll.**

0h. **DO verify Scenarios tab Bull/Base/Bear actually DIFFER, not just labels** (Sid 2026-05-28 caught a build regression where Bull/Base/Bear all showed IDENTICAL rev + FCF). Build script sometimes hardcodes `(1+0)` and `+0` instead of applying `config.SCENARIOS.bull.revenue_delta_pct` / `bear.fcf_margin_delta`.

  **Verification:** read Scenarios tab cells at Bull (typically rows 31-36) vs Base (14-19) vs Bear (48-53). For revenue rows (r15/r32/r49 for SNOW; check ticker for exact rows), they should compute DIFFERENT values per scenario:
  ```python
  if ws.cell(15, 3).value == ws.cell(32, 3).value == ws.cell(49, 3).value:
      print("REGRESSION: Bull/Base/Bear show identical revenue. Apply config deltas.")
  ```

  **Fix:** hand-write the correct delta into the Bull/Bear formulas:
  ```python
  for c in range(3, 9):  # cols C-H (forecast years)
      col = get_column_letter(c)
      ws.cell(row=32, column=c, value=f'={col}15*(1+{bull.revenue_delta_pct})')
      ws.cell(row=49, column=c, value=f'={col}15*(1+{bear.revenue_delta_pct})')
      ws.cell(row=33, column=c, value=f'={col}16+{bull.fcf_margin_delta}')
      ws.cell(row=50, column=c, value=f'={col}16+{bear.fcf_margin_delta}')
  ```

0i. **DO verify Gordon Growth weighting in DCF tab matches config.exit_multiple_weight** (Sid 2026-05-28 — Gordon-Growth-fix regression caught for high-growth ticker). Per [[feedback-terminal-value-high-growth]]: for tickers exiting the explicit window still growing >10% Y/Y (SNOW, NVDA, similar AI/cloud names), Gordon Growth assumes mature steady-state and SYSTEMATICALLY UNDERSTATES TV. Symptom: Gordon-based DCF $/sh comes in 50-80% BELOW market.

  **Verification:** read DCF tab Exit Multiple weight cell (typically G50 for SNOW template) vs config:
  ```python
  dcf_weight = ws_dcf.cell(50, 7).value
  config_weight = cfg.DCF.exit_multiple_weight
  if abs(dcf_weight - config_weight) > 0.01:
      print(f"REGRESSION: DCF G50={dcf_weight} but config={config_weight}. Hand-set G50.")
  ```

  **Fix:** set DCF Exit Multiple weight cell to config value:
  ```python
  ws_dcf.cell(row=50, column=7, value=cfg.DCF.exit_multiple_weight)
  ```

  **Also verify Scenarios tab uses Exit Multiple TV per scenario, NOT Gordon Growth TV.** Some Scenarios tab builds hardcode a Gordon TV formula at K16/K33/K50 (Base/Bull/Bear TV cells). For high-growth tickers, replace with Exit Multiple TV formula:
  ```python
  ws.cell(row=16, column=11, value='=DCF!$G$42*<base_multiple>')          # Base
  ws.cell(row=33, column=11, value='=DCF!$G$42*(H32/H15)*<bull_multiple>') # Bull
  ws.cell(row=50, column=11, value='=DCF!$G$42*(H49/H15)*<bear_multiple>') # Bear
  ```
  Where `<base/bull/bear_multiple>` per config (e.g. SNOW: 24x/30x/18x).

  Sanity check: post-fix, Bear DCF $/sh should NOT be wildly below current stock (e.g., SNOW Bear pre-fix: $8.79; post-fix: $170 = -4% vs $177.60 — sensible).

1. **DON'T rebuild from build_3statement_model.py** — it regenerates the whole workbook from config + Canalyst and you lose the prior trust-≥0.85 wiring. Symptoms: hist cells become None, forecast lands at ~50% of cons, Build tab driver formulas blank.

2. **DON'T hand-edit Canalyst via openpyxl + Excel COM recalc** — the Canalyst file has cross-sheet formula chains that take forever to recalc (10+ min). Symptoms: Excel COM hangs; openpyxl save invalidates formula cache; data_only reads return None.

3. **DO use Excel COM recalc on the Model file only** — small (~1MB), self-contained (no external refs). Save → recalc → save. 30-60 seconds.

4. **DON'T trust audit OK without recalc** — audits read CACHED values from openpyxl. After any write, COM-recalc + re-save before trusting audit output.

5. **DO save the extracted PR/transcript JSON** — referenced by audits, methodology updates, critique agent. Keep under `<TICKER>/<Q><FY>/_q<N>_<FY>_extracted.json`.

6. **DO update CONSENSUS / GUIDANCE in `<ticker>_config.py`** — the audit reads these. Updating them lets audit_va_consensus_delta and audit_archetype_compliance compare against the NEW (post-print) cons + raised guide.

7. **DO grade every WARN** per [[feedback-grade-every-warn]] — don't anchor on "0 FAIL" headline; classify each WARN as cosmetic/minor/material/disqualifying.

8. **DO read 2-3 prior transcripts** per [[feedback-read-transcripts-first]] BEFORE writing any commentary/critique.

---

## Quick-reference: what changes vs what stays (any quarter)

**Per quarter actuals update — what CHANGES:**
- Model tab target_col (hand-input quarterly actuals: IS + BS + CF + display rows + NG bridge add-backs)
- Build tab target_col (Q KPIs)
- Cons rows in Model (post-print VA values for next 4 quarters + FY + out-years)
- Guidance rows in Model (new Q guide + updated FY guide)
- `<ticker>_config.py` CONSENSUS values
- `<ticker>_config.py` GUIDANCE values
- Stock price (Model!A2 via refresh_stock_prices.py)
- **Q4 only:** fy_annual_col (FY annual cumulative actuals from 10-K) + run forecast_rollover_skill.md

**Per quarter actuals update — what STAYS:**
- `<ticker>_config.py` TimeAxis (last_reported, hist_periods, forecast_periods) — UNLESS rolling over (Q4)
- `<ticker>_config.py` _FCST list
- `<ticker>_config.py` BUILD curves (cogs/sm/rd/ga/sbc/fcf_margin/revenue_yy/NRR/customer cohort)
- Canalyst .xlsx (don't touch)
- Row maps (don't touch)
- Build tab section structure (CP1-approved)

---

## Cross-references

- [[forecast-rollover-skill]] — companion skill, runs after Q4 to extend forecast horizon
- [[feedback-track-record-before-tune]] — hard gate before modifying any margin/opex/tax curve
- [[feedback-grade-every-warn]] — classify every WARN after audit
- [[feedback-fix-dont-rationalize]] — never "documented analytical position" without quantified driver
- [[feedback-no-unauthorized-shortcuts]] — full audit suite is the bar
- [[feedback-never-give-up]] — trust ≥0.85; don't accept CONDITIONAL
- [[g12-critique-gate]] — mechanical critique requirement
- [[3stmt-template-metrics]] — row-by-row metric reference for the template
- [[ticker-quirks-8tickers]] — per-ticker template / archetype / M&A / reporter idiosyncracies

Reference example: **SNOW Q1 FY27 update 2026-05-28** — first execution of this skill. Mistakes + recovery documented in `Finance/SNOW/Models/SNOW_RESUME.md`. Defaulted to full rebuild initially (lost validated wiring; triggered 67 va_consensus_delta FAILs); Sid corrected to slot-in pattern; ended with Adj EPS matching reported $0.39 + BS Check 0 + 86/87 audit OK.

---
description: Slot a newly-reported quarter's actuals (IS + BS + CF + non-GAAP bridge + KPIs) into an EXISTING trust-≥0.85 3-statement model, refresh post-print VA consensus + guidance, and run the mandatory audit suite. NO REBUILD — edits the actual column in place. Q4 prints also trigger the FY-annual hand-input + forecast rollover.
---

The user wants to update an existing 3-statement model with a freshly-reported quarter's actuals. Execute the slot-in workflow per `Alt-Data/Builders/3-statement/quarterly_actuals_update_skill.md`. This is NOT a rebuild — `build_3statement_model.py` would regenerate the workbook from config + Canalyst and destroy the trust-≥0.85 wiring (hist data, CP1-approved Build drivers, hand-closed FAILs). Slot the actuals into the existing target column in place.

## Critical pre-reads (load FIRST)
1. `Alt-Data/Builders/3-statement/quarterly_actuals_update_skill.md` — the authoritative step-by-step playbook + pitfalls (#0 NG bridge, #0b APIC balance, #0c restricted-cash, #0e Build formula extension, #0g formatting, #0h scenarios, #0i Gordon-TV).
2. `Alt-Data/Builders/3-statement/stage4_va_scrape_skill.md` — Playwright VA scrape procedure.
3. `Alt-Data/Builders/3-statement/forecast_rollover_skill.md` — companion, runs AFTER a Q4 slot-in.
4. `~/.claude/projects/C--Users-SidSingh-Alt-Data/memory/MEMORY.md` — all behavioral rules apply, esp. `feedback_always_truthful`, `feedback_verify_probe_before_trusting_negative`, `feedback_root_cause_before_fix`, `feedback_track_record_before_tune`, `feedback_grade_every_warn`, `feedback_base_case_consensus_anchor`, `feedback_no_readiness_claim_without_running_checks`, `feedback_no_stop_process_excel`, `feedback_skip_permissions`.

## Inputs the analyst supplies
`<TICKER>`, `<QUARTER>` (Q1/Q2/Q3/Q4), `<FY>`. Press release (8-K full IS+BS+CF; +10-K for Q4), earnings transcript, optional investor deck, `/earnings_grid` tracker if filled.

## Step 0 — Source the ACTUALS (verify freshness at source)
- My training cutoff (Jan 2026) predates most prints — I do NOT know the actuals. Fetch the press release from the IR site / SEC 8-K EX-99.1 / Businesswire / Yahoo (WebFetch; SEC.gov blocks WebFetch → use curl with a UA, or a mirror). **Do NOT trust a pre-print estimate JSON on disk** — check its date vs the print date and cross-check headline rev against the actual. A `*_reported_*.json` dated before the print is an estimate; discard it.
- Extract EVERY line item; **verify internal ties before slotting** (rev = segments; GP = rev−COGS; opex sum; EBT = EBIT+interest+other; NI; NG op inc = GAAP + SBC + amort + one-offs; BS assets = liab + equity; CF: CFO+CFI+CFF+FX = net change, ending cash; Adj FCF recon). Save `<TICKER>/<Q><FY>/_q<N>_<FY>_extracted.json`.

## Step 1 — Auto-derive the column map from THIS model
Read Model row-3 headers to find `target_col` (the `Q<N>-<FY>E` col about to become actual), `prev_q_col`, `prev_yr_q_col` (−4), `next_q_col`, `fy_annual_col`. **Do NOT assume SNOW/other template row numbers** — dump the GAAP IS/BS/CF row labels (col A) and the validation-checks block, and compare each target-col cell type (formula vs literal) to the prev hist col. Match the hist BUNDLING convention (verify against the last hist quarter's computed values via `data_only=True`, e.g. which Canalyst lines roll into "prepaid", "accrued", "other NC", and the CF non-cash bundle) before writing anything.

## Step 2 — CHECKPOINT (AskUserQuestion) — two genuine decisions
1. **Consensus source for the Cons rows + config CONSENSUS:** (a) scrape post-print VA now via Playwright [recommended if your VA session is reachable], (b) use the pre-print VA cons already in config (flag as pre-print), or (c) skip cons refresh. Note: <24h post-print, VA cons may still be "settling" per the VA-freshness rule.
2. **Forecast curves:** hold (skill default for a routine slot-in) and only recalibrate if `audit_va_consensus_delta`/`audit_archetype_compliance` flag a break vs the *raised guide*; or recalibrate now per `feedback_track_record_before_tune`. Recommend HOLD for Q1–Q3.

## Step 3 — VA scrape (if chosen)
Drive Playwright to `https://insights.visiblealpha.com/mex/<TICKER>_<EXCH>/SCH/KV` (+ `NMV/IS` if the config tracks cons adj_ebitda). Login: if redirected to `/login`, the saved email+password are usually pre-filled — click Sign In (device often remembered, no 2FA). **NEVER use Outlook for 2FA (hard-prohibited)** — if a 2FA code is required, STOP and ask the analyst to complete login in the browser. The grid is a horizontally-virtualized Angular `table.datasettable`: extract by DOM column order (each `<td>` is ordered; `tr[datagrid-row-index]`), NOT by pixel x/y (frozen-column + virtualization break pixel mapping). Verify alignment by checking the just-reported quarter's column equals the printed actuals. Write `<TICKER>_va_scrape.json` in the flat schema (`values: [{metric,period,value}]`, periods like "Q2 FY27"/"FY27", ≥63 cells) in BOTH `<TICKER>/<Q><FY>/` and `Finance/<TICKER>/Models/` (audit_data_coverage reads Models/).

## Step 4 — Slot in (archive the workbook first)
Write literals to the Model target_col: GAAP IS, NG add-back rows + total SBC (pitfall #0 — else Adj EPS ~28% low), BS (balance to PR ending equity; back-solve APIC as the residual ONLY if not reported directly; watch restricted-cash double-count), CF (bundle to match hist; tie every subtotal to the PR). Leave subtotals/display rows as formulas so they recompute. Hand-input disclosed Build-tab KPIs as literals; flip paired growth/ratio/BS-days rows to hist-pattern formulas (openpyxl `Translator` AD→AE); leave undisclosed KPIs as committed forecast and document them. Watch for **circular refs** when a Build input row and its Model display row reference each other in forecast (fix the Model side to the hist compute-from-actuals formula).

## Step 5 — Cons + Guidance + config
Update Model Cons rows (forward quarters + annuals; keep the actual quarter's cons as the pre-print beat benchmark) and Guidance rows (new Q+1 guide + raised/updated FY guide; the just-reported quarter's guide becomes track record). Update `<ticker>_config.py` CONSENSUS.values + snapshot_date + broker_panel_note and GUIDANCE.values (`audit_va_consensus_delta` reads `cfg.consensus.values`). Drop any fabricated placeholder guidance the company doesn't actually give. **If you refreshed VA cons (option (a)), stamp the freshness manifest** (Phase H loop-closure — a post-print refresh is the highest-value freshness event): `python Builders/3-statement/check_va_freshness.py <TICKER> --record --pulled-at <pull date> --snapshot <new snapshot_date> --last-reported "<just-slotted Q>"`, so `check_va_freshness` / validate_ticker G9 see the refreshed timestamp. (Skip if you chose (b)/(c) — no new pull.) **MANDATORY TimeAxis updates (2026-06-03):** (a) the slot-in OWNS the boundary advance — set `last_reported_period` → the just-slotted quarter, `hist_periods_kept` += 1, `forecast_periods` -= 1, and drop the slotted quarter from `_FCST` (the col flipped forecast→hist in Step 6; keep `len(_FCST)==forecast_periods`; the annual rollover later re-extends the window). (b) Set `TimeAxis.manual_workbook_edits='Q<X> FY<YY> actuals hand-slotted <date> via quarterly_actuals_update; DO NOT rebuild'` — even with last_reported advanced, the one-time Canalyst source does NOT reproduce the slotted actual, so a rebuild would WIPE it. This makes the build/validate_ticker G1 rebuild-guard (exit 3) + `detect_maintained_model` fire. Verify: `python detect_maintained_model.py <TICKER>` must report MAINTAINED.

## Step 6 — Make target_col behave + look like hist
Relabel row-3 header to literal `Q<N>-<FY>` (no "E"; dependent sheets inherit). Refresh stock price (`refresh_stock_prices.py <TICKER>`). Excel-COM recalc + `PasteSpecial(xlPasteFormats)` AD→target on the quarterly sheets (Model, Build). Verify 0 format mismatches programmatically + open the file for a visual scroll. **Use a separate `DispatchEx` Excel instance; NEVER `Stop-Process EXCEL/python`** (kills the analyst's open work).

## Step 7 — Mandatory audit suite (run ALL; grade every WARN; quote outputs)
`audit_errors.py <model_path>` · `audit_model_comprehensive.py <TICKER>` (integrity — must be 0 FAIL) · `audit_va_consensus_delta.py <TICKER>` · `audit_archetype_compliance.py <TICKER>` · `audit_dcf_scenarios.py <TICKER>` · `audit_data_coverage.py <TICKER>` · `audit_methodology_freshness.py <TICKER>`. Expected-OK slot-in fails: `L r159 SBC hardcoded`, `M r329 not formula`, `M2 revenue not Build-driven` at target_col (by design). NOT-OK: BS/CF check ≠ 0, near-term revenue >5% off cons, archetype non-compliance, Gordon-TV on a high-growth name. A va_delta profitability premium that `audit_archetype_compliance` PASSES = the configured serial-beat half-beat (document + grade, don't silently "fix" by overriding the analyst's half-beat calibration; flag out-year compounding for the next full re-validation).

## Step 8 — Cadence (per skill Step 10)
- **Q1/Q2/Q3:** mechanical audits gate. NO adversarial critique unless a gate fails and can't be fixed in-session (then escalate).
- **Q4:** also hand-input the audited FY-annual col (Step Y), run the full adversarial critique (trust ≥0.85, 0 hard FAILs), then run `/forecast_rollover` (`forecast_rollover_skill.md`) to restore the constant forecast window.

## Step 9 — Document
Write a `<TICKER>_<Q><FY>_slotin_record.md` (beats vs cons, new guidance, ties verified, audit results with every WARN graded, open items). Update ROADMAP / methodology if numbers moved.

## Truthfulness gate
Do NOT call the model "ready/done/validated/clean" without quoting the audit outputs from THIS run (`feedback_no_readiness_claim_without_running_checks`). For a slot-in, "done" = integrity audits 0 FAIL + every va_delta FAIL graded (archetype-consistent or flagged) + ties verified post-recalc. The persona-gate hook blocks written completion-claim keywords without a fresh PASS evidence file.

# `build_mndy_model.py` → Classification for Generic Refactor

Walking every block of the 3,268-line MNDY build script and classifying each as one of:

| Tag | Destination | Meaning |
|---|---|---|
| **T** | `build_3statement_model.py` (generic) | Firm-template logic — ticker-agnostic; refactor as generic code |
| **C** | `<ticker>_config.py` (`TickerConfig` instance) | MNDY-specific values — extract into per-ticker config |
| **S** | `sector_kpis/<sector>.py` | Sector-template-driven — move to sector module |
| **O** | `<ticker>_overrides.py` | One-off MNDY patches that don't generalize — per-ticker overrides hook |
| **M** | Mixed — needs decomposition | Block has multiple concerns; will be split |

---

## Pre-step constants (lines 1–287)

| Line range | Block | Tag | Notes |
|---|---|---|---|
| 1–16 | Module docstring | T | Generic comment; rewrite for generic case |
| 17–20 | Imports | T | Identical for generic |
| 22–25 | File paths (`TEMPLATE`, `CANALYST`, `OUTPUT`) | **C** | Move to `TickerConfig.identity.{canalyst_path, template_path, output_path}` |
| 27–44 | Column maps (`CAN_QTR_COLS_HIST`, `TPL_QTR_COLS_HIST`, `TPL_QTR_COLS_FCST`, `ALL_QTR_COLS`) | **T** but **derived from TimeAxis** | Generic builder computes these from `TickerConfig.time_axis` + `Identity.fiscal_year_end_month`. The `21 hist + 23 forecast` is MNDY-specific (per its `last_reported_period='Q1 FY26'`); generic builder computes dynamically. |
| 46–66 | `ROW_MAP_IS` | **T** | Firm template row numbers (232, 233, 235, etc.) are template-fixed. Canalyst row numbers (28, 84, 112, etc.) **mostly** match Canalyst's standard 3-statement layout — promote to `canalyst_row_map.py` constants with most being shared. **r247, r244** are MNDY-specific sign / mapping quirks → `mndy_overrides.py` |
| 68–84 | `ROW_MAP_BS` | **T** | Same — firm-template + Canalyst standard. r272 (DTA + Other LT) is a MNDY-specific composite → overrides |
| 86–106 | `ROW_MAP_CF` | **T** | Firm-template + Canalyst standard. **The 832-vs-885 YTD-vs-quarterly distinction is universal Canalyst structure** — promote to generic |
| 108 | `ROW_MAP_ALL` merge | T | Generic helper |
| 110–123 | `WIPE_ROWS` | **T** | Firm-template fixed set; same across tickers |
| 125–147 | `FORMULA_ROWS_TO_REPLICATE` | **T** | Firm-template subtotal formulas (GP=Rev-COGS, etc.); identical across tickers |
| 149–171 | Styling constants (FILL_HEADER, FONT_HEADER, etc.) | **T** | Move to `Alt-Data\Builders\3-statement\styling.py`; identical across tickers |
| 173–236 | `VA_CONSENSUS_MNDY` + metadata + `CONSENSUS_METRIC_ROW` | **C** | Move to `mndy_config.py` → `TickerConfig.consensus` (per decision #14 — re-key from col letters to FY-period-names) |
| 238–286 | `MNDY_GUIDANCE` + `GUIDANCE_METRIC_ROWS` | **C** | Move to `mndy_config.py` → `TickerConfig.guidance` (re-key per #14). `GUIDANCE_METRIC_ROWS` row anchors (20/21, 82/83, 194) are firm-template-relative — keep generic |

---

## Step 1 — Copy template (lines 288–290)

| Tag | Notes |
|---|---|
| **T** | `shutil.copy(TEMPLATE, OUTPUT)`. Paths come from config; logic identical for any ticker. |

---

## Step 2 — Open workbooks (lines 292–313)

| Tag | Notes |
|---|---|
| **T** | Open template + Canalyst; clean up "E" suffix from historical period labels (firm-template artifact). Generic. |

---

## Step 3 — Wipe Blackbaud placeholder data (lines 315–371)

| Tag | Notes |
|---|---|
| **T** | Iterates `WIPE_ROWS` × `ALL_QTR_COLS`; clears values. **Replicates** firm-template's `FORMULA_ROWS_TO_REPLICATE` formulas across all quarterly cols (template only ships them in cols C + BE). 100% generic. |
| | **Also** populates `Pasted_financials` with full Canalyst dump — generic; handles `#VALUE!` filtering. |

---

## Step 4 — Load Canalyst historicals (lines 373–460)

| Tag | Notes |
|---|---|
| **T** | The 21-quarter loop loading `ROW_MAP_ALL` values from Canalyst into template Model rows. Generic across tickers. |
| | One **C** sub-piece: hardcoded `0.25` tax rate at r124 for hist quarters. This is the firm's normalized rate convention — keep as a constant in generic builder, but make it `Identity.normalized_tax_rate: float = 0.25` if ever needed. |
| | One block at the end (cols AA–AE display formulas for revenue/GP/etc.) — firm-template formula propagation. Generic. |

---

## Step 4a — SBC by line + company-reported benchmarks (lines 462–522)

| Tag | Notes |
|---|---|
| **T** | Loads SBC by P&L line (r154/r156/r157/r158) from Pasted_financials; populates "company-reported EBIT/NI/FCF" benchmarks at r178/r179/r180 from Canalyst rows. Canalyst row numbers (BI104, BI130, BI434, BI452, BI407) are generic. |

---

## Step 4b — Populate Model ANNUAL columns BG-BR (lines 524–580)

| Tag | Notes |
|---|---|
| **T** | Maps each annual col (BG=FY2020 → BR=FY2031E) to its 4 quarterly cols; populates data layer annual rows via SUM. Logic is generic — but the FY assignment per col **depends on `TimeAxis`** (and on `fiscal_year_end_month` for non-calendar FYs). Generic builder derives from TimeAxis. |
| | `ANNUAL_COL_MAP` constant is MNDY's specific mapping — generic builder computes from TimeAxis. |

---

## Step 4c — Override Model display rows for forecast cols (lines 582–616)

| Tag | Notes |
|---|---|
| **T** | Wires display rows (5, 10, 32, 41, etc.) to formulas referencing data layer for hist cols. Generic firm-template logic. |

---

## Step 5 — Build the Build tab (lines 618–1311) — **biggest single section**

This is the heaviest refactor block. Decomposing:

| Sub-block | Lines | Tag | Notes |
|---|---|---|---|
| Build tab setup (title, period header, freeze panes) | 618–700 | **T** | Generic — firm-template-style header per design conventions |
| Section: Cohort Customer Counts (4 cohorts loaded from Canalyst + Q/Q growth + Y/Y growth) | 702–772 | **S** + **C** | **Sector template**: SaaS-cohort row layout (rows 7-18) lives in `saas.py`. **Config**: which 4 cohorts (10+ users / $50K+ / $100K+ / $500K+) + forecast Q/Q growth curves are MNDY-specific. |
| Cohort Q/Q growth assumptions | 774–845 | **C** | `cohort10_qq`, `cohort50_qq`, etc. — MNDY-specific. Move to `mndy_config.build.sector_inputs`. |
| Section: NDR by cohort (rows 21-24) | 847–886 | **S** + **C** | Same pattern — SaaS section layout + MNDY-specific NDR levels |
| Section: ARR Drivers (ARPU within $50K+, % of ARR from $50K+, Total ARR) | 888–1001 | **S** + **C** | SaaS template; MNDY-specific forecast curves |
| Section: Revenue from ARR (rows 38-43: BoP/EoP/avg/days/365) | 1003–1051 | **S** | **The "daily-weighted revenue from ARR" formula is the SaaS sector's standard** revenue derivation. Move template to `saas.py`. |
| Section: Cost % assumptions (rows 46-52: COGS/S&M/R&D/G&A/SBC/D&A/CapEx as % rev) | 1053–1106 | **T** + **C** | **Generic section layout** (every sector has cost % assumptions). **Config**: the forecast curves are MNDY-specific. Hist cells link to Model rows (r27/41/48/56/162/64/52) — generic. |
| Section: BS driver assumptions (rows 55-59: AR/AP/Accrued days, Prepaid %, DefRev days) | 1108–1154 | **T** + **C** | Generic layout; MNDY-specific forecast curves. |
| Section: Capital Allocation (rows 62-65: Buyback, Tax rate, Cash yield, Option exercises) | 1156–1170 | **T** + **C** | Generic layout; MNDY-specific values |
| Section: FCF Margin (row 68: mgmt-guidance-anchored) | 1172–1283 | **C** | MNDY-specific FCF margin curve (mgmt LT 30% target). Move to config. |
| Apply Build tab color convention | 1285–1311 | **T** | Generic — color rules per design conventions |

**Refactor approach for Step 5:** The "section" pattern repeats. Generic builder takes a `BuildTabPlan` (decision #1) from the config, iterates sections in order, calls per-section writers. KPI rows are populated from `config.kpis` + `config.build.sector_inputs`. Cost / BS / Capital allocation / FCF sections are **always present** (sector-agnostic).

---

## Step 5b — Build the DCF tab (lines 1762–2139)

| Sub-block | Tag | Notes |
|---|---|---|
| Tab setup (title, period header row 3, freeze panes) | **T** + **C** | Generic structure; period labels come from TimeAxis. Hist FY22-25 / Fcst FY26-31 / Terminal mapping computed dynamically. |
| WACC section (Cost of capital — risk-free, ERP, beta, debt weight, etc.) | **C** | All values MNDY-specific — `config.dcf` |
| FCF forecast section (revenue / FCF margin / FCF ex SBC / SBC / FCF incl SBC / discount period / discount factor / PV) | **T** | Generic — formulas link to Model annual cols based on TimeAxis. |
| Terminal value section (FCF margin LT / SBC margin LT / perp g / TV) | **C** | All values MNDY-specific — `config.dcf` |
| EV → Equity Value section (cash, securities, debt, shares) | **T** | Generic — links to Model BS data layer rows |
| Sensitivity analysis (5×5 WACC × g grid) | **T** + **C** | Generic grid logic; WACC + g axis values (e.g., 8%-12%) — could be `config.dcf.sensitivity_wacc_axis` / `sensitivity_g_axis` |
| Methodology notes section | **C** | MNDY-specific rationale text — `config.dcf.rationale_notes` |
| DCF tab color convention pass | **T** | Generic |

---

## Step 5c — Build the Scenarios tab (lines 2141–2735)

| Sub-block | Tag | Notes |
|---|---|---|
| Tab setup + period header | **T** + **C** | Generic structure |
| HISTORICAL REFERENCE block (rows 5-11, populated from Model BI-BL) | **T** | Generic — added in a later session as a hist reference strip |
| BASE CASE block (rows 13-28) | **C** | All assumption curves (revenue growth, FCF margin, multiples, etc.) — `config.scenarios.base` |
| BULL CASE block (rows 30-45) | **C** | `config.scenarios.bull` |
| BEAR CASE block (rows 47-62) | **C** | `config.scenarios.bear` |
| SCENARIO SUMMARY block (rows 64-73) | **T** | Aggregates the 3 cases; generic |
| SCENARIO RATIONALE NOTES | **C** | MNDY-specific narrative — `config.scenarios.rationale_notes` |
| `move_range` shift to insert hist strip above BASE CASE | **T** | Generic |

---

## Step 6 — Wire forecast formulas in Model tab (lines 1313–1503)

| Tag | Notes |
|---|---|
| **T** | Walks forecast quarterly cols (AF-BB); writes formulas for revenue from Build, GAAP/Adj P&L lines, SBC (forecast = % of rev), FCF, BS items, CF roll, etc. **Highly generic firm-template logic** — the formulas just say "this row = some function of Build row X and Model rows Y/Z." Generic builder reuses verbatim. |

---

## Step 6b — Wire ALL display rows to algebraic formulas (lines 1505–1623)

| Tag | Notes |
|---|---|
| **T** | Overrides the firm template's "growth-pattern" forecast formulas in display rows with consistent algebraic formulas referencing data layer. Generic. |

---

## Step 6c — Wire forecast annual display rows BM-BR (lines 1625–1760)

| Tag | Notes |
|---|---|
| **T** | `PCT_RATIO_NUM`, `BPS_DIFF_ROWS`, `FIRM_VS_CONS_ROWS`, `ALG_ROWS`, `SUM_ROWS` — all firm-template row mappings. Generic. |
| **C** (small) | `r124` (tax rate) forecast formula `=AVERAGE({first_q}124:{last_q}124)` — generic logic, but the "use mgmt-guide tax rate" decision is MNDY-specific. Could parametrize. |

---

## Step 6d — Validation check rows (lines 2737–2818)

| Tag | Notes |
|---|---|
| **T** | Adds variance check rows 339-354 comparing Model to Canalyst reported (r103 vs r178, r242 vs r360, r249 vs r370, etc.). Universal Canalyst-validation logic. Generic. |

---

## Step 6e — Model tab formatting (lines 2820–3175) — 7 passes

| Pass | Lines | Tag | Notes |
|---|---|---|---|
| Pass 1: AA-AE parity with col Z (forecast→hist conversion) | 2884 | **T** | Generic firm-template logic |
| Pass 1b: Growth-ratio rows extension | 2970 | **T** | Generic |
| Pass 2: Arial 8 across every Model cell | 2951 | **T** | Generic |
| Pass 3: Consensus → green; Guidance → orange | 3008 | **T** | Generic — uses label match |
| Pass 4: Force formula color (intra-sheet → black, cross-tab → green) | 3036 | **T** | Generic |
| Pass 4b: Number format audit by col-A label | 3065 | **T** | Generic — `_expected_format()` heuristic |
| Pass 5: Fix row 3 fills for AA-AE | 3130 | **T** | Generic |
| Pass 7: IFERROR wrap for division/power formulas | 3138 | **T** | Generic |

---

## Step 6f — Consensus + Guidance writers (lines 3178–3344)

| Tag | Notes |
|---|---|
| **T** | Writes the data dicts (`VA_CONSENSUS_MNDY`, `MNDY_GUIDANCE`) into Model rows. Logic generic; data is MNDY-specific (in config). |
| | Includes Pass 3-rerun fix (force orange/green AFTER values populated) — generic. |
| | r260/263/278 RED-color patch — universal firm-template fix (other tickers will hit the same firm-template bug). Generic. |
| | Hold-flat assumption comments (r253/r261/r268/r272/r282/r283/r286/r290) — comment text could be generic ("X held flat across forecast"), but MNDY's specific phrasing is in config. **Generic logic + per-row text in config**. |

---

## Step 7b — Build / DCF / Scenarios formatting (lines 3346–3484)

| Tag | Notes |
|---|---|
| **T** | `_format_tab(ws, forecast_col_start)` helper applies Arial 8 + color convention + row 3 fills to non-Model tabs. Highly generic. |

---

## Step 7c — Restyle section header bands (lines 3486–3600)

| Tag | Notes |
|---|---|
| **T** | Walks all 4 tabs; converts dark-blue ALL-CAPS section banners → light-grey sentence-case (r182/r202 style). `PROPER_CASE_TOKENS` dict has finance acronyms (FCF/ARR/EBITDA) — generic. Proper nouns (Canalyst/Gordon/Bloomberg) — generic enough; could move to a shared constants file. |

---

## Step 7 — Save (lines 3602–3604)

| Tag | Notes |
|---|---|
| **T** | One-liner. Generic. |

---

## Headline classification summary

| Tag | Approx lines | Description |
|---|---|---|
| **T** (firm-template, ticker-agnostic) | ~2,400 of 3,268 (~74%) | Most of the script — column propagation, formula wiring, formatting passes, audits |
| **C** (MNDY-specific config) | ~600 (~18%) | Cost curves, NDR levels, ARPU paths, scenario assumptions, DCF inputs, Consensus / Guidance data dicts |
| **S** (sector-template) | ~250 (~8%) | SaaS-specific Build tab section layouts (cohort counts, NDR by cohort, ARR drivers, revenue from ARR) |
| **O** (per-ticker overrides) | ~30 lines scattered | r247 tax sign, r244 net financial income remap, r272 DTA composite, r70 EBITDA add-back |

---

## What this means for the refactor work plan

**Chunk 2** (config extraction): Pull the ~600 lines of `C` content into `Alt-Data\Builders\3-statement\config_examples\mndy_config.py` as a fully-populated `TickerConfig` instance. **You review** to confirm I've captured every MNDY-specific value.

**Chunk 3a** (generic builder, steps 1-4): Refactor steps 1-4 (template copy, workbook open, wipe, Canalyst load) — almost all `T`. ~460 lines. Should be straightforward.

**Chunk 3b** (generic builder, step 5 — Build tab): Hardest piece. ~700 lines, mix of `T` + `S` + `C`. SaaS sector template moves to `saas.py`; per-section writers in builder; assumption curves come from config.

**Chunk 3c** (generic builder, steps 5b + 5c — DCF + Scenarios): ~970 lines. Mostly `T` + `C`. DCF tab structure is universal; values are in config.

**Chunk 3d** (generic builder, step 6 — Model forecast formulas): ~190 lines, all `T`. Easy.

**Chunk 3e** (generic builder, step 6c — annual cols): ~140 lines, all `T`. Easy.

**Chunk 3f** (generic builder, step 6d — validation checks): ~80 lines, all `T`. Easy.

**Chunk 3g** (generic builder, step 6e — Model formatting passes 1-7): ~350 lines, all `T`. Verbatim copy.

**Chunk 3h** (generic builder, step 6f — Consensus + Guidance writers): ~170 lines, all `T`. Verbatim copy.

**Chunk 3i** (generic builder, step 7b + 7c — Build/DCF/Scenarios formatting + section header restyling): ~250 lines, all `T`. Verbatim copy.

**Chunk 4** (per-ticker overrides): Write `Alt-Data\Finance\MNDY\Models\mndy_overrides.py` capturing the 4 MNDY-specific Canalyst patches.

**Chunk 5** (Comps tab — Stage 6b): New work per `comps-analysis/SKILL.md`. ~150-300 lines new code.

**Chunk 6** (regression test): Run MNDY through new pipeline; diff vs current xlsx; iterate fixes.

**Estimated total refactor cost:** ~3,400 lines of MNDY-specific code becomes:
- ~2,400 lines of generic `build_3statement_model.py`
- ~600 lines of `mndy_config.py` (data-only)
- ~50 lines of `mndy_overrides.py` (4 hooks)
- ~250 lines added to `saas.py` (sector template)
- ~150-300 lines new Comps builder
- Total: ~3,400 → ~3,500 lines, but ALL the per-ticker variation is concentrated in two compact files.

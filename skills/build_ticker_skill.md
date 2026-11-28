# /build_ticker — 3-Statement Model Build Slash Command

When the user types `/build_ticker <TICKER>` (e.g. `/build_ticker HUBS`), execute the full 9-stage workflow autonomously. Pause at CP1 + CP2 for analyst sign-off via `AskUserQuestion`.

## What this skill replaces

This skill is the lightweight "trigger" for the orchestrator. The actual STAGE-BY-STAGE methodology lives at `skills/3statement_orchestrator_agent.md` — read that FIRST when this skill is invoked.

## Phase 4 helpers — USE these instead of doing manual work

**The orchestrator has Python helpers for the mechanical portions of each stage.** Always invoke these before doing analysis manually.

| Stage | Helper script | What it automates | Status |
|---|---|---|---|
| 0b (Deep Dive) | `from deep_dive.generator import generate_deep_dive` | Renders 12-section .docx + persists `research_data.json` (consumed by Stage 2 + 5) | shipped (JSON persistence pending) |
| 1 (orient) | `python Builders/3-statement/stage1_research.py <TICKER>` | Canalyst metadata + sector classification → Identity + TimeAxis | shipped |
| 1b (Canalyst maps) | `python Builders/3-statement/stage1b_canalyst_maps.py <TICKER>` | Keyword-library shortcut (NOT spec — value-match version owed) | shipped as fallback |
| **1b value-match** (OWED) | `python Builders/3-statement/stage1b_value_match.py <TICKER> --reported <json>` | Spec-prescribed: value-match Canalyst rows to reported lines | Step 4 |
| 1+1b combined | `python Builders/3-statement/build_ticker_orchestrator.py <TICKER>` | Runs Stages 1 + 1b end-to-end and stitches | shipped |
| **2 (BuildTabPlan)** (OWED) | `python Builders/3-statement/stage2_build_tab_design.py <TICKER>` | Drafts `BuildTabPlan` from research_data.json + Canalyst KPI scan + sector defaults | Step 2 |
| 3 (guidance) | `python Builders/3-statement/stage3_guidance.py <TICKER> "<period>" --input <pr_text>` | Regex-extracts guidance from press-release text | shipped |
| 4 (consensus) | [CSV importer](consensus_csv.md) or [Visible Alpha JSON importer](../Builders/3-statement/stage4_va_scrape_skill.md) | Emits a ConsensusData snippet for the model config | shipped |
| **5 (forecast curves)** (OWED) | `python Builders/3-statement/stage5_forecast_curves.py <TICKER>` | Drafts `BuildAssumptions` + `Scenarios` + `DCF` per documented 5-step methodology + 6 sanity checks | Step 3 |
| 6 (build) | `python Builders/3-statement/build_3statement_model.py <TICKER>` | Output workbook | shipped |
| 7 (validate) | `python Builders/3-statement/validate_ticker.py <TICKER>` | 12-gate pipeline; G12 enforces critique trust ≥0.85 | shipped |

For Stage 4, use the [CSV guide](consensus_csv.md) or the [Visible Alpha scrape workflow](../Builders/3-statement/stage4_va_scrape_skill.md).

**Recall against ground truth** (per [[project-3stmt-orchestrator-phase4-stage1b]]): HUBS 91% on CanalystRowMaps; non-HUBS avg ~45% (KEYWORD-LIBRARY SHORTCUT inherits the same recall limits). Value-match Stage 1b (Step 4 below) is owed to remediate.

## LOCKED work sequence 2026-05-26 (do in this order)

1. **Step 1 — Persist `research_data.json` from Stage 0b** (~15 min). Add ~5-line JSON save to `deep_dive/generator.py` alongside the .docx output. Prereq for Steps 2 + 3.
2. **Step 2 — Build `stage2_build_tab_design.py`** (~3-4 hrs). Two modes: Enhanced (research_data.json present) uses synthesis from Stage 0b; Basic (no research_data) falls back to Canalyst + sector defaults.
3. **Step 3 — Build `stage5_forecast_curves.py`** (~3-4 hrs). Consumes research_data.json + Stage 3 + Stage 4 outputs. Applies documented 5-step Fundamental Forecast Methodology (spec §Stage 5) + 6 sanity checks pre-CP2.
4. **Step 4 — Build `stage1b_value_match.py`** (~4-5 hrs). Remediates the keyword-library shortcut. Value-matches Canalyst rows to agent-extracted reported lines; auto-detects multi-row bundles + sign-flip.

After Steps 1-4: Phase 4 truly complete; Phase 5 sector expansion (semis/industrial/healthcare) becomes the next priority.

## Stage 0b — Deep Dive (design + authoring → the `deep_dive` skill)

**The deep-dive report's creation, design, authoring standard, chart construction, and two-phase render are owned by `skills/deep_dive_skill.md` (invocable as `/deep_dive`). READ THAT before generating or editing any deep dive.** build_ticker only owns the orchestration hooks below (when to call it + the data-flow contract). A deep-dive design change lands in the deep_dive skill, not here.

**research_data.json contract (build-pipeline-relevant):** `generate_deep_dive(ticker, research_data)` saves `Research/<YYYY-MM-DD>_<TICKER>_DeepDive.docx` (analyst-readable) AND `Research/<YYYY-MM-DD>_research_data.json` (machine-readable). Downstream stages read it selectively — Stage 2 reads `operating_drivers` + `business_model` + `growth_strategy`; Stage 5 reads `guidance_track_record` + `scenarios`. **These machine-read keys are a contract: presentation upgrades must be ADDITIVE (new keys / richer field shapes), never removing or renaming `operating_drivers` / `business_model` / `growth_strategy` / `guidance_track_record` / `scenarios`.**

**Two-phase render hooks:** Phase A (`phase="initial"`) at Stage 0b (below); Phase B (`phase="review"`) at the **Stage-7 hook** — after `validate_ticker.py` passes (trust ≥0.85), build the `alt_data` + `financial_data` payload and call `generate_deep_dive(ticker, research_data, phase="review")` to emit `…_Initial_Review.docx`. Detail in the deep_dive skill.

## Invocation

User types: `/build_ticker <TICKER>` (e.g. `/build_ticker BIRK`).

## Token efficiency — NO sub-agents for deep-dive / research reading (Sid 2026-06-11, HARD RULE)

Do NOT spawn Agent sub-agents to read/digest source materials (expert calls, earnings transcripts, 10-K/10-Q, IR decks) for Stage 0b or any research synthesis. Parallel reader agents each reload full context and exhaust the session token limit (UNH 2026-06-11: 4 parallel readers ≈ 640K subagent tokens; Sid hit his session cap). Instead the orchestrating agent reads sources DIRECTLY — `Read` on extracted text files, selectively (grep/offset to key sections rather than whole-file dumps) — and synthesizes itself. The ONLY sanctioned sub-agents in a ticker build are the small Sonnet critique agents (staged 1b/5 critiques + the terminal Stage 7 adversarial critique, per [[critique-agents-on-sonnet]]). Direct parallel WebFetch/Playwright/curl TOOL calls (not Agent calls) remain fine for independent data collection.

## Stage-by-stage execution

### Stage 0a + 0b — Materials intake + Deep Dive generation → run the `deep_dive` skill

**Execute `skills/deep_dive_skill.md` ("Generation execution" section) for Stages 0a + 0b** — materials intake (`materials_intake.ensure_intake_folder` + analyst prompt + `discover_materials`), the source + MANDATORY IR-deck sweep, the 12-section `research_data` synthesis, and `generate_deep_dive(ticker, research_data)` (Phase A). That skill owns the how; the only build-orchestration requirements are:
- Deep Dive is **default ON** and must complete + be delivered BEFORE Stage 1 (see Rules: DEEP DIVE FIRST).
- It persists `research_data.json` (the Stage 2 + Stage 5 contract above).
- Tell the analyst where it saved + est. 30-45 min read, then proceed to Stage 1.

### Stage 0c — Comps opt-in

Standard per `3statement_orchestrator_agent.md` Stage 0.

### Stage 1 + 1b — Orchestrator wrapper (mechanical)

1. Verify Canalyst file at `Finance/<TICKER>/Models/Canalyst/*.xlsx` (or `Models/<ticker>*.xlsx` for MNDY-style placement).
2. If not found, ask analyst to download + drop at standard path.
3. **Run the orchestrator wrapper** — it does Stages 1 + 1b in one command:
   ```
   python -X utf8 Builders/3-statement/build_ticker_orchestrator.py <TICKER> --reported <reported.json>
   ```
4. Read the emitted `<TICKER>_orchestrator_summary.md` — it tells you what's mechanically filled vs what's pending at each downstream stage.
5. Read `<TICKER>_stage1b_trace.md` — shows the proposed CanalystRowMaps + ALL alternates per slot. Flag any mismatches for the CP1 review.
6. Per `3statement_orchestrator_agent.md` Stage 1b, also cross-check against the latest press release / filings — Stage 1b's keyword-match approach is not authoritative for bundled / IFRS / sign-flipped rows. Read the filings.

### Stage 2 — KPI design [CHECKPOINT 1]

Per the orchestrator spec — including the research-driven KPI Build tab design rule from `feedback-sector-specific-kpi-build`. PAUSE via `AskUserQuestion` for analyst approval of:
- Sector classification
- Proposed Build tab KPI structure (full section list)
- Operating drivers framework
- **Segment operating-profit build — MANDATORY when disclosed (Sid 2026-06-09, [[feedback_segment_margin_build]]).** During Stage 1b, scan `Pasted_financials` for segment-level operating income / margin rows (e.g. "Retail operating income, mm" / "Foodservice operating margin, %"). If the company discloses **≥2 reportable segments with materially different operating margins (≳300bps spread)**, the Build tab MUST model operating profit **bottom-up per segment** (segment revenue × per-segment margin curve + corporate overhead), tied to consolidated via `audit_segment_tie` — NOT a single consolidated `cogs%/ga%` plug. Declare it via `reportable_segments` (ASC-280 path) or per-segment `ebitda_margin_forecast_curve` on the `BrandSegment`s. A segment **revenue** build (volume×price) is NOT sufficient — the margin mix must be built too. The gate `audit_segment_profit_coverage` FAILs validation if the disclosure is present but no segment-profit build is configured (the MZTI-class miss: it built segment revenue but plugged margins top-down, hiding the Retail-21% vs Foodservice-12% mix).
- **PREDICT every headline KPI the company reports — model it as its own FORECASTED line, don't leave it as display/cross-check (Sid 2026-06-25, STRONG preference, [[feedback_predict_reported_kpis_as_forecast_lines]]).** If the company reports a non-GAAP / operating KPI the Street tracks (e.g. LIME's **Adjusted Gross Profit** = "gross profit excluding D&A"; RVD; fleet; DBNR; ARR), give it an explicit Model-tab row with **$ value + Y/Y growth + margin %**, forecast it, and tie the **consensus comparison to that line** (apples-to-apples basis). For Adj Gross Profit specifically use `BuildAssumptions.adjusted_gross_profit={dollar_row, yy_row, margin_row, gp_source_row, da_source_row, label, hist_reported}` — the builder's `_wire_adjusted_gross_profit()` writes Adj GP = GAAP GP + D&A, and `gross_profit` cons (+ `audit_va_consensus_delta`) read the Adj-GP row, not GAAP GP. **Tie HIST to the company's REPORTED KPI values** (the S-1 / 10-K non-GAAP recon — `hist_reported` keyed by period label), NOT a computed GP+D&A using the model's CF-statement D&A row, which is often a sparse quarterly Q1-stub in pre-IPO/sparse-disclosure filings and would understate the hist KPI. **Investigate the filing for the full reported KPI + its reconciliation before assuming the hist data is unrecoverable** (Sid 2026-06-25: "S1 has adjusted gross profit and D&A. Investigate before assuming.").

### Stage 3 — Guidance pull [MANDATORY]

- Press release → Shareholder letter PDF → Earnings call transcript (in that order)
- Backfill prior 4-5 quarterly prints for guide-vs-actual track record
- Pull EBITDA / EBITDA margin guidance, not just OpInc / revenue
- Populate `CONFIG.guidance.values` AND `CONFIG.guidance.kpi_values` (for Build tab KPI guides)

**Use the helper** (`stage3_guidance.py`):
1. Agent: WebFetch the press release URL — get raw text
2. Save text to `Finance/<TICKER>/Models/raw_pr_<period>.txt`
3. Run: `python Builders/3-statement/stage3_guidance.py <TICKER> "Q2 FY26" --input raw_pr_q1_fy26.txt`
4. Repeat for prior 4 quarters
5. Paste merged GuidanceData snippet into the draft config

### Stage 4 — Consensus estimates [MANDATORY]

For an analyst-supplied export, follow the [consensus CSV guide](consensus_csv.md) and verify the generated Stage 4 check before drafting forecasts. For a Visible Alpha input, follow the steps below.

- Playwright scrape `/mex/<TICKER>_<EXCH>/SCH/KV` + NMV/IS for quarterly + annual
- Pull KPI-level consensus (active buyers / GMS / take rate / etc.) into `kpi_values`
- Standard rev/GP/EBITDA/EBIT/NI/FCF for Model tab consensus rows

**Use the scrape skill + post-processor** (`stage4_va_scrape_skill.md` + `stage4_va_post_process.py`):
1. Agent: drive Playwright MCP per `Builders/3-statement/stage4_va_scrape_skill.md` workflow (navigate, expand FY columns, scrape numeric cells)
2. Agent: emit scrape JSON to `Finance/<TICKER>/Models/<TICKER>_va_scrape.json`
3. Run: `python Builders/3-statement/stage4_va_post_process.py <TICKER> --input <TICKER>_va_scrape.json --last-reported "Q1 FY26"`
4. Paste emitted snippet into the draft config (replacing CONSENSUS placeholder)
5. Verify coverage matrix in `<TICKER>_stage4_consensus_trace.md` — no `_no_` cells for standard metrics in forecast periods.

### Stage 5 — Forecast curves [CHECKPOINT 2]

> **Methodology lives in `skills/forecasting_skill.md`** (base=cons anchoring, track-record/archetype calibration, finest-disclosed breakdown, SEASONALITY in revenue + profitability, terminal value, reported-KPI lines, pre-IPO adaptation — each with its enforcing gate). This Stage covers the PIPELINE wiring only.

Per orchestrator spec — fundamental methodology (guidance ladder + driver decomposition + Bull/Base/Bear with named drivers + sanity checks). PAUSE via `AskUserQuestion` for analyst approval of:
- 6-year forecast revenue + Y/Y growth
- 6-year forecast margins
- DCF inputs proposed
- Bull/Base/Bear scenario differentials with assumption_overrides

**FORECAST REVENUE AT THE FINEST DISCLOSED QUARTERLY BREAKDOWN — more breakdowns are better (Sid 2026-06-22, BIRK).** Do NOT model revenue as one blended top-line growth rate, and do not stop at a single split. Model EVERY dimension the company discloses on a quarterly basis as a separate forecast driver, and capture them all even if only one currently drives the build:
- **Geography × channel matrix** (e.g. Americas-DTC, Americas-Wholesale, Europe-DTC, …, APAC) — each as its own `BrandSegment` with its own YoY/driver curve.
- **Units × ASP** (volume × price/mix) — when the company discloses pairs/units sold + ASP (e.g. BIRK r218-226: "Units Sold and ASP"), decompose growth into volume and price/mix. This exposes the premiumization/mix story a blended rate hides.
- **Product / category / segment** where disclosed as a quarterly revenue series (qualitative-only category color is NOT modelable — don't invent splits).

WHY (two compounding reasons):
1. **Rigor — a blended rate hides mix shifts and makes it easy to mis-fade growth.** BIRK: a blended channel-YoY curve faded to ~+8% by FY30 — essentially its OWN Bear case — while cons held ~+11-14%; decomposing via units×ASP revealed cons's growth was almost entirely **ASP/premiumization** (+11-12%/yr ASP, +2-3% units), which the blended fade under-modeled. The finer breakdown is ALSO the cons-divergence diagnostic: when revenue diverges from cons, decompose by cell (which geography? channel? units vs ASP?) to find WHERE — never attribute a blended gap to one lever without the cell-level decomposition (cf. the MODEL-vs-CONS protocol below).
2. **Alt-data integration — a granular cell can be independently nowcast.** Modeling e.g. **Americas DTC** as its own cell lets a card/receipt/web-traffic alt-data panel drive (or cross-check) that exact line in future, turning the model into a live alt-data harness. You can't plug alt-data into a blended top-line.
PRACTICALLY: check the Canalyst "Segmented Results" rows (geo × channel revenue + EBITDA + margin) and the "Key Metrics — Units Sold and ASP" rows; build the disclosed cells as separate drivers; cross-check the blend via units×ASP. When the data isn't disclosed quarterly, note the limitation rather than inventing it.

**SEASONALITY (revenue AND profitability), base-vs-cons anchoring, terminal value, archetype calibration — see the dedicated `skills/forecasting_skill.md` for the full methodology.** In brief: a quarterly forecast must reproduce the business's historical intra-year seasonality in BOTH revenue (drive it through the seasonal KPI) AND profitability (fixed-cost opex → margin operating leverage), enforced by `audit_forecast_seasonality.py` in validate_ticker G5. Do NOT duplicate the methodology here — keep this Stage 5 section about the PIPELINE wiring (config fields, checkpoints) and defer the analytical rules to the forecasting skill.

**Hist non-GAAP tax rate — DERIVE FROM THE NORMALIZED RATE AT SOURCE, never from GAAP r247/r246, when GAAP EBT is near-zero/negative (Up-C, high-leverage, near-breakeven names) (UTZ 2026-06-11).** The builder defaults hist r124 (non-GAAP tax rate) to GAAP `r247/r246`. For a company whose **GAAP pre-tax is near zero or negative** (e.g. an Up-C structure with large NCI + interest + step-up D&A — UTZ's Q1 GAAP EBT was −$1.8M), that ratio is meaningless (negative/explosive) and **inflates hist Adj NI** (UTZ Q1 Adj NI computed 30.2 vs reported 21.3, +42%). The company computes Adjusted NI/EPS on a **normalized GAAP basis tax rate** disclosed in the 8-K/10-K/transcript guidance (UTZ: "normalized GAAP basis tax expense, which excludes one-time items, of 17-19%"). **Set `BUILD.hist_nongaap_tax_rate` (scalar or `{period: rate}`) to that normalized rate** so hist Adj NI ties reported. Look for "effective tax rate / normalized tax rate" in the latest 8-K outlook + the 10-K MD&A. Same class as KTB's adjusted-vs-GAAP ETR ([[feedback_derived_benchmark_not_ground_truth]]): a GAAP-derived benchmark applied to the adjusted chain is wrong when the two bases diverge.

**Recurring forecast non-GAAP add-backs (multi-year transformation/restructuring programs) (UTZ 2026-06-11).** The add-back injection (`additional_nongaap_addback_canalyst_rows`) ZEROES add-backs in the forecast by default (most are one-time). When a company is mid-way through a **multi-year cost program still winding down** (UTZ supply-chain + corporate transformation; cons forecasts a declining-but-nonzero charge that depresses GAAP NI → CFO → FCF), model it via `BUILD.nongaap_addback_forecast = {canalyst_row: [<forecast $ per period>]}` (a DECLINING curve) AND raise the matching forecast GAAP opex curve (COGS%/SG&A%) by the same $ — the add-back restores Adj EBITDA/NI to consensus while GAAP EBIT/NI/CFO/FCF fall by the (declining) cash charge. Without this, forecast GAAP NI (hence CFO/FCF) is overstated and FCF prints above cons near-term. **Decompose any FCF-vs-cons gap with `diagnose_gap.py <T> fcf` BEFORE concluding a cause** — do NOT dismiss it as "cons aggressive / >100% conversion" (a [[feedback_no_cop_out_investigate_divergence]] cop-out; verify cash_tax/capex/WC/CFO at source).

**MODEL-vs-CONS DIVERGENCE — the gate FLAGS it; the DEEP INVESTIGATION is YOURS (Sid 2026-06-22, ONON).** When `audit_cons_divergence_evidence` / `audit_va_consensus_delta` flags a material model-vs-cons gap, DO NOT (a) shallow-conclude a cause, (b) calibrate a lever, or (c) document it as a "cons artifact" until you have done a PROPER investigation. The gate is a prompt to investigate, not a verdict — it cannot trace the wiring or verify at source for you. Run this protocol EVERY time, in order:
1. **Check the gate is measuring the RIGHT basis first.** A gate can be BLIND due to a basis bug — `audit_cons_divergence_evidence` + `diagnose_gap` once hardcoded adj_ebit=r91 (ex-SBC) and ignored `consensus.adj_ebit_basis='incl_sbc'` (should compare r103); on the wrong row ONON's EBIT showed **+18% ABOVE** cons, masking the real **−10% BELOW**. If a divergence looks implausible (or a model "passed" with a hidden gap), suspect the basis/row the gate reads. (Both tools fixed to respect `adj_ebit_basis`.)
2. **Decompose the gap at SOURCE** with `diagnose_gap.py <T> <metric>` — split into components (D&A / SBC / WC / capex / tax) and tie each to the primary source. EBITDA-tie-but-EBIT-miss ⇒ the gap is below EBITDA (D&A and/or **SBC** — note `EBITDA − EBIT(incl-SBC) = D&A + SBC`, not D&A alone).
3. **TRACE the model wiring before pulling any lever — never ASSUME the mechanics.** Read the actual formulas (which row feeds which) AND empirically test the lever's effect on EVERY affected output (EBIT, EBITDA, NI, FCF) on a scratch rebuild BEFORE relying on it ([[feedback_examine_all_formula_variables]]). (ONON: I assumed "lowering D&A is EBITDA-neutral / raises EBIT" — WRONG; `da_pct_of_rev` drives only the r61 EBITDA add-back, not the r242 EBIT D&A, so lowering it dropped EBITDA and left EBIT unchanged — made it worse. Three wiring mis-reads before I stopped.)
4. **Contradiction-test the conclusion** ([[feedback_root_cause_before_fix]]): "if my cause were true, what ELSE must hold? Is it plausible?" — "cons under-models D&A by HALF the actual" is implausible for professional analysts → distrust it. (It was wrong: Canalyst's HIST D&A ties the reported actual exactly; its FORECAST holds D&A ~flat in dollars while revenue doubles = a deliberate op-leverage assumption, NOT an error.)
5. **Verify the cons line at SOURCE across ALL years** (Canalyst r-line / VA), not just the gap year. Compare cons HIST to the reported actual: if cons HIST ties actual, cons is NOT "wrong" — its forecast is an assumption (op-leverage / declining %-of-rev) to engage with, not dismiss. Has mgmt guided the line? Usually not for D&A/SBC — so the actual trend + structural logic decide.
6. **Only THEN** calibrate (track the defensible path between model and cons) OR document (`divergence_evidence`, only for a genuine, source-verified cons artifact). After ANY change, re-read the affected cells to confirm the empirical effect — do not assume the fix worked.

A `divergence_evidence` entry is a factual claim about WHY cons differs — it must be source-verified, never a label to clear the gate (cf. [[feedback_no_audit_exemption_for_target_defect]]).

**BASE-CASE DIVERGENCE — the base MAY sit off consensus WITH evidence (clarified 2026-06-24).** Default the base to consensus (refined for seasonality). The base case MAY itself sit below or above consensus when — and only when — you have strong, differentiated, source-checkable FUNDAMENTAL evidence; a >±3-5% delta on NI/EBIT/FCF is the threshold that demands documented evidence. A divergent base so justified IS your differentiated position; the base-vs-cons gap is the thesis you are betting, documented in the config rationale (+ `divergence_evidence`). Bull/Bear then bracket YOUR base (Bull above it, Bear below it), NOT consensus. Distinguish a conviction about the MOST-LIKELY outcome (moves the BASE) from a conditional "if-X-happens" upside/downside (a SCENARIO → Bull/Bear). Absent strong evidence, calibrate the base to cons — never drift it on opinion. Full rule: [[feedback_base_case_consensus_anchor]].

**COST-DRIVEN SHORT — model the input-cost MECHANISM bottom-up; do NOT top-down-haircut the margin (Sid 2026-06-24, SONO memory short).** When a short (or long) thesis rests on an input-cost move (memory/DRAM-NAND, commodities, freight, foundry, etc.), a fundamental investor models HOW the cost flows to profit — not "GM down ~Xbps" asserted. Build the mechanism as VISIBLE model rows (Build tab or a dedicated sheet) so the sensitivity is tunable:
1. **Base case = consensus** — here as the deliberate SHORT-SCREEN reference convention (you hold the base AT cons and show your below-cons mechanism as the signal; in a full single-name build the base may itself diverge with evidence — per [[feedback_base_case_consensus_anchor]]). The model's base ties revenue/GM/EPS to cons — the market's view and the benchmark you are betting against. **A short is demonstrated when your MECHANISM-DRIVEN profitability lands BELOW that consensus base; a long, above.** The gap (your EPS vs cons EPS) IS the thesis — quantified, not asserted.
2. **The cost engine** (model rows):
   (a) **input as % of COGS** — if undisclosed, **BACK IT OUT of management's own guided margin hit**: `input %COGS ≈ guided_GM_headwind / [(COGS/rev) × input_price_change]`. (SONO: mgmt guided ~400bps Q3 memory GM hit; 400bps ÷ 56% COGS/rev ÷ ~100% YoY memory price ⇒ memory ≈ ~7% of COGS.) Cross-check vs a teardown/BOM (TechInsights/iFixit) and comparable devices. Carry a sensitivity band.
   (b) **input price-change path** — from the price trackers (TrendForce/Counterpoint for memory; the relevant index for other inputs); use the contract not spot path; note if the company's specific grade diverges (SONO uses DDR4, deprioritized for HBM/DDR5 → potentially worse than the blended index).
   (c) **inventory-turn LAG** — higher-priced input hits COGS with a lag = inventory ÷ COGS (days/turns); phase the cost in N quarters after the price rise. (SONO: $161M inv ÷ ~$900M COGS ≈ 65 days ≈ ~1 quarter.)
   → COGS inflation = COGS_base × input%COGS × price_change, phased by the lag → GM/EBIT/EPS.
3. **CALIBRATE the engine to reproduce any management-guided margin hit** (e.g. the engine must output ~the guided 400bps in the guided quarter). That validation proves the intensity is right BEFORE you project forward. Then run the engine FORWARD: if it drives GM/EPS below the cons path (which already embeds SOME of the hit — check how much, and whether cons fades it too fast), the short is quantified. The below-cons result lives as the analyst's "input-adjusted" view / Bear, with base = cons as the reference.
This is the fundamental-investor build for a cost-squeeze name: bottom-up from the cost driver + the inventory lag + the company's own guided anchor, never a top-down margin haircut.

### Stage 6 — Build the workbook

1. Generate `<ticker>_config.py` from the confirmed assumptions
2. Run `python build_3statement_model.py <TICKER>`
3. Methodology tab auto-injected at Step 7a

**HARD RULE — IS subtotals must be DERIVED FORMULAS, never source-data copies (Sid 2026-06-26, LIME).** Gross profit, EBIT, Adj EBIT, **Adj EBITDA**, profit-before-tax, and net income must each be a formula off the IS line items — NEVER a direct `=Pasted_financials!…` (Canalyst) copy, not even for hist periods. **Why:** LIME's hist Adj EBITDA was `=N(Pasted_financials!AD186)` (a copy of the reported answer). That made every downstream check **tautological** — `audit_model_comprehensive` confirmed the copy equalled Canalyst (trivially true), va_delta compared the copy to cons (trivially close), and the critique read the copied number and trusted it. Beneath the copy the hist build was broken by **~$95M**: D&A and SBC were sparse-mapped to the wrong Canalyst rows (the model summed quarterly cells that were ~0) and the operating addbacks were missing — yet the model "tied S-1 / 0 FAIL / trust 0.88." **A subtotal copied from the source cannot expose a broken build beneath it; only a derived subtotal can.** Corollaries: (a) when a hist line item (D&A, SBC) reads as $0/sparse, that is a **broken-instrument** signal — the complete series is almost always in a different Canalyst row (LIME SBC: sparse r367 → complete r84; LIME D&A: sparse r366 → complete `Add back: D&A` r183) — find it, do NOT allocate/fabricate (per [[feedback_verify_probe_before_trusting_negative]]); (b) reproduce the company's REPORTED reconciliation exactly — e.g. LIME Adj EBITDA = EBIT + total D&A + SBC + the named operating addbacks (vehicle-disposal + market-closure + public-co-readiness), all sourced from the S-1/Canalyst reconciliation table. Enforced by **`audit_is_build_integrity.py`** in validate_ticker G5 (Check A: subtotals are formulas, not copies; Checks B/C: derived hist subtotals + key line items reproduce the Canalyst-reported values).

**HARD RULE — non-cash add-backs (SBC, D&A, amortization) are forecast ONCE in the Build tab; the cash flow LINKS to them, never hardcoded (Sid 2026-06-29, LIME).** A non-cash expense has one Build driver and flows one direction: `Build driver → IS line → CF add-back (a pure link) → equity/BS roll`. For SBC: `Build r25 (SBC%) → r159 (= Build!r25×rev) → r300 (CF SBC) = r159 → r287 (APIC) += r300`; the GAAP opex carries it so GAAP EBIT/NI reflect it. NEVER `r300 = Build!r25×rev + 16.67` (a hardcoded bolus constant) with `r159 = r300` backwards — that was the LIME defect (the Build SBC% was inert). **Key property:** a non-cash add-back is expensed then added back → **Adj-EBITDA- and FCF-neutral** — its level moves only GAAP NI + equity, never the cons-tied metrics, so you can set a clean evidence-based driver (e.g. a documented post-IPO RSU bolus) freely. Enforced by **`audit_noncash_addback_linkage.py`** (validate_ticker G5).

**HARD RULE — if the model CAPITALIZES a cost, it MUST AMORTIZE it, wired BS-clean (Sid 2026-06-29, LIME).** Capitalizing software-dev capex into Intangibles (r270) without amortizing it balloons the asset AND leaves GAAP EBIT above any sell-side that does amortize it (LIME GAAP EBIT ran +4-15% above JPM purely from the missing amort — `Adj EBITDA − GAAP EBIT = D&A + SBC + one-offs` was short by the un-booked amortization; JPM amortizes it). Wire the amort with **three traps in mind**: (1) **don't expense it in COGS** — `AP = days × COGS`, so a non-cash amort in COGS inflates payables → leaks into cash via ΔWC → BS imbalance; put it in a **non-WC-driving opex line** (AP is COGS-driven, accrued is revenue-driven, so R&D/Other opex drive neither); (2) **decrement the RIGHT asset** — raising the D&A% driver decrements PP&E via the `prev+capex−D&A%×rev` roll, so PP&E *and* the intangible both drop for one expense (double-decrement → BS off by the amort); offset the PP&E roll so only the intangible (r270) decrements; (3) the BS then balances (intangible −amort, RE −amort×(1−tax), cash +amort×tax), residual ≈ amort×ETR (immaterial). Amort is Adj-EBITDA-neutral (added back in D&A). **Diagnostic:** a *consistent* GAAP-EBIT-vs-cons gap (same sign/size every year) is a missing/under-booked bridge item like un-amortized capex — decompose the bridge per year to find it. See [[feedback_noncash_addback_cf_linkage_and_amort]].

**HARD RULE — recalibration / cell-edit scripts must handle FORMULA-chained cells, not just values (Sid 2026-06-29, LIME).** Build driver rows (margin %s, growth rates) are often Y/Y-decline *chains* (`W23 = S23 − 0.25%`): some cells are value-anchors, most are formulas. A script guarded by `if isinstance(cell.value, (int,float))` SKIPS every formula cell — so a margin recalibration silently applies to only ~⅓ of the forecast (it cost two failed LIME passes: the SG&A recal and the amort recal both skipped the chain, flowing partially). When recalibrating a chained driver to tie consensus, OVERWRITE ALL forecast cells (read the computed value via data_only, add the delta, write as a value) so the change is complete, and re-verify the metric ties across ALL years.

### Stage 7 — Audit + brief

1. Run `python audit_model_build_wiring.py <TICKER>` (0 failures required across all 10 checks)
2. Run `python assumption_sanity_check_generic.py <TICKER>` (0 failures required)
3. If existing workbook present: archive prior to `Finance/<TICKER>/Models/archive/<YYYY-MM-DD>/`
4. Open in Excel for analyst review
5. Brief the analyst: "Model is at `<path>`. Deep Dive at `<path>`. Methodology tab inside the workbook."

## Quarterly rollover handling

If the analyst invokes `/build_ticker <TICKER>` for an EXISTING ticker (Canalyst has a new quarter):
- Detect existing deep dive in `Research/` folder
- Generate a DELTA report (`deep_dive.delta.generate_delta`) instead of a fresh deep dive
- Update `TimeAxis.last_reported_period` in config
- Re-run forecast curves (curves auto-survive because keyed by FY-period-name per decision #14)
- Archive prior workbook + prior deep dive
- Brief: "Delta report at `<path>` highlights what changed. Full prior deep dive remains at `<prior path>`."

## Rules

- **DEEP DIVE FIRST.** Stage 0b (Deep Dive .docx generation) MUST complete and be delivered to the analyst BEFORE Stage 1 (Canalyst inspection) begins. The analyst reads the Deep Dive in parallel while the build proceeds. Never invert this order. (Reinforced 2026-05-16 by user during BIRK build.)
- **NEVER skip CP1 or CP2.** Both are non-negotiable analyst-sign-off gates.
- **NEVER ask the user for permission for shell-level operations.** All PowerShell, python, openpyxl, win32com, yfinance calls are pre-authorized (see `feedback-skip-permissions` memory — 7+ reinforcements).
- **Use the orchestrator spec at `3statement_orchestrator_agent.md` as the source of truth for stage details.** This skill is the trigger; that file is the playbook.
- If any audit check fails, DO NOT mark the model done. Surface the failure, fix it, re-run.
- Default to terse, decisive communication. Drop status updates only at: stage transitions, CP1/CP2, audit results, and the final brief.

## Reference

- Orchestrator playbook: `skills/3statement_orchestrator_agent.md`
- VA scraping skill: `skills/VA_Consensus_Gathering_skill.md`
- Reference deep dives: `Initiation Report/References/` (MDB/FIGMA/JFROG)
- Memory rules: `~/.claude/projects/C--Users-SidSingh/memory/MEMORY.md` — read all feedback_*.md files relevant to 3-stmt build
- Audit framework: `Builders/3-statement/audit_model_build_wiring.py` (10 checks)
- Sanity check framework: `Builders/3-statement/assumption_sanity_check_generic.py`

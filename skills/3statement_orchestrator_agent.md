# 3-Statement Model Orchestrator Agent

End-to-end agent that builds a Canalyst-anchored 3-statement model (Summary / Model / Build / DCF / Scenarios / Pasted_financials) for **any company ticker**, with two analyst checkpoints for review.

## Helper status table (last updated 2026-05-26)

| Stage | Python helper status |
|---|---|
| 0b Deep Dive | `deep_dive.generator.generate_deep_dive` shipped; **research_data.json persistence pending (Step 1 in locked sequence)** |
| 1 orient | `stage1_research.py` shipped ✓ matches spec |
| 1b CanalystRowMaps | `stage1b_canalyst_maps.py` shipped as **KEYWORD-LIBRARY SHORTCUT** — does NOT match this spec's prescribed value-match + Check-formula trace. Remediation = `stage1b_value_match.py` (Step 4 in locked sequence) |
| 2 BuildTabPlan | **no Python helper today; `stage2_build_tab_design.py` owed (Step 2 in locked sequence)** |
| 3 guidance | `stage3_guidance.py` shipped ✓ matches spec |
| 4 consensus | `stage4_va_post_process.py` + `stage4_va_scrape_skill.md` shipped ✓ matches spec |
| 5 forecast curves | **no Python helper today; `stage5_forecast_curves.py` owed (Step 3 in locked sequence)** |
| 6 build | `build_3statement_model.py` shipped ✓ |
| 7 audit + critique | `validate_ticker.py` 12-gate pipeline shipped ✓ G12 enforces trust ≥0.85 |

## Locked work sequence 2026-05-26

1. Persist `research_data.json` from Stage 0b (prereq for Steps 2 + 3)
2. Build `stage2_build_tab_design.py` — Stage 2 BuildTabPlan drafting
3. Build `stage5_forecast_curves.py` — Stage 5 forecast curves + sanity-check pre-CP2 per documented 5-step methodology
4. Build `stage1b_value_match.py` — remediates Stage 1b shortcut

After Steps 1-4: Phase 4 truly complete; advance to Phase 5 sector module expansion.

---

## Inputs

| Input | Source | Required? |
|---|---|---|
| Ticker | User invocation, e.g. `/build3stmt MNDY` | Yes |
| Canalyst Model xlsx | Downloaded by user at `Alt-Data\Finance\<TICKER>\Canalyst\<TICKER>_Canalyst.xlsx` (or similar) | Yes — source of historical data |
| Sector | Auto-detected from filings; analyst confirms at checkpoint 1 | Yes |
| Fiscal year end month | Inferred from Canalyst date row; analyst confirms | Yes |
| VA credentials | `Alt-Data\Login\Login_info.xlsx` | Required for consensus |
| Outlook desktop running | For VA 2FA code retrieval | Required for VA login |

## Outputs

| Output | Location |
|---|---|
| Built workbook | `Alt-Data\Finance\<TICKER>\Models\<TICKER>_Model_<MMM_YY>.xlsx` |
| Build script | `Alt-Data\Finance\<TICKER>\Models\build_<ticker>_model.py` (calls the generic builder) |
| Per-ticker config | `Alt-Data\Finance\<TICKER>\Models\<ticker>_config.py` |
| Methodology brief | `Alt-Data\Finance\<TICKER>\Models\<TICKER>_methodology.md` |
| Audit reports | `Alt-Data\Finance\<TICKER>\Models\audit_<run_date>.log` |

---

## Token efficiency rule (Sid 2026-06-11): NO sub-agents for research reading

Never spawn Agent sub-agents to read/digest source materials (Stage 0b deep dive, filings, transcripts, expert calls, IR decks). Each reader agent reloads full context — 3-4 parallel readers ≈ 500K+ tokens and exhausts the session limit. The orchestrating agent reads sources directly (selective Read on extracted text) and synthesizes itself. Only sanctioned sub-agents: the small Sonnet critique agents (staged 1b/5 + terminal Stage 7).

## Workflow — 9 stages

### Stage 0 — Mode + Comps opt-in (≈30 sec)

1. Check whether `Alt-Data\Finance\<TICKER>\Models\<ticker>_config.py` exists.
   - **Exists + no `--rebuild` flag** → **refresh mode**: skip Stages 1–2 (sector + KPIs are locked from prior build). Stage 5 (forecast) defaults to "prior curves bumped forward one Q"; analyst confirms or tweaks. Stage 6 builds; Stage 7 audits.
   - **Missing or `--rebuild`** → **full mode**: run all 9 stages, both checkpoints fire fresh.
2. **Ask the analyst: "Want a Comps tab?"** Adds ~10–15 minutes for VA peer pulls. Default: No.
   - If yes → Stage 0b runs after Stage 2 (need sector first to suggest peers).

### Stage 0b — Peer selection (conditional on Comps opt-in)

1. Load `sector_kpis/<sector>.SUGGESTED_PEERS`.
2. Present the suggested peer list to the analyst via `AskUserQuestion` (with "Other" for explicit overrides).
3. Confirmed peer list goes into `TickerConfig.comps.peers`.

### Stage 1 — Identify and orient (≈3 min, no checkpoint)

1. Confirm Canalyst file exists at the standard path; if not, prompt the user for the path.
2. Open the Canalyst xlsx (data-only mode) and read:
   - Company name from header / cover sheet
   - Reporting currency
   - Fiscal year end month (date row + last reported quarter)
   - **Fiscal quarter cadence**: check whether Q1 ends on calendar quarter-end (Mar 31, Jun 30 etc.) or on a 13-week date that falls in next calendar month (e.g. KTB Apr 4). If 13-week pattern detected, the Model tab's r3 quarter-label formula will already handle it via `date - 14 days` trick, and forecast date synthesis uses +91 days per quarter. Just note for the analyst's awareness. (See [[feedback-fiscal-quarter-pitfalls]].)
   - Recent revenue trajectory (last 8 quarters) — used to flag growth / decline regime
3. Web-search the IR site URL and most-recent earnings press release URL.

### Stage 1b — Pull filings + trace Canalyst IS/BS/CF Check formulas

Per [[feedback-filings-before-mapping]] — BEFORE filling `CanalystRowMaps`, read the actual reported financials:

1. **Fetch the latest quarter's press release / 8-K** (US filers) or half-year report (semi-annual reporters like PUIG) using WebFetch from the IR site. Save the PDF text to scratch.
2. **Extract the IS, BS, CF as reported.** Note every line item the company discloses, especially:
   - Multiple opex lines (Distribution, Advertising, SG&A separately for some IFRS reporters)
   - Post-tax items (equity-method investment income, discontinued operations)
   - IFRS-specific line items (Result from associates, Lease liabilities split between current/non-current)
3. **Trace Canalyst's own `IS Check`, `BS Check`, `CF Check` formulas** (usually near the bottom of each reported-statement section). Walk back through the chain to identify every Canalyst row that feeds the subtotal. This is the authoritative source for `CanalystRowMaps` mappings.
4. **For consumer brand / IFRS reporters, watch for:**
   - **Multi-row consolidations** ([[feedback-multirow-canalyst-mapping]]): one template slot often needs to combine several Canalyst rows (e.g. r283 "Other LT liab" = Finance lease NC + DTL + Other liab). Default to list-of-tuples mapping `[(row, sign_flip), ...]` over repurposing unrelated slots.
   - **Post-tax IS items** ([[feedback-post-tax-is-items]]): equity-method income and discontinued operations sit between Tax (r247) and NI (r249) in the reported IS. Map them to template r254 "Post-tax adjustments" via multi-row.
   - **Sign conventions**: IFRS reporters store COGS / opex / tax as NEGATIVE. Use `sign_flip=True` to convert to template's positive-expense convention.
   - **True quarterly vs cumulative CF sections**: some Canalyst files have BOTH (ETSY: r690 cumulative + r767 true quarterly). Always use the TRUE QUARTERLY section.

### Stage 2 — Sector classification + KPI selection + Build tab DESIGN [CHECKPOINT 1]

**Critical step: design the KPI Build tab from research BEFORE writing any code.** The Build tab
must reflect the company's actual operating drivers (Revenue = formula of underlying KPIs), not
a generic margin+BS template. See [[feedback-sector-specific-kpi-build]].

1. **Sector classification:**
   - GICS-style hints in the company name + IR page (`monday.com` → SaaS; `On Holding AG` → Consumer brand; `eBay` → E-commerce).
   - Confirm against Canalyst data flavor (SaaS = high recurring revenue / NDR row; E-commerce = GMV row; etc.).
2. **Load sector module's defaults** (`sector_kpis/<sector>.py` → `DEFAULT_KPIS`).
3. **Research the company's operating model deeply** (10-K + IR deck + investor day + earnings call):
   - What does mgmt headline in earnings calls? (active users? customers? GMV? brand revenue mix?)
   - What KPIs do sell-side models track? Look at Canalyst Model tab's "Key Metrics" / "Revenue Build" sections — they pre-decompose the right drivers.
   - What's the company's REVENUE FORMULA? (SaaS: cohort × ARPU = ARR → revenue. E-comm: buyers × GMS/buyer × take rate. Consumer brand: channel × brand × geography. Industrial: capacity × ASP × volume.)
4. **Design the Build tab sections** based on research:
   - For each section, list the KPI rows + their Canalyst row references
   - Identify which rows are formula-derived (e.g. GMS = buyers × GMS/buyer) vs analyst-input (e.g. take rate %)
   - Standard tail sections: Margin / BS-driver / Capex / FCF (sector module already provides)
5. **CHECKPOINT 1: present to user:**
   - Detected sector + rationale
   - Proposed Build tab structure (full section list, each with row labels + driver type)
   - Why this structure: "Revenue derives from [formula]; engagement metric is X; pricing lever is Y"
   - Mgmt commentary supporting each driver
   - Cite the Canalyst row references where hist values will come from

   **Analyst MUST approve the structure before any code is written.** If the proposed structure is generic / template-y / not driver-based — push back and re-research. A good Build tab for a marketplace company has buyer cohorts and take rate decomp, NOT just "Y/Y growth %." For a brand company, has channel/geography/brand splits, NOT just "total revenue."

### Stage 3 — Pull guidance + shareholder letter [MANDATORY] + Track guide-vs-actual record

**Source order is non-negotiable** — press releases summarize, shareholder letters detail. Per [[feedback-shareholder-letter-first]]:
1. Press release / 8-K → headline numbers
2. **Shareholder letter PDF** → full forward commentary, KPI guidance, line-item color (MANDATORY for ETSY/NFLX/RBLX/U/MTCH/SHOP/AMZN/GOOGL/META/ABNB/DASH/DUOL/COIN/HOOD/PINS/SNAP/TTD/etc.)
3. Earnings call transcript → Q&A nuance

If you only pull #1 and the company publishes #2, you WILL miss next-quarter explicit guidance (which is often the most actionable data point). ETSY 2026: missed Q2-26 GMS $2.48-2.53B + 27-29% EBITDA margin by skipping letter.

For the focal FY (current) and the last 4 prior quarterly prints:

0. **Pull mgmt guide-vs-actual track record FIRST.** For each of the last 4-5 quarterly prints,
   pull the FY guide that was in effect at that print + the eventual full-year actual. Build a
   table showing (initial guide vs each raise vs final actual). Look for patterns:
   - Habitual beat/raise (e.g., ONON: 5 consecutive prints raised FY25 guide, finished +230-280bps above initial)
   - Conservative guider (initial guide always ~80% of consensus, beats every quarter)
   - Aggressive guider (initial guide at consensus, often misses)
   - In-line guider (initial guide accurate; small variances)

   This pattern informs whether the Base case forecast should sit AT current guide (in-line
   guider) or ABOVE current guide (habitual beater). For ONON-style serial raisers, Base at
   current guide is conservative — realistic Base trails the implied beat-raise trajectory.

   **Encode in config rationale_notes**: "Mgmt track record = X consecutive raises, final FY
   actuals +Y bps above initial guide. Base case at current guide is conservative if pattern holds."

1. Identify each prior print's IR press release URL via web search.
2. WebFetch each press release. Extract the Outlook / Business Outlook section:
   - Quarterly guide (revenue, adj op income, adj EBITDA, adj EBITDA margin, gross margin, adj FCF, capex $, opex $, SBC).
   - FY guide (all of the above).
3. **FX reporters** (currency != USD): also extract spot-implied reported-currency floors. See earnings-grid skill's "FX-reporter guidance" rule. ONON example: "≥23% CC growth = ≥CHF 3.51B at spot."
4. **WebFetch the earnings call transcript** — guidance for non-headline line items often appears ONLY here:
   - Marketing spend $ or % of revenue ("expecting marketing intensity in the X% range")
   - D&A trajectory ("D&A stepping up to Y% as we ramp investments")
   - Capex $ or % ("capex 2.5-3% of sales this year")
   - Tax rate ("effective tax rate ~X% on the year")
   - Channel / Geo growth ("we expect DTC to grow mid-twenties, wholesale low-teens")
   - Capital allocation ("we'll continue to evaluate share repurchase")
   - Working capital ("inventory days normalizing to historical 110-115 range")
5. Pull prior Investor Day / Analyst Day decks for medium-term framework (FY+2, FY+3 targets).
6. Populate `GuidanceData.values` dict keyed by (metric, col_letter, low/high). Supported metrics:
   `revenue`, `adj_op_income`, `adj_ebitda`, `adj_ebitda_margin`, `adj_fcf`, `gross_margin`, `capex`.
7. **Populate orange "Guidance" rows in Model tab** (r20/21 revenue, r82/83 op income, r71 EBITDA $, r80 EBITDA margin %, r194 FCF) — wired automatically by builder Step 6f from config.guidance.
8. **Sanity check after load**: confirm at least 3 of (revenue, GM, EBITDA, op income, FCF, capex) have guidance values — if only 1-2 do, you missed transcript color. Re-read transcript.

### Stage 4 — Import consensus (focal ticker) [MANDATORY]

An analyst-supplied [consensus CSV](consensus_csv.md) can feed the model at this stage. The steps below cover the Visible Alpha source.

Follow `VA_Consensus_Gathering_skill.md`:

1. Check VA login state; run login + Outlook 2FA flow if needed.
2. Navigate to `/mex/<TICKER>_<EXCH>/SCH/KV` — `<EXCH>` is `US` or `CH` (Swiss-listed) or `LN` etc. ONON example: `/mex/ONON_CH/SCH/KV`.
3. Expand FY26 / FY27 / FY28 columns via `#fy2026` etc. clicks (each FY is independent toggle, must repeat per schedule).
4. Scrape KV via DOM walk on numeric cells grouped by Y position: revenue / op income / NI / EPS / FCF for quarterly + annual cols.
5. Navigate to `/mex/<TICKER>_<EXCH>/NMV/IS`, re-expand, scrape: gross profit / EBITDA / opex breakdown.
6. If VA hasn't refreshed the focal quarter column (still shows `Consensus` tag), capture directly; otherwise apply Custom Consensus snapshot at `report_date - 1`.
7. Populate `ConsensusData.values` dict in the config keyed by (metric, col_letter).
   **MANDATORY: quarterly AND annual for EVERY metric** -- Q2 through Q4 of current FY + FY+1 through FY+5 annually. Missing quarterly is a common omission; always pull both KV and NMV/IS schedules. ETSY example: initial pull was annuals only -- had to redo to capture quarterly GP/EBITDA/EBIT/NI.
8. **Populate green "Consensus" rows in Model tab** (r17/35/77/98/130) — wired automatically by builder Step 6f from config.consensus.
9. **Sanity-check post-load**: Firm forecast row should be within ±5% of consensus for FY+1; >20% gap is a red flag.

### Stage 4b — Pull consensus for peers (conditional on Comps opt-in)

For each peer in `TickerConfig.comps.peers`:

1. Navigate to `/mex/<peer>_US/SCH/KV`.
2. Expand the focal FY column.
3. Scrape: revenue, op income, NI, EPS, FCF (LTM + FY26E + FY27E).
4. Optionally NMV/IS for gross profit, EBITDA if VA carries them.
5. Populate `TickerConfig.comps.peer_data`. Cell comments capture VA snapshot date per peer.

Custom Consensus state persists across pages within a ticker but **must be re-applied per ticker**.

### Stage 5 — Build initial forecast curves [CHECKPOINT 2]

**Use the Fundamental Forecast Methodology (5 steps). No placeholder Y/Y curves.**
Every forecast must be a defensible fundamental build — drivers, not assumptions.

**Step 1 — Guidance ladder (3 horizons, pin numeric values):**
- Near (current + next 1-2 quarters): most recent press release + earnings call. Exact FY guide: rev CC%, GM%, EBITDA%, line-item color (DTC/Wholesale, geo, capex).
- Medium (FY+2 to FY+3): prior Investor Day targets, reiterations on the call, multi-year framework.
- Long (FY+5 onwards): stated long-term algorithm / sector steady-state.

**Step 2 — Driver decomposition (each forecast line gets a named driver, not an assumption):**
- Revenue: channel growth + geography growth + FX drag (cite constant-currency vs reported gap).
- GM%: sourcing mix + DTC mix uplift + FX + tariffs + freight (each as bps delta from current).
- Marketing %, SG&A %: operating leverage trajectory or hist scaling pattern.
- Tax: jurisdictional statutory + mix shift.
- BS days (AR / Inv / AP / Accrued): inside hist 5-yr range bounds.
- Capex %: investment cycle (store buildout, capacity, tech).

**Step 3 — Bull / Base / Bear scenarios anchored in real drivers (not ±X% blanket swings):**
- Base = management guide ladder, period-by-period.
- Base MAY diverge from consensus (below or above) — but ONLY with strong, differentiated, source-checkable fundamental evidence (a >±3-5% delta on NI/EBIT/FCF demands documented evidence). A justified divergent base IS your differentiated position (the base-vs-cons gap is the thesis); Bull/Bear bracket THAT base. A conditional "if-X-happens" upside/downside is a SCENARIO → Bull/Bear, not the base. Absent evidence, calibrate base to cons. See [[feedback_base_case_consensus_anchor]].
- Bull / Bear = 2-3 NAMED DRIVER swings (e.g. "DTC mix accelerates 40%→55% AND competitor misexecutes" — NOT "+3% revenue growth").
- Pick scenarios based on what actually matters for THIS company. Ask analyst at CP2 if not obvious.

**Step 4 — Sanity-check loop (all must pass; reject and re-iterate if any fail):**
- Forecast YoY vs (consensus, guidance, hist trajectory) — flag if >20% gap.
- GM% / EBITDA% inside ±200bps of guidance band.
- AR / Inv / AP days inside hist 5-yr range.
- PP&E roll ≈ capex - D&A (no implied write-offs unless announced).
- Cash trajectory consistent with capital allocation policy (no phantom buyback).
- Implied DCF EV/Sales + EV/EBITDA multiple vs ≥3 peers (Comps tab).

**Step 5 — Document each curve:**
- Every `ForecastCurve` in config has a `notes` field citing: source (press release date / earnings call quote / Investor Day target), driver, scenario sensitivity.
- Workbook Methodology tab captures: guidance ladder, drivers per line, scenario rationale, sanity-check log.

**CHECKPOINT 2 — present to user:**
- Guidance ladder (3 horizons, numbered).
- Per-line driver table (line → driver → forecast curve value at FY+1, FY+3, FY+5).
- 6-year forecast revenue + Y/Y growth (Base case).
- 6-year forecast margins (gross / opex / EBITDA / EBIT / NI / FCF).
- DCF inputs proposed (WACC components, terminal margins, perp growth).
- Bull / Base / Bear scenarios with NAMED driver swings + DCF $/share for each.
- Sanity-check log (each check pass/fail).

Analyst confirms / tweaks. Do NOT proceed to Stage 6 with any sanity check failing.

### Stage 6 — Build the workbook (Summary / Model / Build / DCF / Scenarios / Pasted_financials / Methodology / [Comps])

1. Generate `<ticker>_config.py` from the confirmed assumptions (writes a `TickerConfig` instance).
2. Generate `build_<ticker>_model.py` — a thin script that imports the generic builder + the per-ticker config, then calls `build_3statement_model.build(config)`.
3. Run the build script. Verify no exceptions; verify the workbook saves successfully.

### Stage 6b — Build the Comps tab (conditional on Comps opt-in)

Per `Alt-Data\claude-financial-services\plugins\vertical-plugins\financial-analysis\skills\comps-analysis\SKILL.md`:

1. **Visual convention:** Times New Roman 11/12pt; dark blue `#1F4E79` + light blue `#D9E1F2` + light grey `#F2F2F2` palette. **Distinct from the Model tab's Arial 8 convention** — Comps is a different analytical product.
2. **Operating section:** revenue, revenue growth Y/Y, gross margin, EBITDA margin, FCF margin (5 metrics × N peers + focal).
3. **Valuation section:** market cap, EV, EV/Revenue, EV/EBITDA, P/E (5 metrics).
4. **Statistics block** under each section: Max, 75th, Median, 25th, Min (`=QUARTILE(range, n)` formulas).
5. **Cell comments** on every hardcoded input (VA snapshot date + peer ticker).
6. **Formulas, not hardcodes**: every margin / multiple is `=cell/cell` referencing input cells.

### Stage 7 — Audit + brief

> **CANONICAL GATE PIPELINE (2026-06): `python validate_ticker.py <T>` runs G0–G12.** This supersedes running
> the individual audits by hand for the gate decision (they still run inside it). Key gates:
> - **G5** = every `audit_*.py` 0 hard FAIL (integrity, va_delta, archetype, DCF, recon, etc.).
> - **G5c** (`audit_stage_sequence.py`, NEW 2026-06-03) = **SEQUENTIAL stage enforcement**: every stage 1b→6
>   must have a FRESH PASS artifact, or an explicit `TimeAxis.stage_waivers` entry. **A MISSING stage now
>   BLOCKS** (it used to be silently tolerated — that let a model validate with Stage 3 never run). Waivers
>   require `{stage, reason, approved_by, date}`; deferral-language reasons ("pending/TODO") are rejected; they
>   expire after 120d. Staleness / out-of-order are WARN, not block. See `validation_phase_skill.md`.
> - **G12** = adversarial critique (trust ≥0.85, today's date) + G12b freshness + G12c quant-claim Verifier.
> - For MAINTAINED models (`manual_workbook_edits` set) use `--skip-rebuild`; G1b/G4/cp_signoffs are maintained-aware.
>
> **The full path from integrity-0 → VALIDATED (evidence PASS) is its own skill: `validation_phase_skill.md`**
> (va_delta grade → archetype/half-beat recalibration → methodology resync → CP sign-offs → adversarial critique
> iterate → `produce_validation_evidence.py`). Stage 7 below is the legacy per-audit detail; the validation-phase
> skill is the authoritative closeout.

1. Run `audit_errors.py <ticker_workbook_path>` — must return 0 errors.
2. Run `audit_formatting.py <ticker_workbook_path>` — must return 0 format issues + 0 wrong-color formulas.
3. **Run `audit_model_build_wiring.py <TICKER>` — must return 0 FAILures** (warnings OK with analyst review):
   - No hardcoded values in forecast assumption-input rows (r10/24/32/33/74/75/124/191/215/232/247/249)
   - Every Model->Build reference (r124 tax, r215 capex, r191 FCFF) lands on a row labeled with the expected metric — catches the MNDY-hardcoded-Build-row bug
   - r178-180 (company-reported) either populated correctly via per-ticker config OR fully wiped — never pointing to wrong-meaning Canalyst rows
   - IS/BS/CF Checks tie to 0 at last hist + cumulative <5 across FY annuals
   - Forecast trajectory passes sanity (no unexplained re-acceleration; cash <7x without buyback)
   - Build tab hist cols populated for all input curves (analyst sees trajectory alongside forecast)
   - Consensus + Guidance rows have values in expected forward periods

   This audit catches the class of bugs that came out of ONON's first build (r33 hardcoded 50, r124 pulled inventory days, r215 pulled inventory days, r178-180 pulled MNDY-specific Canalyst rows, r191 used MNDY's FCF margin approach). Add to git pre-merge if iterating in version control.
3. Generate `<TICKER>_methodology.md` documenting:
   - Sector + KPI selection rationale
   - Guidance pulled with source URLs
   - Consensus snapshot date + broker panel
   - Forecast methodology (which curves are mgmt-guide-anchored, which are sector defaults, which are analyst inputs)
   - DCF inputs + rationale notes
   - Scenarios summary table (Bull / Base / Bear implied price + upside)
   - Validation check status (variance vs Canalyst reported for each historical quarter)
   - Known limitations / TODOs
4. Open the workbook in Excel for the analyst to inspect.

---

## Skill stack used by this agent

**(Cleaned up 2026-06-04 — the table now reflects the ACTUAL files. The 2025 plan to rename the MNDY-named
skills into generalized `skills/3-statement-model-*.md` files never executed; generalization happened a
different way — the generic build logic lives in the `stage*.py` helpers + `sector_kpis/` modules + this
orchestrator skill, NOT in a renamed monolith. So the table points to where things really are.)**

| Skill / doc | When | Real path |
|---|---|---|
| **`3statement_orchestrator_agent.md`** (this file) | Stages 0–7 build orchestration | `Alt-Data\skills\` |
| **`validation_phase_skill.md`** | integrity-0 → validated-state closeout (authoritative) | `Alt-Data\Builders\3-statement\` |
| **`quarterly_actuals_update_skill.md`** | quarterly slot-in (maintenance; owns `last_reported` advance) | `Alt-Data\Builders\3-statement\` |
| **`forecast_rollover_skill.md`** | annual window extension at Q4 | `Alt-Data\Builders\3-statement\` |
| **`stage4_va_scrape_skill.md`** + **`earnings-grid-va-instructions.md`** | Stage 4 VA Playwright scrape (login/FX/recovery) | `Builders\3-statement\` + `Alt-Data\Earnings-grid\` |
| **`templates\critique_prompt.md`** (+ `critique_stage1b_prompt.md`, `critique_stage5_prompt.md`) | Stage 7 adversarial critique rubric | `Alt-Data\Builders\3-statement\templates\` |
| **`VA_Consensus_Gathering_skill.md`** | Stage 4 VA consensus gathering | `Alt-Data\skills\` |
| **`comps-analysis/SKILL.md`** | Stage 6b — Comps tab structure/formulas/visuals | `Alt-Data\claude-financial-services\plugins\vertical-plugins\financial-analysis\skills\comps-analysis\` |
| **`mndy-model-design-conventions.md`** | Stage 6 — color/format/fill conventions (CANONICAL; MNDY-named for historical reasons, still the reference cited above) | `Alt-Data\Finance\MNDY\Models\` |
| `MNDY-3-statement-model-skill.md`, `MNDY-3-statement-model-audit-skill.md` | LEGACY MNDY-specific reference — superseded by this orchestrator + the `stage*.py` helpers + `validation_phase_skill.md`; kept for historical detail only | `Alt-Data\Finance\MNDY\Models\` |

---

## Tools required

| Tool | Purpose | Notes |
|---|---|---|
| `openpyxl` | Read Canalyst + write the built workbook | |
| `win32com.client` | Excel recalc for audit_errors | Classic Excel must be installed |
| Playwright (`mcp__playwright__*`) | VA login + page scrape | Skill: earnings-grid login flow |
| WebFetch / WebSearch | IR press releases, 10-K outlook section, sector classification | |
| `va_login_helper.py` | Outlook COM 2FA code retrieval | At `Alt-Data\Earnings-grid\` |
| Python ≥ 3.10 (for `from __future__ import annotations` + dataclass `field`) | Generic builder runtime | |

---

## Time-axis handling — rollover, non-calendar FYs, semi-annual reporters

**Period keying convention (decision #14):** all forecast curves, consensus values, guidance values, and scenario overrides use **FY-period-name keys** (e.g. `'Q1 FY26'`, `'H2 FY25'`, `'FY26'`), NOT Excel column letters. Fiscal year always follows the **company's** fiscal year, not the calendar year. Builder translates names → col letters at write time via the `TimeAxis` declaration.

**Why this matters:**
- MNDY (Dec FY-end): `'Q1 FY26'` = Q ending Mar 31 2026.
- MDB (Jan FY-end): `'Q1 FY27'` = Q ending Apr 30 2026 — **same calendar period, different FY label.**
- Survives rollover: when FY26 actuals report, period keys in `BuildAssumptions` / `ScenarioCase.assumption_overrides` stay valid; only the new `'FY32'` entries need adding at CP2.

**Quarter-to-quarter handling — TWO paths (2026-06-03/04, corrected):**

*Path A — MAINTAINED model (has `TimeAxis.manual_workbook_edits`; the normal once-built ticker).* Do NOT rebuild
(a rebuild wipes hand-slotted actuals). Each new print:
1. **Quarterly slot-in** (`quarterly_actuals_update_skill.md`): hand-slot the actuals into the existing column.
   **The slot-in OWNS the `last_reported` advance** — it sets `last_reported_period` → the slotted quarter PLUS
   the coupled fields (`hist_periods_kept +1`, `forecast_periods −1`, drop the quarter from `_FCST`); col count
   unchanged. It also (re)sets `manual_workbook_edits`. [[project_slotin_owns_last_reported...]]
2. **Annual rollover** at the Q4 print (`forecast_rollover_skill.md`): `last_reported` is already current (the Q4
   slot-in advanced it) — the rollover only RE-EXTENDS the window (+4Q/+1FY via col-insert) and just VERIFIES
   last_reported. The model stays MAINTAINED through both.

*Path B — FRESH re-build (no `manual_workbook_edits`; rare — e.g. a from-scratch rebuild on a new Canalyst).*
1. User downloads new Canalyst with the just-reported quarter as actual.
2. Refresh mode detects `TimeAxis.last_reported_period` no longer matches Canalyst's most recent actual; update it forward.
3. Oldest hist year drops into Pasted_financials (full dump preserved); new forecast year appears at right; extend `BuildAssumptions` at CP2.
4. Builder rebuilds fresh (no cell-shifting); pre-rebuild backup auto-saved to `Models/_rebuild_backups/`.

Either way, `last_reported` must always be an ACTUALLY-reported quarter (`audit_time_axis_actuality` enforces;
set `last_reported_print_date` for a quarter <60d past its end). G5c requires all stages fresh after the change.

**Non-calendar fiscal year (decision #16):**
- `Identity.fiscal_year_end_month` (1..12) drives row-2 date computation and period labels.
- All filing fetches (10-K / 10-Q / earnings release) refer to the company's fiscal year.
- Period labels everywhere read "Q1 FY26" / "FY 2026" — never "calendar Q1 2026".

**Reporting frequency (decision #15):**
| Frequency | Periods per FY | Model quarterly cols | Build tab cadence | Growth rates |
|---|---|---|---|---|
| `'quarterly'` (default) | 4 (Q1/Q2/Q3/Q4) | 44 (K-BB) | per-Q | Q/Q + Y/Y |
| `'semi_annual'` | 2 (H1/H2) | ~22 cols | per-H | H/H + Y/Y |
| `'annual'` | 1 | none — annual cols only | per-Y | Y/Y |

DCF + Scenarios + Summary tabs operate on annual values regardless of frequency.

---

## Invariants preserved across all tickers

1. **Tab structure:** Summary, Model, Build, DCF, Scenarios, Pasted_financials, Methodology + optionally Comps. Always in that order.
2. **Model tab row anchors (firm template):** Revenue r10, GP r29, Adj EBITDA r70, Adj EBIT (ex SBC) r91, Adj EBIT (incl SBC) r103, Adj NI (ex SBC) r125, NI (incl SBC) r133, SBC r159, FCFF r191, FCFE r198. **Do not** rearrange.
3. **Color convention:** Blue hardcoded hist / Red forecast input / Black intra-sheet formula / Green cross-tab link / Orange guidance / White-on-#1F4E79 title bar / Light-grey r182-style section bands. Per `mndy-model-design-conventions.md`.
4. **FY annual % rows:** FY-numerator / FY-denominator, never AVERAGE of quarterly %s. Per `feedback_fy_annual_ratios.md`.
5. **SUM vs algebraic at annual cols:** Per the `ALG_ROWS` / `SUM_ROWS` classification in step 6c. Pure data-link rows → SUM; derived rows → algebraic.
6. **Canalyst CF data:** Use quarterly rows 885–934, NOT the YTD section at 832–878.
7. **Audit gate:** Both `audit_errors.py` and `audit_formatting.py` must report 0 issues before the build is considered complete.

---

## Sample invocation

```
User: "Build me a 3-statement model for HUBS. Canalyst file is at Alt-Data\Finance\HUBS\Canalyst\HUBS_Canalyst.xlsx."

Agent:
  Stage 1 (orient):
    - Opens HUBS Canalyst, reads "HubSpot Inc, USD, FY end Dec, last reported Q1 26"
    - Finds IR press release URL
  Stage 2 (KPI):
    - Classifies: SaaS
    - Loads sector_kpis/saas.py defaults
    - Scans HUBS 10-K → confirms cohort metrics: "Total Customers", "Subscription Revenue per Customer"
    - CHECKPOINT 1: presents KPIs + initial assumptions → user confirms with minor tweak
  Stage 3 (guidance):
    - Pulls last 4 + current press releases → guide ranges
  Stage 4 (consensus):
    - VA login (using earnings-grid skill); scrapes KV + NMV/IS for HUBS_US
  Stage 5 (forecast):
    - Builds initial curves based on HUBS guide + SaaS sector defaults
    - CHECKPOINT 2: presents forecast → user adjusts Bull case
  Stage 6 (build):
    - Writes hubs_config.py + build_hubs_model.py
    - Runs build → HUBS_Model_May_26.xlsx
  Stage 7 (audit + brief):
    - audit_errors → 0
    - audit_formatting → 0
    - Writes HUBS_methodology.md
    - Opens the workbook
```

---

## Edge cases the agent must handle

| Case | Handling |
|---|---|
| Company doesn't guide NI | Leave r132 empty (per MNDY pattern). Note in methodology brief. |
| FX reporter | Pull spot-implied absolute alongside c/c growth %. See earnings-grid skill. |
| Canalyst file uses non-standard CF rows | `canalyst_row_overrides` dict in TickerConfig. Add detection heuristic for known variants. |
| VA doesn't cover the ticker | Surface "no VA coverage" message at Stage 4. Skip consensus rows; leave the methodology brief with that note. |
| VA covers some but not all metrics | Populate what's available, leave the rest empty with a comment. |
| Custom Consensus needed (post-print) | Apply VA Custom Consensus at `report_date - 1`. See VA_Consensus_Gathering_skill. |
| Sector not in library | Use the closest fit + open a TODO to add the sector to `sector_kpis/`. |
| Build script fails | Halt, surface the traceback, save the partial workbook with `_FAILED.xlsx` suffix. Do not silently overwrite. |
| Audits fail | Run them, report the count + first 10 issues, ask analyst whether to investigate or proceed. |

---

## Future extensions

- **Sector library growth:** semis, industrial, healthcare modules. Each new ticker that doesn't fit existing sectors → add a module.
- **`--auto` mode:** Skip both checkpoints for repeat builds (e.g., quarterly refresh of MNDY).
- **Methodology diff:** When refreshing a model post-print, show what changed in guidance + consensus + actuals + forecast since the last build.
- **Cross-ticker comp tables:** Generate Summary tab comp tables across multiple ticker builds.

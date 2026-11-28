# Validation-Phase Skill — drive an integrity-clean ticker to VALIDATED (evidence PASS)

This is the **post-integrity-0 closeout**: the repeatable process that takes a model from
"0 integrity FAIL" to "VALIDATED" (validate_ticker G0–G12 all green + adversarial critique ≥0.85 +
`produce_validation_evidence.py` PASS). Codified 2026-06-03/04 from the HUBS (0.90) + GTLB (0.91) runs.

Build-side process lives in `skills/3statement_orchestrator_agent.md` (Stages 0–7). Maintenance lives in
`quarterly_actuals_update_skill.md` + `forecast_rollover_skill.md`. THIS skill is the bridge between
"integrity-clean" and "validated".

## Precondition (do NOT start the validation phase until both hold)
1. `python audit_model_comprehensive.py <T>` = **0 FAIL** (integrity-clean; the FIRST gate).
2. `python audit_stage_sequence.py <T>` = **PASS** (G5c — every stage 1b→6 has a fresh PASS artifact, or a
   justified `stage_waivers` entry). If Stage 3 is MISSING, run it first (see Step 0) — the gate now BLOCKS it.

## Maintained models (SNOW, GTLB, any with `TimeAxis.manual_workbook_edits`)
- **Use `--skip-rebuild` on EVERY validate_ticker / produce_validation_evidence call. NEVER rebuild** — a
  rebuild wipes hand-slotted actuals (the builder aborts exit 3, but don't rely on it). G1b/G4/cp_signoffs are
  maintained-aware (config edits don't demand a rebuild). Fix forecast assumptions by editing the config
  (curves/half-beat) — they propagate to the audits without a rebuild; do NOT hand-edit the workbook cells
  unless absolutely necessary, and never touch the actuals rows.

## Step 0 — Stage 3 guidance (if missing)
If `audit_stage_sequence` shows Stage 3 MISSING: collect the guide-vs-actual record + run the helper.
- WebFetch the last ~5 quarterly PRs; build a guide-vs-actual table for revenue + non-GAAP op income (the
  guide GIVEN the prior quarter vs the ACTUAL). This grounds the archetype half-beat (Step 2).
- Save the latest PR's guidance text to `Finance/<T>/Models/raw_pr_<period>.txt`; run
  `python stage3_guidance.py <T> "<next-Q label>" --input <abs path>` → emits `<T>_stage3_check.json` (PASS).
  (Helper writes .md/.json artifacts only — it does NOT touch the workbook.)

## Step 1 — va_delta: grade EVERY FAIL (do not skim the count)
`python audit_va_consensus_delta.py <T>`
- If **FCF fails ~-50% across years** → the cons basis is PRE-SBC: set `fcf_basis='pre_sbc'` (model's post-SBC
  r197 ≈ cons − SBC). Cleared 6 HUBS FCF FAILs.
- A **profitability premium that `audit_archetype_compliance` PASSES** = the configured serial-beat half-beat
  (document + grade, don't "fix" by overriding the analyst calibration). Flag out-year compounding.
- A **tautological 0-FAIL on revenue** (rev = cons by construction) is a RED flag, not green — revenue must be
  Build-driven (M2/M2b PASS), not a cons copy. [[feedback_no_audit_exemption_for_target_defect]]

## Step 2 — archetype_forecast_consistency: recalibrate the half-beat from the REAL record
`python audit_archetype_forecast_consistency.py <T>`
- FY+1 op-margin / revenue must sit within the archetype-Base band (guide-mid + `empirical_half_beat`).
- If the model is BELOW archetype-Base for a serial beater: pull the **real guide-vs-actual beat history**
  (Step 0 table) and set `empirical_half_beat` to ~half the average beat — don't leave a free number.
  [[feedback_track_record_before_tune]]
- **Reinvestment-year exception** (named, transcript-evidenced): if mgmt is reinvesting the upside (raises
  revenue guide but holds margin guide; "reinvest the savings", "profitability troughs"), the op-margin
  half-beat is SUPPRESSED for that year (the beat flows to revenue/dollars, not margin %). GTLB FY27: op_margin
  half-beat 225→40bps, rev half-beat stays 180bps. This is a documented analytical position, NOT gate-dodging —
  it requires the transcript quote. A Base ABOVE cons needs strong evidence; a sandbag-beat track record IS that
  evidence (flag the name long); a reinvestment year holds margin AT cons. [[feedback_base_case_consensus_anchor]]

## Step 3 — assumption_sanity: verify at SOURCE
`python assumption_sanity_check_generic.py <T>`
- Share count: the model's diluted row is the NON-GAAP wtd-avg-diluted (EPS denominator); Canalyst's "diluted
  shares" may be the GAAP/cover-page count → a 3-6% divergence for a GAAP-loss/non-GAAP-profit name is expected
  (E5 is the primary check; verify model ties reported non-GAAP EPS at source).
- Buyback: verify the authorization at the 8-K. Model only the COMMITTED buyback (don't assume renewal); if that
  puts EPS below cons, document it as conservative + upside-if-renewed. [[project_hubs_validation...]]
- D&A: a hist D&A ≈ 0 means the company bundles D&A in opex on the IS (only in the CF) — a small forecast D&A is
  fine (va_delta checks the EBITDA).

## Step 4 — reported_nongaap E5 anchors
`python audit_hist_nongaap_reconciliation.py <T>` = 0 FAIL. Populate `reported_nongaap` from the 8-Ks so Adj
EBIT/NI tie reported (<~0.02%).

## Step 5 — methodology resync (and HUNT the prose stragglers)
`python render_methodology.py <T>` (writes `_auto.md`) → update the live `<T>_methodology.md` →
`python audit_methodology_freshness.py <T>` = **0 drift**.
- **The freshness audit checks the NI/forecast TABLES, NOT the prose.** Drift stragglers ALWAYS hide in:
  the WARN-grading table, the EPS-decomposition prose, the LT-margin narrative, the DCF headline ($X vs $Y spot),
  the WACC prose, and the share-walk. **Grep the doc for the OLD numbers** and fix each. (GTLB: found stale
  "OI margin +150bps / above cons", "$0.85 EPS", "42% LT margin", "$59 DCF", "9.4% WACC" — all missed by the
  freshness audit.) [[feedback_methodology_drift]]

## Step 6 — CP sign-offs (GENUINE review, not baselines)
`python render_cp_signoffs.py <T> --overwrite` (writes CP1/CP2/visual baselines with PENDING verdicts) → then
COMPLETE each with cited evidence + an APPROVED/CLEAN verdict. The gate (`audit_cp_signoffs`) only checks
freshness+presence, but per [[feedback_signoffs_require_actual_inspection]] a sign-off must reflect real
inspection: cite specific observed values + gate results. Visual inspection = actually scan every tab for error
cells (openpyxl, all 7 tabs CLEAN) — don't just re-render a stale-clearing baseline.

## Step 7 — adversarial critique (Sonnet, sequential, NO anchoring) → iterate to clean ≥0.85
- Spawn ONE critique agent (`model: sonnet`), point it at `templates/critique_prompt.md` + the materials +
  the audit suite. Adversarial framing ("find what's wrong"); do NOT cite a prior score, do NOT pre-list fixes,
  do NOT put your rationalization in the prompt. [[feedback_always_truthful]] [[feedback_critique_agents_on_sonnet]]
- Save the report to `critiques/<T>_<YYYY-MM-DD>.md` (must contain `Trust score: 0.XX`).
- FIX the defects it finds (most are methodology prose; the model numbers are usually sound). Re-critique only
  after fixing real defects — this is iterate-to-clean, NOT verdict-shopping ([[feedback_never_give_up]]). The
  Verifier (G12c) parses "metric FYxx +X%" from the critique FILE — quote CORRECT live values, not stale ones.
- Threshold: **trust ≥0.85** AND all mechanical gates 0 FAIL.

## Step 8 — validate + produce evidence
- `python validate_ticker.py <T> --skip-rebuild` → G0–G12 all PASS (G12 reads the critique; G12c Verifier 0
  MISMATCH; G5c sequential PASS).
- `python produce_validation_evidence.py <T> --skip-rebuild --trust-score 0.NN --claim "<one line>"` →
  `pass_status: PASS`, `hard_fails: 0`. This is the ONLY artifact that authorizes a "validated" claim
  ([[feedback_no_readiness_claim_without_running_checks]]; the persona-gate hook requires it).

## Done criterion
`<T>_validation_evidence.json` `pass_status: PASS` + `hard_fails: 0` + fresh (<5min). Not before.
A subset of audits passing is NOT "validated".

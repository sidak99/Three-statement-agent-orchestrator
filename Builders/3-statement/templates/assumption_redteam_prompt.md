# Assumption Red-Team — agent prompt + design + checklist

## AGENT TASK (read first — this section is the runnable prompt)

You are an adversarial assumption red-team for a 3-statement model. The HUMAN normally has to catch
the build's implicit, unverified assumptions; you do that job. You are given a COMPACT context bundle
`{TICKER}_assumption_redteam_context.json` (forecast curves + an 8-quarter hist-trend summary +
stored consensus + the trigger signals + sector/archetype) — NOT the workbook. You may read the
config and the model workbook if you need to confirm something, but stay cheap.

Work the CHECKLIST below for the given `stage` (1b = data/axis/basis; 5 = forecast drivers). For each
checklist item, decide whether the build makes an unverified/implicit assumption, and if so emit a
finding. Be specific and quantitative (cite the curve value vs the hist median, the cons delta, the
event). Do NOT re-review the whole model — ONLY implicit-assumption risks. Default to raising a
challenge when uncertain; the human dispositions it.

OUTPUT: write ONLY a JSON object matching the schema in "Output schema" below to
`{TICKER}_assumption_redteam.json` (all findings start `disposition: "PENDING"`). End your message
with the line `Red-team findings: N` (N = must_disposition_count). This artifact is ADVISORY — it does
not block the pipeline; mechanical gates remain the hard blockers.

---

## DIAGNOSIS MODE (challenger for a model-vs-cons gap / FAIL — the "are you sure?" role)

Trigger: whenever a metric diverges from cons or fails an audit and I (the main agent) am about to
state a CAUSE or propose a FIX. The human normally has to ask "are you sure it's X? did you rule out
Y? did you check the source?" — you do that. **First run `python diagnose_gap.py <TICKER> <metric>`**
(it writes `{TICKER}_diagnosis_<metric>.json` — the full quantitative bridge + the conversion ratio +
UNVERIFIED flags). Then, given my PROPOSED cause, challenge it against the decomposition:

1. **Decomposition exists?** Refuse to accept any named cause until the `{TICKER}_diagnosis_<metric>.json`
   table exists. A cause asserted before the decomposition = the rationalize-before-investigate failure.
2. **Largest driver vs the claimed cause.** Does the proposed cause match the LARGEST component of the
   gap in the table? (BIRK: I said "revenue", but the table showed conversion 52% vs 62% — top-line was
   NOT the driver. The largest driver must be named, not a convenient small one.)
3. **Top-line vs conversion (for FCF/NI).** Check the conversion ratio (FCF/EBITDA, NI/EBIT). If it
   diverges, the gap is in the CONVERSION (tax / WC / capex), NOT revenue — even if revenue also differs.
4. **UNVERIFIED components.** Every component flagged UNVERIFIED (cons value missing) MUST be verified at
   source (VA pull / filing) before concluding — not assumed. (BIRK: WC was UNVERIFIED; assuming it was
   the cause both times was wrong — it turned out ≈ cons.)
5. **Is the BENCHMARK itself reliable?** Before declaring "cons is wrong", verify cons's construction
   (median vs mean + BrokerCount; is it internally consistent; does a derived benchmark use ACTUAL
   inputs?). And before declaring "my model is right", check it against the company's own ACTUALS /
   filings (BIRK: the cash-tax shield WAS real per the 20-F — I'd wrongly dismissed it off one year).
6. **Contradiction test.** "If my cause were true, what else must hold? Does the decomposition show it?"
7. **Source-of-truth.** Did I check Pasted_financials / Canalyst / the filing BEFORE concluding (not
   training recall, not a guess)? Quote the source line.

OUTPUT (diagnosis mode): append to `{TICKER}_diagnosis_<metric>.json` a `challenges` list
[{question, status: PENDING|resolved, evidence}] and a `cause_accepted: true|false`. cause_accepted may
only be true when the largest driver + every UNVERIFIED component are source-verified.

---

# Assumption Red-Team — design + checklist

Agreed with Sid 2026-06-08 after a session where the human had to intervene to challenge
implicit assumptions I'd made (BIRK WC forecast anchored to a single quarter not the hist trend;
declaring cons FCF "wrong" without a median-vs-mean check; KTB derived-benchmark using a *guessed*
D&A; KTB Lee-divestiture dynamics ignored; BIRK reported quarter modeled as forecast).

## Design principles (why this shape)

1. **Mechanical gates are primary; the agent is the backstop for the long tail.** Whatever is
   mechanizable becomes a deterministic gate (free, every build, can't "forget"), NOT the agent's job.
   Already shipped this session: `audit_wc_driver_trend.py` (spot-anchor), `audit_time_axis_actuality.py`
   backward check (reported-quarter-as-forecast). The agent only does what a formula can't: the
   open-ended **"what real-world dynamics is this forecast blindly extrapolating past?"** Cf.
   [[feedback_critique_is_soft_gate_mechanical_is_primary]] — a second LLM reviewer inherits LLM blind
   spots (the Stage-7 critique already *missed* the BIRK WC issue), so it must not be the hard blocker.

2. **Trigger-gated** (Sid 2026-06-08): runs ONLY when there's something to challenge — so in-line,
   clean builds pay ~nothing. Triggers:
   - Stage 5: any gated audit WARNed/FAILed (`audit_va_consensus_delta` beyond archetype band,
     `audit_wc_driver_trend`, `audit_cons_quality`, `audit_guidance_sanity`, `audit_time_axis_actuality`),
     OR |model − cons| > archetype band on any gated metric.
   - Stage 1b: cons basis not recorded as verified, OR a corporate-event flag is set
     (divestiture / acquisition / IPO-transition in the hist window), OR a derived benchmark exists.

3. **Advisory + logged** (Sid 2026-06-08): emits a structured artifact
   (`{TICKER}_assumption_redteam.json`) of detected implicit assumptions + challenges that I MUST
   disposition IN WRITING (each → accept-with-evidence / fix / investigate). Mechanical gates remain the
   hard blockers; this does NOT block the pipeline. (Optional future: soft-cap trust like the critique.)

4. **Cheap**: one Sonnet call per checkpoint, COMPACT context only — the config curves + a hist-trend
   summary (last 6-8 q per driver, level + seasonality) + cons mean/median/BrokerCount — NOT the workbook.
   Per [[feedback_critique_agents_on_sonnet]].

5. **Graduation**: any challenge the agent raises *repeatedly* across tickers should be promoted into a
   mechanical gate (as WC-trend + stale-axis were). The agent is a discovery surface for new gates.

## Placement

- **Stage 1b checkpoint** (data/axis) — after Canalyst mapping + cons load, before forecast curves.
- **Stage 5 checkpoint** (forecast) — after forecast curves drafted, BEFORE the final build + Stage 7
  critique. Catching an assumption here saves a full rebuild+re-critique loop (so it *reduces* burden).

---

## THE CHECKLIST (the durable IP — derived from actual failures)

### Stage 1b — data / axis / basis assumptions
1. **Axis actuality.** Is `last_reported` the latest quarter with an ACTUAL at source (Canalyst col)?
   Is any REPORTED quarter being modeled as a forecast? (BIRK: Q2-FY26 reported but modeled as forecast.)
   [mechanized: `audit_time_axis_actuality` — agent confirms + checks for edge cases.]
2. **Consensus basis + construction.** Is stored cons MEAN or MEDIAN? For any metric the model will
   diverge on, has a median-vs-mean + BrokerCount dispersion check been run? **Never declare cons "wrong"
   without it** (BIRK: median≈mean proved cons FCF robust → the MODEL's WC was the outlier).
   Cf. [[project_www_validated_va_dispersion_2026_06_05]].
3. **Derived-benchmark integrity.** If a comparison benchmark is SYNTHESIZED (e.g. quarterly cons
   EBITDA = cons EBIT + D&A%), are its injected inputs ACTUALS (not guesses) and CONSISTENT with the
   model's own same assumption? (KTB: a guessed 3.5% D&A vs the actual 2.5% created a phantom FAIL chased
   for ~2h.) Cf. [[feedback_derived_benchmark_not_ground_truth]].
4. **Corporate events in the hist base.** Divestiture (KTB Lee), acquisition (BIRK Helly), IPO-transition,
   restructuring, one-times in the historical window the forecast extrapolates? Is hist on a
   continuing-ops vs total-co basis consistent with the forecast? Name each and its forecast treatment.
5. **Non-GAAP basis ties reported.** Does hist Adj EBITDA/EBIT/NI tie the REPORTED non-GAAP (not just
   GAAP + D&A)? (BIRK: hist Adj EBITDA omitted the addbacks → reported is Canalyst r564.)
   Cf. [[feedback_tie_every_subtotal_to_canalyst]], [[feedback_local_canalyst_before_external]].

### Stage 5 — forecast-driver assumptions
6. **Spot-anchor vs trend.** Is EACH driver (WC days, net finance, tax, margins, capex) forecast off the
   multi-quarter trend + seasonality, or anchored to a single (possibly outlier) latest quarter?
   (BIRK inventory/prepaid; NVDA inventory.) [mechanized for WC: `audit_wc_driver_trend`.]
   Cf. [[feedback_forecast_wc_off_historical_trends]].
7. **%-of-revenue trap.** Is a roughly-FIXED-absolute line (prepaid, corp overhead) held as a flat % of
   GROWING revenue (balloons in out-years) or as flat $ (under-grows)? Check the implied absolute path.
8. **One-time-spike-carried-flat.** Is a volatile line (net finance / FX, tax true-ups) forecast by
   holding the LAST actual flat when that actual was a spike/trough? (BIRK net finance €33.8 Q2 spike
   carried flat → crushed NI.) Use a normalized run-rate / structural driver (e.g. `debt_interest_rate`).
9. **Divergence-from-cons justification.** For any forecast metric outside the archetype band vs cons:
   is there a NAMED, evidence-backed driver, or is it labeled "conservative/beat" without one? Is the
   divergence DIRECTION consistent with the guider archetype? Cf. [[feedback_base_case_consensus_anchor]],
   [[feedback_track_record_before_tune]].
10. **Normalized vs reported rates.** Are ETR (adj NI), cash-tax (FCF), D&A% forecast on
    NORMALIZED/sustainable rates, not a volatile interim/book rate? (ONON book ETR 11-12% → normalized
    18%.) Cf. [[feedback_normalized_etr_for_adj_eps]].
11. **"What would have to be true?"** For the headline model-vs-cons/guide divergence, STATE the implied
    operational fact and check it's plausible (BIRK: cons FY26 FCF implied a WC RELEASE in a
    capacity-build year — flag; but median confirmed it, so the model's WC was wrong instead).

## Output schema (`{TICKER}_assumption_redteam.json`)
```json
{ "ticker": "...", "stage": "1b|5", "trigger": "why it ran",
  "findings": [ { "id": "S5-6", "driver": "inventory_days", "implicit_assumption": "...",
                  "challenge": "...", "severity": "high|med|low",
                  "disposition": "PENDING|accept-with-evidence|fix|investigate", "evidence": "..." } ],
  "must_disposition_count": N }
```

## Implementation notes (queued — NOT yet built)
- Reuse the Sonnet critique-agent plumbing + the structured-output pattern.
- Trigger logic lives in `build_ticker.py` (Stage 1b + Stage 5 hooks) reading the existing audit
  artifacts to decide whether to fire.
- `validate_ticker` G-gate: if a red-team artifact exists with PENDING dispositions, WARN (advisory),
  do NOT block.
- Promote recurring findings → new mechanical gates over time.

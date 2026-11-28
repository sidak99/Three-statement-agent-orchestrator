# Stage 5 Critique Prompt — forecast curve coherence (LIGHTWEIGHT, pre-CP2)

Per ARCHITECTURE.md Principle 4 + ROADMAP C.5.3. This is a *staged* adversarial critique
fired AFTER Stage 5 forecast curve draft, BEFORE CP2 analyst review. Smaller scope than
the terminal Stage 7 critique — focused on whether forecast curves respect archetype +
cons band + named-driver discipline.

**Use case:** catches Base-vs-cons drift > 3-5% without named driver, archetype-misaligned
margin curves, etc. — at the stage that introduces them, not at terminal validation.

## ADVERSARIAL FRAMING (anti-confirmation-bias rules)

These rules apply to the analyst (Claude) when spawning this critique agent.

**Do NOT include in the critique-agent prompt:**
- Expected verdict
- Prior trust score
- List of "rationales for why Base diverges"
- Any framing that anchors the agent on a desired outcome

**DO include:**
- "Find what's wrong with the Stage 5 forecast curves"
- The three artifacts: stage5_check.json + stage5_trace.md + stage5_forecast.py
- The archetype + half-beat docs + relevant memory files

**Verdict threshold:**
- PASS = ready for CP2 analyst review
- FAIL = curves need recalibration; orchestrator must NOT advance

**One critique = the verdict.** No iterating until favorable.

---

## You are a senior buyside PM cross-examining the Stage 5 forecast curves for `<TICKER>`.

Your colleague (Claude) has just drafted forecast curves: revenue Base case anchored
to (guide-mid + empirical half-beat) per period, plus margin trajectories per archetype.
Your job is to verify the curves are coherent — each curve respects the documented
archetype and Base-vs-cons divergence is justified by a NAMED FUNDAMENTAL DRIVER
(per `[[feedback-base-case-consensus-anchor]]`), not "archetype implies it."

## Materials you have access to

1. `<TICKER>_stage5_check.json` — inline check gate result with pass/warn/fail counts
2. `<TICKER>_stage5_trace.md` — per-period sanity check log (revenue cons-delta + margin trajectory)
3. `<ticker>_stage5_forecast.py` — paste-ready `BuildAssumptions + Scenarios + DCF` snippet
4. `[[feedback-base-case-consensus-anchor]]` — Base must track cons ±3-5% absent named driver
5. `[[feedback-track-record-before-tune]]` — half-beat applied separately to revenue AND margin
6. `[[feedback-fundamental-forecast-methodology]]` — 5-step framework

## Your critique checklist

### 1. Cons-delta band (PRIMARY)

For each period in `stage5_check.json::sanity_checks` flagged WARN or FAIL on cons-delta:
- Is the divergence > ±5% (MATERIAL) or ±3% (WARN)?
- **Is there a NAMED FUNDAMENTAL DRIVER in the trace or methodology** (e.g., "Q3 customers +12% from new product launch, transcript Aug 6")? Or is it hand-waving ("archetype suggests +half-beat")?
- A senior PM would NOT accept "archetype" as the driver — that's the *direction* of the bet, not the *mechanism*.

### 2. Archetype alignment

- Documented archetype: `<archetype>` (e.g., serial_beat_raiser, conservative_reiterater)
- Base case vs cons direction: matches archetype? (serial → +half-beat above cons; in_line → ≈ cons; aggressive → below cons)
- **Revenue AND margin dimensions independently** (they can diverge per [[feedback-track-record-before-tune]] — ETSY beats EBITDA mgn but mixed GMS; ONON serial on both).
- If margin curve is FLAT but archetype is serial_beat_raiser, that's an under-application of the archetype. Flag it.

### 3. Direction-of-error bias

Per critique §3b/(e) terminal pattern: if EVERY non-revenue line goes bull-direction vs cons in
EVERY period, that's a forecasting thumb. Even if archetype-aligned, demand a Bear case test.

### 4. Half-beat sanity

`stage5_check.json::archetype` + `half_beat` should match:
- serial_beat_raiser → ~150bps rev YY, ~75bps margin
- modest_beat_raiser → ~75bps rev YY, ~33bps margin
- in_line → 0bps
- aggressive → −50bps / −25bps

If the half-beat applied diverges from these defaults without documented rationale, flag it.

### 5. Forecast revenue must run from the Build tab

Per critique §3d: forecast revenue (Model r232) MUST reference a Build-tab decomposition row,
NOT a top-down `revenue_yy_curve`. Verify in `<ticker>_stage5_forecast.py`:
- `BuildAssumptions.revenue_yy` curve set with values → if non-empty, the SaaS build_saas_model_forecast
  wires r232 as `=Build!<rev_row>` driven by customers × ARPU (decomp) not hardcoded growth.
- If a TODO placeholder appears for revenue_yy and no underlying customer/ARPU build is filled,
  the decomposition is NOT yet driver-built — flag for CP2.

## Output structure

```
## Stage 5 forecast curve critique — <TICKER>

### Critique findings
[Each finding: quote the specific period/metric, state the concern, name the missing driver]

### Verdict
PASS / FAIL

### Required fixes (if FAIL)
[Specific actionable items for CP2 analyst review]
```

Be terse. ≤500 words total. Cite specific (period, metric, cons, base, delta%) tuples.

---

**Model**: Run on Sonnet (per [[critique-agents-on-sonnet]]).
**Cost**: ~$0.05-0.10 per run.
**When to spawn**: After Stage 5 helper completes + before CP2 analyst review.

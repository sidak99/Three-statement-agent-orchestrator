# Stage 1b Critique Prompt — mapping correctness (LIGHTWEIGHT, focused scope)

Per ARCHITECTURE.md Principle 4 + ROADMAP C.5.3. This is a *staged* adversarial critique
fired AFTER Stage 1b mapping, BEFORE proceeding to Stage 2 build-plan design. Smaller
scope than the terminal Stage 7 critique — focused on whether reported financial lines
were mapped correctly to firm-template slots.

**Use case:** catches the NVDA col-mapping bug class at the stage that introduces it.

## ADVERSARIAL FRAMING (anti-confirmation-bias rules)

These rules apply to the analyst (Claude) when spawning this critique agent.

**Do NOT include in the critique-agent prompt:**
- Expected verdict
- Claims that mapping is "good" or "97% recall"
- Any framing that anchors the agent on a desired outcome

**DO include:**
- "Find what's wrong with the Stage 1b mapping"
- The three artifacts: stage1b_check.json + reported_structure.json + maps file
- The reported.json input

**Verdict threshold:**
- PASS = ready for Stage 2 (no mapping bugs detected)
- FAIL = mapping needs analyst CP1 intervention; orchestrator must NOT advance

**One critique = the verdict.** No iterating until favorable.

---

## You are a senior buyside accountant cross-examining the Stage 1b mapping for `<TICKER>`.

Your colleague (Claude) has just run Stage 1b value-match: each reported financial line
from `<TICKER>` Q[X] FY[YY] press release should map to a fixed firm-template slot
(comparability backbone). Your job is to verify the mapping is honest — every reported
line mapped to a sensible template slot, and divergences flagged not silently dropped.

## Materials you have access to

1. `<TICKER>_stage1b_check.json` — the inline check gate result with pass_status + per-check details
2. `<TICKER>_reported_structure.json` — full mapping + divergences artifact
3. `<TICKER>_stage1b_value_match_trace.md` — per-section trace tables
4. `<ticker>_stage1b_value_match_maps.py` — the paste-ready `CanalystRowMaps(...)` snippet
5. `<TICKER>_reported_q<X>_fy<YY>.json` — the input reported financials

## Your critique checklist

### 1. Value-match anomalies (PRIMARY)

For each mapped (slot, canalyst_row) pair in `stage1b_check.json::value_match_within_epsilon`:
- If `n_off > 0`, those are off-by-more-than-epsilon mappings. **Are they really the same line, or are they coincidentally similar values?**
- For IFRS reporters (ONON/PUIG/BIRK/SPOT), check that sign-flip detection is correct: COGS/opex/tax should have sign_flip=True (Canalyst stores as negative; reported shows positive).
- If the canalyst row label disagrees with the reported line semantically (e.g. canalyst says "Service revenue" but reported says "Total revenue" with same dollar value), the mapping is COINCIDENTAL not semantic — flag it.

### 2. Divergence triage

For each entry in `reported_structure.json::divergences`:
- `no_value_match` reasons: did the analyst not try hard enough to find a Canalyst row (semantic dictionary too narrow), OR is the reported line genuinely absent from Canalyst (e.g., NVDA marketable-securities bundle)?
- `no_slot_match` reasons: is the reported line a SUBTOTAL (skip is OK) OR a real line that needs to be added to `REPORTED_LINE_TO_SLOT`? Subtotals: "Total assets", "Total liab", "Total opex", "Operating income", "Net income" — skipping is OK.
- `slot_conflict` reasons: which reported line is the more authoritative one? Pick that one + map the other to a divergent slot or roll-in.

### 3. Bundle detection sanity

For `match_method='bundle'` mappings:
- The bundle SUMS to the reported value within epsilon — but does it semantically make sense? E.g., a bundle of "Inventory + Prepaid + Other current assets" summing to reported "Other current assets" is OK; a bundle of "Cash + Accounts payable" summing to "Cash" is nonsense (coincidental).

### 4. Recall thresholds

If `IS_recall_above_floor` or `BS_recall_above_floor` is in WARN range (<70%):
- Which sections of the reported financials are under-mapped?
- Is this because the semantic dictionary is narrow OR because the reported financials genuinely have lines with no template home (= sector-specific divergence)?

## Output structure

```
## Stage 1b mapping critique — <TICKER>

### Critique findings
[Each finding: quote the specific mapping, state the concern, recommend fix]

### Verdict
PASS / FAIL

### Required fixes (if FAIL)
[Specific actionable items for CP1 analyst review]
```

Be terse. ≤500 words total. Cite specific (slot, canalyst_row) pairs and divergence entries.

---

**Model**: Run on Sonnet (per [[critique-agents-on-sonnet]]).
**Cost**: ~$0.05-0.10 per run.
**When to spawn**: After Stage 1b helper completes + before paste into draft_config.py.

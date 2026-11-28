# 3-Statement Orchestrator — Architecture & Migration Path

**Written 2026-05-26** in response to: "what's the most effective way to build a comprehensive 3-statement model from Canalyst data + my template, for any ticker across any sector — is our approach the best?"

**Short answer**: The current approach is good for the SaaS/consumer/e-commerce cluster but the *derived-row semantics* are hardcoded to consumer/SaaS accounting conventions. NVDA (first Semis ticker) proved this — it surfaced 7+ bugs that 8 prior tickers never hit. The fix is NOT to rebuild the structure around reported financials — it is to keep the fixed template as the comparability backbone and make the **derived-row semantics + line-mapping sector-aware**.

**Design principle (set by Sid 2026-05-26)**: *Comparability matters most. Faithful per-company structure only where it genuinely diverges.* The template (`Model_Template_May_26.xlsx`) IS the comparability backbone — follow its fixed rows wherever possible; diverge into company-specific structure only where a reported line has no honest template home, and even then map it to the nearest slot + flag the divergence.

---

## 1. Current architecture (as-built, 2026-05-26)

```
Stage 0a  intake folder
Stage 0b  deep-dive research → research_data.json
Stage 1   Canalyst metadata + sector classification → Identity, TimeAxis
Stage 1b  value-match reported lines → CanalystRowMaps  (+ keyword-library fallback)
Stage 2   BuildTabPlan (sector-specific sections)
Stage 3   guidance extraction → GuidanceData
Stage 4   VA consensus scrape → ConsensusData
Stage 5   forecast curves + DCF + Scenarios → BuildAssumptions
Stage 6   build workbook (firm template + Build tab + Model wiring)
Stage 7   audit pipeline + adversarial critique → trust score
```

- **Config-driven**: one `TickerConfig` per ticker; generic schema in code, ticker values in config (no `if ticker ==` hardcodes outside config_examples).
- **Fixed firm template**: consumer_brand row layout (r1-r340) is the substrate; sector modules bolt on.
- **Gates**: `validate_ticker.py` (G1-G12) + adversarial critique (trust ≥0.85) + persona-gate Layer 1 (keyword-claim hook) + Layer 2 (data-coverage + Open Items grading + critique §3c anti-rationalization).

**What works**: config-driven generality within a sector family; mechanical gates catching errors; the stage decomposition mirrors a real analyst's workflow; human checkpoints (CP1/CP2) at the right places.

---

## 2. Diagnosis — three structural weaknesses

### 2.1 Template-coupling (the core weakness)

The firm template's fixed rows encode SaaS/consumer accounting conventions:
- `r70 Adj EBITDA = r10 - r59 + r61 + r159` — adds SBC back (SaaS/consumer convention). Wrong for Semis where cons excludes SBC.
- `r125 Adj NI = r123 × (1 - r124)` where r123 includes r245 (other income) — pulls NVDA's $15.9B non-recurring equity gain into "Adj" NI. Cons excludes it.
- `validation_rows` default to MNDY-specific Pasted_financials rows (142/365/367).
- `period_to_col_letter` hardcoded to a HUBS anchor (FY26 → BM); NVDA's anchor is -1 off.

Every one of these is a template-coupling failure. Patching per-sector is **O(sectors × conventions)** — it does not converge. Healthcare (PMPM × member-months, MLR, medical-claims-liability IBNR) and Industrial (ASC 606 contract assets ≠ AR, backlog/book-to-bill, pension mark-to-market) will break the template harder than Semis did.

### 2.2 Errors surface too late

The NVDA col-mapping bug should have failed at Stage 4 (cons load). It surfaced at Stage 7 critique. Stages hand off without verifying their own output. One late critique = expensive rework + the temptation to rationalize ("definitional gap", "not blocking") rather than fix.

### 2.3 Single-agent judgment with one late check

A single builder agent runs all stages, so its blind spots propagate until the critique — which the builder spawns, once, at the end. The persona-gate + Layer 2 (this session) patch this, but the structural fix is **adversarial verification at every stage, not just terminally**.

---

## 3. Target architecture (four principles, priority order)

### Principle 1 — Sector-semantics registry (the biggest lever)

Keep the fixed template rows (comparability backbone). The bug class this session was NOT "wrong rows" — it was "derived-row SEMANTICS hardcoded to consumer/SaaS conventions." The r70 (EBITDA SBC add-back), r125 (Adj NI non-recurring inclusion), and validation_rows fixes should NOT be code branches. They are **declarative entries** in a sector-semantics table:

```
SECTOR_SEMANTICS = {
  'Semis': {
    'adj_ebitda':  {'add_back_sbc': False, 'formula': 'op_income + d_and_a'},
    'adj_ni':      {'exclude_non_recurring': True, 'non_recurring_lines': ['gains_on_equity_securities']},
    'validation_rows': {'gaap_op_income': '<derived from reported structure>', ...},
  },
  'Healthcare': {
    'adj_ebitda':  {...},
    'premium_revenue': {'formula': 'pmpm * member_months'},
    'mlr':         {'formula': 'medical_costs / premium_revenue', 'target_band': [0.81, 0.83]},
  },
  ...
}
```

Adding a sector = adding a registry entry + a sector KPI module, not editing the build script. This is the difference between "works for 4 sectors with patching" and "works for any sector." Critically, the DISPLAY ROWS stay identical across sectors (comparability preserved) — only the *computation convention* per derived row varies.

### Principle 2 — Value-match mapping + explicit divergence handling

Stage 1b value-match fits each company's reported lines onto the FIXED template slots (comparability). The discipline:
- Map every reported line to its template slot by value-match + sector semantic dictionary.
- Where a reported line has a clean template home → map it (the common case).
- Where a reported line genuinely diverges (no honest template slot — e.g., NVDA marketable-securities bundle, Healthcare medical-claims-liability IBNR, Industrial contract-assets ≠ AR) → map to the NEAREST slot for comparability AND emit a `divergence_flag` in the trace so CP1 review sees it. Never silently force-fit; never silently drop.
- Persist `<TICKER>_reported_structure.json` as the audit trail of what mapped cleanly vs what diverged. This is a *verification artifact*, NOT a replacement structural spine — the template remains primary.

This keeps comparability first (every ticker uses the same rows) while handling genuine per-company divergence honestly (flagged, not hidden).

### Principle 3 — Verification-first gates per stage

Each stage emits a checkable artifact + runs its own mini-audit before handoff. The orchestrator refuses to advance if a stage's check fails. Examples:
- Stage 1b → `<TICKER>_stage1b_check.json`: every mapped row value-matches reported within ε; BS skeleton ties.
- Stage 4 → cons coverage check (the `audit_data_coverage.py` gate built this session — move it inline, fire at Stage 4 not Stage 7).
- Stage 5 → cons-delta band check + archetype compliance, before CP2.
- Stage 6 → BS-tie + CF-tie checks immediately post-build.

The gate primitives already exist (data-coverage, persona-gate, critique §3c). The change is **firing them at the stage that introduces the error**, not terminally.

### Principle 4 — Staged independent critique + targeted parallelism

- **Staged critique**: spawn a lightweight adversarial critique after Stage 1b (mapping correctness) and Stage 5 (forecast logic), not only at Stage 7. Cheap; catches cascades early.
- **Targeted parallelism, NOT a swarm**: the spine is inherently sequential (can't forecast before cons exist; can't build before mapping). Parallelize *within* stages — e.g., Stage 0b/3/4 can scrape consensus + pull guidance + read filings concurrently. Do **not** fragment the pipeline into a coordination-heavy agent swarm; more agents without fixing template-coupling just parallelizes the same errors.

---

## 4. Why NOT a full multi-agent swarm

The instinct to answer "system of agents" with "more agents" is wrong here. The bottleneck is **hardcoded derived-row semantics + late verification**, not agent count or throughput. A swarm adds:
- Coordination overhead + handoff-error surface
- Harder debugging (which agent introduced the bug?)
- No fix for the core derived-row-semantics problem

The one place independent agents genuinely help is **adversarial verification** (the critique agent) — and the lesson from this session is to use it *more often + earlier*, not to parallelize the building.

---

## 5. Migration path (incremental, non-destructive)

This does NOT touch the template rows (comparability backbone stays fixed). It moves the derived-row *semantics* + line-mapping into a sector-parameterized layer, one step at a time. Each step is independently shippable + testable on existing tickers.

| Step | Change | Risk | Validates on |
|---|---|---|---|
| M1 | Persist `<TICKER>_reported_structure.json` from Stage 1b as a VERIFICATION ARTIFACT (what mapped cleanly vs diverged) + `divergence_flag` in trace. Template stays primary. | low — additive | NVDA, then re-run for 8 prior tickers |
| M2 | Build `SECTOR_SEMANTICS` registry; move r70/r125/validation_rows fixes from code branches → registry entries. DISPLAY ROWS unchanged — only the per-row computation convention varies by sector. | medium — touches build script | NVDA + HUBS regression (rows must stay identical) |
| M3 | Make the derived-row FORMULAS (EBITDA SBC add-back, Adj NI non-recurring exclusion, validation_rows) read from the registry instead of hardcoded arithmetic. Same template rows, sector-aware formulas. | medium — core change | HUBS (rows + values must not regress) + NVDA |
| M4 | Move `audit_data_coverage` + BS-tie + cons-band checks INLINE (fire at the stage that introduces them) | low — reuses existing gates | all tickers |
| M5 | Add staged critique hooks after Stage 1b + Stage 5 | low — additive | NVDA |
| M6 | Parallelize Stage 0b/3/4 scrapes (concurrent WebFetch + Playwright + filings read) | low — perf only | any ticker |

**Note vs original framing**: an earlier draft of this doc proposed making reported financials the *structural spine* (template as renderer). Sid corrected: comparability matters most, so the template stays primary. M1-M3 are therefore LESS invasive than first proposed — the fixed rows never move; only the derived-row computation + mapping become sector-parameterized. `reported_structure.json` is a verification/divergence-audit artifact, not a replacement spine.

**Sequencing vs the ticker roadmap**: M1 + M4 can happen alongside Phase B (system fixes) — they ARE several of the Phase B fixes, framed architecturally. M2 + M3 are the registry rebuild; best done AFTER NVDA closes out (passing Semis ticker to regression-test against) and BEFORE Wave 2 new sectors (so UNH/GEV don't re-discover the same semantics bugs). M5 + M6 are opportunistic.

**Recommended insertion point**: after Phase C (re-verify prior tickers), before Phase D (Wave 3). Rationale: M2/M3 need a stable regression baseline (the re-verified prior tickers) to prove the registry-driven derived rows produce IDENTICAL output to the current hardcoded formulas for SaaS/consumer (comparability preserved), then extend cleanly to Semis/Healthcare/Industrial.

---

## 6. Resolved + open questions

1. **Comparability vs fidelity** — RESOLVED 2026-05-26 (Sid): comparability matters most; faithful per-company structure only where it genuinely diverges. The template is the comparability backbone — follow it where possible; flag divergence, don't hide or force-fit. This is why the architecture keeps the fixed template primary and only parameterizes the semantics layer.
2. **Template ownership**: is the firm template (Model_Template_May_26.xlsx) itself editable to make derived-row formulas sector-parameterized in-sheet, or should sector semantics live only in the build script that writes formulas into the fixed template? (Recommend: build-script-side registry writing into fixed template cells — keeps the template file itself sector-neutral.)
3. **Migration appetite**: do M2/M3 now (slower Wave 2/3 but cleaner), or push Wave 3 first on the current per-sector-patching approach and migrate later? (Recommend: M2/M3 after Phase C, before Phase D — per the sequencing above.)

---

## 7. Bottom line

- Current approach: solid pipeline + correct instinct to keep a fixed comparability template. Real weakness = derived-row semantics hardcoded to consumer/SaaS conventions + terminal verification.
- Highest-leverage single change: **a sector-semantics registry** — keep the fixed template rows (comparability), make each derived row's *computation convention* sector-parameterized. Value-match maps reported lines onto the fixed slots + flags genuine divergence.
- Do NOT rebuild the structure around reported financials (would sacrifice comparability). Do NOT build a full agent swarm. DO add a sector-semantics registry + staged adversarial critique + inline per-stage gates.
- Migration is incremental (M1-M6), non-destructive, template rows never move, and regression-tested so SaaS/consumer output stays identical at each step.

Tracked as task #93. Cross-refs: [[project-3stmt-orchestrator]], [[project-phase5-sector-expansion-2026-05-26]], [[project-persona-gate-layer2-2026-05-26]], [[feedback-generic-sector-agnostic-design]].

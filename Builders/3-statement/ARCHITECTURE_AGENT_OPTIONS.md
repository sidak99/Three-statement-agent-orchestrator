# Agent Architecture Options — one-page comparison

**Question**: which agent topology catches today's defect classes? Draft 2026-05-29.

## TL;DR

Agents fix PROCESS gaps (handoff verification, separation of concerns, role isolation). They do NOT fix GATE gaps (structural rules, basis-mismatch checks, format conventions). Both need to ship — the agent count is a second-order choice once the mechanical gates are in place.

## The three architectures

**A. Current orchestrator (single builder + single Stage-7 critique sub-agent)**
- One Claude session drives Stages 1→7 sequentially. Adversarial critique sub-agent spawned only at Stage 7 terminal. Inline check JSONs (C.5.2 M4a-f) emit per stage. Analyst CP1/CP2 nominally enforced via AskUserQuestion.

**B. Proposed 5-agent (Planner / Research-Data / Model Builder / Alt-Data / Forensic Audit)**
- Planner = artifact checklist + source plan upfront. Research-Data = filings/transcripts/datasets collection. Model Builder = historicals + forecast + sensitivities. Alt-Data = clean/document/reconcile. Forensic Audit = formula + hardcode + unit/date + source tie-out checks.

**C. Proposed 8-agent (B + Methodology Writer + Critique Verifier + CP-Gate Auditor)**
- Methodology Writer = reads live model, mechanically renders brief (NO hand-written claims). Critique Verifier = 2nd-pass agent that ONLY spot-checks the Forensic Audit's quantitative claims against the workbook. CP-Gate Auditor = enforces analyst visual-inspection sign-off via artifact files (`cp1_signoff.md`, `cp2_signoff.md`).

## Per-defect-class catch matrix

| # | Defect class | Today's example | A | B | C | Gate also needed? |
|---|---|---|---|---|---|---|
| 1 | Hardcoded sector-conv'n bug | NVDA r70 +SBC for Semis; r103 −SBC twice | Catches when audit fires + critique reads it (delayed) | Forensic Audit catches earlier | Same as B + Verifier confirms | **Yes** — SECTOR_SEMANTICS registry (shipped today) |
| 2 | Build-tab assumption-row formatting | NVDA assumptions not in red, not on dedicated lines | **Missed** — no audit covers this | **Missed** — Forensic Audit needs the rule encoded | **Missed** without gate; CP-Gate-Auditor only catches if analyst notices | **Yes** — `audit_build_tab_structure.py` |
| 3 | Cons-basis mismatch | r191 vs r197 FCF; cons FCF def vs model FCF def | Missed for months; fixed today manually | Forensic Audit catches IF given the right ruleset | Same as B; Verifier confirms | **Yes** — `audit_cons_basis_alignment.py` |
| 4 | Methodology-vs-impl drift | BIRK methodology claimed AR=45/Inv=155; actual config 28/320 | Possible (audit_methodology_freshness limited to specific number patterns) | Same as A if Model Builder also writes methodology | **Caught** — Methodology Writer reads live model mechanically; can't write wrong numbers | Helpful but partial |
| 5 | Critique-agent arithmetic errors | FY28 FCF +14.8% hand-calc vs actual +2.7% | **Missed** — single critique = verdict | Possible if Forensic Audit is structured against cells | **Caught** — Critique Verifier spot-checks quantitative claims | No gate substitute |
| 6 | Pre-IPO hist artifact filter incompleteness | BIRK B3a/B3c/H/I1 not filtered by pre_ipo_date | Partial (filter covers A/E series only) | Same as A | Same as A | **Yes** — widen `_PRE_IPO_FILTERED_CHECKS` set |
| 7 | Cross-segment internal consistency | BIRK channel B2B+DTC ≠ geographic Americas+EMEA+APAC totals | **Missed** — no audit | Possible if Forensic Audit mandate covers cross-tab | Same as B | **Yes** — `audit_segment_cross_consistency.py` |
| 8 | Visual inspection unenforced | "Tabs reviewed" claim with no proof analyst opened workbook | **Missed** — soft persona rule only | Possible if Planner artifact checklist requires it | **Caught** — CP-Gate-Auditor enforces `cp1_signoff.md`/`cp2_signoff.md` artifacts | No gate substitute |
| 9 | Forecast curve trajectory risk | NVDA AR days flat at trough of declining hist | **Missed** by current critique playbook (caught only this round opportunistically) | Possible if Forensic Audit pattern-checks | Same as B; Verifier confirms | **Yes** — `audit_forecast_trajectory_risk.py` |
| 10 | Critique verdict drift | NVDA 0.83→0.80→0.75→0.85 across 4 same-materials iterations | **Inherent** to single-pass agent | Same — single Audit agent | Partial mitigation — Verifier reduces variance; doesn't eliminate | **Yes** — 2-agent parallel vote (reject if std-dev > 0.05) |
| 11 | Build-tab segment system ambiguity | BIRK has TWO segment cuts (channel + geographic) with no stated primary | **Missed** by current M2 check | Forensic Audit catches IF given the rule | Same as B + Verifier | **Yes** — extend M2 to flag dual-decomp without primary declaration |
| 12 | Stale config comments vs behavior | NVDA `sbc_dilution_per_qtr=2.5` config comment claims it's the live driver, actually dead fallback | **Missed** — no audit cross-references config comments to formula path | Same | Same | **Yes** — `audit_config_comment_drift.py` (regex config comments vs grep wire functions) |

## Reading the matrix

**Total defect classes**: 12.
- Today's caught (current A): 5 of 12 (the audit-suite ones + integrity)
- Adoption of B 5-agent alone: catches +1 (#4 partial if Model Builder is good; mostly same as A) → 6 of 12
- Adoption of C 8-agent: catches +3 over B (#4 fully, #5, #8) → 9 of 12
- Gates added in parallel (the "Yes" column): catches +8 over A → 13 of 12 (some defects caught by both arch + gate)

**The 3 defects only AGENTS catch**: #4 methodology drift (Writer agent), #5 critique arithmetic (Verifier agent), #8 visual inspection (CP-Gate agent).
**The 8 defects only GATES catch**: #1, #2, #3, #6, #7, #9, #10, #11, #12. All mechanical.

## Recommendation

1. **Ship the 6 high-leverage gates first** (~6-10h cumulative across sessions):
   - `audit_build_tab_structure.py` (#2 — today's NVDA defect)
   - `audit_cons_basis_alignment.py` (#3 — high cross-ticker leverage)
   - `audit_segment_cross_consistency.py` (#7)
   - `audit_forecast_trajectory_risk.py` (#9)
   - `audit_config_comment_drift.py` (#12)
   - Widen `_PRE_IPO_FILTERED_CHECKS` to all hist-only audits (#6)

2. **Adopt 3 of the 8 agent roles** (the ones with no gate substitute):
   - Methodology Writer (replace hand-written brief with read-live-model + render — `methodology_render.py` could be the implementation; an agent or a script both work)
   - Critique Verifier (spot-checks Forensic Audit's quantitative claims — could be a 2nd Sonnet sub-agent with constrained prompt: "verify these N claims against cells; report mismatches")
   - CP-Gate Auditor (artifact-driven; could be a hook on `validate_ticker.py` requiring `<TICKER>_cp1_signoff.md` + `<TICKER>_cp2_signoff.md` files with specific cell-evidence)

3. **Defer the other 5 agent roles** (Planner / Research-Data / Model Builder / Alt-Data / Forensic Audit-distinct):
   - Current stage helpers already structure this work (Stage 1/2 = Planner; Stage 0b/3/4 = Research-Data; Stage 5/6 = Model Builder; Stage 7 audit suite = Forensic Audit).
   - Adding agent boundaries here = more handoff edges without changing what's caught. Per ARCHITECTURE.md M6 — targeted parallelism over swarm.

## Bottom line

The 8-agent topology helps for 3 of 12 defect classes (mostly process discipline). The 6 mechanical gates help for 8 of 12 (mostly structural rules). They are NOT substitutes — both are needed. Ship the gates first because they're bounded scope and high leverage; layer the 3 agent roles second.

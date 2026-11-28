# Model Build — Defense-in-Depth Architecture

**Synthesis 2026-05-29.** Consolidating gate gaps, agent role gaps, and process discipline gaps into a single layered framework.

## Core insight

The orchestrator architecture (1 builder / 5 agents / 8 agents) is a **second-order** choice. The first-order choice is **what mechanical gates fire at each layer of the pipeline**. Today's three defect classes (NVDA Build-tab formatting, BIRK methodology WC days, NVDA critique arithmetic errors) failed at DIFFERENT layers with DIFFERENT root causes. No single architecture catches all three — only a layered defense does.

## The 8 defense layers

| L | Layer | What it gates | Today's failure modes |
|---|---|---|---|
| L1 | **Config validation** | Inputs to build script | NVDA `sbc_dilution_per_qtr=2.5` comment vs dead-fallback formula path; BIRK methodology stub PENDING for weeks before render |
| L2 | **Build-time formula correctness** | Formulas written by build script | NVDA r103 −SBC twice (Semis sbc=False case) — only caught by post-build audit, should have been caught at write-time |
| L3 | **Tab-by-tab structural audits** | Each tab's structure + format | Build-tab assumption-row formatting (today's NVDA); Comps tab uncovered; Methodology tab (workbook) uncovered |
| L4 | **Cross-tab consistency** | Cells that should tie across tabs | r197 vs r191 FCF basis; cross-segment (channel vs geographic) totals; Scenarios vs DCF EV ties |
| L5 | **Methodology brief verification** | The .md file vs the live model | BIRK methodology claimed AR=45/Inv=155, actual config 28/320 — hand-written claim diverged from model |
| L6 | **Independent adversarial critique** | Substance + judgment | Critique-agent arithmetic errors (FY28 FCF +14.8% hand-calc; AR-days hand-calc); critique playbook doesn't tab-walk; verdict drift across iterations |
| L7 | **Analyst sign-off gates** | Visual inspection + judgment claims | "Tabs reviewed" claimed without proof; Visual inspection sign-off unenforced (persona memory only) |
| L8 | **Process discipline enforcement** | Completion claims, rationalization | Persona-gate hook fires on keywords but doesn't catch all rationalized defects |

## Per-layer: what we have vs what's missing

### L1 — Config validation
- Have: `ticker_config.py` dataclass type validation; pre-build manual review
- Missing: `audit_config_sanity.py` (days curves anchored, scenarios Bull>Base>Bear, required fields populated); `audit_config_comment_drift.py` (grep comments vs wire-function usage); per-sector required-field schema; archetype-vs-track-record consistency

### L2 — Build-time formula correctness
- Have: `SECTOR_SEMANTICS` registry (r70 + r103); `build_3statement_model.py` writes formulas
- Missing: sector-aware coverage extension to r123/r125/r133 (still `CONFIG.build` branches not registry); build-script self-test (parse each formula post-write); sector convention regression baseline per sector

### L3 — Tab-by-tab structural audits
- Have: Model (8+ audits), DCF (G1-G4), Scenarios (SE-tv-method), Summary (~35 checks)
- Missing: `audit_build_tab_structure.py` (today's NVDA defect); `audit_comps_tab.py`; `audit_methodology_tab.py` (in-workbook); `audit_pasted_financials_integrity.py` (vs Canalyst source)

### L4 — Cross-tab consistency
- Have: M2 (Model r232 ← Build), segment tie, Summary mkt cap ← Model A2
- Missing: `audit_cons_basis_alignment.py` (r191 vs r197 class); `audit_segment_cross_consistency.py` (BIRK channel vs geographic); `audit_scenarios_dcf_tie.py` (NVDA stale Base price); `audit_comps_summary_tie.py`

### L5 — Methodology brief verification
- Have: `audit_methodology_freshness` (numeric drift); `audit_archetype_compliance` (sections + WARN grading format)
- Missing: Methodology Writer script (`render_methodology.py` reads live model + emits brief MECHANICALLY); methodology archive verification (claimed-fix-actually-shipped check); WARN grading completeness across all audit scripts

### L6 — Independent adversarial critique
- Have: `templates/critique_prompt.md` (§1, §2, §3, §3c, §3d, §3e); Sonnet sub-agent
- Missing: tab-walk addendum (§3f-3h forcing systematic inspection); Critique Verifier (2nd-pass agent spot-checks quant claims); verdict drift mitigation (2-agent parallel vote with std-dev threshold); explicit format-check rule in playbook

### L7 — Analyst sign-off gates
- Have: AskUserQuestion at CP1/CP2 nominally; `[[feedback-signoffs-require-actual-inspection]]` persona rule
- Missing: `<TICKER>_cp1_signoff.md` artifact (cite Build sections + KPIs reviewed); `<TICKER>_cp2_signoff.md` artifact (cite per-FY values reviewed); `<TICKER>_visual_inspection_log.md` (tabs opened + cells observed + anomalies); sign-off staleness check

### L8 — Process discipline enforcement
- Have: Persona-gate Layer 1 (keyword block) + Layer 2 (data coverage + archetype + anti-rationalization in critique §3c)
- Missing: anti-rationalization scan widened beyond methodology to critique outputs + analyst messages; time-budget per stage (catch under-engineered builds); audit pipeline orchestration enforcement of CP-gate signoff artifacts; Layer 3 keyword scan (force EVIDENCE: row citations in methodology brief)

## What's needed (total new artifacts)

**Mechanical gates (10 new audits)**:
1. `audit_config_sanity.py` (L1)
2. `audit_config_comment_drift.py` (L1)
3. `audit_build_tab_structure.py` (L3) ← today's NVDA
4. `audit_comps_tab.py` (L3)
5. `audit_methodology_tab.py` (L3)
6. `audit_pasted_financials_integrity.py` (L3)
7. `audit_cons_basis_alignment.py` (L4) ← high cross-ticker leverage
8. `audit_segment_cross_consistency.py` (L4)
9. `audit_scenarios_dcf_tie.py` (L4)
10. `audit_comps_summary_tie.py` (L4)

**Agent roles (3 new)**:
1. **Methodology Writer** — mechanical brief render
2. **Critique Verifier** — 2nd-pass quant claim verification
3. **CP-Gate Auditor** — sign-off artifact enforcement

**Process artifacts (3 new file types)**:
1. `<TICKER>_cp1_signoff.md`
2. `<TICKER>_cp2_signoff.md`
3. `<TICKER>_visual_inspection_log.md`

**Critique playbook additions**:
1. §3f Build-tab walk
2. §3g Summary-tab walk
3. §3h Comps-tab walk

**Build-script enhancements**:
1. Self-test (parse + verify formulas write evaluates clean)
2. Snapshot regression baseline per sector
3. Sector convention coverage extension to r123/r125/r133

**validate_ticker.py additions**:
1. G5c — verify all L3+L4 audit JSONs PASS
2. G6b — verify CP signoff artifacts exist + not stale

## Implementation priority (ship order)

**P0 — today's defect class (4-6h)**:
- `audit_build_tab_structure.py` (#3) + critique §3f
- `audit_cons_basis_alignment.py` (#7) — high cross-ticker leverage
- Methodology Writer v1: `render_methodology.py` (catches BIRK WC days class)

**P1 — known gap classes (6-8h cumulative)**:
- `audit_config_comment_drift.py` (#2) — catches NVDA sbc_dilution dead param class
- `audit_segment_cross_consistency.py` (#8) — BIRK class
- `audit_scenarios_dcf_tie.py` (#9) — NVDA stale Base price class
- `audit_comps_tab.py` (#4)
- Critique Verifier v1

**P2 — defense depth (6-8h cumulative)**:
- `audit_config_sanity.py` (#1)
- `audit_methodology_tab.py` (#5)
- `audit_pasted_financials_integrity.py` (#6)
- `audit_comps_summary_tie.py` (#10)
- CP-Gate Auditor + 3 signoff artifact types
- Build-script self-test + sector regression baseline

**P3 — process refinement (4-6h)**:
- Critique playbook §3g (Summary) + §3h (Comps) walks
- Verdict drift mitigation (2-agent parallel vote)
- Anti-rationalization Layer 3 (also flag analyst messages)
- Time-budget per stage tracking

**Total estimated effort to ship full layered defense: ~25-30 hours across sessions.**

## What's the "best architecture" given this?

Not the agent topology (5 vs 8). The best architecture is:

1. **Layered mechanical gates at L1, L2, L3, L4** — these catch 8 of 12 known defect classes deterministically. Ship in P0-P2.
2. **3 agent roles at L5, L6, L7** — Methodology Writer (no hand-writing), Critique Verifier (no unverifiable deductions), CP-Gate Auditor (no unenforced sign-off). These catch the 3 process-discipline defects.
3. **Persona-gate hook at L8** — keyword + rationalization enforcement (already shipped).
4. **The current 1-builder orchestrator stays** — adding more agents (5 → 8) at the BUILD layer doesn't catch new defect classes; it adds handoff edges and coordination cost. Per `ARCHITECTURE.md` M6, targeted parallelism over swarm.

The big insight: **the orchestrator's # of agents matters less than what each layer checks for**. Today's failures happened in layers WITHOUT a gate, not in layers with a single builder vs multiple builders. Build the gates first; the agent count is a follow-on optimization.

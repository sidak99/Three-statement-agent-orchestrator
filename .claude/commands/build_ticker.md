---
description: Build a full 3-statement model for a ticker via the 9-stage orchestrator (Stages 1+1b automated via Python helpers; Stages 3+4 use agent helpers; Stages 6+7 build + audit). Pauses at CP1 (sector + KPIs) and CP2 (forecast curves) for analyst sign-off.
---

The user wants a full 3-statement model build for a ticker. Execute the 9-stage Phase 4 Orchestrator workflow per `Alt-Data/skills/build_ticker_skill.md` and `Alt-Data/skills/3statement_orchestrator_agent.md`.

## Critical pre-reads (load these FIRST)

1. `Alt-Data/skills/build_ticker_skill.md` — the trigger / stage-by-stage execution guide
2. `Alt-Data/skills/3statement_orchestrator_agent.md` — the full 9-stage methodology playbook
3. `Alt-Data/skills/deep_dive_skill.md` — Stage 0a/0b deep-dive creation + design standard (run for the Deep Dive; also `/deep_dive`)
4. `Alt-Data/Builders/3-statement/ROADMAP.md` — live priorities + decision log
5. `~/.claude/projects/C--Users-SidSingh-Alt-Data/memory/MEMORY.md` — all `feedback-*.md` rules apply (esp. `feedback-skip-permissions`, `feedback-fix-dont-rationalize`, `feedback-never-give-up`, `feedback-base-case-consensus-anchor`, `feedback-sector-specific-kpi-build`, `feedback-strict-audit-pipeline`)

## Phase 4 helper invocations (use these — they save 60-80% of manual work)

These Python helpers shipped 2026-05-26 — invoke them at each stage instead of doing the work by hand. Their outputs land at `Alt-Data/Finance/<TICKER>/Models/`.

| Stage | Command | Output |
|---|---|---|
| 1 + 1b combined | `python Builders/3-statement/build_ticker_orchestrator.py <TICKER>` | `<ticker>_draft_config.py` + `<TICKER>_orchestrator_summary.md` |
| 1b (value-match — preferred over keyword library) | `python Builders/3-statement/stage1b_value_match.py <TICKER> --reported <reported.json>` | `<TICKER>_stage1b_check.json` + `<TICKER>_reported_structure.json` + `<TICKER>_stage1b_value_match_trace.md` + `<ticker>_stage1b_value_match_maps.py` |
| 2 (build plan) | `python Builders/3-statement/stage2_build_tab_design.py <TICKER>` | `<TICKER>_stage2_check.json` + `<TICKER>_stage2_trace.md` + `<ticker>_stage2_buildplan.py` |
| 3 (guidance) | `python Builders/3-statement/stage3_guidance.py <TICKER> "<period>" --input <pr_text>` | `<TICKER>_stage3_check.json` + `<TICKER>_stage3_guidance_<period>.md` |
| 4 (consensus + coverage check) | `python Builders/3-statement/stage4_va_post_process.py <TICKER> --input <scrape.json>` then `python Builders/3-statement/audit_data_coverage.py <TICKER>` | `<TICKER>_stage4_consensus_trace.md` + `<TICKER>_stage4_consensus_snippet.py` + `<TICKER>_stage4_check.json` |
| 5 (forecast curves) | `python Builders/3-statement/stage5_forecast_curves.py <TICKER>` | `<TICKER>_stage5_check.json` + `<TICKER>_stage5_trace.md` + `<ticker>_stage5_forecast.py` |
| 6 (build) | `python Builders/3-statement/build_3statement_model.py <TICKER>` | Output workbook |
| 6b (comprehensive audit + stage6_check) | `python Builders/3-statement/audit_model_comprehensive.py <TICKER>` | `<TICKER>_stage6_check.json` |
| 7 (validate) | `python Builders/3-statement/validate_ticker.py <TICKER>` | 12-gate pipeline; G12 enforces critique trust ≥0.85 |

**Inline check gates (C.5.2 M4 — added 2026-05-29):** every stage helper now emits `<TICKER>_stage<N>_check.json` with `pass_status: PASS|FAIL`. The orchestrator MUST verify pass_status=PASS before advancing to the next stage. `build_ticker.py` consumes all 6 stage JSONs and reports consolidated status at end-of-build. Use `--strict` flag on the final "ready-for-Stage-7" build to require ALL 6 inline artifacts present + PASS (default tolerates missing artifacts during intermediate iterations). If any gate FAILs, fix the underlying issue before continuing — the gate exits the helper non-zero by design.

**Staged critique prompts (C.5.3 M5 — added 2026-05-29):** for lightweight adversarial review BEFORE terminal Stage 7 critique:
- After Stage 1b: `python Builders/3-statement/build_staged_critique_prompt.py <TICKER> --stage 1b` → emits `<TICKER>_stage1b_critique_prompt.md`. Spawn a Sonnet sub-agent with this prompt to cross-examine the mapping (catches NVDA-class col-mapping defects at introduction).
- After Stage 5: `python Builders/3-statement/build_staged_critique_prompt.py <TICKER> --stage 5` → emits `<TICKER>_stage5_critique_prompt.md`. Spawn a Sonnet sub-agent to cross-examine the forecast curves (catches Base-vs-cons drift without named driver).
- Both critique sub-agents must run on Sonnet (per [[critique-agents-on-sonnet]]) and one critique = the verdict (no iterating until favorable).

**Token efficiency — NO sub-agents for deep-dive / research reading (Sid 2026-06-11, HARD RULE):** do NOT spawn Agent sub-agents to read/digest source materials (expert calls, transcripts, filings, IR decks) for Stage 0b or any research synthesis — parallel reader agents each reload full context and burn the session token limit (UNH 2026-06-11: 4 readers ≈ 640K subagent tokens). The orchestrating agent reads the sources DIRECTLY (Read tool on extracted text, selectively — key sections, not whole-file dumps) and synthesizes itself. The ONLY sanctioned sub-agents in a ticker build are the small Sonnet critique agents (staged 1b/5 critiques + the terminal Stage 7 adversarial critique). Direct parallel WebFetch/Playwright/curl tool calls (not Agent calls) remain fine for independent data collection (Stage 3 PR fetch + Stage 4 VA scrape).

For Stage 4's scrape JSON, follow the agent-driven workflow in `Alt-Data/skills/stage4_va_scrape_skill.md`.

## Stage flow with checkpoints

1. **Stage 0a/0b/0c** — materials intake (Source_Materials/ folder), Deep Dive opt-in, Comps opt-in
2. **Stages 1 + 1b** — run `build_ticker_orchestrator.py` for Stage 1, then `stage1b_value_match.py --reported <reported.json>` for the value-match version of Stage 1b (preferred over keyword library). Verify `<TICKER>_stage1b_check.json::pass_status` == PASS before advancing. Optional staged critique: `build_staged_critique_prompt.py <TICKER> --stage 1b` + spawn Sonnet sub-agent.
3. **Stage 2** — run `stage2_build_tab_design.py`. Verify `<TICKER>_stage2_check.json::pass_status` == PASS (BuildTabPlan has sector-specific sections, NOT silent fallback).
4. **CHECKPOINT 1** — use `AskUserQuestion` to confirm:
   - Sector classification (from Stage 1 hypothesis + Stage 2 sections)
   - Build tab plan (KPIs + section design)
   - Any CanalystRowMaps mismatches found in `<TICKER>_stage1b_value_match_trace.md`
   - Any divergence flags in `<TICKER>_reported_structure.json`
5. **Stage 3** — pull guidance via WebFetch + `stage3_guidance.py <TICKER> "<Q+1>" --input <pr_text>`. Verify `<TICKER>_stage3_check.json::pass_status` == PASS (revenue + GM Q+1 metrics range-extracted). Backfill last 4-5 prints for archetype derivation. **PARALLEL**: run Stage 3 + Stage 4 scrapes concurrently (independent inputs).
6. **Stage 4** — agent drives Playwright MCP to scrape VA; helper emits ConsensusData snippet. Then `audit_data_coverage.py <TICKER>` emits `<TICKER>_stage4_check.json`. Verify pass_status == PASS (annual cons + quarterly current-FY cons + VA scrape JSON cell count ≥63).
7. **Stage 5** — `stage5_forecast_curves.py <TICKER>` drafts forecast curves (cost%, BS days, FCF margin, capital allocation), DCF inputs, Scenarios (Bull/Base/Bear with NAMED driver overrides). Verify `<TICKER>_stage5_check.json::pass_status` == PASS (cons-delta band + archetype compliance). Optional staged critique: `build_staged_critique_prompt.py <TICKER> --stage 5` + spawn Sonnet sub-agent BEFORE CP2.
8. **CHECKPOINT 2** — use `AskUserQuestion` to confirm:
   - 6-year forecast revenue + Y/Y trajectory
   - 6-year forecast margins
   - DCF inputs (WACC, terminal margins, perp growth)
   - Bull/Base/Bear scenario differentials
   - Sanity-check log (all 6 checks pass per Stage 5 methodology) — already auto-checked in `<TICKER>_stage5_check.json`
9. **Stage 6** — generate `<ticker>_config.py`; run `build_ticker.py <TICKER>` (wraps build_3statement_model.py + audit_model_build_wiring + audit_model_comprehensive + sanity-check + consolidated inline-gate status). Verify `<TICKER>_stage6_check.json::pass_status` == PASS.
10. **Stage 7** — run `validate_ticker.py` (12-gate pipeline incl. G12 critique gate; trust ≥0.85 required); generate methodology brief; open workbook in Excel

## Rules

- **Skip-permissions applies throughout** ([[feedback-skip-permissions]]) — all PowerShell, Python, openpyxl, win32com, WebFetch, Playwright MCP calls are pre-authorized.
- **Never skip CP1 or CP2** — both are non-negotiable analyst-sign-off gates.
- **Never claim VALIDATED without G12 critique trust ≥0.85** (enforced by validate_ticker.py).
- **Always run the Python helpers** — don't reinvent. They're tested across all 8 validated tickers.
- **Always sanity-check helper output** — Stage 1b's keyword-match averages ~45% recall outside HUBS; analyst review at CP1 is required.

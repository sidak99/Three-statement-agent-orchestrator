# Architecture

Two builders + a methodology layer, orchestrated through Claude Code.

## 1. 3-statement model builder (`Builders/3-statement/`)
A config-driven engine that builds a fully-linked 3-statement model (IS/BS/CF + DCF +
scenarios) for any ticker, then validates it through ~100 audit gates.

**9-stage pipeline** (see `skills/build_ticker_skill.md` for the authoritative spec):
- **Stage 1 / 1b** — pull Canalyst, auto-draft the row-map (IS/BS/CF), trace to source.
- **Stage 3** — guidance + track-record pull; classify the guider archetype.
- **Stage 4** — import dated [CSV consensus](skills/consensus_csv.md) or a Visible Alpha JSON scrape and check coverage across the model’s fiscal periods.
- **Stage 5** — forecast curves off the finest disclosed revenue breakdown (geo × channel,
  units × ASP), calibrated to consensus + the archetype beat pattern.
- **Stage 6** — build the workbook (`build_3statement_model.py`).
- **Stage 7** — audit + adversarial critique + evidence.

**Key modules**
- `build_3statement_model.py` — the builder.
- `ticker_config.py` — the generic schema (sector-agnostic; per-ticker facts live in `config_examples/<t>_config.py`).
- `sector_kpis/` — per-sector renderers (SaaS, consumer_brand, ecommerce, semis, …) dispatched via a `SECTOR_MODULES` table; no `if ticker ==` branches.
- `validate_ticker.py` — G1–G12 gate pipeline (structural + consensus-delta + methodology-freshness + a G12 adversarial-critique gate requiring trust ≥ 0.85).
- `audit_*.py` — the ~100 integrity/consensus/coherence audits.
- `produce_validation_evidence.py` — the single authority for a pass verdict: refuses to write `pass_status: PASS` unless validate + comprehensive + consensus-delta audits all pass and the trust score meets threshold.
- `templates/critique_prompt.md` — the adversarial critique checklist.

**Enforcement philosophy.** Behavioral discipline is externalized into *mechanical gates*,
not left to recall: a PreToolUse **persona-gate hook** blocks completion claims lacking
paired evidence; the evidence producer gates the model-passed label. See `.claude/hooks/`.

## 2. Alternative-data cross-check

The [alternative-data workflow](skills/alt_data_analysis_skill.md) reads a dated, additive signal from a Snowflake view or CSV and compares it with reported actuals and the model’s base case. It uses explicit fiscal periods, an as-of cutoff, and observation thresholds. A separate JSON report records coverage, growth gaps, and source information for the analyst. Claude Code users can invoke the [alternative-data command](.claude/commands/alt_data_analysis.md).

## 3. Methodology layer (`memory/` + `skills/`)
- `memory/feedback_*.md` — behavioral/process discipline (truthfulness, no-shortcuts, root-cause-before-fix, consensus-anchoring, terminal-value rules, …).
- `memory/user_*.md` — investing persona + working style.
- `memory/reference_*.md` — technical reference notes.
- `memory/project_*.md` — per-project + per-ticker learnings.
- `skills/*.md` — the reusable methodology playbooks the commands invoke.

## Runtime
Claude Code drives the commands/skills; Python does the building + auditing; **Excel COM
(`win32com`) on Windows** runs the workbook audits. See `SETUP.md`.

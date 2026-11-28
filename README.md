# Equity Research Tooling — portable export

A standalone copy of the equity-research tooling I built: a 9-stage **3-statement
model builder** with ~100 audit gates, an **alt-data analysis** framework, a library of
**methodology skills**, Claude Code **slash commands + hooks**, and my **persona /
methodology memories**. Plus the **financial models** I built across 77 tickers.

> **Provenance.** Everything here is my own work (authored by me or by Claude under my
> direction). A colleague-authorship audit (`../COLLEAGUE_EXCLUSIONS.txt` in the source
> repo) confirmed no colleague-authored files are included. Third-party *credentials* and
> the Cleveland Research vendor notes were excluded; Canalyst / Visible Alpha data embedded
> in the models is retained (I keep access to those feeds).

## What's here

| Path | What it is |
|---|---|
| `Builders/3-statement/` | The model builder: `build_3statement_model.py`, `validate_ticker.py` (G1–G12 gates), `produce_validation_evidence.py`, ~100 `audit_*.py`, `sector_kpis/` (per-sector modules), `templates/`, `tests/`, `docs/`, `config_examples/` (23 ticker configs). |
| `skills/` | Methodology skill files — `build_ticker_skill.md`, `forecasting_skill.md`, `alt_data_analysis_skill.md`, `deep_dive_skill.md`, `short_long_thesis_vetting_skill.md`, `visualization_design_skill.md`, `initiating-coverage/`, etc. |
| `.claude/commands/` | 17 Claude Code slash commands (build_ticker, earnings_grid, deep_dive, alt_data_analysis, …). |
| `.claude/hooks/` | Enforcement hooks (persona-gate, diagnostic-claim gate, continuous-work gate, approval-gate). |
| `.claude/settings.json` | Claude Code config (secrets to be re-provisioned — see `SETUP.md`). |
| `memory/` | 280 persona + methodology + project memories (behavioral discipline, forecast methodology, per-ticker learnings). |
| `Finance/` | The financial models I built — 1,248 workbooks across 77 tickers. |
| `CLAUDE.md` | Project operating instructions (Snowflake/MCP identifiers to be re-provisioned — see `SETUP.md`). |

## Start here
1. `ARCHITECTURE.md` — how the 3-statement pipeline and alt-data framework work.
2. `SETUP.md` — dependencies, Windows/Excel-COM requirement, and how to re-point data
   connectors + credentials at a new environment.

## Hard requirements (carried over)
- **Windows + Microsoft Excel** — the model audits drive Excel via COM (`win32com`).
- **Python 3.13** — see `requirements.txt`.
- Data feeds (Canalyst / Visible Alpha / Snowflake) must be re-wired to the new
  environment's own licenses/credentials — this export ships the *code*, not credentials.

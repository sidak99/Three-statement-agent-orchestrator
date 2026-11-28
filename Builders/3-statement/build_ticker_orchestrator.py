"""End-to-end orchestrator wrapper for the 3-statement Phase 4 agent — Stages 1 + 1b.

Runs:
  1. Stage 1 (research aggregation, `stage1_research.py`)
  2. Stage 1b (Canalyst row maps tracer, `stage1b_canalyst_maps.py`)
  3. Stitch: integrate Stage 1's draft config + Stage 1b's row maps into a single
     `<ticker>_draft_config.py` ready for Stage 2 (analyst CP1 review)

Output (under Alt-Data/Finance/<TICKER>/Models/):
  - <TICKER>_stage1_notes.md          — Stage 1 research notes
  - <TICKER>_stage1b_trace.md          — Stage 1b row-maps trace report
  - <ticker>_draft_config.py           — INTEGRATED draft TickerConfig
                                          (Identity + TimeAxis + CanalystRowMaps populated)
  - <TICKER>_orchestrator_summary.md   — top-level summary of what's filled / what's
                                          left for downstream stages

CLI:
    python build_ticker_orchestrator.py <TICKER> [--canalyst-path <override>]

The downstream stages (CP1 review, then Stages 3/4/5/CP2/6/7) remain analyst-driven.
This wrapper covers the MECHANICAL portion of the orchestrator — about 30% of total
ticker-build effort.
"""
from __future__ import annotations
import argparse
import ast
import importlib.util
import os
import sys
import subprocess
from datetime import datetime
from pathlib import Path

from project_paths import BUILDER_DIR, models_dir as ticker_models_dir


def run_stage(label: str, cmd: list[str]) -> bool:
    """Run a stage script; print output; return True on success."""
    print(f"\n{'='*70}\n>>> {label}\n{'='*70}")
    result = subprocess.run(cmd, cwd=str(BUILDER_DIR), capture_output=True, encoding='utf-8',
                            env={**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'})
    print(result.stdout)
    if result.returncode != 0:
        print(f"STAGE FAILED ({result.returncode}):\n{result.stderr}")
        return False
    return True


def find_assignment(source: str, name: str) -> ast.Assign:
    for statement in ast.parse(source).body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in statement.targets
        ):
            return statement
    raise ValueError(f"Could not find {name} in the generated config")


def stitch_draft_config(ticker: str, models_dir: Path, maps_path: Path | None = None) -> Path:
    """Merge Stage 1's draft + Stage 1b's row maps into a single draft config file.

    Prefers value-match output (`<ticker>_stage1b_value_match_maps.py`) when
    available; falls back to keyword-library output (`<ticker>_stage1b_canalyst_maps.py`)."""
    stage1_path  = models_dir / f'{ticker.lower()}_stage1_draft_config.py'
    stage1b_vm_path = models_dir / f'{ticker.lower()}_stage1b_value_match_maps.py'
    stage1b_kw_path = models_dir / f'{ticker.lower()}_stage1b_canalyst_maps.py'
    if maps_path is None:
        maps_path = stage1b_vm_path if stage1b_vm_path.exists() else stage1b_kw_path
    if not maps_path.is_file():
        raise FileNotFoundError(f"Stage 1b output missing: {maps_path}")
    output_path  = models_dir / f'{ticker.lower()}_draft_config.py'

    if not stage1_path.exists():
        raise FileNotFoundError(f"Stage 1 output missing: {stage1_path}")
    print(f"  Stage 1b source: {maps_path.name}")

    stage1_src = stage1_path.read_text(encoding='utf-8')
    stage1b_src = maps_path.read_text(encoding='utf-8')
    placeholder = find_assignment(stage1_src, 'CANALYST_ROW_MAPS')
    row_maps = find_assignment(stage1b_src, f'{ticker}_ROW_MAPS')
    stage1_lines = stage1_src.splitlines(keepends=True)
    map_expression = ast.get_source_segment(stage1b_src, row_maps.value)
    canalyst_maps_block = f'CANALYST_ROW_MAPS = {map_expression}'

    integrated = (
        ''.join(stage1_lines[:placeholder.lineno - 1])
        + f'# Stage 1b auto-populated (analyst confirms at CP1; see {ticker}_stage1b_trace.md)\n'
        + canalyst_maps_block
        + '\n\n'
        + ''.join(stage1_lines[placeholder.end_lineno:])
    )

    # Update the top docstring to note that Stage 1b ran
    today = datetime.now().strftime('%Y-%m-%d')
    integrated = integrated.replace(
        f'"""STAGE 1 DRAFT CONFIG',
        f'"""STAGES 1 + 1b INTEGRATED DRAFT CONFIG ({today})',
    )
    integrated = integrated.replace(
        '  - Stage 1b:  CanalystRowMaps.is_rows / bs_rows / cf_rows (trace Check formulas)\n',
        '  - Stage 1b:  CanalystRowMaps DRAFTED — review trace.md, fix mismatches at CP1\n',
    )

    compile(integrated, str(output_path), 'exec')
    output_path.write_text(integrated, encoding='utf-8')
    return output_path


def render_summary(ticker: str, models_dir: Path, maps_path: Path | None = None) -> Path:
    """Top-level summary report — what Stages 1+1b filled, what's left."""
    today = datetime.now().strftime('%Y-%m-%d')
    summary_path = models_dir / f'{ticker}_orchestrator_summary.md'

    # Load the integrated draft to count what's populated
    draft_path = models_dir / f'{ticker.lower()}_draft_config.py'
    spec = importlib.util.spec_from_file_location(f'{ticker}_draft', draft_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    cfg = m.CONFIG

    value_match = maps_path is not None and maps_path.name.endswith('_value_match_maps.py')
    trace_name = f'{ticker}_stage1b_value_match_trace.md' if value_match else f'{ticker}_stage1b_trace.md'
    maps_name = maps_path.name if maps_path else f'{ticker.lower()}_stage1b_canalyst_maps.py'

    n_is = len(cfg.canalyst_row_maps.is_rows)
    n_bs = len(cfg.canalyst_row_maps.bs_rows)
    n_cf = len(cfg.canalyst_row_maps.cf_rows)
    n_val = len(cfg.canalyst_row_maps.validation_rows)

    out = []
    out.append(f"# {ticker} — Orchestrator (Stages 1 + 1b) summary\n\n")
    out.append(f"**Generated**: {today}  (`build_ticker_orchestrator.py`)\n\n")
    out.append(f"**Canalyst file**: `{cfg.identity.canalyst_path.name}`\n\n")
    out.append("---\n\n")

    out.append("## Filled by mechanical stages\n\n")
    out.append("### Identity\n\n")
    out.append(f"- ticker: `{cfg.identity.ticker}`\n")
    out.append(f"- company_name: `{cfg.identity.company_name}`\n")
    out.append(f"- sector: **`{cfg.identity.sector}`** (CP1: confirm)\n")
    out.append(f"- reporting_currency: `{cfg.identity.reporting_currency}`\n")
    out.append(f"- fiscal_year_end_month: `{cfg.identity.fiscal_year_end_month}`\n")
    out.append(f"- is_fx_reporter: `{cfg.identity.is_fx_reporter}` (CP1: override if >20% intl revenue)\n\n")

    out.append("### TimeAxis\n\n")
    out.append(f"- reporting_frequency: `{cfg.time_axis.reporting_frequency}`\n")
    out.append(f"- last_reported_period: `{cfg.time_axis.last_reported_period}`\n")
    out.append(f"- hist_periods_kept: {cfg.time_axis.hist_periods_kept}\n")
    out.append(f"- forecast_periods: {cfg.time_axis.forecast_periods}\n\n")

    out.append("### CanalystRowMaps (drafted by Stage 1b; analyst confirms at CP1)\n\n")
    out.append(f"| Section | Slots populated |\n|---|---|\n")
    out.append(f"| IS rows | {n_is} |\n")
    out.append(f"| BS rows | {n_bs} |\n")
    out.append(f"| CF rows | {n_cf} |\n")
    out.append(f"| Validation rows | {n_val} |\n\n")
    out.append(f"See **{trace_name}** for row-map candidates and verification.\n\n")

    out.append("---\n\n")
    out.append("## NOT yet filled — analyst-driven downstream stages\n\n")
    out.append("| Stage | What's left | Reference |\n|---|---|---|\n")
    out.append("| **CP1 review** | Confirm sector, fix any CanalystRowMaps mismatches, design Build tab | `Stage1_notes.md` §2-6 |\n")
    out.append("| **Stage 2** | Build tab plan (sections, builder_fn dispatch, KPI definitions) | `sector_kpis/<sector>.py` SUGGESTED_SECTIONS |\n")
    out.append("| **Stage 3** | Pull guidance (latest press release + shareholder letter + transcript) | WebFetch — IR site, manual |\n")
    out.append("| **Stage 4** | Pull VA consensus (KV + NMV/IS schedules) | Playwright MCP (persistent profile configured) |\n")
    out.append("| **Stage 5 CP2** | Forecast curves (cost%, BS days, FCF margin, scenarios, DCF) | Analyst — uses guidance + cons as anchors |\n")
    out.append("| **Stage 6** | Build the workbook | `python build_3statement_model.py " + ticker + "` |\n")
    out.append("| **Stage 7** | Audit + methodology brief + critique loop | `python validate_ticker.py " + ticker + "` (12-gate pipeline incl. G12 critique gate) |\n\n")

    out.append("---\n\n")
    out.append("## Files written this run\n\n")
    out.append(f"- `{ticker}_stage1_notes.md` — Stage 1 research notes (sector, KPIs, fiscal cadence)\n")
    out.append(f"- `{ticker.lower()}_stage1_draft_config.py` — Stage 1 raw draft (Identity + TimeAxis only)\n")
    out.append(f"- `{trace_name}` — Stage 1b CanalystRowMaps trace report\n")
    out.append(f"- `{maps_name}` — Stage 1b raw row maps\n")
    out.append(f"- `{ticker.lower()}_draft_config.py` — **integrated draft (use this for downstream stages)**\n")
    out.append(f"- `{ticker}_orchestrator_summary.md` — this file\n")

    summary_path.write_text(''.join(out), encoding='utf-8')
    return summary_path


def main():
    ap = argparse.ArgumentParser(description='Orchestrator wrapper — Stages 1 + 1b end-to-end')
    ap.add_argument('ticker')
    ap.add_argument('--canalyst-path', type=Path, default=None,
                    help='Override Canalyst xlsx path (forwarded to both stages)')
    ap.add_argument('--reported', type=Path, default=None,
                    help='Path to reported.json (agent-extracted IS/BS/CF from press release). '
                          'When provided, uses stage1b_value_match.py (preferred per spec). '
                          'When absent, falls back to stage1b_canalyst_maps.py (keyword library).')
    ap.add_argument('--out-dir', type=Path, help='Directory for the generated Stage 1 and 1b artifacts')
    args = ap.parse_args()

    ticker = args.ticker.upper()
    models_dir = (args.out_dir or ticker_models_dir(ticker)).resolve()
    input_args = ['--out-dir', str(models_dir)]
    if args.canalyst_path:
        input_args.extend(['--canalyst-path', str(args.canalyst_path.resolve())])

    print(f"[orchestrator] {ticker} — running Stages 1 + 1b")
    stage1 = [sys.executable, 'stage1_research.py', ticker, *input_args]
    if not run_stage('Stage 1: research aggregation', stage1):
        sys.exit(1)

    reported = args.reported
    if reported is None:
        candidates = models_dir.glob(f'{ticker}_reported_*.json')
        reported = max(candidates, key=lambda path: (path.stat().st_mtime_ns, path.name), default=None)
    if reported is not None:
        stage1b = ['stage1b_value_match.py', ticker, '--reported', str(reported.resolve())]
        stage_label = f'Stage 1b: value-match ({reported.name})'
        maps_path = models_dir / f'{ticker.lower()}_stage1b_value_match_maps.py'
    else:
        stage1b = ['stage1b_canalyst_maps.py', ticker]
        stage_label = 'Stage 1b: keyword-library fallback'
        maps_path = models_dir / f'{ticker.lower()}_stage1b_canalyst_maps.py'

    if not run_stage(stage_label, [sys.executable, *stage1b, *input_args]):
        sys.exit(1)

    # Stitch
    print(f"\n{'='*70}\n>>> Stitch: integrate Stage 1 + Stage 1b into draft config\n{'='*70}")
    try:
        draft_path = stitch_draft_config(ticker, models_dir, maps_path)
        print(f"  Integrated draft: {draft_path}")
    except Exception as e:
        print(f"STITCH FAILED: {e}")
        sys.exit(1)

    # Summary
    try:
        summary_path = render_summary(ticker, models_dir, maps_path)
        print(f"  Summary report:  {summary_path}")
    except Exception as e:
        print(f"SUMMARY RENDER FAILED: {e}")
        sys.exit(1)

    print(f"\n[orchestrator] {ticker} complete. Next steps:")
    print(f"  1. Review {summary_path.name}")
    print(f"  2. Open Stage 1b trace and validate row-map picks at CP1")
    print(f"  3. Run Stage 3 (guidance) + Stage 4 (consensus) — analyst-driven")
    print(f"  4. Stage 5 CP2 forecast curves; then build + audit + critique")


if __name__ == '__main__':
    main()

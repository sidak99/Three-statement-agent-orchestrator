"""build_ticker -- routine boilerplate wrapper for the /build_ticker slash command flow.

Handles Stage 6 (build) + Stage 7 (audit + brief) boilerplate so the slash command
prompt doesn't need to spell out shell commands. Use from Claude via subprocess or
import directly.

Stages it handles:
  1. Archive prior workbook to Models/archive/<YYYY-MM-DD>/
  2. Run build_3statement_model.py <TICKER>
  3. Run audit_model_build_wiring.py <TICKER>
  4. Run assumption_sanity_check_generic.py <TICKER>
  5. Optionally open in Excel

Stages it does NOT handle (require Claude's reasoning):
  - Stage 0a/0b/0c (materials intake, deep dive, comps opt-in)
  - Stage 1/1b (filings + Canalyst trace)
  - Stage 2 KPI design + CP1
  - Stage 3/4 (guidance + consensus pull -- needs WebFetch / playwright)
  - Stage 5 forecast curves + CP2

Usage:
    python build_ticker.py <TICKER> [--no-open] [--skip-archive]

Returns exit code 0 on full success; non-zero if any audit/sanity check failed.
"""
from __future__ import annotations
import sys
import argparse
import os
import subprocess
import shutil
from pathlib import Path
from datetime import datetime


BUILDER_DIR = Path(__file__).resolve().parent


def find_workbook(ticker: str) -> Path | None:
    """Locate the output workbook for a ticker by reading its CONFIG."""
    sys.path.insert(0, str(BUILDER_DIR / 'config_examples'))
    import importlib
    try:
        mod = importlib.import_module(f'{ticker.lower()}_config')
    except ImportError:
        return None
    cfg = mod.CONFIG
    return Path(str(cfg.identity.output_path))


def archive_prior(workbook: Path) -> Path | None:
    """Move existing workbook to Models/archive/<YYYY-MM-DD>/. Returns archive path."""
    if not workbook.exists():
        return None
    archive_dir = workbook.parent / 'archive' / datetime.now().strftime('%Y-%m-%d')
    archive_dir.mkdir(parents=True, exist_ok=True)
    target = archive_dir / workbook.name
    if target.exists():
        target = archive_dir / f"{workbook.stem}_{datetime.now().strftime('%H%M%S')}.xlsx"
    shutil.copy2(workbook, target)
    return target


def run_step(label: str, cmd: list[str]) -> tuple[int, str]:
    """Run a subprocess step. Returns (returncode, combined_output)."""
    print(f"\n{'='*70}\n>>> {label}\n{'='*70}")
    result = subprocess.run(cmd, capture_output=True, encoding="utf-8", cwd=str(BUILDER_DIR))
    out = (result.stdout or '') + (result.stderr or '')
    print(out)
    return result.returncode, out


def open_in_excel(workbook: Path):
    """Open the workbook in Excel via PowerShell Start-Process."""
    if not workbook.exists():
        print(f"Cannot open: workbook missing at {workbook}")
        return
    os.startfile(workbook)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker')
    ap.add_argument('--no-open', action='store_true', help='Skip opening in Excel at end')
    ap.add_argument('--skip-archive', action='store_true', help='Skip archiving prior workbook')
    ap.add_argument('--skip-sanity', action='store_true', help='Skip sanity-check step')
    ap.add_argument('--strict', action='store_true',
                    help='Require all 6 inline stage gates PASS (no missing artifacts). '
                          'Use this for "ready-for-Stage-7" final builds.')
    args = ap.parse_args()
    os.environ["PYTHONUTF8"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"

    ticker = args.ticker.upper()
    print(f"[/build_ticker] {ticker} -- Stage 6/7 boilerplate runner")

    workbook = find_workbook(ticker)
    if workbook is None:
        print(f"FAIL: no config_examples/{ticker.lower()}_config.py found.")
        print("      Run Stages 1-5 first (config generation).")
        sys.exit(2)
    print(f"Target workbook: {workbook}")

    # Step 1 -- archive
    if not args.skip_archive:
        archived = archive_prior(workbook)
        if archived:
            print(f"Archived prior to: {archived}")
        else:
            print("No prior workbook to archive (fresh build).")

    # Step 2 -- build
    rc, _ = run_step(f"Building {ticker}",
                     [sys.executable, 'build_3statement_model.py', ticker])
    if rc != 0:
        print(f"\nFAIL: build_3statement_model.py exited {rc}")
        sys.exit(rc)

    # Step 3 -- audit
    rc_audit, audit_out = run_step(f"Auditing {ticker}",
                                    [sys.executable, 'audit_model_build_wiring.py', ticker])

    # Step 3b -- comprehensive audit (also emits stage6_check.json per C.5.2 M4c)
    rc_comp, _ = run_step(f"Comprehensive audit {ticker} (emits stage6_check.json)",
                           [sys.executable, 'audit_model_comprehensive.py', ticker])

    # Step 4 -- sanity check
    rc_sanity = 0
    if not args.skip_sanity:
        rc_sanity, _ = run_step(f"Sanity-checking {ticker}",
                                 [sys.executable, 'assumption_sanity_check_generic.py', ticker])

    # Step 4c -- sequential-stage report (task #30). NON-BLOCKING here: the build produces stages
    # iteratively, so a missing stage at build time is expected. validate_ticker G5c is the
    # AUTHORITATIVE block (a model cannot reach 'validated' with a stage missing/failed). This
    # surfaces the sequencing status at build time so the builder sees what still needs running.
    run_step(f"Stage-sequence report {ticker} (validate_ticker G5c is the authoritative block)",
             [sys.executable, 'audit_stage_sequence.py', ticker])

    # Step 4b -- inline gate consolidated status (C.5.2 M4 artifacts)
    # Reads any <TICKER>_stage<N>_check.json files in the Models dir and reports
    # PASS/FAIL per stage. These artifacts are emitted by Stage 1b/4/5/6 helpers when
    # those stages run; this just consolidates the visible status at orchestrator level.
    import json as _json
    inline_fail = False
    inline_missing_count = 0
    inline_lines = []
    models_dir = workbook.parent
    for stage in ('1b', '2', '3', '4', '5', '6'):
        check_path = models_dir / f'{ticker}_stage{stage}_check.json'
        if not check_path.exists():
            inline_missing_count += 1
            missing_flag = ' [STRICT-FAIL]' if args.strict else ''
            inline_lines.append(f"  Stage {stage:>2}:    -- (no artifact; helper may not have run yet){missing_flag}")
            if args.strict:
                inline_fail = True
            continue
        try:
            doc = _json.loads(check_path.read_text(encoding='utf-8'))
            status = doc.get('pass_status', '?')
            warn = ' (with WARN)' if doc.get('any_warn') else ''
            counts = doc.get('counts', {})
            # Schema varies per stage: Stage 1b uses individual check['pass'] booleans;
            # Stages 4/5/6 use counts.fails / counts.fail.
            n_fail = counts.get('fails', counts.get('fail'))
            if n_fail is None and 'checks' in doc:
                n_fail = sum(1 for c in doc['checks'] if not c.get('pass', True))
            inline_lines.append(f"  Stage {stage:>2}:    {status}{warn} (fails={n_fail if n_fail is not None else '0'})  [{check_path.name}]")
            if status != 'PASS':
                inline_fail = True
        except Exception as e:
            inline_lines.append(f"  Stage {stage:>2}:    UNREADABLE: {e}")
            inline_fail = True

    # Step 5 -- open
    if not args.no_open:
        open_in_excel(workbook)

    # Summary
    print(f"\n{'='*70}")
    print(f"SUMMARY for {ticker}:")
    print(f"  Build:        OK")  # got here means build OK
    print(f"  Audit:        {'OK (0 failures)' if rc_audit == 0 else f'FAIL (exit {rc_audit})'}")
    print(f"  Comprehensive:{'OK (0 failures)' if rc_comp == 0 else f'FAIL (exit {rc_comp})'}")
    if not args.skip_sanity:
        print(f"  Sanity check: {'OK' if rc_sanity == 0 else f'FAIL (exit {rc_sanity})'}")
    print(f"")
    print(f"  Inline gate status (C.5.2 M4):")
    for line in inline_lines:
        print(line)
    if args.strict:
        print(f"  [--strict mode]: {inline_missing_count} missing artifact(s); "
              f"{'BLOCKED' if inline_fail else 'all-PASS'}")
    print(f"")
    print(f"  Workbook:     {workbook}")
    print(f"{'='*70}")

    # Assumption red-team TRIGGER check (advisory; 2026-06-08). Runs the cheap trigger+context engine
    # at both checkpoints; if TRIGGERED it tells the operator to spawn the Sonnet red-team agent
    # (templates/assumption_redteam_prompt.md + the written context) -> {TICKER}_assumption_redteam.json.
    # Never blocks the build; clean/in-line builds print SKIP and cost ~nothing.
    print(f"\n{'='*70}\n>>> Assumption red-team trigger (advisory)\n{'='*70}")
    for _stage in ('1b', '5'):
        try:
            subprocess.run([sys.executable, 'assumption_redteam.py', ticker, '--stage', _stage],
                            cwd=str(BUILDER_DIR), timeout=180)
        except Exception as e:
            print(f"  (red-team trigger [{_stage}] skipped: {e})")

    # Final: build the consolidated audit dashboard scoreboard
    print(f"\n{'='*70}\n>>> Building consolidated audit dashboard\n{'='*70}")
    try:
        subprocess.run([sys.executable, 'audit_dashboard.py', ticker],
                        cwd=str(BUILDER_DIR), timeout=60)
    except Exception as e:
        print(f"  (dashboard skipped: {e})")

    sys.exit(max(rc_audit, rc_comp, rc_sanity, 1 if inline_fail else 0))


if __name__ == '__main__':
    main()

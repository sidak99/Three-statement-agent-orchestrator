"""Master audit runner — invokes all audits + reports consolidated summary.

Recalcs the workbook via Excel COM first (so data_only=True caches resolve), then runs:
  1. audit_model_build_wiring        (template wiring, formula hardcodes, 11 checks)
  2. audit_va_consensus_delta v2     (my fcst vs VA cons, 9 gaps baked in)
  3. audit_kpi_coverage              (per-ticker required cons/guide coverage)
  4. audit_segment_tie               (segment EBITDA + corp overhead == consolidated)
  5. audit_format_colors             (font color convention check)
  6. audit_build_cons_sync           (Build/Model cons cell matches CONFIG)
  7. assumption_sanity_check_generic (Q1/hist/guide curve sanity)

Usage:
    python run_all_audits.py <TICKER> [--no-recalc]
    python run_all_audits.py <TICKER1> <TICKER2> ...    (multi-ticker)
"""
from __future__ import annotations
import sys
import subprocess
import time
from pathlib import Path

BUILDER = Path(__file__).resolve().parent

AUDITS = [
    ('Wiring',          'audit_model_build_wiring.py',          'FAIL'),
    ('VA delta',        'audit_va_consensus_delta.py',          'FAIL'),
    ('Coverage',        'audit_kpi_coverage.py',                'FAIL'),
    ('Segment tie',     'audit_segment_tie.py',                 'FAIL'),
    ('Format colors',   'audit_format_colors.py',               'FAIL'),
    ('Build cons sync', 'audit_build_cons_sync.py',             'FAIL'),
    ('DCF+Scenarios',   'audit_dcf_scenarios.py',               'FAIL'),
    ('Summary tab',     'audit_summary.py',                     'FAIL'),
    ('Sanity check',    'assumption_sanity_check_generic.py',   'FAIL'),
    # 2026-05-19: archetype compliance gate. Catches the methodology-discipline
    # failures Claude's standard audits miss (WARN grading, archetype invocation,
    # Base case justification, visual inspection sign-off). See feedback_track_record_before_tune.
    ('Archetype compliance', 'audit_archetype_compliance.py',   'FAIL'),
    # 2026-05-20 (Sid ask): fundamental coherence audit. Flags inconsistent forecasting
    # outcomes (rev~cons but margin diverges; EBITDA up but NI/FCF down; etc.). Each flag
    # requires a fundamental driver in methodology. Surfaces patterns the critique agent
    # specifically interrogates. Not a hard FAIL — flagged for critique agent / analyst.
    ('Coherence flags', 'audit_fundamental_coherence.py',       'WARN'),
]


def recalc(ticker: str) -> bool:
    """Use Excel COM to open + recalc + save the workbook (so data_only caches resolve)."""
    import os
    try:
        import win32com.client, pythoncom
        pythoncom.CoInitialize()
        # DispatchEx spawns a SEPARATE Excel instance (not attached to any open user session) —
        # avoids "Property Excel.Application.Visible can not be set" when the user has Excel open,
        # and never disturbs their workbooks. 2026-05-27.
        try:
            xl = win32com.client.DispatchEx('Excel.Application')
        except Exception:
            xl = win32com.client.Dispatch('Excel.Application')
        try:
            xl.Visible = False
        except Exception:
            pass  # separate instance may still reject; recalc works regardless
        xl.DisplayAlerts = False
        p = os.path.abspath(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models\{ticker}_Model_May_26.xlsx')
        wb = xl.Workbooks.Open(p)
        wb.Application.CalculateFullRebuild()
        wb.Save()
        wb.Close(SaveChanges=False)
        xl.Quit()
        time.sleep(0.5)
        return True
    except Exception as e:
        print(f"  ! recalc failed: {e}")
        return False


def run_one(ticker: str, recalc_first: bool = True) -> dict:
    print(f"\n{'#'*100}\n# {ticker} -- all audits\n{'#'*100}")
    if recalc_first:
        print(f"\n[recalc] Excel COM ...")
        recalc(ticker)

    results = {}
    for name, script, _ in AUDITS:
        script_path = BUILDER / script
        if not script_path.exists():
            results[name] = ('skipped', 0)
            continue
        try:
            r = subprocess.run(['python', str(script_path), ticker], capture_output=True, text=True, cwd=str(BUILDER))
            out = (r.stdout or '') + (r.stderr or '')
            # Find SUMMARY: line
            summary = None
            for line in out.split('\n'):
                if 'SUMMARY' in line or 'AUDIT RESULT' in line:
                    summary = line.strip()
                    break
            ok = r.returncode == 0
            results[name] = ('OK' if ok else 'FAIL', summary or '')
        except Exception as e:
            results[name] = ('error', str(e))

    print(f"\n{'-'*100}\nCONSOLIDATED -- {ticker}:")
    for name, (status, summ) in results.items():
        marker = '[OK]' if status == 'OK' else '[XX]' if status == 'FAIL' else '[-]'
        print(f"  {marker} {name:<18} {status:<5}  {summ}")
    return results


def main():
    args = sys.argv[1:]
    no_recalc = '--no-recalc' in args
    args = [a for a in args if a != '--no-recalc']
    if not args:
        print("Usage: python run_all_audits.py <TICKER> [<TICKER> ...] [--no-recalc]")
        sys.exit(2)
    summary = {}
    for t in args:
        summary[t.upper()] = run_one(t.upper(), recalc_first=not no_recalc)

    # Final grand summary
    if len(summary) > 1:
        print(f"\n{'='*100}\nGRAND SUMMARY ({len(summary)} tickers, {len(AUDITS)} audits each)\n{'='*100}")
        names = [a[0] for a in AUDITS]
        print(f"{'Ticker':<8} | " + ' | '.join(f"{n[:14]:<14}" for n in names))
        print('-' * 100)
        for t, results in summary.items():
            row = f"{t:<8} | "
            row += ' | '.join(f"{results.get(n, ('?', ''))[0]:<14}" for n in names)
            print(row)


if __name__ == '__main__':
    main()

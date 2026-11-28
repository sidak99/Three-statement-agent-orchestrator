"""One-off batch helper: rebuild + recalc + refresh + audit a list of tickers.
Skips tickers whose workbook is locked. Prints a per-ticker summary. NOT auto-saved
into the build script; just a session helper for the 2026-05-28 Phase C re-verify.
"""
import subprocess
import sys
import time
from pathlib import Path

TICKERS = ['HUBS', 'SPOT', 'WWW', 'KTB', 'ETSY', 'ONON', 'MNDY', 'PUIG']
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # Alt-Data/


def _wb_path(ticker):
    import importlib
    sys.path.insert(0, str(HERE / 'config_examples'))
    m = importlib.import_module(f'{ticker.lower()}_config')
    return str(m.CONFIG.identity.output_path)


def _is_locked(p):
    try:
        with open(p, 'r+b') as _:
            return False
    except (PermissionError, OSError):
        return True


def _run(cmd, timeout=180):
    r = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True, timeout=timeout, shell=False)
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main(tickers):
    summary = []
    for t in tickers:
        print(f"\n{'='*72}\n{t}\n{'='*72}")
        wb = _wb_path(t)
        if _is_locked(wb):
            print(f"  SKIP {t}: workbook locked: {wb}")
            summary.append((t, 'SKIP-LOCKED', '', '', ''))
            continue
        rc, out = _run([sys.executable, 'build_3statement_model.py', t], timeout=240)
        if rc != 0:
            print(f"  BUILD FAIL {t}: rc={rc}")
            print(out[-1500:])
            summary.append((t, f'BUILD-rc={rc}', '', '', ''))
            continue
        # 2026-05-28 fix: refresh_stock_prices.py (openpyxl save) BEFORE audit_errors.py
        # (Excel COM recalc + save). Previous order caused openpyxl save to strip the
        # Excel-cached formula values that data_only=True reads, making subsequent
        # va_consensus_delta + methodology_freshness audits report "(empty)" / "MISSING".
        _run([sys.executable, 'refresh_stock_prices.py', t], timeout=60)
        rc, out = _run([sys.executable, 'audit_errors.py', wb], timeout=180)
        if rc != 0:
            print(f"  RECALC errors {t}")
            print(out[-1000:])
        rc1, o1 = _run([sys.executable, 'audit_dcf_scenarios.py', t], timeout=60)
        rc2, o2 = _run([sys.executable, 'audit_model_comprehensive.py', t], timeout=120)
        # extract summary lines
        def _last_summary(s):
            for line in s.splitlines()[::-1]:
                if 'SUMMARY' in line.upper() or 'FAIL' in line:
                    return line.strip()
            return ''
        dcf_sum = ''
        for line in o1.splitlines():
            if 'SUMMARY' in line.upper():
                dcf_sum = line.strip(); break
        comp_sum = ''
        for line in o2.splitlines():
            if 'SUMMARY:' in line.upper():
                comp_sum = line.strip(); break
        print(f"  {t}: dcf={dcf_sum}  comp={comp_sum}")
        summary.append((t, 'OK' if (rc1 == 0 and rc2 == 0) else f'FAIL dcf={rc1} comp={rc2}', dcf_sum, comp_sum, ''))
    print(f"\n{'='*72}\nFINAL\n{'='*72}")
    for row in summary:
        print(f"  {row[0]:6s}  {row[1]:18s}  {row[2]:35s}  {row[3]}")


if __name__ == '__main__':
    args = sys.argv[1:] or TICKERS
    main(args)

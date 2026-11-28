"""One-off helper: emit a per-ticker "live values cheat sheet" for methodology refresh.

Pulls the cells that critiques most often flag as stale (PPS triplet, spot, FY27-31
NI vs cons deltas, share counts, DCF headline price) directly from the workbook.
Output: stdout report per ticker, or a single combined markdown file.

Usage:
  python _methodology_live_values.py                # all 9 tickers
  python _methodology_live_values.py HUBS ETSY      # specific tickers
"""
import sys
from pathlib import Path
import importlib
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'config_examples'))

TICKERS = ['HUBS', 'MNDY', 'SPOT', 'WWW', 'KTB', 'ETSY', 'PUIG', 'ONON', 'NVDA']


def _val(ws, r, c):
    v = ws.cell(r, c).value
    return v if isinstance(v, (int, float)) else None


def emit(ticker):
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    wb_path = str(cfg.identity.output_path)
    try:
        wb = load_workbook(wb_path, data_only=True)
    except Exception as e:
        print(f"\n## {ticker}\n  ERROR: {e}")
        return
    m = wb['Model']
    sc = wb['Scenarios'] if 'Scenarios' in wb.sheetnames else None
    dcf = wb['DCF'] if 'DCF' in wb.sheetnames else None
    cur = cfg.identity.reporting_currency
    sym = {'USD': '$', 'EUR': '€', 'CHF': 'CHF ', 'GBP': '£', 'JPY': '¥'}.get(cur, cur + ' ')

    print(f"\n## {ticker} ({cur})")
    print(f"  Workbook: {wb_path}")
    spot = _val(m, 2, 1)
    if spot: print(f"  Spot (Model!A2): {sym}{spot:.2f}")

    if sc:
        bear = _val(sc, 67, 3); base = _val(sc, 67, 4); bull = _val(sc, 67, 5)
        if all(x is not None for x in (bear, base, bull)) and spot:
            print(f"  Scenarios summary row 67 — Bear/Base/Bull PPS:")
            print(f"    Bear: {sym}{bear:.2f}  ({(bear/spot-1)*100:+.1f}%)")
            print(f"    Base: {sym}{base:.2f}  ({(base/spot-1)*100:+.1f}%)")
            print(f"    Bull: {sym}{bull:.2f}  ({(bull/spot-1)*100:+.1f}%)")

    if dcf:
        c49 = _val(dcf, 49, 3); c50 = _val(dcf, 50, 3); c51 = _val(dcf, 51, 3)
        a49 = dcf.cell(49, 1).value
        if c49: print(f"  DCF C49 ({a49 or 'Implied PPS'}): {sym}{c49:.2f}")
        if c51 is not None: print(f"  DCF C51 upside: {c51*100:+.1f}%")

    # Annual FY26-31 NI + cons deltas
    print(f"  FY26-31 Adj NI vs cons:")
    for c in range(60, 75):
        lab = m.cell(3, c).value
        if not isinstance(lab, str) or not lab.upper().startswith('FY'):
            continue
        if not lab.upper().endswith('E'):
            continue
        ni_mine = _val(m, 125, c)
        ni_cons = _val(m, 130, c)
        sh = _val(m, 253, c)
        if ni_mine and ni_cons and sh:
            delta = (ni_mine/ni_cons - 1) * 100
            print(f"    {lab}: mine {sym}{ni_mine:,.0f}M  cons {sym}{ni_cons:,.0f}M  {delta:+.1f}%  (WAD {sh:.2f}M)")

    # Run audit summaries
    import subprocess
    for audit, label in [('audit_model_comprehensive.py', 'comprehensive'),
                         ('audit_va_consensus_delta.py', 'va_cons'),
                         ('audit_data_coverage.py', 'data_coverage'),
                         ('audit_dcf_scenarios.py', 'dcf_scenarios')]:
        try:
            r = subprocess.run([sys.executable, str(HERE / audit), ticker],
                               capture_output=True, text=True, timeout=120)
            import re as _re
            line = None
            for L in (r.stdout or '').splitlines()[::-1]:
                if 'SUMMARY' in L.upper():
                    line = L.strip(); break
            print(f"  {label}: {line or '(no SUMMARY found)'}")
        except Exception as e:
            print(f"  {label}: ERROR {e}")


if __name__ == '__main__':
    args = [a.upper() for a in sys.argv[1:]] or TICKERS
    print(f"# Methodology refresh cheat sheet — generated {Path(__file__).name}")
    print(f"# Use these LIVE values to update each ticker's methodology .md brief.")
    for t in args:
        emit(t)

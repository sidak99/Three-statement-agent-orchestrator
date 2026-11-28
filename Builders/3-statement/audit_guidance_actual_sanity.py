"""audit_guidance_actual_sanity.py -- a GUIDED period that has since REPORTED must be within a
plausible beat/miss of its actual. A wild divergence signals a wrong-basis / mis-entered guide.

WHY (Sid 2026-06-10, RBLX): the guidance dict held quarterly Adj EBITDA guides of 80-200 and an
FY25 guide of 1,075 against reported headline actuals of 3.7-99 / 126 -- i.e. the guides were on
RBLX's COVENANT (bookings) basis, not the reported headline basis (the same covenant-vs-headline
confusion caught earlier, lurking in the GUIDANCE inputs); and the quarterly REVENUE guides
(796/887/975) were misaligned FY2024 values sitting under 2025 labels. These corrupt the archetype
/ half-beat logic. No gate compared a guide to the actual that period went on to report.

CHECK: for each guidance column that maps to a period the model now carries as an ACTUAL, compare
guide-mid to the reported actual. |guide/actual - 1| beyond a plausible beat/miss band (default
30%) -> FAIL (basis mismatch or data-entry error, not a beat). Forecast-period guides (no actual
yet) are skipped.

Usage: python audit_guidance_actual_sanity.py <TICKER>
Self-test: python audit_guidance_actual_sanity.py --selftest
"""
from __future__ import annotations
import sys
import re
import importlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
BAND = 0.30      # |guide/actual - 1| beyond this on a REPORTED period => implausible as a beat/miss
REV_BAND = 0.10  # AND |guide-actual| must exceed this fraction of revenue to be a wrong-basis flag
                 # (covenant-vs-headline basis errors are ~14-19% of rev; legitimate small-base
                 # Adj-EBITDA sandbag swings are ~6-7% of rev -> 0.10 separates them)
METRIC_ROW = {'revenue': 232, 'adj_ebitda': 70, 'adj_op_income': 91, 'gross_margin': None}
REV_ROW = 232


def flag(guide_mid, actual, band=BAND, revenue=None, rev_band=REV_BAND):
    """PURE. Returns (status, ratio) — FAIL if the guide diverges from the actual beyond `band`.

    revenue (optional): when supplied, a divergence is only a wrong-BASIS flag if it is also large
    RELATIVE TO REVENUE. A genuine basis error (covenant-vs-headline Adj EBITDA: guide 1075 vs actual
    126 = +753% AND ~$950M ≈ 19% of revenue) is large both ways. But a legitimate small-base swing —
    e.g. RBLX heavily sandbags Adj EBITDA: Q3-25 guide -$43M → actual +$45.7M = -194% (sign flip) but
    only $89M ≈ 6.5% of $1.36B revenue — is a real serial-beat, NOT a basis error. So require BOTH the
    %-divergence > band AND |guide-actual|/revenue > rev_band to FAIL. (2026-06-10, RBLX sandbagger.)"""
    if not isinstance(guide_mid, (int, float)) or not isinstance(actual, (int, float)) or actual == 0:
        return ('SKIP', None)
    r = guide_mid / actual - 1.0
    pct_flag = abs(r) > band
    if isinstance(revenue, (int, float)) and revenue > 0:
        rev_flag = abs(guide_mid - actual) / revenue > rev_band
        return (('FAIL' if (pct_flag and rev_flag) else 'OK'), r)
    return (('FAIL' if pct_flag else 'OK'), r)


def _is_forecast_label(lbl):
    return isinstance(lbl, str) and lbl.strip().upper().endswith('E')


def run(ticker: str) -> int:
    import openpyxl
    from openpyxl.utils import column_index_from_string as cidx
    sys.path.insert(0, str(HERE / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    g = getattr(getattr(cfg, 'guidance', None), 'values', None) or {}
    if not g:
        print(f"[guidance_actual_sanity] {ticker}: no guidance configured -> N/A")
        return 0
    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)
    ws = wb['Model']

    # guidance keys: (metric, col, 'mid'|'low'|'high'). Use mid (or low/high midpoint).
    cols = {}
    for k in g:
        if isinstance(k, tuple) and len(k) == 3:
            cols.setdefault((k[0], k[1]), {})[k[2]] = g[k]

    fails, oks, skips = [], [], []
    for (metric, col), parts in cols.items():
        row = METRIC_ROW.get(metric)
        if not row:
            continue
        gmid = parts.get('mid')
        if gmid is None and 'low' in parts and 'high' in parts:
            gmid = (parts['low'] + parts['high']) / 2.0
        try:
            ci = cidx(col)
        except Exception:
            continue
        lbl = ws.cell(3, ci).value
        if _is_forecast_label(lbl):
            skips.append(f"{metric} {col} ({lbl}): forecast period, no actual yet")
            continue
        actual = ws.cell(row, ci).value
        rev_period = ws.cell(REV_ROW, ci).value
        status, r = flag(gmid, actual, revenue=rev_period)
        if status == 'SKIP':
            continue
        if status == 'FAIL':
            fails.append(f"{metric} {col} ({lbl}): guide {gmid:.0f} vs reported actual {actual:.0f} "
                         f"= {r:+.0%} -- implausible as a beat/miss; likely wrong-basis or mis-entered guide")
        else:
            oks.append(f"{metric} {col} ({lbl}): guide {gmid:.0f} vs actual {actual:.0f} ({r:+.0%})")

    print("=" * 92)
    print(f"GUIDANCE vs REPORTED-ACTUAL SANITY -- {ticker}  (band +/-{BAND:.0%})")
    print("=" * 92)
    for o in oks:
        print(f"  OK   {o}")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"SUMMARY: {len(fails)} FAIL, {len(oks)} OK, {len(skips)} forecast-skipped "
          f"-> {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


def _selftest():
    cases = [
        (975, 1415, 'FAIL', 'RBLX Q4-25 revenue guide misaligned (-31%, beyond band)'),
        (796, 1035, 'OK', 'RBLX Q1-25 revenue -23% within 30% band (heuristic misses the smaller misaligns)'),
        (200, 3.7, 'FAIL', 'RBLX Q4-25 adj_ebitda covenant-basis guide vs headline actual'),
        (1075, 126, 'FAIL', 'RBLX FY25 adj_ebitda covenant guide vs headline actual'),
        (1035, 1035, 'OK', 'guide matches actual'),
        (1090, 1035, 'OK', 'guide +5% (normal beat)'),
        (255, 271, 'OK', 'FY26 headline guide vs model (within band)'),
    ]
    ok = True
    for gm, ac, exp, name in cases:
        st, _ = flag(gm, ac)
        if st != exp:
            ok = False; print(f"  MISS: {name}: got {st}, expected {exp}")
        else:
            print(f"  ok:   {name}: {st}")
    # revenue-normalized cases (the run() path): basis errors FAIL, legitimate sandbag-beats exempt
    rev_cases = [
        (-43, 45.7, 1360, 'OK', 'RBLX Q3-25 Adj EBITDA sandbag: guide -43 -> actual +45.7 (sign-flip, $89M=6.5% of rev) -- real serial-beat, NOT basis error'),
        (1075, 126, 4900, 'FAIL', 'RBLX FY25 covenant-vs-headline Adj EBITDA: $949M = 19% of rev -- real basis error'),
        (200, 3.7, 1415, 'FAIL', 'RBLX Q4-25 covenant guide vs headline: $196M = 14% of rev -- basis error'),
        (1135, 1359.6, 1359.6, 'OK', 'RBLX Q3-25 revenue sandbag: guide 1135 -> actual 1360 (+20%, within band anyway)'),
    ]
    for gm, ac, rv, exp, name in rev_cases:
        st, _ = flag(gm, ac, revenue=rv)
        if st != exp:
            ok = False; print(f"  MISS: {name}: got {st}, expected {exp}")
        else:
            print(f"  ok:   {name}: {st}")
    print("SELFTEST PASS" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(_selftest())
    if len(sys.argv) < 2:
        print("usage: python audit_guidance_actual_sanity.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))

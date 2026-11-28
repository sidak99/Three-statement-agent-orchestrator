"""detect_maintained_model.py -- classify a 3-statement model as MAINTAINED vs FRESH (rebuild-safe).

WHY (Sid 2026-06-03): Canalyst (Pasted_financials) is a ONE-TIME source used only for the FIRST build
of a company; it does NOT refresh. Ongoing quarterly actuals are added MANUALLY (quarterly-update skill)
straight into the Model tab. So an actively-maintained model carries hand-entered actuals that a rebuild
(build_3statement_model = copy template + re-fill from config + Canalyst) would WIPE -- it only knows
history up to the first build. (SNOW 2026-06-03: a rebuild wiped hand-slotted Q1-FY27 actuals.)

DETECTION SIGNAL (verified empirically 2026-06-03 against SNOW=maintained, BIRK/PUIG/RBLX=fresh):
A properly-built model fills its driver/total rows with FORMULAS -- hist cols link to Pasted_financials
(`=Pasted_financials!..`), forecast cols are computed formulas (`={c}300`, `=IF(..Build!..)`). The
quarterly-update skill, slotting an actual into a column, writes HARDCODED LITERAL numbers there
(Canalyst has no source for it). So: a period column with >=2 driver rows that are LITERAL numbers (not
formulas/PF-links) is a hand-slotted actual => the model is MAINTAINED and must NOT be rebuilt.
SNOW col31 (Q1-2027): r232 + r159 LITERAL. BIRK/PUIG/RBLX: zero literal driver cols. Clean separation.

The explicit `time_axis.manual_workbook_edits` flag (set by the skill / by hand) also forces MAINTAINED.

Usage:
    python detect_maintained_model.py SNOW          # one ticker
    python detect_maintained_model.py --all         # scan every config_examples/*_config.py
Exit code 0 always (diagnostic).
"""
from __future__ import annotations
import sys
from pathlib import Path

import openpyxl

BUILDER_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BUILDER_DIR / 'config_examples'))

# Driver/total rows that are ALWAYS formulas/PF-links in a built model; a LITERAL here = manual slot.
KEY_ROWS = {232: 'revenue', 159: 'SBC', 70: 'AdjEBITDA', 91: 'AdjEBIT', 125: 'AdjNI', 249: 'GAAP-NI'}
_MIN_LITERALS = 2   # >=2 literal driver rows in one column => hand-slotted actual (avoids a stray single literal)


def detect_manual_cols(get_formula, get_label, cols=range(11, 75)) -> list[dict]:
    """PURE detection core (testable in isolation). A period column whose driver rows (KEY_ROWS) hold
    >=2 non-zero LITERAL numbers (vs formulas/PF-links) is a hand-slotted actual.
      get_formula(row, col) -> cell's formula-or-value (data_only=False semantics)
      get_label(row, col)   -> cell's computed value (data_only=True semantics), used for the period label
    Returns a list of {col, period, literal_rows}."""
    manual = []
    for c in cols:
        if get_label(3, c) in (None, ''):
            continue
        lits = []
        for row, name in KEY_ROWS.items():
            v = get_formula(row, c)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v != 0:
                lits.append(name)
        if len(lits) >= _MIN_LITERALS:
            manual.append({'col': c, 'period': get_label(3, c), 'literal_rows': lits})
    return manual


def classify(ticker: str) -> dict:
    import importlib
    try:
        cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    except Exception as e:
        return {'ticker': ticker, 'status': 'ERROR', 'detail': f'config load failed: {e}'}
    path = Path(str(cfg.identity.output_path))
    explicit_flag = getattr(cfg.time_axis, 'manual_workbook_edits', None)
    if not path.exists():
        return {'ticker': ticker, 'status': 'NO_WORKBOOK', 'detail': str(path), 'explicit_flag': explicit_flag}
    try:
        wbf = openpyxl.load_workbook(str(path), data_only=False)['Model']
        wbv = openpyxl.load_workbook(str(path), data_only=True)['Model']
    except PermissionError:
        return {'ticker': ticker, 'status': 'LOCKED', 'detail': 'open in Excel; cannot inspect',
                'explicit_flag': explicit_flag}

    manual_cols = detect_manual_cols(lambda r, c: wbf.cell(r, c).value,
                                     lambda r, c: wbv.cell(r, c).value)

    maintained = bool(manual_cols or explicit_flag)
    return {
        'ticker': ticker,
        'status': 'MAINTAINED' if maintained else 'FRESH',
        'rebuild_safe': not maintained,
        'manual_actual_periods': [mc['period'] for mc in manual_cols],
        'manual_cols': manual_cols,
        'explicit_flag': explicit_flag,
    }


def _print(r: dict):
    s = r['status']
    if s in ('ERROR', 'NO_WORKBOOK', 'LOCKED'):
        print(f"  {r['ticker']:6} {s:11} {r.get('detail','')}"
              + (f"  flag='{r.get('explicit_flag')}'" if r.get('explicit_flag') else ''))
        return
    mark = 'DO-NOT-REBUILD' if s == 'MAINTAINED' else 'rebuild-safe '
    extra = ''
    if r['manual_actual_periods']:
        extra = f"  manual-actual cols: {r['manual_actual_periods']} ({r['manual_cols'][0]['literal_rows']}...)"
    if r['explicit_flag']:
        extra += f"  flag set"
    print(f"  {r['ticker']:6} {s:11} [{mark}]{extra}")


def main():
    args = sys.argv[1:]
    if args and args[0] != '--all':
        r = classify(args[0].upper())
        _print(r)
        # one-ticker mode: also print the actionable guidance
        if r['status'] == 'MAINTAINED':
            print(f"\n  => {args[0].upper()} is MAINTAINED. DO NOT rebuild (build_ticker/validate_ticker G1 would")
            print(f"     wipe the hand-slotted actuals). Fix issues by editing the workbook in place.")
            if not r['explicit_flag']:
                print(f"     Also: set time_axis.manual_workbook_edits in the config so the builder guard fires.")
        return
    tickers = sorted(p.stem[:-7].upper() for p in (BUILDER_DIR / 'config_examples').glob('*_config.py'))
    print("=" * 80)
    print("MAINTAINED-MODEL SCAN  (MAINTAINED = hand-slotted actuals present => DO NOT rebuild)")
    print("=" * 80)
    for t in tickers:
        _print(classify(t))


if __name__ == '__main__':
    main()

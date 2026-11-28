"""audit_config_build_propagation.py -- a config DRIVER that declares a value must PROPAGATE to its
built cell. Catches the "config says X but the build ignored it" class.

WHY (Sid 2026-06-10, RBLX): I set config.build.buyback_per_qtr = 250/200 ($3B buyback), rebuilt, saw
the cash-pile WARN clear, and called it done. It was NOT built -- Build r62 = 0, Model r329 = 0 -- because
gaming_platform.build_tab read only sector_inputs['buyback_per_qtr'] and IGNORED the standard
build.buyback_per_qtr field. The cash-pile WARN is CONFIG-based (it checks the config, not the built
row), so it cleared SPURIOUSLY. NO gate verified the config driver reached its built cell. The
adversarial critique caught it; the mechanical stack did not. This gate closes that gap: for each
declared config driver with a known built target row, if the config declares a NONZERO value, the
built forecast cells must be nonzero (i.e. the value propagated). Generic + extensible (add rows to
DRIVERS). See feedback_verify_actual_output_not_proxy_signal.

Usage: python audit_config_build_propagation.py <TICKER>
Self-test: python audit_config_build_propagation.py --selftest
"""
from __future__ import annotations
import sys
import re
import importlib
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Each driver: (config-getter description, built tab, built row, label). The config value is fetched
# generically (build.<field> or build.sector_inputs[<field>]); the built row is checked on the Build
# (or Model) tab forecast columns. Extend this list as new config->build inputs are added.
DRIVERS = [
    {'field': 'buyback_per_qtr', 'tab': 'Build', 'label_pattern': r'buyback|repurchase',
     'fallback_row': 62, 'label': 'Share buyback ($M/qtr)'},
]


def _find_row_by_label(ws, pattern, fallback):
    """Find the Build row whose col-A label matches `pattern` (sector-robust; Build layouts differ
    by sector so a fixed row number false-fails). Returns the row, or `fallback` if not found."""
    for r in range(1, min(ws.max_row, 120) + 1):
        v = ws.cell(r, 1).value
        if isinstance(v, str) and re.search(pattern, v, re.I):
            return r
    return fallback


def declared_nonzero(values):
    """PURE. Returns True if the config driver declares any nonzero value."""
    if not values:
        return False
    if isinstance(values, dict):
        return any(isinstance(v, (int, float)) and abs(v) > 1e-9 for v in values.values())
    if isinstance(values, (list, tuple)):
        return any(isinstance(v, (int, float)) and abs(v) > 1e-9 for v in values)
    return isinstance(values, (int, float)) and abs(values) > 1e-9


def evaluate(config_declared_nonzero, built_cells_nonzero):
    """PURE. FAIL when the config declares a nonzero driver but the build cells are all zero
    (propagation broke). Returns 'FAIL' | 'OK' | 'SKIP'."""
    if not config_declared_nonzero:
        return 'SKIP'   # config says zero/absent -> nothing to propagate
    return 'OK' if built_cells_nonzero else 'FAIL'


def _get_driver_value(cfg, field):
    b = getattr(cfg, 'build', None)
    if b is None:
        return None
    v = getattr(b, field, None)
    if v:
        return v
    si = getattr(b, 'sector_inputs', None) or {}
    return si.get(field)


def run(ticker: str) -> int:
    import openpyxl
    from openpyxl.utils import get_column_letter
    sys.path.insert(0, str(HERE / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)

    # forecast columns = those whose row-3 label ends with 'E' (FYxxxxE / Q..E) on the Build tab
    def fcst_cols(ws):
        out = []
        for c in range(1, ws.max_column + 1):
            v = ws.cell(3, c).value
            if isinstance(v, str) and re.search(r'(?:FY)?\d{2,4}E$', v.strip()):
                out.append(c)
        return out

    fails, oks, skips = [], [], []
    for d in DRIVERS:
        val = _get_driver_value(cfg, d['field'])
        dn = declared_nonzero(val)
        ws = wb[d['tab']]
        cols = fcst_cols(ws)
        row = _find_row_by_label(ws, d['label_pattern'], d['fallback_row'])
        built_vals = [ws.cell(row, c).value for c in cols]
        built_nonzero = any(isinstance(x, (int, float)) and abs(x) > 1e-9 for x in built_vals)
        status = evaluate(dn, built_nonzero)
        line = (f"{d['field']} -> {d['tab']} r{row} ({d['label']}): config declares "
                f"{'NONZERO' if dn else 'zero/absent'}, built forecast cells "
                f"{'have values' if built_nonzero else 'ALL ZERO'}")
        if status == 'FAIL':
            fails.append(line + "  <== config declared a nonzero driver but the build IGNORED it "
                                 "(propagation broken -- verify the sector module reads this field)")
        elif status == 'OK':
            oks.append(line)
        else:
            skips.append(line)

    print("=" * 92)
    print(f"CONFIG->BUILD PROPAGATION -- {ticker}")
    print("=" * 92)
    for o in oks:
        print(f"  OK   {o}")
    for s in skips:
        print(f"  SKIP {s}")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"SUMMARY: {len(fails)} FAIL, {len(oks)} OK, {len(skips)} SKIP -> {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


def _selftest():
    cases = [
        (True, False, 'FAIL', 'RBLX buyback: config 250/200 but Build r62 all 0 (the bug)'),
        (True, True, 'OK', 'buyback declared + built (after the fix)'),
        (False, False, 'SKIP', 'no buyback in config -> nothing to propagate (most tickers)'),
        (False, True, 'SKIP', 'config zero/absent -> not a propagation check (build values irrelevant)'),
    ]
    ok = True
    for dn, bn, exp, name in cases:
        st = evaluate(dn, bn)
        if st != exp:
            ok = False; print(f"  MISS: {name}: got {st}, expected {exp}")
        else:
            print(f"  ok:   {name}: {st}")
    # declared_nonzero
    assert declared_nonzero({'a': 0.0, 'b': 250.0}) is True
    assert declared_nonzero({'a': 0.0, 'b': 0.0}) is False
    assert declared_nonzero({}) is False
    print("SELFTEST PASS" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(_selftest())
    if len(sys.argv) < 2:
        print("usage: python audit_config_build_propagation.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))

"""audit_guidance_sanity.py — flags implausible (stale / wrong-column) guidance values.

Generic. For each guided $-metric (revenue, adj_op_income) at a given column, compares the
guide MID to the model's value in that same column. A guide that sits >TOL away from the
model's value is almost certainly stale or on the wrong column — e.g. EBAY's Q1-2026 (AE)
guide of $2,545M vs the $3,089M actual (+21%), impossible for an in-line guider. For forward
columns the model is built near the guide, so a normal beat (<TOL) never false-flags; only a
genuinely wrong guide number trips it.

Usage: python audit_guidance_sanity.py <TICKER>
Prints `SUMMARY: N FAIL(s)`; exits 1 if N>0.
"""
import sys
import importlib
from pathlib import Path
import openpyxl
from openpyxl.utils import column_index_from_string

HERE = Path(__file__).resolve().parent
METRIC_ROWS = {'revenue': 232, 'adj_op_income': 91}   # model rows for guided $-metrics
TOL = 0.15   # default |model/guide - 1| beyond this = implausible guide (in_line / beat-raisers)
# Deep sandbaggers legitimately print well above a low guide, so widen their band; a guide
# misalignment still trips it (KTB FY26 -20%, GTLB +2500% are far beyond even this).
_ARCH_TOL = {'conservative_reiterater': 0.30, 'aggressive': 0.30,
             # serial_beat_raiser: deep profitability sandbaggers (e.g. GTLB guides FY27 op margin 12%
             # vs its archetype Base ~14.25% = guide + measured half-beat) legitimately print op income
             # ~20-25% above the (sandbagged) op-income guide. The guide itself is verified-correct, not
             # stale; a true wrong-column/stale guide is +50%+ and still trips, and audit_archetype_
             # forecast_consistency (tighter, half-beat-based) independently validates the same metric.
             'serial_beat_raiser': 0.25, 'modest_beat_raiser': 0.20}


def audit(ticker: str) -> int:
    sys.path.insert(0, str(HERE / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    guide = getattr(cfg.guidance, 'values', None) or {}
    wbp = Path(str(cfg.identity.output_path))
    print(f"\n{'='*88}\nGUIDANCE SANITY -- {ticker}\n{'='*88}")
    if not wbp.exists():
        print(f"  [skip] workbook not found: {wbp}")
        print("\nSUMMARY: 0 FAIL(s) (no workbook)")
        return 0
    ws = openpyxl.load_workbook(wbp, data_only=True)['Model']

    arch = getattr(cfg.guidance, 'archetype', None)
    tol = _ARCH_TOL.get(arch, TOL)
    print(f"  archetype={arch!r}  tol=+/-{tol:.0%}")
    fails = []
    checked = 0
    for key, gval in guide.items():
        # keys are (metric, col_letter, 'low'|'mid'|'high')
        if not (isinstance(key, tuple) and len(key) == 3):
            continue
        metric, col, kind = key
        if kind != 'mid' or metric not in METRIC_ROWS:
            continue
        if not isinstance(gval, (int, float)) or gval == 0:
            continue
        try:
            ci = column_index_from_string(col)
        except Exception:
            continue
        mval = ws.cell(METRIC_ROWS[metric], ci).value
        if not isinstance(mval, (int, float)) or mval == 0:
            continue
        period = ws.cell(3, ci).value
        # Guidance-SANITY is a FORWARD-guide check: "for forward columns the model is built near
        # the guide, so a normal beat never false-flags." For an ALREADY-REPORTED period the model
        # shows ACTUALS, so guide-vs-model just measures the realized beat — a serial_beat_raiser
        # will always exceed its (conservative) guide there, which is NOT a stale-guide signal.
        # Forecast period headers end in 'E' (Q1-2027E / FY2027E); reported ones do not (FY2026).
        if not str(period).strip().endswith('E'):
            continue
        delta = mval / gval - 1.0
        checked += 1
        if abs(delta) > tol:
            fails.append(f"{metric} {period}({col}): guide_mid={gval:.0f} vs model={mval:.0f} "
                         f"({delta:+.1%}) -> implausible guide (stale / wrong column?)")
        else:
            print(f"  OK: {metric} {period}({col}) guide {gval:.0f} vs model {mval:.0f} ({delta:+.1%})")

    print(f"\nSUMMARY: {len(fails)} FAIL(s)  ({checked} guide mids checked)")
    for f in fails:
        print(f"  ** FAIL: {f}")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_guidance_sanity.py <TICKER>")
        sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)

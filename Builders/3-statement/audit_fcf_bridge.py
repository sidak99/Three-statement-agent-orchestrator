"""audit_fcf_bridge.py -- the FCF/Adj-EBITDA bridge must tie consensus COMPONENT-BY-COMPONENT.

WHY (Sid 2026-06-10, RBLX): the model's FCF tied consensus (1,200 vs 1,208) but ENTIRELY via
OFFSETTING component errors -- GAAP NI too small (+284 vs cons), SBC too low (-183), D&A too high
(+168) -- which net to ~0 at the aggregate. Every AGGREGATE gate (cons-divergence on revenue / GP /
adj_ebitda / FCF) stayed green because it only checks totals. A matching aggregate is NOT evidence
the components are right: it can be coincidental. This gate checks each bridge component against the
consensus reconciliation so offsetting errors can't pass.

DATA: the VA consensus reconciliation (net income, SBC, D&A, change-in-deferred-rev/cost, tax,
nonoperating) -- pulled from the VA REC tab and stored as Finance/<T>/Models/<T>_va_cons*adjebitda*.json
under key "reconciliation_components_consensus" (keyed by FY label, e.g. "FY-2026E").

  - If the reconciliation file exists: compare model FY+1/FY+2 components to cons; FAIL on any
    component diverging beyond max($100M, 15% of cons).
  - If it does NOT exist: WARN "reconciliation not pulled" -- this is the data-completeness gap that
    lets offsetting errors hide; the fix is to pull the VA REC tab for that ticker. (The fleet-wide
    cost-ratio cliffs are caught by audit_forecast_continuity.py regardless.)

Usage: python audit_fcf_bridge.py <TICKER>
Self-test: python audit_fcf_bridge.py --selftest
"""
from __future__ import annotations
import sys
import re
import json
import glob
import importlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent  # Alt-Data

# cons reconciliation key -> model row (CF statement)
COMP_ROW = {
    'net_income': 297,
    'sbc': 300,
    'd_and_a': 298,
    'change_deferred_rev': 309,
    # change_deferred_cor: model lumps it into r306 (prepaid & other assets) -- approximate, low weight
}
ABS_TOL = 100.0   # $M: ignore divergences smaller than this
REL_TOL = 0.15    # 15% of the cons component


def compare_component(model_val, cons_val, abs_tol=ABS_TOL, rel_tol=REL_TOL):
    """PURE. Returns (status, delta) for one bridge component. FAIL if |delta| beyond both tolerances."""
    if not isinstance(model_val, (int, float)) or not isinstance(cons_val, (int, float)):
        return ('SKIP', None)
    delta = model_val - cons_val
    thresh = max(abs_tol, rel_tol * abs(cons_val))
    return (('FAIL' if abs(delta) > thresh else 'OK'), delta)


def _find_recon(ticker):
    pats = [
        str(REPO / 'Finance' / ticker / 'Models' / f'{ticker}_va_cons*adjebitda*.json'),
        str(REPO / 'Finance' / ticker / 'Models' / f'{ticker}_cons_reconciliation*.json'),
    ]
    for p in pats:
        hits = sorted(glob.glob(p))
        if hits:
            return hits[-1]
    return None


def _fy_cols(ws):
    out = {}
    for c in range(1, ws.max_column + 1):
        v = ws.cell(3, c).value
        if isinstance(v, str):
            mm = re.match(r'FY(\d{4})E?', v.strip())
            if mm:
                out[int(mm.group(1))] = c
    return out


def run(ticker: str) -> int:
    import openpyxl
    sys.path.insert(0, str(HERE / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    recon_path = _find_recon(ticker)
    print("=" * 92)
    print(f"FCF / ADJ-EBITDA BRIDGE COMPONENT CHECK -- {ticker}")
    print("=" * 92)
    if not recon_path:
        print(f"  WARN: no VA consensus reconciliation file found for {ticker} "
              f"(Finance/{ticker}/Models/{ticker}_va_cons*adjebitda*.json).")
        print("        Component-level offsetting errors CANNOT be ruled out without it. "
              "Pull the VA REC tab (net income / SBC / D&A / change-in-deferred-rev&cost) to enable this gate.")
        print("SUMMARY: 0 FAIL, 1 WARN (reconciliation not pulled) -> PASS (continuity gate still applies)")
        return 0
    recon = json.loads(Path(recon_path).read_text(encoding='utf-8'))
    comps = recon.get('reconciliation_components_consensus', {})
    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)
    ws = wb['Model']
    fycols = _fy_cols(ws)
    print(f"  reconciliation: {Path(recon_path).name}")

    fails = []
    oks = []
    for fy_label, cons_comps in comps.items():
        mm = re.search(r'(\d{4})', fy_label)
        if not mm:
            continue
        fy = int(mm.group(1))
        col = fycols.get(fy)
        if not col:
            continue
        print(f"  -- {fy_label} (model FY{fy} col) --")
        for key, crow in COMP_ROW.items():
            cons_val = cons_comps.get(key)
            mval = ws.cell(crow, col).value
            status, delta = compare_component(mval, cons_val)
            if status == 'SKIP':
                continue
            line = f"    {key:<22} model {mval:>8.0f}  cons {cons_val:>8.0f}  delta {delta:+8.0f}"
            if status == 'FAIL':
                fails.append(f"{fy_label} {key}: model {mval:.0f} vs cons {cons_val:.0f} ({delta:+.0f}; "
                             f"|delta| > max(${ABS_TOL:.0f}M, {REL_TOL:.0%}))")
                print(line + "  <== FAIL")
            else:
                oks.append(line); print(line + "  OK")
    print(f"SUMMARY: {len(fails)} FAIL, {len(oks)} OK -> {'FAIL' if fails else 'PASS'}")
    if fails:
        print("  Offsetting-component errors (an aggregate FCF/EBITDA tie does NOT make these right):")
        for f in fails:
            print(f"    - {f}")
    return 1 if fails else 0


def _selftest():
    cases = [
        (-790, -1073, 'FAIL', 'RBLX NI too small'),
        (1008, 1191, 'FAIL', 'RBLX SBC too low'),
        (454, 286, 'FAIL', 'RBLX D&A too high'),
        (-262, -242, 'OK', 'deferred-cost close (delta 20)'),
        (1451, 1560, 'OK', 'deferred-rev delta 109 < max($100M,15%x1560=234)'),
        (6000, 6005, 'OK', 'revenue ties'),
    ]
    ok = True
    for mv, cv, exp, name in cases:
        st, _ = compare_component(mv, cv)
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
        print("usage: python audit_fcf_bridge.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))

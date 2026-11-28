"""audit_dividend_per_share.py - DPS populated + ties reported when the company pays a dividend.

Why (UTZ 2026-06-19): the model's Dividend-Per-Share chain (display r145, payout r146, ratio r147,
data r255) was entirely TEMPLATE-inherited — the builder wires the dividend CASH (r326 from config
dividend_per_period) but NEVER the per-share rows. So r255 sat empty and r145/146/147 were 0 hist
AND forecast, even though UTZ pays a dividend (Canalyst 'Dividend Per Share' = 0.054->0.063). No gate
caught it: the recon/Canalyst gates check Adj EBITDA/EBIT/NI/EPS (not DPS); va_delta tracks
rev/EBITDA/EPS/FCF; comprehensive checks BS/CF integrity. And an EMPTY data row reads as 0, not a
#REF/#DIV error literal -> the 'blank != error' class (cf. feedback_summary_layout_gate_and_blank_not_error).

This gate closes it, ticker-agnostic and unambiguous (one reported 'Dividend Per Share' figure — no
definitional minefield like Adj EBITDA):
  - Dividend-payer test: Canalyst 'Dividend Per Share' row exists with nonzero hist values.
  - If a payer: Model DPS (r145) must be (a) non-zero across hist, (b) tie reported DPS per hist
    period within tol, and (c) non-zero across forecast. Else FAIL (DPS chain not wired).
  - Non-payer (no nonzero reported DPS): r145=0 is correct -> PASS.
Writes {T}_dps_check.json. Usage: python audit_dividend_per_share.py <TICKER>
"""
from __future__ import annotations
import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

REPO = Path(__file__).resolve().parent
DPS_MODEL_ROW = 145          # template convention: r145 'DPS' display row
TOL = 0.05                   # hist DPS must tie reported within 5%


def _label_to_col(ws, row, lo=2, hi=400):
    out = {}
    for c in range(lo, hi):
        v = ws.cell(row=row, column=c).value
        if isinstance(v, str) and v.strip() and not v.strip().endswith('E'):
            out.setdefault(v.strip(), c)
    return out


def _find_pasted_dps_row(pf):
    for r in range(1, pf.max_row + 1):
        v = pf.cell(r, 1).value
        if not isinstance(v, str):
            continue
        s = v.lower().strip()
        if s == 'dividend per share' or (s.startswith('dividend per share')
                                         and 'consensus' not in s and 'growth' not in s and '%' not in s):
            if any(isinstance(pf.cell(r, c).value, (int, float)) for c in range(2, pf.max_column + 1)):
                return r
    return None


def _write(out_dir, ticker, status, fails, oks, note):
    try:
        (out_dir / f'{ticker}_dps_check.json').write_text(json.dumps({
            'ticker': ticker, 'audit': 'audit_dividend_per_share', 'gate_type': 'E7_dps_populated',
            'generated_at': datetime.now().isoformat(timespec='seconds'), 'pass_status': status,
            'note': note, 'counts': {'fails': len(fails), 'oks': len(oks)},
            'fails': fails, 'oks': oks}, indent=2), encoding='utf-8')
    except Exception as e:
        print(f"  (could not write check json: {e})")


def run(ticker: str) -> int:
    T = ticker.upper()
    if str(REPO / 'config_examples') not in sys.path:
        sys.path.insert(0, str(REPO / 'config_examples'))
    try:
        cfg = importlib.import_module(f'{T.lower()}_config').CONFIG
        out_path = Path(str(cfg.identity.output_path))
    except Exception as e:
        print(f"  ** FAIL  cannot resolve config/output_path: {e}")
        return 1
    if not out_path.exists():
        print(f"  ** FAIL  workbook not found: {out_path}")
        return 1

    wb = openpyxl.load_workbook(out_path, data_only=True)
    ws, pf = wb['Model'], wb['Pasted_financials']
    fails, oks = [], []

    dps_row = _find_pasted_dps_row(pf)
    if dps_row is None:
        _write(out_path.parent, T, 'PASS', fails, oks, "no Canalyst 'Dividend Per Share' row — treating as non-dividend-payer")
        print("  PASS (no reported DPS row; non-payer — r145=0 is correct)")
        return 0

    mcols, pcols = _label_to_col(ws, 3, 2, 75), _label_to_col(pf, 5, 2, pf.max_column + 1)
    common = [p for p in mcols if p in pcols]
    # Is it a dividend-payer? (any nonzero reported hist DPS)
    rep = {p: pf.cell(dps_row, pcols[p]).value for p in common
           if isinstance(pf.cell(dps_row, pcols[p]).value, (int, float))}
    payer = any(abs(v) > 1e-9 for v in rep.values())
    if not payer:
        _write(out_path.parent, T, 'PASS', fails, oks, 'reported DPS all zero — non-payer')
        print("  PASS (reported DPS all zero; non-payer)")
        return 0

    # Payer: model r145 must be non-zero hist + forecast, and hist must tie reported DPS.
    hist_model = {p: ws.cell(DPS_MODEL_ROW, mcols[p]).value for p in mcols
                  if p in rep and isinstance(ws.cell(DPS_MODEL_ROW, mcols[p]).value, (int, float))}
    # forecast cols = Model row-3 labels ending 'E'
    fcst_vals = [ws.cell(DPS_MODEL_ROW, c).value for lbl, c in _label_to_col_incl_fcst(ws).items()
                 if lbl.endswith('E') and isinstance(ws.cell(DPS_MODEL_ROW, c).value, (int, float))]

    if hist_model and all(abs(v) < 1e-9 for v in hist_model.values()):
        fails.append({'scope': 'hist', 'reason': 'dps_all_zero',
                      'message': "company pays a dividend but Model DPS (r145) is 0 across ALL hist periods — DPS chain not wired"})
    else:
        for p in sorted(hist_model):
            mv, rv = hist_model[p], rep.get(p)
            if not isinstance(rv, (int, float)) or rv == 0:
                continue
            dev = (mv - rv) / abs(rv)
            rec = {'period': p, 'model_dps': round(mv, 4), 'reported_dps': round(rv, 4),
                   'dev_pct': round(dev * 100, 2)}
            (fails if abs(dev) > TOL else oks).append(
                {**rec, **({'reason': 'hist_dps_off'} if abs(dev) > TOL else {})})
    if fcst_vals and all(abs(v) < 1e-9 for v in fcst_vals):
        fails.append({'scope': 'forecast', 'reason': 'fcst_dps_zero',
                      'message': "Model DPS (r145) is 0 across ALL forecast periods despite a dividend-payer"})

    status = 'PASS' if not fails else 'FAIL'
    print(f"  reported DPS row: Pasted r{dps_row} | payer=True | hist periods checked={len(hist_model)}")
    for f in fails:
        print(f"  ** FAIL {f.get('scope', f.get('period',''))}: {f.get('message') or f}")
    print(f"\nSUMMARY: {len(fails)} FAIL, {len(oks)} OK -> {status}")
    if fails:
        print("  FIX: wire the DPS chain — hist r255 = Canalyst 'Dividend Per Share'; forecast r145 ="
              " modeled dividend / shares; annual r145/r146 = SUM(quarters). NOT a tolerance to loosen.")
    _write(out_path.parent, T, status, fails, oks, f"payer; reported DPS row r{dps_row}")
    return 0 if status == 'PASS' else 1


def _label_to_col_incl_fcst(ws, row=3, lo=2, hi=75):
    out = {}
    for c in range(lo, hi):
        v = ws.cell(row=row, column=c).value
        if isinstance(v, str) and v.strip():
            out.setdefault(v.strip(), c)
    return out


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_dividend_per_share.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))

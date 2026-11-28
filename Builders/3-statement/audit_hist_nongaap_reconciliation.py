"""audit_hist_nongaap_reconciliation.py - HIST NON-GAAP fidelity gate (2026-06-01, Sid directive).

THE MISSING NON-GAAP ANALOG OF E1-E4.

The model embeds variance rows (E1 r342 / E2 r348 / E3 r352 / E4 r358) that tie hist
GAAP EBIT/EBT/NI/CFO to Canalyst-reported. But the NON-GAAP thesis metrics --
Adj EBITDA (r70), Adj EBIT (r91), Adj NI (r125), Adj EPS (r129) -- were NEVER tied to
company-reported. They were only:
  - checked for INTERNAL algebra (comprehensive D6: r125 = r123*(1-r124)), which passes
    even when r123 itself is wrong (e.g. EBAY zero-finance overstated FY2025 Adj EPS +6.2%);
  - compared to CONSENSUS (va_delta), which for hist periods is hand-populated -> if cons is
    set = the wrong model value, the check is tautological (passes on a defect).

This gate closes that hole. For each hist period in CONFIG.reported_nongaap (sourced from
company press releases / 8-K exhibits -- NOT the per-ticker-fragile Canalyst r178-180), it
compares the model's non-GAAP rows to the reported value and FAILs on any deviation > tol.

  CONFIG.reported_nongaap = {
      'FY2025':  {'adj_eps': 5.52, 'adj_ni': 2583.0},
      'Q1-2026': {'adj_eps': 1.66, 'adj_ni': 760.0},
      ...
  }
  CONFIG.reported_nongaap_tol = 0.005   # +/-0.5% default (Sid 2026-06-01: hist must match reported within 0.5%)

NO ANCHORS => FAIL ('unverified'): a model whose non-GAAP hist metrics have never been tied
to reported is NOT validated. Populate anchors from the press releases to clear it.

Writes {T}_hist_nongaap_recon_check.json.  Usage: python audit_hist_nongaap_reconciliation.py <TICKER>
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

# Non-GAAP thesis metric -> Model tab row. These are the rows va_delta / the methodology cite.
METRIC_ROWS = {
    'adj_ebitda': 70,   # r70 Adj EBITDA
    'adj_ebit':   91,   # r91 Adj EBIT (ex SBC)
    'adj_ni':     125,  # r125 Adj Net income (ex SBC)
    'adj_eps':    129,  # r129 Adj EPS - Diluted
    # 2026-06-05 (SPOT): GAAP/IFRS + FCF anchor metrics for reporters that publish NO
    # non-GAAP profit lines (Spotify reports IFRS OI/NI + FCF only). Anchoring what the
    # company actually publishes is the fidelity check; the adj_* rows have no company
    # analogue for such tickers.
    'gaap_oi':    242,  # r242 GAAP Income from operations
    'gaap_ni':    249,  # r249 GAAP Net income
    'fcf':        191,  # r191 FCF (pre-SBC basis; = CFO - capex for IFRS reporters)
}
METRIC_LABEL = {
    'adj_ebitda': 'Adj EBITDA (r70)',
    'adj_ebit':   'Adj EBIT (r91)',
    'adj_ni':     'Adj NI (r125)',
    'adj_eps':    'Adj EPS dil (r129)',
    'gaap_oi':    'GAAP/IFRS OI (r242)',
    'gaap_ni':    'GAAP/IFRS NI (r249)',
    'fcf':        'FCF (r191)',
}


def audit(ticker: str) -> int:
    ticker = ticker.upper()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.path.insert(0, str(REPO))
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG

    anchors = getattr(cfg, 'reported_nongaap', {}) or {}
    tol = float(getattr(cfg, 'reported_nongaap_tol', 0.005))

    out_path = Path(str(cfg.identity.output_path))
    print(f"\n{'=' * 92}")
    print(f"HIST NON-GAAP RECONCILIATION -- {ticker}  (model vs company-reported, tol +/-{tol:.1%})")
    print(f"{'=' * 92}\n")

    fails, oks, warns = [], [], []

    # No anchors => the non-GAAP thesis metrics are UNVERIFIED against reported. That is a FAIL.
    if not anchors:
        msg = ("no CONFIG.reported_nongaap anchors supplied -> hist non-GAAP metrics (Adj EBITDA/EBIT/"
               "NI/EPS) are UNVERIFIED against company-reported. Add anchors from the earnings press "
               "releases (8-K exhibits). This is the non-GAAP analog of E1-E4; an unverified model is "
               "not validated.")
        print(f"  ** FAIL  {msg}")
        fails.append({'period': '*', 'metric': '*', 'reason': 'no_anchors', 'message': msg})
        _write_check(out_path, ticker, 'FAIL', fails, oks, warns, tol)
        print(f"\nSUMMARY: {len(fails)} FAIL, 0 OK, 0 WARN -> FAIL (no anchors)")
        return 1

    if not out_path.exists():
        print(f"  ** FAIL  workbook not found: {out_path}")
        _write_check(out_path, ticker, 'FAIL',
                     [{'period': '*', 'metric': '*', 'reason': 'no_workbook', 'message': str(out_path)}],
                     oks, warns, tol)
        return 1

    ws = openpyxl.load_workbook(out_path, data_only=True)['Model']
    # period label (row 3) -> column index
    label_to_col = {}
    for c in range(8, 72):
        lbl = ws.cell(row=3, column=c).value
        if lbl:
            label_to_col[str(lbl).strip()] = c

    print(f"  {'Period':<10} {'Metric':<20} {'Model':>12} {'Reported':>12} {'Delta':>9}  Status")
    print(f"  {'-'*10} {'-'*20} {'-'*12} {'-'*12} {'-'*9}  {'-'*6}")

    for period, metrics in anchors.items():
        col = label_to_col.get(str(period).strip())
        if col is None:
            msg = (f"period label '{period}' not found in Model row 3 "
                   f"(available e.g. {', '.join(list(label_to_col)[:6])} ...). Fix the anchor key.")
            print(f"  ** FAIL  {msg}")
            fails.append({'period': period, 'metric': '*', 'reason': 'bad_label', 'message': msg})
            continue
        # forecast columns end with 'E' -> reported anchors must be HIST/actual periods only
        if str(period).strip().endswith('E'):
            msg = f"period '{period}' is a FORECAST column (ends 'E'); reported anchors must be actuals."
            print(f"  [WARN] {msg}")
            warns.append({'period': period, 'message': msg})
            continue
        for metric, reported in metrics.items():
            mkey = metric.strip().lower()
            if mkey not in METRIC_ROWS:
                warns.append({'period': period, 'metric': metric,
                              'message': f"unknown metric '{metric}' (expected {list(METRIC_ROWS)})"})
                continue
            if not isinstance(reported, (int, float)):
                warns.append({'period': period, 'metric': metric,
                              'message': f"non-numeric reported value {reported!r}"})
                continue
            row = METRIC_ROWS[mkey]
            model_val = ws.cell(row=row, column=col).value
            cl = get_column_letter(col)
            if not isinstance(model_val, (int, float)):
                msg = f"model {cl}{row} is non-numeric ({model_val!r}) -- cannot reconcile"
                print(f"  ** FAIL  {period:<8} {METRIC_LABEL[mkey]:<20} {str(model_val)[:12]:>12} "
                      f"{reported:>12,.2f}  {'n/a':>9}  FAIL")
                fails.append({'period': period, 'metric': mkey, 'reason': 'non_numeric_model',
                              'model_cell': f'{cl}{row}', 'reported': reported, 'message': msg})
                continue
            denom = abs(reported) if reported else 1.0
            delta = (model_val - reported) / denom
            rec = {'period': period, 'metric': mkey, 'model_cell': f'{cl}{row}',
                   'model': round(model_val, 4), 'reported': reported, 'delta_pct': round(delta * 100, 2)}
            status = 'OK' if abs(delta) <= tol else 'FAIL'
            print(f"  {'**FAIL' if status=='FAIL' else '      '} {period:<8} {METRIC_LABEL[mkey]:<20} "
                  f"{model_val:>12,.2f} {reported:>12,.2f} {delta*100:>+8.2f}%  {status}")
            (fails if status == 'FAIL' else oks).append(rec)

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {len(fails)} FAIL, {len(oks)} OK, {len(warns)} WARN -> {pass_status}")
    if fails:
        print("\n  FIX: a FAIL means the model's computed non-GAAP metric does NOT match what the company")
        print("       reported. This is a real hist-fidelity defect (e.g. wrong finance/tax/SBC bridge),")
        print("       NOT a tolerance to loosen. Trace the bridge for that period and fix it.")
    _write_check(out_path, ticker, pass_status, fails, oks, warns, tol)
    return 0 if pass_status == 'PASS' else 1


def _write_check(out_path, ticker, pass_status, fails, oks, warns, tol):
    try:
        check = {
            'ticker': ticker,
            'audit': 'audit_hist_nongaap_reconciliation',
            'gate_type': 'E5_hist_nongaap_fidelity',
            'generated_at': datetime.now().isoformat(timespec='seconds'),
            'pass_status': pass_status,
            'any_warn': bool(warns),
            'tolerance_pct': round(tol * 100, 2),
            'counts': {'fails': len(fails), 'oks': len(oks), 'warns': len(warns)},
            'fails': fails, 'oks': oks, 'warns': warns,
            'guidance': (
                'PASS - every supplied hist non-GAAP anchor ties model within tolerance.'
                if pass_status == 'PASS' else
                ('FAIL - no reported_nongaap anchors: non-GAAP hist metrics UNVERIFIED. Populate from '
                 'press releases.' if any(f.get('reason') == 'no_anchors' for f in fails) else
                 'FAIL - model non-GAAP metric(s) deviate from company-reported beyond tolerance. Fix '
                 'the per-period bridge (finance/tax/SBC), do NOT loosen tolerance.')),
        }
        p = Path(str(out_path)).parent / f'{ticker}_hist_nongaap_recon_check.json'
        p.write_text(json.dumps(check, indent=2, default=str), encoding='utf-8')
        print(f"[hist_nongaap_recon_check] Wrote {p.name} - {pass_status}")
    except Exception as e:
        print(f"[hist_nongaap_recon_check] could not write: {e}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_hist_nongaap_reconciliation.py <TICKER>")
        sys.exit(2)
    sys.exit(audit(sys.argv[1]))


if __name__ == '__main__':
    main()

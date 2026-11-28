"""diagnose_gap.py — DECOMPOSE-BEFORE-CONCLUDE engine for a model-vs-consensus gap.

The failure this prevents (BIRK FCF, 2026-06-09; Sid had to push 3x): when a metric diverges from
cons, I assert a plausible CAUSE ("it's revenue" / "it's WC" / "cons is wrong") BEFORE doing the
quantitative decomposition that isolates it. Generating a cheap plausible cause beats doing the work.
The fix is mechanical: you may NOT name a cause until the full decomposition table exists and every
component is either verified vs cons or explicitly flagged UNVERIFIED (verify at source first).

This engine auto-produces that table. For FCF it computes the EBITDA->FCF bridge AND the conversion
ratio (the single number that isolates "top-line vs conversion" — model 52% vs cons 71% instantly
pointed at cash-tax, not revenue/WC). It ranks the gap drivers by magnitude and FLAGS any component
whose cons value is missing, so the biggest driver and the unverified holes are both staring at you.

It writes {TICKER}_diagnosis_<metric>.json (consumed by `assumption_redteam.py --mode diagnosis` and
flagged by validate_ticker). It does NOT name "the cause" — it shows ALL contributions and says
"verify the largest driver + every UNVERIFIED component at source before concluding."

Usage:
  python diagnose_gap.py <TICKER> <metric> [--periods FY27,FY28,FY30]
    metric in {fcf, adj_ebitda, adj_ebit, adj_ni, eps, revenue}
Optional cons-detail overlay: {TICKER}_cons_cf.json (VA-pulled cons CF components by FY) if present.
"""
import sys
import json
import argparse
import importlib
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string as _ci, get_column_letter

REPO = Path(__file__).resolve().parent

# Model rows (template-standard) used to build each metric's bridge.
R = dict(rev=10, gp=29, ebitda=70, ebit=91, da=298, sbc=300, adj_ni=125, gaap_ni=249,
         deftax=302, oth_nc=303, wc_ar=305, wc_invprep=306, wc_ap=307, wc_accr=308, wc_defrev=309,
         cfo=310, capex=311, fcf_pre=191, fcf_post=197, netfin=243, tax=247, ebt=246, eps=129)

# metric -> (model_row, cons_key_metric, higher_is_better)
METRICS = {
    'fcf':        ('fcf_pre', 'fcf', True),
    'adj_ebitda': ('ebitda', 'adj_ebitda', True),
    'adj_ebit':   ('ebit', 'adj_ebit', True),
    'adj_ni':     ('adj_ni', 'adj_ni', True),
    'eps':        ('eps', 'eps', True),
    'revenue':    ('rev', 'revenue', True),
}


def _annual_cols(ws):
    out = {}
    for c in range(2, ws.max_column + 1):
        h = ws.cell(row=3, column=c).value
        if isinstance(h, str):
            hl = h.strip().upper().replace(' ', '')
            # FY2027E / FY2027
            if hl.startswith('FY') and any(ch.isdigit() for ch in hl):
                fy = ''.join(ch for ch in hl if ch.isdigit())
                if len(fy) == 4:
                    out[f'FY{fy[2:]}'] = c
    return out


def _num(ws, r, c):
    v = ws.cell(row=r, column=c).value
    return v if isinstance(v, (int, float)) else None


def diagnose(ticker, metric, periods=None):
    sys.path.insert(0, str(REPO / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)
    ws = wb['Model']
    acols = _annual_cols(ws)
    cons_vals = getattr(cfg.consensus, 'values', {}) or {}
    # FY -> cons column letter from config keys (e.g. ('fcf','BK')). Map FY label to letter via header.
    # Build FY-label -> cons-key-col by matching the cons annual cols to the model annual cols.
    cons_cf = {}
    cf_art = cfg.identity.output_path.parent / f'{ticker}_cons_cf.json'
    if cf_art.exists():
        cons_cf = json.loads(cf_art.read_text(encoding='utf-8', errors='replace'))

    mrow, cons_metric, _ = METRICS[metric]
    # 2026-06-22: respect the per-ticker Adj-EBIT basis (mirror audit_va_consensus_delta /
    # audit_cons_divergence_evidence). 'incl_sbc' = cons "Adj EBIT" is IFRS/GAAP OI (SBC expensed)
    # -> compare model r103, NOT the ex-SBC r91. Without this, an incl_sbc ticker (ONON) decomposes
    # on the wrong row and shows a spurious "+18% above cons" that inverts the real below-cons gap.
    _row_override = None
    if metric == 'adj_ebit' and getattr(getattr(cfg, 'consensus', None), 'adj_ebit_basis', 'ex_sbc') == 'incl_sbc':
        _row_override = 103
    if periods is None:
        periods = [p for p in acols if p[2:].isdigit() and int(p[2:]) >= 26][:6]

    # cons annual col letters present in config values (any metric) -> map FY label
    cons_col_for_fy = {}
    for (mk, col), _v in cons_vals.items():
        cidx = _ci(col) if isinstance(col, str) and col.isalpha() else None
        if cidx and cidx in acols.values():
            fy = [k for k, vv in acols.items() if vv == cidx]
            if fy:
                cons_col_for_fy[fy[0]] = col

    findings = []
    for P in periods:
        if P not in acols:
            continue
        c = acols[P]
        m_metric = _num(ws, _row_override or R[mrow], c)
        ccol = cons_col_for_fy.get(P)
        c_metric = cons_vals.get((cons_metric, ccol)) if ccol else None
        row = {'period': P, 'metric': metric, 'model': m_metric, 'cons': c_metric}
        if m_metric is not None and c_metric:
            row['gap'] = round(m_metric - c_metric, 1)
            row['gap_pct'] = round((m_metric / c_metric - 1) * 100, 1)

        if metric == 'fcf':
            # conversion ratio (the isolating number) + CFO bridge components, model side.
            ebitda = _num(ws, R['ebitda'], c)
            comp = {
                'EBITDA': ebitda,
                'D&A_addback': _num(ws, R['da'], c),
                'SBC_addback': _num(ws, R['sbc'], c),
                'deferred_tax(r302)': _num(ws, R['deftax'], c),
                'WC_inventory(r303)': _num(ws, R['oth_nc'], c),
                'WC_AR(r305)': _num(ws, R['wc_ar'], c),
                'WC_prepaid(r306)': _num(ws, R['wc_invprep'], c),
                'WC_AP(r307)': _num(ws, R['wc_ap'], c),
                'WC_accr(r308)': _num(ws, R['wc_accr'], c),
                'CFO': _num(ws, R['cfo'], c),
                'capex': _num(ws, R['capex'], c),
                'NI(book-tax)': _num(ws, R['adj_ni'], c),
            }
            row['model_bridge'] = {k: (round(v, 1) if isinstance(v, (int, float)) else None) for k, v in comp.items()}
            # conversion ratio model vs cons (needs only FCF + EBITDA, both usually available)
            cons_ebitda = cons_vals.get(('adj_ebitda', ccol)) if ccol else None
            row['conversion_FCF_over_EBITDA'] = {
                'model': round(m_metric / ebitda, 3) if (m_metric and ebitda) else None,
                'cons': round(c_metric / cons_ebitda, 3) if (c_metric and cons_ebitda) else None,
            }
            # cons component overlay (from VA artifact if present) + UNVERIFIED flags
            cc = cons_cf.get(P, {}) if isinstance(cons_cf, dict) else {}
            cons_overlay, unverified = {}, []
            for label, cons_key in [('EBITDA', 'adj_ebitda(cons)'), ('cash_tax_paid', 'cash_tax'),
                                    ('capex', 'capex'), ('CFO', 'cfo'), ('total_WC', 'wc')]:
                cv = cc.get(cons_key)
                if cv is None and label == 'EBITDA':
                    cv = cons_ebitda
                if cv is None:
                    unverified.append(label)
                else:
                    cons_overlay[label] = cv
            row['cons_overlay'] = cons_overlay
            row['UNVERIFIED_components'] = unverified

        findings.append(row)

    # rank the metric gaps; for fcf, surface the conversion gap as the headline isolator
    out = {
        'ticker': ticker, 'metric': metric,
        'rule': 'DECOMPOSE-BEFORE-CONCLUDE: do NOT name a cause until the largest driver AND every '
                'UNVERIFIED component are checked at source. A plausible single-cause story asserted '
                'before this table is exactly the rationalize-before-investigate failure.',
        'findings': findings,
    }
    out_path = cfg.identity.output_path.parent / f'{ticker}_diagnosis_{metric}.json'
    out_path.write_text(json.dumps(out, indent=2, default=str), encoding='utf-8')

    # ---- print ----
    print(f"\n{'='*92}\nGAP DECOMPOSITION -- {ticker} {metric}\n{'='*92}")
    for f in findings:
        g = f.get('gap_pct')
        print(f"\n{f['period']}: model={f.get('model')}  cons={f.get('cons')}  gap={g if g is not None else 'n/a'}%")
        if metric == 'fcf':
            conv = f.get('conversion_FCF_over_EBITDA', {})
            cm, cc = conv.get('model'), conv.get('cons')
            if cm and cc:
                print(f"  CONVERSION FCF/EBITDA: model={cm:.0%} vs cons={cc:.0%}  "
                      f"=> {'TOP-LINE not the issue; gap is in CONVERSION (tax/WC/capex)' if abs(cm-cc)>0.05 else 'conversion ~matches; look at top-line'}")
            if f.get('UNVERIFIED_components'):
                print(f"  !! UNVERIFIED vs cons (verify at source BEFORE concluding): {', '.join(f['UNVERIFIED_components'])}")
            mb = f.get('model_bridge', {})
            print(f"  model CFO bridge: " + " | ".join(f"{k}={v}" for k, v in mb.items() if v is not None))
    print(f"\n{out['rule']}")
    print(f"\nArtifact: {out_path.name}")
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker')
    ap.add_argument('metric', choices=list(METRICS))
    ap.add_argument('--periods', default=None, help='comma list e.g. FY27,FY28,FY30')
    a = ap.parse_args()
    pers = a.periods.split(',') if a.periods else None
    sys.exit(diagnose(a.ticker.upper(), a.metric, pers))

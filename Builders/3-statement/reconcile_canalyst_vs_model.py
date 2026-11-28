"""reconcile_canalyst_vs_model.py -- comprehensive Canalyst-vs-model reconciliation.

WHY (Sid 2026-06-03): the model sums mapped Canalyst lines into subtotals; Canalyst reports those
subtotals (and non-GAAP figures) independently. Any unmapped/mis-mapped line makes them diverge. The
existing checks are PIECEMEAL + CONFIG-DEPENDENT (E1-E4 GAAP IS/CFO; EBSA/EBSE BS but only if
validation_rows is populated; E5 non-GAAP but only if reported_nongaap anchors are hand-entered). BIRK's
$355.8M BS break (unmapped Treasury shares r947) slipped through because EBSA/EBSE weren't configured.

This tool reconciles every Canalyst-reported total against the model's computed subtotal, across all
three statements (IS/BS/CF), GAAP AND non-GAAP, for EVERY historical period, by AUTO-DISCOVERING
Canalyst's own total rows (no per-ticker config dependency) with a POSITIVE CONTROL, and flags anything
it cannot check as an explicit COVERAGE GAP (never a silent pass). Direct observation, not inference.

Architecture: reconcile_core() is a PURE function (synthetic self-test in test_reconcile.py). The
discovery/alignment layer reads the workbook and feeds observations into it.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

BUILDER_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BUILDER_DIR / 'config_examples'))

# concept -> (model_row, [canalyst label regexes], statement, point_in_time)
# point_in_time=True (BS) aligns to the period-END column; False (IS/CF flows) aligns to the period column.
CONCEPTS = [
    # ---- GAAP income statement ----
    ('Revenue',            232, [r'^\s*total\s+revenue\s*,?\s*mm', r'^\s*net\s+revenue', r'^\s*total\s+net\s+revenue', r'^\s*revenue\s*,?\s*mm'], 'IS', False),
    ('Gross profit',       234, [r'^\s*gross\s+profit\b(?!.*non)'], 'IS', False),
    ('GAAP operating income', 242, [r'^\s*operating\s+(income|profit)\b(?!.*non)', r'^\s*(income|profit)\s+from\s+operations'], 'IS', False),
    ('GAAP pretax income', 246, [r'^\s*(income|profit).*(before|pre).*tax', r'^\s*pretax'], 'IS', False),
    ('GAAP net income',    249, [r'^\s*net\s+income\b(?!.*non)(?!.*per)'], 'IS', False),
    # ---- balance sheet (point-in-time) ----
    ('Total assets',       273, [r'^\s*total\s+assets\s*$', r'^\s*total\s+assets\s*,?\s*mm'], 'BS', True),
    ('Total liabilities',  284, [r'^\s*total\s+liabilities\s*$', r'^\s*total\s+liabilities\s*,?\s*mm'], 'BS', True),
    ('Total equity',       291, [r'^\s*total\s+(SE|shareholders.?\s*equity|stockholders.?\s*equity)\s*$', r'^\s*total\s+equity\s*$'], 'BS', True),
    ('Total L&E',          293, [r'liabilit.*(and|&|\+).*(equity|SE)\b', r'^\s*total\s+equity\s+and\s+liab'], 'BS', True),
    # ---- cash flow (flows) ----
    ('CFO',                310, [r'cash.*operating\s+activit', r'(net\s+)?cash.*(from|provided|generated).*operat', r'^\s*cash\s+from\s+operations'], 'CF', False),
    ('CFI',                318, [r'cash.*investing\s+activit', r'(net\s+)?cash.*(from|used).*invest'], 'CF', False),
    ('CFF',                332, [r'cash.*financing\s+activit', r'(net\s+)?cash.*(from|used).*financ'], 'CF', False),
    # ---- non-GAAP (Canalyst carries these; ties model Adj rows) ----
    ('Non-GAAP gross profit', 29, [r'non[- ]?gaap\s+(product\s+)?gross\s+profit\b'], 'NONGAAP', False),
    ('Adj operating income',  91, [r'non[- ]?gaap\s+(operating|op).*(income|profit)', r'adjusted\s+(operating|op).*(income|profit)'], 'NONGAAP', False),
    ('Adj EBITDA',            70, [r'adjusted\s+ebitda', r'non[- ]?gaap\s+ebitda'], 'NONGAAP', False),
    ('Adj net income',       125, [r'non[- ]?gaap\s+net\s+income', r'adjusted\s+net\s+income'], 'NONGAAP', False),
]


def reconcile_core(observations, tol_abs=1.0, tol_pct=0.005):
    """PURE comparison core (synthetic-testable).
      observations: list of {concept, period, statement, model, canalyst}  (model/canalyst float or None)
    Returns findings with status OK / DIVERGE / GAP. A None on either side => GAP (could-not-check) so a
    coverage hole NEVER masquerades as a pass."""
    findings = []
    for o in observations:
        m, can = o.get('model'), o.get('canalyst')
        f = {**o}
        if m is None or can is None:
            f['status'] = 'GAP'
            f['delta'] = None
            f['reason'] = ('model subtotal not found' if m is None else 'Canalyst total not found/aligned')
        else:
            delta = m - can
            tol = max(tol_abs, abs(can) * tol_pct)
            f['status'] = 'OK' if abs(delta) <= tol else 'DIVERGE'
            f['delta'] = delta
        findings.append(f)
    return findings


def summarize(findings):
    return {
        'diverge': [f for f in findings if f['status'] == 'DIVERGE'],
        'gap': [f for f in findings if f['status'] == 'GAP'],
        'ok': [f for f in findings if f['status'] == 'OK'],
    }


# ----------------------------- discovery / alignment (integration layer) -----------------------------
def _norm(s):
    return str(s).strip() if isinstance(s, str) else ''


def discover_canalyst_rows(pf, max_row=1200):
    """Auto-find Canalyst total rows by label, DISAMBIGUATING by value magnitude. A label pattern can
    match sub-lines that start with the concept words (e.g. 'Net revenues related to exchange rate
    effect' matched ^net revenue; 'Net Income to NCI' matched ^net income). Among all matches, pick the
    one with the LARGEST |value| over recent annual (FY) columns -- the real total dwarfs its
    sub-components. Returns {concept: row}.
    POSITIVE CONTROL: if neither 'Revenue' nor 'Total assets' resolves, raise (don't trust an empty result)."""
    # reference columns = the most recent FY (annual) columns with data, for magnitude disambiguation
    fy_cols = [c for c in range(3, 260) if str(_norm(pf.cell(5, c).value)).upper().startswith('FY')]
    ref_cols = fy_cols[-5:] if fy_cols else list(range(3, 30))

    def ref_mag(r):
        vals = [pf.cell(r, c).value for c in ref_cols]
        vals = [abs(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
        return max(vals) if vals else 0.0

    found = {}
    for concept, _mrow, pats, _stmt, _pit in CONCEPTS:
        rx = [re.compile(p, re.I) for p in pats]
        cands = []  # (magnitude, row, label)
        for r in range(1, max_row):
            for cc in (1, 2, 3):
                lab = _norm(pf.cell(r, cc).value)
                if lab and any(p.search(lab) for p in rx):
                    cands.append((ref_mag(r), r, lab))
                    break
        if cands:
            cands.sort(key=lambda x: x[0], reverse=True)
            # require a non-trivial magnitude so a tiny stray match (e.g. an FX line) isn't accepted
            if cands[0][0] > 0:
                found[concept] = cands[0][1]
    if 'Revenue' not in found and 'Total assets' not in found:
        raise RuntimeError("discovery positive-control FAILED: resolved neither 'Revenue' nor 'Total assets' "
                           "in Pasted_financials -> label patterns/layout unrecognized; fix discovery, do "
                           "NOT trust an empty result.")
    return found


def _date_row(ws, hdr_scan=12):
    """Find a row whose cells are mostly dates (the period-date row)."""
    import datetime as _dt
    for r in range(1, hdr_scan):
        ds = sum(1 for c in range(3, 260) if isinstance(ws.cell(r, c).value, (_dt.date, _dt.datetime)))
        if ds >= 6:
            return r
    return None


def build_observations(ticker):
    import importlib, openpyxl
    import datetime as _dt
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    path = Path(str(cfg.identity.output_path))
    wb = openpyxl.load_workbook(str(path), data_only=True)
    m = wb['Model']
    if 'Pasted_financials' not in wb.sheetnames:
        raise RuntimeError(f"{ticker}: no Pasted_financials tab")
    pf = wb['Pasted_financials']
    disc = discover_canalyst_rows(pf)

    # pre-IPO cutoff: skip periods ending before the IPO (Canalyst pre-IPO data is restated/YTD noise).
    _cut = None
    pid = getattr(cfg.time_axis, 'pre_ipo_date', None)
    if pid:
        try:
            _cut = _dt.datetime.strptime(pid, '%Y-%m-%d').date()
        except Exception:
            _cut = None
    # model period columns: hist only (label w/o trailing 'E'); skip pre-IPO; flag annual (FY) vs quarterly.
    model_cols = []
    for c in range(11, 75):
        lab = m.cell(3, c).value
        if not (isinstance(lab, str) and lab.strip() and not lab.strip().upper().endswith('E')):
            continue
        d = m.cell(2, c).value
        dd = d.date() if isinstance(d, _dt.datetime) else d
        if _cut and isinstance(dd, _dt.date) and dd < _cut:
            continue
        model_cols.append((c, lab.strip(), d, lab.strip().upper().startswith('FY')))
    # canalyst columns: label (row5) + date (auto-found date row)
    pf_dr = _date_row(pf)
    pf_cols = []
    for c in range(3, 260):
        lab = pf.cell(5, c).value
        d = pf.cell(pf_dr, c).value if pf_dr else None
        if lab:
            pf_cols.append((c, _norm(lab), d))

    def align(model_lab, model_date):
        # exact label match first
        for cc, clab, cd in pf_cols:
            if clab == model_lab:
                return cc
        # date match (handles BS annual <-> fiscal-year-end quarter column)
        if isinstance(model_date, (_dt.date, _dt.datetime)):
            md = model_date.date() if isinstance(model_date, _dt.datetime) else model_date
            best = None
            for cc, clab, cd in pf_cols:
                if isinstance(cd, (_dt.date, _dt.datetime)):
                    cdd = cd.date() if isinstance(cd, _dt.datetime) else cd
                    if abs((cdd - md).days) <= 20:
                        best = cc
            if best:
                return best
        return None

    obs = []
    for concept, mrow, _pats, stmt, _pit in CONCEPTS:
        can_row = disc.get(concept)
        for c, lab, mdate, is_annual in model_cols:
            # Flows (IS/CF/non-GAAP) compared on ANNUAL periods only -- Canalyst quarterly columns may be
            # YTD/cumulative vs the model's discrete quarters. BS (point-in-time) compares every period.
            if stmt in ('IS', 'CF', 'NONGAAP') and not is_annual:
                continue
            mval = m.cell(mrow, c).value
            mval = mval if isinstance(mval, (int, float)) else None
            cval = None
            if can_row is not None:
                cc = align(lab, mdate)
                if cc is not None:
                    v = pf.cell(can_row, cc).value
                    cval = v if isinstance(v, (int, float)) else None
            # only emit observations where the model has a value (skip blank model rows)
            if mval is not None or can_row is not None:
                obs.append({'concept': concept, 'period': lab, 'statement': stmt,
                            'model': mval, 'canalyst': cval,
                            'discovered': can_row is not None})
    return obs, disc


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(0)
    ticker = sys.argv[1].upper()
    try:
        obs, disc = build_observations(ticker)
    except Exception as e:
        print(f"{ticker}: RECONCILE ERROR -> {e}")
        sys.exit(1)
    findings = reconcile_core(obs)
    s = summarize(findings)
    print("=" * 90)
    print(f"CANALYST-vs-MODEL RECONCILIATION -- {ticker}   "
          f"(discovered Canalyst totals: {sorted(disc)})")
    print("=" * 90)
    # concepts whose Canalyst total was never discovered = coverage gaps to surface loudly
    not_disc = [c for c, *_ in CONCEPTS if c not in disc]
    if not_disc:
        print(f"  COVERAGE GAP -- Canalyst total NOT discovered for: {not_disc} "
              f"(these concepts could not be checked; not a pass)")
    if s['diverge']:
        print(f"\n  ** {len(s['diverge'])} DIVERGENCE(S) (model subtotal != Canalyst reported total):")
        for f in s['diverge']:
            print(f"     [{f['statement']}] {f['concept']:24} {f['period']:10} "
                  f"model={f['model']:,.1f} canalyst={f['canalyst']:,.1f} diff={f['delta']:+,.1f}")
    aligned_gaps = [f for f in s['gap'] if f['discovered'] and f['model'] is not None]
    if aligned_gaps:
        print(f"\n  {len(aligned_gaps)} ALIGNMENT GAP(S) (Canalyst total discovered but no column aligned):")
        for f in aligned_gaps[:12]:
            print(f"     [{f['statement']}] {f['concept']:24} {f['period']:10} (model={f['model']:,.1f}, no Canalyst col)")
    print(f"\nSUMMARY: {len(s['diverge'])} DIVERGENCE, {len(not_disc)} undiscovered concept(s), "
          f"{len(aligned_gaps)} alignment-gap, {len(s['ok'])} OK")
    sys.exit(1 if s['diverge'] else 0)


if __name__ == '__main__':
    main()

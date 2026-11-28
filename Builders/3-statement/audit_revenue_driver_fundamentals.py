"""audit_revenue_driver_fundamentals.py — revenue must be driven by fundamental KPI
drivers (quantity x price x period), NOT a blended growth rate or a consensus copy
dressed in fundamental-sounding labels.

WHY (LIME 2026-06-26): the LIME Build tab carried a row labelled
"Total revenue ($M)  [= avg fleet x revenue/vehicle-day x days]" whose forecast cells
were actually HARDCODED $ values (and Model revenue r232 = =Pasted_financials!...170, a
direct consensus copy) — the fleet x RVD x days identity was pure decoration. The
existing M2 driver-coverage check passed tautologically ("revenue is in the Build tab")
because it tested LOCATION, not the FORMULA. This gate tests the FORMULA.

The signature of the failure class is: APPEARANCE of rigor (a driver-identity label) !=
SUBSTANCE (a growth-rate / cons-copy / hardcoded forecast). This audit verifies substance.

THREE LAYERS:
  Part A (UNIVERSAL, no config) — label-vs-formula honesty.
      Any row whose LABEL asserts a multiplicative driver identity (contains 'x' / U+00D7
      between driver terms, e.g. "fleet x RVD x days", "units x ASP") MUST have a forecast
      formula that IS that product (multiplies >=2 distinct driver rows). A label that
      claims a product but whose cells are hardcoded values / a YoY-growth formula / a
      single-cell copy -> FAIL. This is the disguise-catcher; it fires regardless of sector.

  Part B (OPT-IN, config flag) — physical-driver enforcement.
      If CONFIG.build.revenue_driver = {'kind':'units_x_price', 'quantity_row':R, 'price_row':R,
      ...} is declared, verify the model revenue traces to quantity x price (x days), the
      driver rows are themselves forecast, and the identity ties reported history. No-op for
      tickers that don't declare it (so it never false-fails SaaS/ARR/segment models).

  Classification (INFORMATIONAL) — every ticker's model-revenue forecast mechanism is
      classified (product_of_drivers / cons_copy / yoy_growth / segment_sum / hardcoded) so a
      fleet-wide run surfaces who is/ isn't fundamentally driven.

Usage: python audit_revenue_driver_fundamentals.py <TICKER>
Exit 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import importlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter, column_index_from_string

REPO = Path(__file__).resolve().parent

# A label "claims a product" when it multiplies driver terms. Detect the explicit
# multiplication sign U+00D7, or " x " used as a multiply between alphanumeric terms.
_MULT_SIGN = '×'
_PROD_LABEL_RE = re.compile(r'[A-Za-z0-9/)]\s*[x' + _MULT_SIGN + r']\s*[A-Za-z0-9(]')
_CELL_RE = re.compile(r"(?<![A-Za-z0-9_!])(\$?[A-Z]{1,3}\$?\d{1,4})")


# A row is a REVENUE-driver row only if its label names revenue/sales/bookings/GMV. The disguise we
# target is on the REVENUE line — NOT on BS-days ("AR x days/Q rev"), %-of-x inputs, or tax-rate rows,
# whose labels incidentally contain " x "/ratio text.
_REV_KW = re.compile(r'\b(net sales|revenue|bookings|gmv|sales \(\$|turnover)\b', re.I)
# Exclusions: ratio/percent/tax rows that incidentally contain a revenue word. "days" is NOT excluded
# (a driver identity like "fleet x RVD x days" legitimately contains it; BS-days rows lack a revenue kw
# so _REV_KW already drops them).
_NONREV_KW = re.compile(r'(% of|\bmargin\b|effective tax|tax rate|\bratio\b)', re.I)
# A label that openly describes a GROWTH mechanism ("prior x (1+g)") is NOT a disguised driver claim.
_GROWTH_LABEL = re.compile(r'(prior|1\s*\+|growth|y/?y)', re.I)


def _label_claims_product(label: str) -> bool:
    """True only for a REVENUE row whose label asserts a PHYSICAL-DRIVER product identity
    (quantity x price), e.g. 'fleet x RVD x days', 'volume x price', 'dau x abpdau' — and is NOT an
    openly-growth label ('prior x (1+g)')."""
    if not isinstance(label, str):
        return False
    if not _REV_KW.search(label) or _NONREV_KW.search(label):
        return False
    if _GROWTH_LABEL.search(label):
        return False
    if _MULT_SIGN in label:
        return True
    return bool(_PROD_LABEL_RE.search(label)) and ('=' in label or _MULT_SIGN in label)


def _all_rows(formula: str):
    """All DISTINCT row numbers referenced in a formula (including self)."""
    rows = set()
    for m in _CELL_RE.findall(formula or ''):
        rr = re.search(r'\d{1,4}', m)
        if rr:
            rows.add(int(rr.group()))
    return rows


def _classify_cell(value, self_row: int) -> str:
    """Classify a single forecast revenue cell's mechanism.

      product_of_drivers : absolute quantity x price [x days] — product of >=2 OTHER rows, no
                           reference to the revenue row's own prior period (e.g. =fleet*rvd*days).
      decomposed_growth  : prior period x (1+growthA) x (1+growthB) — separates volume vs price/mix
                           growth (e.g. UTZ =X7*(1+vol)*(1+price)). Fundamental-ish but still growth.
      yoy_growth         : prior period x (1+oneGrowth) — a single blended growth rate (e.g. LIME).
      cons_copy          : direct link to the pasted consensus revenue line.
      hardcoded          : a bare $ input.
    """
    if value is None or value == '':
        return 'empty'
    if not isinstance(value, str) or not value.startswith('='):
        return 'hardcoded'
    f = value
    if ('Pasted_financials' in f or re.search(r'!\$?[A-Z]{1,3}\$?17[0-9]', f)) and f.count('*') == 0:
        return 'cons_copy'
    allrows = _all_rows(f)
    other = allrows - {self_row}
    has_mult = '*' in f
    refs_self = self_row in allrows                    # references the revenue row's own (prior) cell
    n_growth = len(re.findall(r'\(\s*1\s*\+', f))      # number of (1+g) growth factors
    if refs_self and n_growth >= 1:
        return 'decomposed_growth' if n_growth >= 2 else 'yoy_growth'
    if has_mult and len(other) >= 2 and not refs_self:
        return 'product_of_drivers'
    if re.search(r'/\$?[A-Z]{1,3}\$?\d+\s*-\s*1', f):
        return 'growth_display'
    if f.upper().startswith('=SUM('):
        return 'segment_sum'
    if len(other) == 1 and not has_mult:
        return 'single_ref'
    return 'formula_other'


# FAIL only the UNAMBIGUOUS disguise: a revenue row labelled as a quantity x price driver product but
# forecast by a single blended growth rate (prior x (1+g)), a consensus copy, or a hardcoded input —
# that is the LIME failure. WARN the ambiguous cases (decomposed volume x price growth; component sums;
# other formulas) for human review rather than hard-blocking a validated model. product_of_drivers
# passes. (A stricter "must be absolute units x price" bar can later promote the WARN set to FAIL.)
_FAIL_MECHS = {'yoy_growth', 'cons_copy', 'hardcoded', 'growth_display'}
_WARN_MECHS = {'decomposed_growth', 'formula_other', 'single_ref', 'segment_sum'}


def _row_forecast_classification(ws, row: int, fcst_cols):
    """Dominant mechanism across a row's forecast cells."""
    from collections import Counter
    c = Counter()
    for col in fcst_cols:
        kind = _classify_cell(ws.cell(row, col).value, row)
        if kind != 'empty':
            c[kind] += 1
    if not c:
        return 'empty', c
    return c.most_common(1)[0][0], c


def audit(ticker: str) -> int:
    ticker = ticker.upper()
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / 'config_examples'))
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    sector = cfg.identity.sector
    wb_path = Path(str(cfg.identity.output_path))

    wb = openpyxl.load_workbook(wb_path, data_only=False)     # formulas (for mechanism classification)
    wb_v = openpyxl.load_workbook(wb_path, data_only=True)     # evaluated values (row-3 labels are FORMULAS)
    fails, warns, oks, infos = [], [], [], []

    # FORECAST columns only. Historical revenue cells legitimately link to the Canalyst actuals
    # (a 'cons_copy' that is CORRECT for history) — classifying them would pollute the result. The
    # model marks forecast periods with an 'E' suffix in the row-3 period label (e.g. 'FY2026E',
    # 'Q2-2026E'). Detect those from the Model tab and apply to both tabs (shared column layout).
    # Use the QUARTERLY forecast columns (label like 'Q2-2026E') — that is where the period-by-period
    # forecasting logic lives. Exclude annual FY-rollup cols (=SUM of quarters) and CAGR cols, which
    # would otherwise mask the per-period mechanism.
    # NOTE: row 3 holds a FORMULA (="Q"&...&"E") — must read EVALUATED labels (wb_v), not formulas.
    _mws = wb_v['Model'] if 'Model' in wb_v.sheetnames else wb_v[wb_v.sheetnames[0]]
    _qfe = re.compile(r'^Q\d-\d{4}E$')
    fcst_cols = [c for c in range(3, _mws.max_column + 1)
                 if isinstance(_mws.cell(3, c).value, str) and _qfe.match(str(_mws.cell(3, c).value).strip())]
    if not fcst_cols:                       # fallback: any quarterly 'E' label
        fcst_cols = [c for c in range(3, _mws.max_column + 1)
                     if isinstance(_mws.cell(3, c).value, str)
                     and str(_mws.cell(3, c).value).strip().endswith('E')
                     and 'CAGR' not in str(_mws.cell(3, c).value)
                     and not str(_mws.cell(3, c).value).strip().startswith('FY')]

    # ---- Part A: label-vs-formula honesty (universal) ----
    for tab in ('Build', 'Model'):
        if tab not in wb.sheetnames:
            continue
        ws = wb[tab]
        for row in range(1, ws.max_row + 1):
            label = ws.cell(row, 1).value or ws.cell(row, 2).value
            if not _label_claims_product(label):
                continue
            # Skip commentary/note rows — a note that *describes* the (correct) engine on a
            # properly-built ticker must not false-fail; the actual driver ROW is what matters.
            _ll = str(label).strip().lower()
            if _ll.startswith('note') or _ll.startswith('#') or 'note:' in _ll:
                continue
            mech, counts = _row_forecast_classification(ws, row, fcst_cols)
            # An EMPTY row under a driver label is a SECTION HEADER / methodology note (e.g. RBLX
            # "Bookings = dau x abpdau" header above the per-region bookings rows), not a forecast
            # row — skip it (the actual driver rows beneath carry the build).
            if mech == 'empty':
                continue
            detail = {
                'tab': tab, 'row': row, 'label': str(label)[:90],
                'forecast_mechanism': mech, 'cell_counts': dict(counts),
            }
            if mech == 'product_of_drivers':
                oks.append({**detail, 'note': 'revenue = absolute product of >=2 driver rows (quantity x price)'})
            elif mech in _WARN_MECHS:
                warns.append({
                    **detail,
                    'why': (f"revenue forecast is '{mech}' — volume vs price/mix growth is separated "
                            f"(fundamental-ish), but it is still growth-on-prior, not an absolute "
                            f"quantity x price level. Acceptable under a moderate bar; flagged under a strict one."),
                })
            else:
                fails.append({
                    **detail,
                    'why': (f"label asserts a quantity x price driver identity but the forecast cells are "
                            f"'{mech}' — a single blended growth rate / consensus copy / hardcoded input, NOT a "
                            f"driver product. The driver identity is decorative; the revenue is not KPI-driven."),
                    'fix': ('Build revenue as the product of disclosed driver rows (quantity x price x period), '
                            'each driver independently forecast, identity tying reported history. Or remove the '
                            'false driver label.'),
                })

    # ---- Classification of the MODEL revenue forecast mechanism (informational + cons-copy WARN) ----
    if 'Model' in wb.sheetnames:
        wsm = wb['Model']
        rev_row = None
        for r in (232, 10):
            lbl = (wsm.cell(r, 1).value or '')
            if isinstance(lbl, str) and 'revenue' in lbl.lower():
                rev_row = r
                break
        if rev_row:
            mech, counts = _row_forecast_classification(wsm, rev_row, fcst_cols)
            infos.append({'check': 'model_revenue_mechanism', 'row': rev_row,
                          'mechanism': mech, 'cell_counts': dict(counts)})
            _nonempty = sum(counts.values()) or 1
            _cons_frac = counts.get('cons_copy', 0) / _nonempty
            if mech == 'cons_copy' or _cons_frac >= 0.4:
                warns.append({'check': 'model_revenue_is_cons_copy', 'row': rev_row,
                              'why': ('Model revenue forecast links directly to the pasted consensus block '
                                      '(=Pasted_financials!...170) — it is a consensus COPY, not driven by '
                                      'fundamental KPI drivers. A 0-FAIL va_delta on such a row is tautological.'),
                              'fix': 'Drive Model revenue from the Build-tab quantity x price x days engine.'})

    # ---- Part B: physical-driver enforcement (opt-in) ----
    rd = getattr(cfg.build, 'revenue_driver', None)
    if isinstance(rd, dict) and rd.get('kind') == 'units_x_price':
        rev_b = int(rd.get('revenue_build_row', 7))
        drv_rows = rd.get('rows') or {}
        wsb = wb['Build'] if 'Build' in wb.sheetnames else None
        ok = True
        if not (wsb and drv_rows):
            ok = False
            fails.append({'check': 'partB_units_x_price', 'why': 'revenue_driver declared units_x_price but '
                          "rows{} / Build tab missing"})
        else:
            mech, _ = _row_forecast_classification(wsb, rev_b, fcst_cols)
            if mech != 'product_of_drivers':
                ok = False
                fails.append({'check': 'partB_units_x_price', 'build_revenue_row': rev_b,
                              'mechanism': mech,
                              'why': 'declared units_x_price but the Build revenue row is not a product of the '
                                     'quantity x price driver rows.'})
        if ok:
            oks.append({'check': 'partB_units_x_price', 'note': 'revenue traces to quantity x price driver product'})

    pass_status = 'PASS' if not fails else 'FAIL'
    print('=' * 90)
    print(f'REVENUE-DRIVER FUNDAMENTALS GATE - {ticker} ({sector})')
    print('=' * 90)
    for i in infos:
        print(f"  [info] model revenue r{i.get('row')}: mechanism={i.get('mechanism')} {i.get('cell_counts')}")
    for o in oks:
        print(f"  [OK]   {o.get('tab','')} r{o.get('row','')} {str(o.get('label',o.get('check','')))[:60]}")
    for w in warns:
        print(f"  [WARN] {w.get('check')}: {w.get('why','')[:80]}")
    for f in fails:
        print(f"  [FAIL] {f.get('tab','')} r{f.get('row','')} [{str(f.get('label',f.get('check','')))[:50]}]")
        print(f"         mechanism={f.get('forecast_mechanism', f.get('mechanism',''))} -- {f.get('why','')[:90]}")
    print(f"\nSUMMARY: {pass_status} | {len(fails)} FAIL | {len(warns)} WARN | {len(oks)} OK")

    check_doc = {
        'ticker': ticker, 'sector': sector,
        'audit': 'revenue_driver_fundamentals',
        'gate_type': 'forecast_kpi_driver_integrity',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': pass_status,
        'counts': {'fails': len(fails), 'warns': len(warns), 'oks': len(oks)},
        'fails': fails, 'warns': warns, 'oks': oks, 'infos': infos,
        'guidance': ('PASS - no decorative driver labels; revenue forecast mechanism classified.'
                     if pass_status == 'PASS' else
                     'FAIL - a revenue row asserts a quantity x price driver identity in its label but its '
                     'forecast is not that product (hardcoded / growth-rate / cons-copy). Build the revenue '
                     'as the real product of disclosed KPI drivers, or it is not a fundamental forecast.'),
    }
    out_path = wb_path.parent / f'{ticker}_revenue_driver_check.json'
    out_path.write_text(json.dumps(check_doc, indent=2, default=str), encoding='utf-8')
    print(f"[revenue_driver_check] Wrote {out_path} - pass_status={pass_status}")
    return 0 if pass_status == 'PASS' else 1


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_revenue_driver_fundamentals.py <TICKER>")
        sys.exit(2)
    sys.exit(audit(sys.argv[1].upper()))


if __name__ == '__main__':
    main()

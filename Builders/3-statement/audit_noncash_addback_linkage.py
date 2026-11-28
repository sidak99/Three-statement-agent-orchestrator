#!/usr/bin/env python3
"""
audit_noncash_addback_linkage.py <TICKER>

Non-cash add-back LINKAGE gate (2026-06-29, LIME). A non-cash expense (SBC, D&A) has exactly ONE
forecast assumption — the Build driver — and must flow one direction: Build driver -> IS line ->
CF add-back -> equity roll. The cash-flow add-back is a LINK to the IS line, never an independent
hardcoded number.

The LIME defect this catches: the IPO-RSU bolus + reclassed one-offs were hardcoded as additive
constants in the cash flow (r300 = `=Build!T25*T232+16.6667`) and in G&A, with the IS SBC line
(r159) pointing BACK at the CF (`=T300`) — so SBC was "forecast" in the cash flow via arbitrary
numbers, exactly backwards, and the Build SBC% (r25) was inert. SBC is Adj-EBITDA/FCF-neutral, so
no cons gate caught it.

Checks (forecast columns only):
  A. SBC SOURCE — r159 (IS Total SBC) must be a formula referencing the Build SBC driver
     (`Build!..`), NOT a hardcoded number and NOT a backward reference to the CF add-back row (r300).
  B. SBC ADD-BACK LINK — r300 (CFO SBC add-back) must link to r159 (or be `Build!..25*..232`),
     with NO additive literal constant (`+16.67`) and not a hardcoded number.
  C. D&A ADD-BACK — r298 (CFO D&A add-back) must not carry an additive literal constant / be hardcoded.

Generic + fleet-safe: a clean `=T159` / `=Build!T25*T232` link PASSes; a no-SBC ticker (blank/0) PASSes.
Emits <TICKER>_noncash_addback_linkage_check.json; exits non-zero on FAIL.
"""
import sys, re, json, time
from pathlib import Path
import openpyxl
from openpyxl.utils import get_column_letter

# standard template rows
R_SBC_IS    = 159   # IS Total SBC
R_SBC_CF    = 300   # CFO SBC add-back
R_DA_CF     = 298   # CFO D&A add-back
_ADDITIVE_CONST = re.compile(r'[+\-]\s*\d')          # a +/- immediately followed by a digit = literal constant
_REFS_ROW   = lambda f, row: re.search(rf'(?<![0-9]){row}\b', f or '')  # references row <row>


def _load(path, attempts=4, delay=2.0, **kw):
    last = None
    for _ in range(attempts):
        try:
            return openpyxl.load_workbook(path, **kw)
        except Exception as e:  # noqa: BLE001 transient lock
            last = e; time.sleep(delay)
    raise last


def _find_model(ticker):
    repo = Path(__file__).resolve().parents[2]
    base = repo / 'Finance' / ticker / 'Models'
    if not base.exists():
        base = Path('Finance') / ticker / 'Models'
    cands = [c for c in sorted(base.glob(f'{ticker}_Model*.xlsx')) + sorted(base.glob('*.xlsx'))
             if 'Template' not in c.name and not c.name.startswith('~$')]
    if not cands:
        raise FileNotFoundError(f'No model under {base}')
    return cands[0]


def _fcst_cols(ws_data):
    # forecast QUARTERLY cols only (where Build drives r159 per quarter); annual cols legitimately
    # = SUM(quarters), so they are not Build-direct and must NOT be flagged. Headers are date-formulas,
    # so read the COMPUTED values (data_only).
    out = []
    for c in range(2, (ws_data.max_column or 2) + 1):
        v = ws_data.cell(3, c).value
        if isinstance(v, str) and re.search(r'Q[1-4][-\s]?\d{4}', v) and v.strip().endswith('E'):
            out.append(c)
    return out


def audit(ticker):
    wb_path = _find_model(ticker)
    m = _load(wb_path)['Model']
    m_data = _load(wb_path, data_only=True)['Model']
    fcst = _fcst_cols(m_data)
    fails = []

    def is_num(v):    return isinstance(v, (int, float))
    def is_formula(v): return isinstance(v, str) and v.startswith('=')

    for c in fcst:
        cl = get_column_letter(c)
        sbc_is = m.cell(R_SBC_IS, c).value
        sbc_cf = m.cell(R_SBC_CF, c).value
        da_cf  = m.cell(R_DA_CF, c).value
        # SBC pair (IS r159 + CF add-back r300) must be DRIVER-CONNECTED, but the template ships
        # EITHER direction as canonical and BOTH are clean:
        #   (a) IS = Build-driven source, CF links to IS   (=Build!..×rev / =r159)   [LIME-corrected]
        #   (b) CF = Build-driven source, IS links to CF   (=Build!..×rev / =r300)   [standard fleet template]
        # The DEFECT class (LIME pre-fix) is a HARDCODED NUMBER or an ADDITIVE LITERAL CONSTANT on
        # either line (+16.67) — that severs the driver connection and is what we FAIL. Earlier this
        # gate hard-FAILed direction (b) as "backwards", which broke ~19/21 validated tickers'
        # re-validation (their r300 = rev×Build!SBC% is genuinely driven). Recalibrated 2026-06-29 to
        # topology-agnostic: catches LIME's real defect without flagging the benign fleet convention.
        for r_line, lab in ((R_SBC_IS, 'A_sbc'), (R_SBC_CF, 'B_sbc')):
            v = m.cell(r_line, c).value
            if is_num(v) and v not in (0, None):
                fails.append({'check': f'{lab}_hardcoded', 'cell': f'{cl}{r_line}', 'value': v,
                              'detail': f'r{r_line} SBC is a hardcoded number ({v}) — must be Build-driven or a clean link'})
            elif is_formula(v) and _ADDITIVE_CONST.search(v):
                fails.append({'check': f'{lab}_const', 'cell': f'{cl}{r_line}',
                              'detail': f'r{r_line} SBC carries a hardcoded additive constant ({v}) — severs the Build-driver connection'})
        # connection: at least one line carries the Build driver and the other carries it or links to it
        is_src   = is_formula(sbc_is) and 'Build!' in sbc_is
        cf_src    = is_formula(sbc_cf) and 'Build!' in sbc_cf
        is_links  = is_formula(sbc_is) and bool(_REFS_ROW(sbc_is, R_SBC_CF))
        cf_links  = is_formula(sbc_cf) and bool(_REFS_ROW(sbc_cf, R_SBC_IS))
        connected = (is_src and (cf_src or cf_links)) or (cf_src and (is_src or is_links))
        # "SBC present" iff a Build driver is referenced OR a non-zero value/hardcode exists. A bare
        # link to an EMPTY add-back (GEV: r159='=P300', r300 blank, both compute to 0) is a NO-SBC
        # forecast → PASS (a Build-driven line with uncached values is still caught by 'Build!').
        v_is = m_data.cell(R_SBC_IS, c).value
        v_cf = m_data.cell(R_SBC_CF, c).value
        _nz = lambda x: isinstance(x, (int, float)) and abs(x) > 1e-6
        sbc_present = is_src or cf_src or _nz(v_is) or _nz(v_cf) \
                      or (is_num(sbc_is) and sbc_is) or (is_num(sbc_cf) and sbc_cf)
        _flagged = any(f['cell'] in (f'{cl}{R_SBC_IS}', f'{cl}{R_SBC_CF}') for f in fails)
        if sbc_present and not connected and not _flagged:
            fails.append({'check': 'AB_sbc_pair_unlinked', 'cell': f'{cl}{R_SBC_IS}',
                          'detail': f'SBC pair not driver-connected — IS r{R_SBC_IS}={sbc_is!r}, CF r{R_SBC_CF}={sbc_cf!r}; '
                                    f'one line must carry the Build driver and the other carry it or link to it (either direction)'})
        # C. D&A add-back: no hardcoded additive constant / hardcoded number
        if is_formula(da_cf) and _ADDITIVE_CONST.search(da_cf):
            fails.append({'check': 'C_da_addback_const', 'cell': f'{cl}{R_DA_CF}',
                          'detail': f'CF D&A r{R_DA_CF} carries a hardcoded additive constant ({da_cf})'})

    status = 'PASS' if not fails else 'FAIL'
    print(f'=== non-cash add-back linkage: {ticker} ({wb_path.name}) ===')
    for f in fails:
        print(f"  ** FAIL [{f['check']}] {f['cell']}: {f.get('detail', f.get('value'))}")
    if not fails:
        print('  SBC/D&A add-backs link cleanly to their forecast drivers (no hardcoded constants).')
    print(f"SUMMARY: {status} | {len(fails)} FAIL | cols checked: {len(fcst)}")
    (wb_path.parent / f'{ticker}_noncash_addback_linkage_check.json').write_text(
        json.dumps({'ticker': ticker, 'audit': 'noncash_addback_linkage', 'pass_status': status,
                    'fails': fails}, indent=2, default=str), encoding='utf-8')
    return 1 if fails else 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('usage: audit_noncash_addback_linkage.py <TICKER>'); sys.exit(2)
    sys.exit(audit(sys.argv[1].upper()))

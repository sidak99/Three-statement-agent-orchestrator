"""Audit of Summary tab (~35 checks).

Coverage:
  A. Header / orientation (3)
  B. P&L block formula integrity (10)
  C. Current multiples sanity (8)
  D. Target share price + IRR block (6)
  E. Cross-tab integrity (4)
  F. Output sanity (4)

Usage: python audit_summary.py <TICKER>
"""
from __future__ import annotations
import sys
from pathlib import Path
import importlib
from openpyxl import load_workbook

FAILS = []
WARNS = []


def fail(cat, msg): FAILS.append(f"[FAIL][{cat}] {msg}")
def warn(cat, msg): WARNS.append(f"[WARN][{cat}] {msg}")


def _is_formula(v): return isinstance(v, str) and v.startswith('=')
def _vnum(v): return isinstance(v, (int, float))


def audit(ticker: str) -> int:
    cfg_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(cfg_path))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    out_path = Path(str(cfg.identity.output_path))
    wb_v = load_workbook(out_path, data_only=True)
    wb_f = load_workbook(out_path, data_only=False)

    print(f"\n{'='*82}\nSUMMARY TAB AUDIT -- {ticker}\n{'='*82}")

    if 'Summary' not in wb_v.sheetnames:
        fail('missing', 'Summary tab missing entirely')
        _report()
        return len(FAILS)
    ws_v = wb_v['Summary']
    ws_f = wb_f['Summary']

    # =============================================================
    # A. HEADER / ORIENTATION (3)
    # =============================================================
    r1_f = ws_f.cell(1, 2).value   # B1 share price
    if not _is_formula(r1_f) or 'Model!A2' not in str(r1_f):
        fail('A1', f'B1 share price should link to Model!A2; got: {r1_f}')

    r2_f = ws_f.cell(2, 2).value   # B2 date
    if not _is_formula(r2_f) or 'TODAY' not in str(r2_f).upper():
        warn('A2', f'B2 date should be =TODAY(); got: {r2_f}')

    # r4 year headers — at least 5 FY years populated
    yr_cells = [ws_v.cell(4, c).value for c in range(2, 13)]
    yr_count = sum(1 for v in yr_cells if v is not None)
    if yr_count < 5:
        warn('A3', f'Row 4 year headers: only {yr_count} populated (expected >=5)')

    # =============================================================
    # B. P&L BLOCK FORMULA INTEGRITY (10)
    # =============================================================
    # Sales (r6), Y/Y (r7), Cons (r8), vs Cons (r9)
    if not _is_formula(ws_f.cell(6, 3).value) or 'SUMIF' not in str(ws_f.cell(6, 3).value):
        fail('B1', f'C6 Sales should use SUMIF(Model!$3:$3, ...); got: {ws_f.cell(6, 3).value}')
    if not _is_formula(ws_f.cell(7, 3).value) or 'C6' not in str(ws_f.cell(7, 3).value) or 'B6' not in str(ws_f.cell(7, 3).value):
        warn('B2', f'C7 Y/Y growth should be =C6/B6-1; got: {ws_f.cell(7, 3).value}')

    # MGM vs cons rows (r9, r13, r21, r31) — all should be formulas
    for r, name in [(9, 'Sales vs cons'), (13, 'GP vs cons'), (21, 'EBIT vs cons'), (31, 'NI vs cons')]:
        v = ws_f.cell(r, 7).value   # G col (forecast)
        if v is not None and not _is_formula(v):
            warn('B3', f'r{r} {name} G col not a formula: {v}')

    # EBITDA margin row r16 should be =r14/r6
    r16_f = ws_f.cell(16, 3).value
    if not _is_formula(r16_f) or 'C14' not in str(r16_f) or 'C6' not in str(r16_f):
        warn('B4', f'C16 EBITDA margin should be =C14/C6; got: {r16_f}')
    # Sales values monotonically increasing across forecast cols
    sales_fcst = [ws_v.cell(6, c).value for c in range(7, 12)]
    if all(_vnum(v) for v in sales_fcst):
        if not all(sales_fcst[i] <= sales_fcst[i+1] for i in range(len(sales_fcst)-1)):
            warn('B5', f'Sales not monotonic across forecast cols G-K: {sales_fcst}')
    # EBITDA values
    ebitda_fcst = [ws_v.cell(14, c).value for c in range(7, 12)]
    if all(_vnum(v) for v in ebitda_fcst):
        # Allow some periods of decline but overall trend should be positive
        if max(ebitda_fcst) < min(ebitda_fcst) * 0.5:
            warn('B6', f'EBITDA range too wide G-K: {ebitda_fcst}')

    # =============================================================
    # C. CURRENT MULTIPLES (8)
    # =============================================================
    # r40 share price, r41 share count, r42 market cap
    if not _is_formula(ws_f.cell(40, 2).value):
        warn('C1', f'B40 share price should be formula link to Model; got: {ws_f.cell(40, 2).value}')
    mkt_cap_f = ws_f.cell(42, 2).value
    if not _is_formula(mkt_cap_f) or 'B41' not in str(mkt_cap_f) or 'B40' not in str(mkt_cap_f):
        warn('C2', f'B42 Market cap should be =B41*B40; got: {mkt_cap_f}')

    # r45 EV formula
    ev_f = ws_f.cell(45, 2).value
    if not _is_formula(ev_f) or 'SUM' not in str(ev_f):
        warn('C3', f'B45 EV should be SUM of mkt cap + net debt + NCI; got: {ev_f}')

    # C0. Forecast multiples must be POPULATED (catches circular/broken upstream refs).
    # MNDY 2026-05-18: r140/r141 forecast share count was empty due to circular display-row
    # formula → r42 mkt cap blank → r45 EV blank → ALL multiples r46-r54 blank for FY26E+.
    # Audits previously missed this because numeric range checks below silently passed on None.
    MULTIPLES_ROWS = {
        41: 'Diluted shares', 42: 'Market cap', 45: 'EV',
        46: 'EV/Sales', 47: 'EV/EBITDA', 48: 'EV/EBIT', 54: 'P/E',
    }
    # Forecast cols typically start at col D (= FY+1) through col L (~FY+7).
    # Use r5 year labels to detect "E"-suffix forecast cols.
    fcst_cols = []
    for c in range(2, 16):
        lbl = ws_v.cell(5, c).value
        if isinstance(lbl, str) and lbl.endswith('E'):
            fcst_cols.append(c)
    for r, lbl in MULTIPLES_ROWS.items():
        empty_cols = []
        for c in fcst_cols:
            v = ws_v.cell(r, c).value
            if v is None or (isinstance(v, str) and not v.strip()):
                empty_cols.append(ws_v.cell(5, c).value or f'col{c}')
        if empty_cols:
            fail('C0', f'Summary r{r} ({lbl}) BLANK in forecast cols: {empty_cols}')

    # C0b. Detect stale last-col hardcodes — adjacent forecast cols (e.g. FY30 vs FY31)
    # must NOT have identical numeric values when the underlying Model rows differ.
    # MNDY 2026-05-18: builder loop `range(2, 12)` skipped col 12 (FY+last), leaving stale
    # `=Model!BQ141` template hardcode → FY30E and FY31E showed identical shares/EV/mkt cap.
    SCAN_ROWS_FOR_LAST_COL = {
        41: 'Diluted shares', 42: 'Market cap', 43: 'Net debt', 45: 'EV',
    }
    if len(fcst_cols) >= 2:
        last_col = fcst_cols[-1]
        prior_col = fcst_cols[-2]
        for r, lbl in SCAN_ROWS_FOR_LAST_COL.items():
            v_last = ws_v.cell(r, last_col).value
            v_prior = ws_v.cell(r, prior_col).value
            if (isinstance(v_last, (int, float)) and isinstance(v_prior, (int, float))
                    and v_last != 0 and abs(v_last - v_prior) < 1e-6):
                fail('C0b', f'Summary r{r} ({lbl}) identical in last 2 forecast cols '
                            f'({ws_v.cell(5, prior_col).value}={v_prior:.2f} vs '
                            f'{ws_v.cell(5, last_col).value}={v_last:.2f}) — stale hardcode?')

    # Multiples sanity at FY+1 = the first forecast col (layout-aware; see _fy1_col rationale below).
    _mc = next((c for c in range(2, 16)
                if isinstance(ws_v.cell(5, c).value, str) and ws_v.cell(5, c).value.endswith('E')), 4)
    ev_sales_fy1 = ws_v.cell(46, _mc).value   # EV/Sales FY+1
    if _vnum(ev_sales_fy1) and not (0.5 <= ev_sales_fy1 <= 50):
        warn('C4', f'EV/Sales FY+1 = {ev_sales_fy1:.1f}x outside [0.5, 50]')
    ev_ebitda_fy1 = ws_v.cell(47, _mc).value
    if _vnum(ev_ebitda_fy1) and not (3 <= ev_ebitda_fy1 <= 100):
        warn('C5', f'EV/EBITDA FY+1 = {ev_ebitda_fy1:.1f}x outside [3, 100]')
    pe_fy1 = ws_v.cell(54, _mc).value
    if _vnum(pe_fy1) and not (5 <= pe_fy1 <= 200):
        warn('C6', f'P/E FY+1 = {pe_fy1:.1f}x outside [5, 200]')

    # Multiples trend: EV/Sales should generally decrease as revenue grows
    ev_sales_trend = [ws_v.cell(46, c).value for c in range(4, 8)]
    if all(_vnum(v) for v in ev_sales_trend) and len(ev_sales_trend) >= 3:
        if ev_sales_trend[0] < ev_sales_trend[-1]:   # later year > earlier year — unusual
            warn('C7', f'EV/Sales not declining over time: {ev_sales_trend}')

    # FCF yields > 0
    fcfe_yield = ws_v.cell(56, 4).value
    if _vnum(fcfe_yield) and fcfe_yield < 0:
        warn('C8', f'FCFE yield {fcfe_yield:.1%} negative')

    # =============================================================
    # D. TARGET SHARE PRICE + IRR BLOCK (6)
    # =============================================================
    # r64 Exit multiple is the analyst input (typically 15-30x for SaaS, 8-15x for mature)
    exit_mult = ws_v.cell(64, 7).value
    if _vnum(exit_mult) and not (5 <= exit_mult <= 60):
        warn('D1', f'Exit EV/NOPAT multiple G64 = {exit_mult}x outside [5, 60]')

    # r65 Exit EV formula
    exit_ev_f = ws_f.cell(65, 8).value
    if exit_ev_f is not None and (not _is_formula(exit_ev_f) or 'H64' not in str(exit_ev_f) or 'H63' not in str(exit_ev_f)):
        warn('D2', f'H65 Exit EV should be =H64*H63; got: {exit_ev_f}')

    # r69 Target share price > 0
    target_prices = [ws_v.cell(69, c).value for c in range(8, 13)]
    valid_prices = [v for v in target_prices if _vnum(v) and v > 0]
    if not valid_prices:
        warn('D3', f'r69 Target share prices all empty/non-positive')

    # r72 TSR should be reasonable [-50%, +500%]
    tsrs = [ws_v.cell(72, c).value for c in range(8, 13) if _vnum(ws_v.cell(72, c).value)]
    for tsr in tsrs:
        if not (-0.5 <= tsr <= 5.0):
            warn('D4', f'r72 TSR {tsr:+.1%} outside [-50%, +500%]')
            break

    # r74 IRR should be reasonable [-30%, +60%]
    irrs = [ws_v.cell(74, c).value for c in range(9, 13) if _vnum(ws_v.cell(74, c).value)]
    for irr in irrs:
        if not (-0.3 <= irr <= 0.6):
            warn('D5', f'r74 IRR {irr:+.1%} outside [-30%, +60%]')
            break

    # Target price trend: later year should be HIGHER (compounding)
    if len(valid_prices) >= 3:
        if not all(valid_prices[i] <= valid_prices[i+1] * 1.05 for i in range(len(valid_prices)-1)):
            warn('D6', f'r69 target prices not monotonic increasing: {[f"{p:.2f}" for p in valid_prices]}')

    # =============================================================
    # E. CROSS-TAB INTEGRITY (4)
    # =============================================================
    # Multiple sample cells should link to Model!
    cross_tab_count = 0
    for r_check in [6, 14, 17, 22, 28]:
        v = ws_f.cell(r_check, 3).value
        if isinstance(v, str) and 'Model!' in v:
            cross_tab_count += 1
    if cross_tab_count < 3:
        warn('E1', f'Only {cross_tab_count}/5 sampled P&L rows link to Model — expected most rows to use Model refs')

    # Net debt B43 links to Model
    nd_f = ws_f.cell(43, 2).value
    if not _is_formula(nd_f) or 'Model!' not in str(nd_f):
        warn('E2', f'B43 Net debt should link to Model; got: {nd_f}')

    # =============================================================
    # F. OUTPUT SANITY (4)
    # =============================================================
    # FY+1 = the FIRST forecast col (r5 label ends 'E'), NOT a hardcoded col D. Short-history
    # tickers (1 hist annual year, e.g. GEV: FY2025 in F) RIGHT-ALIGN, so FY+1 lands in G, not D
    # (col D is empty). Longer-history tickers (BIRK: FY2023-25 in B/C/D) have FY+1 in E. Read the
    # actual layout (consistent with the C0 fcst_cols detection + audit_summary_layout).
    _fy1_col = next((c for c in range(2, 16)
                     if isinstance(ws_v.cell(5, c).value, str) and ws_v.cell(5, c).value.endswith('E')), 4)
    sales_curr = ws_v.cell(6, _fy1_col).value
    if _vnum(sales_curr) and sales_curr <= 0:
        fail('F1', f'Sales at FY+1 (col {_fy1_col}) {sales_curr} not positive')

    # Market cap / EV: check across col B-F (current + first forecast years). For tickers
    # that IPO'd post-FY2020, col B may be pre-IPO (FY2023 partial year, diluted shares=0).
    # Fail only if NO col B-F has positive market cap.
    # PRE-IPO accommodation: a not-yet-public IPO had NO public market cap in ANY historical year
    # (cols B-F are all pre-IPO). Market cap exists only in the POST-IPO forecast cols. When Stage 4
    # is waived (pre-IPO) and a forecast col carries a positive market cap, hist-zero B-F is correct
    # (not a defect) — check the forecast window (G-L) instead of hard-failing on the pre-IPO hist.
    try:
        _cfgmod = importlib.import_module(f"{ticker.lower()}_config")
        _is_preipo = any(str(w.get('stage')) == '4' for w in (getattr(_cfgmod.CONFIG.time_axis, 'stage_waivers', None) or []))
    except Exception:
        _is_preipo = False
    _mc_window = range(2, 13) if _is_preipo else range(2, 7)   # pre-IPO: include forecast cols G-L
    mkt_caps = [ws_v.cell(42, c).value for c in _mc_window]
    mkt_caps_pos = [v for v in mkt_caps if _vnum(v) and v > 0]
    if not mkt_caps_pos:
        fail('F2', f'Market cap r42 all zero/negative across {"B-L (pre-IPO)" if _is_preipo else "B-F"}: {mkt_caps}')
    elif _is_preipo:
        print(f"  [F2] pre-IPO: hist market cap = 0 (private in hist years); post-IPO forecast mkt cap positive (${mkt_caps_pos[0]:,.0f}M+) — OK")
    else:
        mkt_cap_curr = ws_v.cell(42, 2).value
        if _vnum(mkt_cap_curr) and mkt_cap_curr <= 0:
            warn('F2', f'B42 mkt cap = {mkt_cap_curr} (likely pre-IPO yr); fallback yr has ${mkt_caps_pos[0]:,.0f}M')

    evs = [ws_v.cell(45, c).value for c in _mc_window]
    evs_pos = [v for v in evs if _vnum(v) and v > 0]
    if not evs_pos:
        fail('F3', f'EV r45 all zero/negative across {"B-L (pre-IPO)" if _is_preipo else "B-F"}: {evs}')

    _report()
    return len(FAILS)


def _report():
    print(f"\nSUMMARY: {len(FAILS)} FAIL, {len(WARNS)} WARN")
    for f in FAILS: print(f"  {f}")
    for w in WARNS[:25]: print(f"  {w}")
    if len(WARNS) > 25: print(f"  ... ({len(WARNS) - 25} more)")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_summary.py <TICKER>"); sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)

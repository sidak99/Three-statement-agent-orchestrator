"""Comprehensive audit of DCF + Scenarios tabs (58 checks).

Coverage:
  DCF tab (44 checks)
    A. Input sanity (rf/ERP/beta/debt/WACC/g/tax) [8]
    B. Formula integrity (CoE, WACC, discount factors, TV chain) [10]
    C. Output sanity (EV/Equity/price/multiples) [7]
    D. Exit Multiple sidecar (if configured) [7]
    E. Cross-tab integrity (Model link consistency) [8]
    F. Sensitivity table monotonicity [4]
    G. Terminal-value method appropriateness — high-growth guard [4]
       (Gordon Growth invalid when exit-year revenue growth >> perp g; require exit-multiple TV)

  Scenarios tab (14 checks)
    A. Structure (Bull/Base/Bear present, ordering) [4]
    B. Curve overrides direction (Bull better, Bear worse than Base) [5]
    C. Coverage (overrides populated, valid keys, period count) [3]
    D. DCF linkage (scenario uses DCF outputs) [2]

Usage: python audit_dcf_scenarios.py <TICKER>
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

    print(f"\n{'='*82}\nDCF + SCENARIOS AUDIT -- {ticker}\n{'='*82}")

    if 'DCF' in wb_v.sheetnames:
        ws_dv = wb_v['DCF']; ws_df = wb_f['DCF']
        _audit_dcf(ws_dv, ws_df, cfg)
    else:
        warn('dcf-missing', 'No DCF tab found')

    if 'Scenarios' in wb_v.sheetnames:
        ws_sv = wb_v['Scenarios']; ws_sf = wb_f['Scenarios']
        _audit_scenarios(ws_sv, ws_sf, cfg)
    else:
        warn('scenarios-missing', 'No Scenarios tab found')

    print(f"\nSUMMARY: {len(FAILS)} FAIL, {len(WARNS)} WARN")
    for f in FAILS: print(f"  {f}")
    for w in WARNS[:25]: print(f"  {w}")
    if len(WARNS) > 25: print(f"  ... ({len(WARNS) - 25} more)")
    return len(FAILS)


def _audit_dcf(ws_v, ws_f, cfg):
    """44 checks on DCF tab."""
    # =============================================================
    # A. INPUT SANITY (8 checks)
    # =============================================================
    rf  = ws_v.cell(6, 3).value     # Risk-free rate
    erp = ws_v.cell(7, 3).value     # Equity Risk Premium
    beta = ws_v.cell(8, 3).value
    coe = ws_v.cell(9, 3).value
    cod_pretax = ws_v.cell(10, 3).value
    tax = ws_v.cell(11, 3).value
    cod_aftertax = ws_v.cell(12, 3).value
    debt_wgt = ws_v.cell(13, 3).value
    eq_wgt = ws_v.cell(14, 3).value
    wacc = ws_v.cell(15, 3).value
    g = ws_v.cell(33, 3).value      # Perp growth

    if _vnum(rf) and not (0 <= rf <= 0.08):       fail('A1', f'Risk-free rate {rf:.2%} outside [0%, 8%]')
    if _vnum(erp) and not (0.03 <= erp <= 0.08):  warn('A2', f'ERP {erp:.2%} outside typical [3%, 8%]')
    if _vnum(beta) and not (0.3 <= beta <= 2.5):  warn('A3', f'Beta {beta:.2f} outside [0.3, 2.5]')
    if _vnum(debt_wgt) and not (0 <= debt_wgt <= 0.5): warn('A4', f'Debt weight {debt_wgt:.0%} outside [0%, 50%]')
    if _vnum(wacc) and not (0.06 <= wacc <= 0.15):     warn('A5', f'WACC {wacc:.2%} outside reasonable [6%, 15%]')
    if _vnum(g) and _vnum(wacc) and g >= wacc:    fail('A6', f'Perp growth {g:.2%} >= WACC {wacc:.2%} → TV diverges')
    if _vnum(g):
        cur = cfg.identity.reporting_currency
        max_g = 0.025 if cur == 'EUR' else 0.030
        if g > max_g + 0.005:
            warn('A7', f'Perp growth {g:.2%} exceeds LT nominal GDP cap ({max_g:.1%}) for {cur}')

    # =============================================================
    # B. FORMULA INTEGRITY (10 checks)
    # =============================================================
    coe_f = ws_f.cell(9, 3).value
    if not _is_formula(coe_f) or 'C6' not in str(coe_f) or 'C7' not in str(coe_f) or 'C8' not in str(coe_f):
        fail('B1', f'Cost of Equity C9 should be formula =C6+C8*C7; got: {coe_f}')

    wacc_f = ws_f.cell(15, 3).value
    if not _is_formula(wacc_f) or ('C9' not in str(wacc_f) and 'C14' not in str(wacc_f)):
        fail('B2', f'WACC C15 should reference C9 and C14; got: {wacc_f}')

    # Discount factors monotonic (cols G-L = years 1-6 mid-year)
    df_vals = [ws_v.cell(26, c).value for c in range(7, 13)]
    if all(_vnum(v) for v in df_vals):
        if df_vals != sorted(df_vals, reverse=True):
            fail('B3', f'Discount factors r26 not monotonically decreasing: {df_vals}')
    # Year numbers should be 0.5, 1.5, ..., 5.5 (mid-year)
    yr_vals = [ws_v.cell(25, c).value for c in range(7, 13)]
    expected_yr = [0.5, 1.5, 2.5, 3.5, 4.5, 5.5]
    if any(_vnum(v) and abs(v - e) > 0.01 for v, e in zip(yr_vals, expected_yr)):
        warn('B4', f'Year numbers r25 not mid-year [0.5..5.5]: {yr_vals}')

    # PV FCF (r27) = FCF (r22) × discount (r26)
    for c in range(7, 13):
        fcf = ws_v.cell(22, c).value
        df = ws_v.cell(26, c).value
        pv = ws_v.cell(27, c).value
        if _vnum(fcf) and _vnum(df) and _vnum(pv):
            expected = fcf * df
            if abs(pv - expected) / max(abs(expected), 1) > 0.01:
                fail('B5', f'PV FCF r27 col {chr(64+c)}: {pv:,.1f} ≠ FCF×DF {expected:,.1f}')
                break
    # TV = TermFCF / (WACC - g)
    tv = ws_v.cell(36, 13).value
    termfcf = ws_v.cell(35, 13).value
    if all(_vnum(v) for v in [tv, termfcf, wacc, g]) and wacc > g:
        expected_tv = termfcf / (wacc - g)
        if abs(tv - expected_tv) / max(abs(expected_tv), 1) > 0.01:
            fail('B6', f'TV r36 {tv:,.0f} ≠ Term FCF / (WACC-g) {expected_tv:,.0f}')
    # PV TV = TV × discount at terminal
    pvtv = ws_v.cell(38, 13).value
    dft = ws_v.cell(37, 13).value
    if all(_vnum(v) for v in [pvtv, tv, dft]):
        if abs(pvtv - tv * dft) / max(abs(pvtv), 1) > 0.01:
            fail('B7', f'PV TV r38 {pvtv:,.0f} ≠ TV × DF {tv*dft:,.0f}')

    # =============================================================
    # C. OUTPUT SANITY (7 checks)
    # =============================================================
    sum_pv = ws_v.cell(41, 3).value
    pvtv_c = ws_v.cell(42, 3).value
    ev = ws_v.cell(43, 3).value
    equity = ws_v.cell(47, 3).value
    implied = ws_v.cell(49, 3).value
    current = ws_v.cell(50, 3).value
    upside = ws_v.cell(51, 3).value

    if _vnum(ev) and ev <= 0: fail('C1', f'EV {ev:,.0f} not positive')
    if _vnum(equity) and equity <= 0: fail('C2', f'Equity value {equity:,.0f} not positive')
    if _vnum(implied) and implied <= 0: fail('C3', f'Implied price {implied:.2f} not positive')
    if _vnum(upside) and not (-0.90 <= upside <= 5.0):
        warn('C4', f'Upside {upside:+.1%} outside [-90%, +500%] band')

    # EV / FY+1 Revenue sanity: typical EV/Sales 1-30x
    fy1_rev = ws_v.cell(18, 7).value  # G18 = FY26 revenue
    if _vnum(ev) and _vnum(fy1_rev) and fy1_rev > 0:
        ev_sales = ev / fy1_rev
        if not (0.5 <= ev_sales <= 35):
            warn('C5', f'EV/FY+1 Sales = {ev_sales:.1f}x outside [0.5x, 35x]')
    # EV / FY+1 EBITDA sanity (if Model EBITDA exists)
    # Skip — Model EBITDA reference is sector-dependent

    # =============================================================
    # D. EXIT MULTIPLE SIDECAR (7 checks) — only when configured
    # =============================================================
    exit_mult = getattr(cfg.dcf, 'exit_multiple_ev_ebitda', None)
    if exit_mult is not None:
        mult_cell = ws_v.cell(41, 7).value
        if _vnum(mult_cell):
            # Check within sector typical band (broad: 5-40x)
            if not (5 <= mult_cell <= 40):
                warn('D1', f'Exit multiple {mult_cell}x outside typical [5x, 40x]')
        else:
            fail('D2', f'Exit multiple G41 not numeric: {mult_cell}')
        # Term EBITDA formula references Model
        tebitda_f = ws_f.cell(42, 7).value
        if not _is_formula(tebitda_f) or 'Model' not in str(tebitda_f):
            warn('D3', f'Term EBITDA G42 should link to Model EBITDA; got: {tebitda_f}')
        # PV TV (exit) formula uses M37 discount factor (consistent with Gordon)
        pvtv_x_f = ws_f.cell(44, 7).value
        if not _is_formula(pvtv_x_f) or 'M37' not in str(pvtv_x_f):
            warn('D4', f'PV TV (exit) G44 should use M37 discount factor; got: {pvtv_x_f}')
        # EV (exit) = PV FCF + PV TV
        ev_x = ws_v.cell(46, 7).value
        pvtv_x = ws_v.cell(44, 7).value
        sum_pv_x = ws_v.cell(45, 7).value
        if all(_vnum(v) for v in [ev_x, pvtv_x, sum_pv_x]):
            if abs(ev_x - (pvtv_x + sum_pv_x)) / max(abs(ev_x), 1) > 0.01:
                fail('D5', f'EV (exit) G46 {ev_x:,.0f} ≠ PV FCF + PV TV {pvtv_x+sum_pv_x:,.0f}')
        # Implied $/share (exit) > 0
        ipx = ws_v.cell(49, 7).value
        if _vnum(ipx) and ipx <= 0: fail('D6', f'Implied price (Exit) G49 {ipx} not positive')
        # Blended weight in [0, 1]
        weight = ws_v.cell(50, 7).value
        if _vnum(weight) and not (0 <= weight <= 1):
            fail('D7', f'Blended weight G50 {weight} outside [0, 1]')

    # =============================================================
    # E. CROSS-TAB INTEGRITY (8 checks)
    # =============================================================
    rev_g_f = ws_f.cell(18, 7).value
    if not _is_formula(rev_g_f) or 'Model!' not in str(rev_g_f):
        fail('E1', f'DCF Revenue G18 should link to Model; got: {rev_g_f}')
    fcf_g_f = ws_f.cell(20, 7).value
    if not _is_formula(fcf_g_f) or 'Model!' not in str(fcf_g_f) or '191' not in str(fcf_g_f):
        fail('E2', f'DCF FCF G20 should link to Model r191; got: {fcf_g_f}')
    cash_f = ws_f.cell(44, 3).value
    if not _is_formula(cash_f) or 'Model!' not in str(cash_f):
        warn('E3', f'Cash C44 should link to Model BS; got: {cash_f}')
    debt_f = ws_f.cell(46, 3).value
    if not _is_formula(debt_f) or 'Model!' not in str(debt_f):
        warn('E4', f'Debt C46 should link to Model BS; got: {debt_f}')
    shares_f = ws_f.cell(48, 3).value
    if not _is_formula(shares_f) or 'Model!' not in str(shares_f):
        warn('E5', f'Diluted shares C48 should link to Model; got: {shares_f}')
    price_f = ws_f.cell(50, 3).value
    if not _is_formula(price_f) or 'Model!' not in str(price_f) or 'A2' not in str(price_f):
        warn('E6', f'Current price C50 should link to Model!A2; got: {price_f}')

    # =============================================================
    # F. SENSITIVITY TABLE (5 checks — F1 population, F2-F5 = Phase G2 2026-05-30)
    # =============================================================
    # Sens at r53+ with WACC × g grid. Look at FORMULAS (formula-mode), not values —
    # values are None if workbook wasn't Excel-recalc'd. Formula presence = populated.
    sens_populated = sum(1 for r in range(55, 62) for c in range(4, 11)
                          if _is_formula(ws_f.cell(r, c).value)
                          or _vnum(ws_v.cell(r, c).value))
    if sens_populated < 10:
        warn('F1', f'Sensitivity table only {sens_populated} cells populated (expected 20-40)')

    # Phase G2 (2026-05-30): center-cell=base proof + axis-symmetry / odd-dim checks.
    # The center cell of a WACC × g sensitivity grid should equal the base-case DCF
    # implied price (at config WACC, config g). If it doesn't, the grid is offset by
    # a wiring bug or axis-misalignment — the existing F1 / monotonicity checks PASS
    # even when this happens. Per `model_builder_gap_analysis.html` §5.
    #
    # WARN-first (per Phase G disruption protocol): promote to FAIL only after backfilling
    # each ticker's sensitivity to satisfy the check.
    #
    # Layout detection: WACC axis at row 54 (cols 4..10), g axis at col C (rows 56..62).
    # Read axes dynamically + compute center indices.
    wacc_axis = []
    for c in range(4, 11):
        v = ws_v.cell(54, c).value
        if _vnum(v):
            wacc_axis.append((c, v))
    g_axis = []
    for r in range(56, 62):
        v = ws_v.cell(r, 3).value
        if _vnum(v):
            g_axis.append((r, v))

    if len(wacc_axis) >= 3 and len(g_axis) >= 3:
        # F2: axes odd-dimensioned (so a center cell exists)
        if len(wacc_axis) % 2 == 0:
            warn('F2', f'WACC axis has {len(wacc_axis)} values (even) — no single center cell exists. '
                 f'Use odd number of points (typically 5 or 7) for symmetric sensitivity.')
        if len(g_axis) % 2 == 0:
            warn('F2', f'g axis has {len(g_axis)} values (even) — no single center cell exists. '
                 f'Use odd number of points.')

        # F3: axes symmetric around their midpoint (e.g. base ±2pp, base ±1pp, base, ...)
        # Tolerance 5bps for floating-point comparison.
        def _is_symmetric(axis_vals):
            n = len(axis_vals)
            mid = n // 2
            center = axis_vals[mid]
            for i in range(mid):
                low = axis_vals[i]
                high = axis_vals[n - 1 - i]
                expected_high = 2 * center - low  # symmetric reflection
                if abs(high - expected_high) > 0.0005:
                    return False
            return True

        wacc_vals = [v for _, v in wacc_axis]
        g_vals = [v for _, v in g_axis]
        if len(wacc_axis) % 2 == 1 and not _is_symmetric(wacc_vals):
            warn('F3', f'WACC axis not symmetric around midpoint: {[f"{v:.2%}" for v in wacc_vals]}. '
                 f'Should be e.g. (base-2pp, base-1pp, base, base+1pp, base+2pp).')
        if len(g_axis) % 2 == 1 and not _is_symmetric(g_vals):
            warn('F3', f'g axis not symmetric around midpoint: {[f"{v:.2%}" for v in g_vals]}. '
                 f'Should be e.g. (base-50bps, base-25bps, base, base+25bps, base+50bps).')

        # F4: center axis values match config WACC + g (within 25bps tolerance).
        # If the center of the WACC axis is NOT the config WACC, the whole grid is offset
        # vs the "base case" and the center cell won't equal the base-case implied price.
        if len(wacc_axis) % 2 == 1 and _vnum(wacc):
            center_wacc = wacc_vals[len(wacc_axis) // 2]
            if abs(center_wacc - wacc) > 0.0025:
                warn('F4', f'WACC sensitivity center {center_wacc:.2%} != config WACC {wacc:.2%} '
                     f'(delta {(center_wacc - wacc)*10000:.0f}bps > 25bps). Grid is offset from base case.')
        if len(g_axis) % 2 == 1 and _vnum(g):
            center_g = g_vals[len(g_axis) // 2]
            if abs(center_g - g) > 0.0025:
                warn('F4', f'g sensitivity center {center_g:.2%} != config g {g:.2%} '
                     f'(delta {(center_g - g)*10000:.0f}bps > 25bps). Grid is offset from base case.')

        # F5: center cell of grid ≈ base-case DCF implied price.
        # If we can locate a "DCF Gordon-implied price per share" cell, compare. Common locations
        # in this template: r51 col G (BLENDED implied) is the post-blend price, NOT Gordon-only.
        # For Gordon-only base, we expect the center cell of the WACC×g grid to be close to a
        # standalone Gordon-only implied price cell. If we cannot identify it, skip F5.
        if len(wacc_axis) % 2 == 1 and len(g_axis) % 2 == 1:
            center_wacc_col = wacc_axis[len(wacc_axis) // 2][0]
            center_g_row = g_axis[len(g_axis) // 2][0]
            center_val = ws_v.cell(center_g_row, center_wacc_col).value
            if _vnum(center_val) and center_val > 0:
                # Look for "DCF Gordon implied" or similar price cell. Heuristic: a price cell
                # in the DCF tab that is NOT the blended price (r51 col G) and is the Gordon-only.
                # If the blended price exists and the center cell differs by >30%, that's expected
                # (exit-multiple TV creates a wedge). If exit_multiple_weight == 0 (pure Gordon),
                # blended price SHOULD equal center cell within ~5%.
                blended = ws_v.cell(51, 7).value
                exit_w_val = getattr(cfg.dcf, 'exit_multiple_weight', 0.0)
                if _vnum(blended) and blended > 0 and exit_w_val == 0.0:
                    delta = abs(center_val - blended) / blended
                    if delta > 0.05:
                        warn('F5', f'Pure-Gordon DCF: sensitivity center cell {center_val:.1f} '
                             f'differs from blended implied price {blended:.1f} by {delta:.1%} '
                             f'(>5%). Center cell should ≈ base case under pure Gordon.')

    # =============================================================
    # G. TERMINAL-VALUE METHOD APPROPRIATENESS (high-growth guard)
    # =============================================================
    # Gordon Growth TV assumes the exit year is at steady state — FCF growing at perp g
    # forever. If the exit-year REVENUE is still growing well above perp g, Gordon forces an
    # instantaneous collapse (e.g. 20%->3%) the moment the explicit window ends and therefore
    # SYSTEMATICALLY UNDERSTATES TV. Such companies must be valued on an EXIT MULTIPLE
    # (benchmarked to mature-growth comps), not a perpetuity. Learning: SNOW 2026-05-27 — a
    # 50/50 Gordon+exit blend dragged the DCF far below market purely because the (invalid)
    # Gordon leg was half the weight. See [[feedback-terminal-value-high-growth]].
    rev_expl = [ws_v.cell(18, c).value for c in range(7, 13)]   # FY+1..FY+6 revenue (cols G..L)
    rev_nums = [v for v in rev_expl if _vnum(v) and v > 0]
    # 2026-05-28 (calibration fix): also read FCF row 20 — high op-leverage can produce FCF
    # growth >> revenue growth at terminal, which still makes Gordon invalid. SPOT critique
    # 2026-05-28 surfaced this: SPOT rev growth ~6-7% (below 8% threshold) but FCF growth
    # +13.9% (above) — G2 didn't fire under revenue-only check.
    fcf_expl = [ws_v.cell(20, c).value for c in range(7, 13)]
    fcf_nums = [v for v in fcf_expl if _vnum(v) and v > 0]
    exit_w = getattr(cfg.dcf, 'exit_multiple_weight', 0.0) if exit_mult is not None else 0.0
    if len(rev_nums) >= 2 and _vnum(g):
        exit_growth_rev = rev_nums[-1] / rev_nums[-2] - 1
        exit_growth_fcf = fcf_nums[-1] / fcf_nums[-2] - 1 if len(fcf_nums) >= 2 else None
        # Use max of rev / FCF growth as the high-growth signal (whichever is higher invalidates Gordon).
        if exit_growth_fcf is not None:
            exit_growth = max(exit_growth_rev, exit_growth_fcf)
            growth_label = f'rev {exit_growth_rev:.0%} / FCF {exit_growth_fcf:.0%}'
        else:
            exit_growth = exit_growth_rev
            growth_label = f'rev {exit_growth_rev:.0%}'
        high_growth = exit_growth > max(2 * g, 0.08)   # terminal year not mature
        if high_growth:
            if exit_mult is None:
                fail('G1', f'Exit-year growth ({growth_label}) still > max(2g={2*g:.1%}, 8%) but TV is pure Gordon Growth — a perpetuity understates a non-mature terminal. Configure exit_multiple_ev_ebitda and weight it.')
            elif exit_w < 0.75:
                # Catches the SNOW 50/50 defect: at high terminal growth a half-weighted Gordon leg
                # materially drags the blend below fair value. Gordon should be ~0 weight here.
                fail('G2', f'Exit-year growth ({growth_label}) > max(2g={2*g:.1%}, 8%) but exit_multiple_weight is only {exit_w:.0%} — the invalid Gordon leg ({1-exit_w:.0%} weight) drags the valuation below fair value. Use exit-multiple-dominant TV (weight >= 0.75, ideally 1.0).')
            elif exit_w < 1.0:
                warn('G3', f'Exit-year growth ({growth_label}) > max(2g={2*g:.1%}, 8%); exit_multiple_weight {exit_w:.0%} leaves a small (invalid-here) Gordon residual. Consider pure exit (1.0).')
            # If terminal growth is only ~high-teens or below, the exit multiple should NOT be a
            # hypergrowth multiple priced for a much faster grower; benchmark to mature-growth comps.
            # 2026-06-05: SECTOR-AWARE bands. The flat >28x bar was software-calibrated and let
            # ONON (consumer brand) carry a 25x terminal EV/EBITDA — a software-class multiple on
            # a footwear brand whose mature comps (NKE/LULU/DECK mid-cycle) run ~12-18x. Bands =
            # ceiling for a DECELERATED terminal-year grower in that sector's mature comp set.
            _EXIT_MULT_CEILING = {
                'SaaS': 28.0, 'Semis': 28.0, 'Subscription internet': 24.0,
                'Ecommerce': 20.0, 'Consumer brand': 18.0, 'Industrial': 16.0,
            }
            _sector = getattr(cfg.identity, 'sector', '') or ''
            _ceil = _EXIT_MULT_CEILING.get(_sector, 28.0)
            em = ws_v.cell(41, 7).value if exit_mult is not None else None
            if _vnum(em) and exit_growth_rev < 0.20 and em > _ceil:
                warn('G4', f'Exit multiple {em:.0f}x exceeds the {_sector or "default"} mature-comp ceiling (~{_ceil:.0f}x EV/EBITDA) with exit-year revenue growth only {exit_growth_rev:.0%} — benchmark to that sector\'s mature growing comps, not a faster-grower/software multiple.')


def _audit_scenarios(ws_v, ws_f, cfg):
    """14 checks on Scenarios tab."""
    # A. Structure
    rows = {}
    for r in range(1, 100):
        v = ws_v.cell(r, 1).value
        if not isinstance(v, str): continue
        vl = v.lower()
        if vl.startswith('base case') and 'rows' not in rows: rows['base'] = r
        elif vl.startswith('bull case'): rows['bull'] = r
        elif vl.startswith('bear case'): rows['bear'] = r
    for case in ('bull', 'base', 'bear'):
        if case not in rows:
            fail('SA-struct', f'Scenarios tab missing {case.upper()} case header')
    # Description (non-empty) — already implied by header label presence

    # Implied prices ordering: STRICT Bull > Base > Bear.
    # NOTE: must be strict (>), not >=. A scenario engine that perturbs nothing produces
    # Bull == Base == Bear, which a >= check passes silently (the original defect, caught
    # 2026-05-27). With only the TV perp-g knob differing, prices can also be near-flat yet
    # ordered -- so price ordering ALONE is insufficient; see the sheet-perturbation block below.
    bear_p = ws_v.cell(67, 3).value
    base_p = ws_v.cell(67, 4).value
    bull_p = ws_v.cell(67, 5).value
    if all(_vnum(v) for v in [bull_p, base_p, bear_p]):
        if not (bull_p > base_p > bear_p):
            fail('SA-order', f'Price ordering not STRICT Bull({bull_p:.2f})>Base({base_p:.2f})>Bear({bear_p:.2f}) -- scenarios not differentiated')

    # SHEET-LEVEL PERTURBATION (the real test): Bull/Bear must actually diverge from Base on
    # the worksheet -- not inherit Base via a zero delta. Reads the Scenarios sheet directly
    # (Base rev r15 / Bull rev r32 / Bear rev r49; Bull FCF-mgn r33 / Bear r50). Checks BOTH the
    # FORMULA (catches hardcoded *(1+0) / +0 on a non-recalc'd file) AND the value magnitude in
    # the out-years (cols G/H = FY+4/FY+5). Closes the gap where Section B validated CONFIG intent
    # but never verified the perturbation reached the sheet.
    from openpyxl.utils import get_column_letter as _cl
    import re as _re
    def _zero_delta(formula):
        if not _is_formula(formula): return False
        f = str(formula).replace(' ', '')
        return bool(_re.search(r'\*\(1\+-?0(\.0+)?\)$', f) or _re.search(r'[+\-]\(?-?0(\.0+)?\)?$', f))
    for tag, r in (('bull-rev', 32), ('bull-fcfmgn', 33), ('bear-rev', 49), ('bear-fcfmgn', 50)):
        zero_cells = [_cl(c) for c in (7, 8) if _zero_delta(ws_f.cell(r, c).value)]
        if len(zero_cells) == 2:
            fail('SA-pert', f'{tag} out-years {zero_cells} are zero-delta vs Base (scenario not perturbed): {ws_f.cell(r, 8).value}')
    MIN = 0.03  # require >=3% operating divergence by the out-year (FY+5 = col H)
    base_r = ws_v.cell(15, 8).value; bull_r = ws_v.cell(32, 8).value; bear_r = ws_v.cell(49, 8).value
    if all(_vnum(v) for v in (base_r, bull_r, bear_r)) and base_r:
        if bull_r <= base_r * (1 + MIN):
            fail('SA-pert-bull', f'Bull FY+5 revenue {bull_r:,.0f} not >= Base {base_r:,.0f} x {1+MIN:.2f} (no real upside)')
        if bear_r >= base_r * (1 - MIN):
            fail('SA-pert-bear', f'Bear FY+5 revenue {bear_r:,.0f} not <= Base {base_r:,.0f} x {1-MIN:.2f} (no real downside)')

    # B. Curve overrides direction (compare CONFIG.scenarios.bull vs base vs bear)
    if cfg.scenarios:
        base_curves = (cfg.scenarios.base.assumption_overrides if cfg.scenarios.base else {})
        bull_curves = (cfg.scenarios.bull.assumption_overrides if cfg.scenarios.bull else {})
        bear_curves = (cfg.scenarios.bear.assumption_overrides if cfg.scenarios.bear else {})

        # For each curve in Bull/Bear, compare avg vs Base
        for key in ('cogs_pct_of_rev', 'ga_pct_of_rev'):
            base_avg = _avg(base_curves.get(key))
            bull_avg = _avg(bull_curves.get(key))
            bear_avg = _avg(bear_curves.get(key))
            # Bull should have LOWER cost % (better margin); Bear HIGHER
            if base_avg is not None and bull_avg is not None and bull_avg > base_avg + 0.005:
                warn('SB-bull', f'Bull {key} avg {bull_avg:.1%} >= Base {base_avg:.1%} (should be lower for better margin)')
            if base_avg is not None and bear_avg is not None and bear_avg < base_avg - 0.005:
                warn('SB-bear', f'Bear {key} avg {bear_avg:.1%} <= Base {base_avg:.1%} (should be higher for worse margin)')

        # C. Coverage — Bull and Bear should have non-empty assumption_overrides
        if not bull_curves: warn('SC-bull-empty', 'Bull case has no assumption_overrides')
        if not bear_curves: warn('SC-bear-empty', 'Bear case has no assumption_overrides')

        # Valid keys — all override keys should exist in BuildAssumptions
        valid_keys = {'cogs_pct_of_rev', 'sm_pct_of_rev', 'marketing_pct_of_rev', 'rd_pct_of_rev',
                      'ga_pct_of_rev', 'sbc_pct_of_rev', 'da_pct_of_rev', 'capex_pct_of_rev',
                      'fcf_margin', 'buyback_per_qtr', 'effective_tax_rate'}
        for case_name, curves in [('bull', bull_curves), ('bear', bear_curves)]:
            for k in curves.keys():
                if k not in valid_keys:
                    fail('SC-bad-key', f'{case_name.upper()} override key {k!r} not a valid BuildAssumptions field')

    # E. TERMINAL-VALUE METHOD on the scenario DCF leg (high-growth guard, mirrors DCF §G).
    # The Scenarios tab computes its OWN per-scenario terminal value. If the summary DCF leg is
    # labeled / computed as Gordon Growth while the exit-year is still growing fast, the primary
    # scenario signal is on the same invalid perpetuity the DCF tab was fixed off of.
    # (Learning: SNOW 2026-05-27 — DCF tab moved to exit-multiple but Scenarios stayed Gordon.)
    try:
        dcf_ws = ws_v.parent['DCF'] if 'DCF' in ws_v.parent.sheetnames else None
    except Exception:
        dcf_ws = None
    if dcf_ws is not None:
        rev_expl = [dcf_ws.cell(18, c).value for c in range(7, 13)]
        rev_nums = [v for v in rev_expl if _vnum(v) and v > 0]
        g = dcf_ws.cell(33, 3).value
        if len(rev_nums) >= 2 and _vnum(g):
            exit_growth = rev_nums[-1] / rev_nums[-2] - 1
            if exit_growth > max(2 * g, 0.08):
                # Find the scenario-summary DCF leg label (row varies by builder version).
                # 2026-05-28: skip "Blended" labels — the new builder writes
                # "DCF (..., blended X% Exit + Y% Gordon)" when 0 < exit_w < 1. That's the
                # configured method, not a pure-Gordon defect. Only flag pure Gordon (no
                # "exit" or "blended" in label) OR Gordon-dominant blend (Exit < 50%).
                gordon_row = None
                for r in range(55, 72):
                    lab = ws_v.cell(r, 1).value
                    if not isinstance(lab, str): continue
                    L = lab.upper()
                    if not L.startswith('DCF'): continue
                    if 'EXIT-MULTIPLE TV' in L or 'EXIT MULTIPLE' in L: continue   # pure exit OK
                    if 'BLENDED' in L:
                        # Parse the exit weight from "blended X% Exit + Y% Gordon"; flag only if Exit<50%
                        import re as _ree
                        m = _ree.search(r'BLENDED\s+(\d+)\s*%\s*EXIT', L)
                        if m and int(m.group(1)) >= 50: continue
                    if 'GORDON' in L:
                        gordon_row = r
                        break
                if gordon_row is not None:
                    fail('SE-tv-method', f'Scenario DCF leg (row {gordon_row}: "{ws_v.cell(gordon_row,1).value}") uses Gordon-dominant TV, but exit-year growth is {exit_growth:.0%} (>> perp g {g:.1%}). Switch the per-scenario terminal value to exit-multiple-dominant (consistent with the DCF tab).')

    # D. DCF linkage — scenario summary should pull from DCF
    s_dcf_f = ws_f.cell(67, 3).value
    if not _is_formula(s_dcf_f) or ('DCF' in str(s_dcf_f) or '!' not in str(s_dcf_f)):
        # Could link to DCF or to internal cells (K56/K22/K39)
        if 'K' not in str(s_dcf_f):
            warn('SD-link', f'Scenarios DCF method row r67 C should link to DCF or internal cell; got: {s_dcf_f}')


def _avg(curve):
    if not curve or not isinstance(curve, dict): return None
    vals = [v for v in curve.values() if isinstance(v, (int, float))]
    return sum(vals) / len(vals) if vals else None


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_dcf_scenarios.py <TICKER>"); sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)

"""Gaming / UGC bookings-platform sector module — generic, config-driven.

For platforms whose economics run on BOOKINGS (cash collected) with revenue
RECOGNIZED over an extended deferral period (e.g. Roblox: durable virtual goods
recognized over ~27-month avg paying-user life). Distinct from SaaS/subscription
because:
  - Revenue = Bookings − Δdeferred-revenue (NOT an ARR/cohort build).
  - Adj EBITDA is BOOKINGS-based: GAAP op result + D&A + SBC + Δdeferred-revenue
    − Δdeferred-cost-of-revenue (the deferral add-back is the dominant driver and
    is present in BOTH hist and forecast — so it CANNOT use the hist-only
    additional_nongaap_addback channel; it is wired here every period).
  - Cost structure includes platform-specific lines a SaaS company lacks:
    DEVELOPER EXCHANGE FEES (revenue-share to creators, % of bookings) and
    INFRASTRUCTURE & TRUST/SAFETY (% of bookings).

Build-tab revenue section: DAU (by region) × ABPDAU → regional bookings → total
bookings → deferred-revenue roll → recognized revenue.

Canonical example: RBLX (`Alt-Data\\Finance\\RBLX\\Models\\`). See
RBLX_REARCHITECTURE_DESIGN.md for the full data + formula spec.

Per decision #1 (Build tab is per-company, config-driven) and
[[feedback_generic_sector_agnostic_design]] — all ticker-specific values live in
config.build.sector_inputs; this module holds only generic schema + render logic.
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition, BuildSection
from openpyxl.utils import get_column_letter

# Reuse the generic curve helpers from the SaaS module (no duplication).
from sector_kpis.saas import _slowing, _curve_as_list, _forecast_period_names


# ---------------------------------------------------------------------------
# Region set for a global bookings platform. Generic: a config may override the
# region labels + Canalyst anchor rows via build.sector_inputs['regions'].
# ---------------------------------------------------------------------------
DEFAULT_REGIONS = ['US & Canada', 'Europe', 'Asia-Pacific', 'Rest of World']


DEFAULT_KPIS: list[KPIDefinition] = [
    KPIDefinition(
        key='dau_total',
        label='Daily Active Users (DAU, M)',
        units='M',
        number_format='#,##0.0',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Average DAU. Primary engagement driver; bookings = DAU × ABPDAU.',
    ),
    KPIDefinition(
        key='abpdau',
        label='Average Bookings per DAU (ABPDAU, $)',
        units='$',
        number_format='#,##0.00',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Monetization per active user. Region-specific (US&CA >> APAC).',
    ),
    KPIDefinition(
        key='bookings',
        label='Bookings ($M)',
        units='$M',
        number_format='#,##0.0',
        historical_source='press_release',
        forecast_method='driver',
        notes='Cash collected. The leading metric mgmt guides on. = Σ region DAU × ABPDAU.',
    ),
    KPIDefinition(
        key='deferred_revenue',
        label='Deferred revenue balance ($M)',
        units='$M',
        number_format='#,##0.0',
        historical_source='press_release',
        forecast_method='driver',
        notes='Bookings deferred over ~27mo. Revenue = bookings − Δdeferred. Add-back to Adj EBITDA.',
    ),
    KPIDefinition(
        key='dev_exchange_pct',
        label='Developer exchange fees (% of bookings)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
        notes='Revenue-share paid to creators. ~24% of bookings for RBLX.',
    ),
    KPIDefinition(
        key='infra_pct',
        label='Infrastructure & trust/safety (% of bookings)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
        notes='Servers, trust & safety. ~11% of bookings for RBLX.',
    ),
]

SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(label='DAU by region', kpi_keys=['dau_total'], rationale='Engagement driver; regional ABPDAU differs ~7x (US&CA vs APAC).'),
    BuildSection(label='ABPDAU by region', kpi_keys=['abpdau'], rationale='Monetization per user; the price lever on bookings.'),
    BuildSection(label='Bookings (DAU × ABPDAU)', kpi_keys=['bookings'], rationale='Leading cash metric; mgmt guidance basis.'),
    BuildSection(label='Deferred-revenue roll → recognized revenue', kpi_keys=['deferred_revenue'], rationale='Revenue = bookings − Δdeferred (27mo amortization).'),
    BuildSection(label='Cost % assumptions', kpi_keys=['dev_exchange_pct', 'infra_pct'], rationale='Dev-exchange + infra (% of bookings) + cost-of-rev/R&D/S&M/G&A.'),
    BuildSection(label='Balance sheet drivers', rationale='Standard WC days + deferred-rev balance.'),
    BuildSection(label='Capital allocation', rationale='Buyback, tax, cash yield.'),
    BuildSection(label='Adjusted FCF margin', rationale='FCF margin cross-check vs mgmt Rule-of-40 target.'),
]

TYPICAL_GUIDANCE_METRICS = ['bookings', 'revenue', 'adj_ebitda', 'capex', 'adj_fcf_margin']

VA_CONSENSUS_SCHEDULES = ['Bookings', 'Revenue', 'Adjusted EBITDA', 'DAU', 'Free Cash Flow']


# ===========================================================================
# Canalyst-source row anchors (sheet 'Model' of the Canalyst .xlsx). Verified
# 2026-06-09 against 'Roblox RBLX US.xlsx'. Override via
# build.sector_inputs['canalyst_rows_gp'] for a different bookings platform.
# ===========================================================================
_CAN_ROWS = {
    'dau_usca': 7,  'dau_eur': 10, 'dau_apac': 13, 'dau_row': 16, 'dau_total': 19,
    'abpdau_usca': 75, 'abpdau_eur': 96, 'abpdau_apac': 117, 'abpdau_row': 138,
    'bookings_usca': 79, 'bookings_eur': 100, 'bookings_apac': 121, 'bookings_row': 142,
    'bookings_total': 33, 'deferred_rev_bal': 53, 'chg_deferred_rev': 48,
}


def build_gaming_platform_build_tab(out_wb, can_ws, config, ctx):
    """Build tab for a bookings platform (RBLX). Revenue = bookings - change in deferred rev.

    Row contract (kept aligned with the generic builder + wire fn):
      r40 = days in quarter; r41 = quarterly revenue (REV_ROW; scanner 'quarterly revenue ($m) =');
      r46-52 = cost % curves; r55-59 = BS drivers; r62-65 = capital alloc; r68 = FCF margin.
    Bookings driver lives r5-r33; dev-exchange/infra % of bookings at r34/r35;
    deferred-rev roll r37-r43.
    """
    from openpyxl.utils import get_column_letter
    F = ctx['fonts']; FILL = ctx['fills']
    FONT_HEADER = F['FONT_HEADER']; FONT_BOLD = F['FONT_BOLD']; FONT_INPUT = F['FONT_INPUT']
    FONT_LINK = F['FONT_LINK']
    FILL_HEADER = FILL['FILL_HEADER']; FILL_COLHEADER = FILL['FILL_COLHEADER']
    CAN_H = ctx['CAN_QTR_COLS_HIST']; TPL_H = ctx['TPL_QTR_COLS_HIST']
    TPL_F = ctx['TPL_QTR_COLS_FCST']; ALL_C = ctx['ALL_QTR_COLS']
    CR = dict(_CAN_ROWS); CR.update(config.build.sector_inputs.get('canalyst_rows_gp', {}))
    FCST = _forecast_period_names(config.time_axis)
    NF_AMT = '#,##0.0;(#,##0.0)'

    def _curve(field, d_start, d_end):
        c = config.build.sector_inputs.get(field) or getattr(config.build, field, None)
        if c:
            return _curve_as_list(c, FCST, default_curve_fn=lambda i, s=d_start, e=d_end: _slowing(s, e, len(FCST))[i])
        return _slowing(d_start, d_end, len(FCST))

    if 'Build' in out_wb.sheetnames:
        del out_wb['Build']
    ws = out_wb.create_sheet('Build', index=2)
    ws.cell(1, 1).value = (config.identity.company_name + ' (' + config.identity.ticker
                           + ') - Build Tab (bookings platform: DAU x ABPDAU -> bookings -> deferred-rev -> revenue)')
    ws.cell(1, 1).font = FONT_HEADER; ws.cell(1, 1).fill = FILL_HEADER
    for c in ALL_C:
        cl = get_column_letter(c)
        ws.cell(3, c).value = "=Model!" + cl + "3"; ws.cell(3, c).font = FONT_LINK; ws.cell(3, c).fill = FILL_COLHEADER
        ws.cell(4, c).value = "=Model!" + cl + "2"; ws.cell(4, c).number_format = 'yyyy-mm-dd'; ws.cell(4, c).font = FONT_LINK

    def _hist_link(build_r, can_r, fmt='#,##0.00'):
        for i, can_c in enumerate(CAN_H):
            tcol = TPL_H[i]; v = can_ws.cell(can_r, can_c).value
            if isinstance(v, (int, float)):
                ws.cell(build_r, tcol).value = v
                ws.cell(build_r, tcol).number_format = fmt
                ws.cell(build_r, tcol).font = FONT_INPUT

    # --- DAU by region (M) ---
    ws.cell(5, 1).value = 'DAU BY REGION (M users)'; ws.cell(5, 1).font = FONT_HEADER; ws.cell(5, 1).fill = FILL_HEADER
    dau_rows = [(6, 'US & Canada DAU (M)', 7, 'dau_usca', 'dau_usca_qq'),
                (8, 'Europe DAU (M)', 9, 'dau_eur', 'dau_eur_qq'),
                (10, 'Asia-Pacific DAU (M)', 11, 'dau_apac', 'dau_apac_qq'),
                (12, 'Rest of World DAU (M)', 13, 'dau_row', 'dau_row_qq')]
    for vr, lab, gr, crkey, curvekey in dau_rows:
        ws.cell(vr, 1).value = lab; ws.cell(vr, 1).font = FONT_BOLD
        ws.cell(gr, 1).value = '  Q/Q growth (input)'
        _hist_link(vr, CR[crkey], '#,##0.0')
        qq = _curve(curvekey, 0.03, 0.01)
        for i, tcol in enumerate(TPL_F):
            cl = get_column_letter(tcol); pl = get_column_letter(tcol - 1)
            ws.cell(gr, tcol).value = qq[i]; ws.cell(gr, tcol).number_format = '0.0%'; ws.cell(gr, tcol).font = FONT_INPUT
            ws.cell(vr, tcol).value = "=" + pl + str(vr) + "*(1+" + cl + str(gr) + ")"; ws.cell(vr, tcol).number_format = '#,##0.0'
    ws.cell(14, 1).value = 'Total DAU (M)'; ws.cell(14, 1).font = FONT_BOLD
    for c in TPL_H + TPL_F:
        cl = get_column_letter(c)
        ws.cell(14, c).value = "=" + cl + "6+" + cl + "8+" + cl + "10+" + cl + "12"
        ws.cell(14, c).number_format = '#,##0.0'

    # --- ABPDAU by region ($/DAU/qtr) ---
    ws.cell(16, 1).value = 'ABPDAU BY REGION ($/DAU/qtr)'; ws.cell(16, 1).font = FONT_HEADER; ws.cell(16, 1).fill = FILL_HEADER
    abp_rows = [(17, 'US & Canada ABPDAU ($)', 18, 'abpdau_usca', 'abpdau_usca_qq'),
                (19, 'Europe ABPDAU ($)', 20, 'abpdau_eur', 'abpdau_eur_qq'),
                (21, 'Asia-Pacific ABPDAU ($)', 22, 'abpdau_apac', 'abpdau_apac_qq'),
                (23, 'Rest of World ABPDAU ($)', 24, 'abpdau_row', 'abpdau_row_qq')]
    for vr, lab, gr, crkey, curvekey in abp_rows:
        ws.cell(vr, 1).value = lab; ws.cell(vr, 1).font = FONT_BOLD
        ws.cell(gr, 1).value = '  Q/Q growth (input)'
        _hist_link(vr, CR[crkey], '#,##0.00')
        qq = _curve(curvekey, 0.02, 0.01)
        for i, tcol in enumerate(TPL_F):
            cl = get_column_letter(tcol); pl = get_column_letter(tcol - 1)
            ws.cell(gr, tcol).value = qq[i]; ws.cell(gr, tcol).number_format = '0.0%'; ws.cell(gr, tcol).font = FONT_INPUT
            ws.cell(vr, tcol).value = "=" + pl + str(vr) + "*(1+" + cl + str(gr) + ")"; ws.cell(vr, tcol).number_format = '#,##0.00'

    # --- Bookings = DAU x ABPDAU ---
    ws.cell(26, 1).value = 'BOOKINGS ($M) = DAU x ABPDAU'; ws.cell(26, 1).font = FONT_HEADER; ws.cell(26, 1).fill = FILL_HEADER
    bk_rows = [(27, 'US & Canada Bookings ($M)', 6, 17, 'bookings_usca'),
               (28, 'Europe Bookings ($M)', 8, 19, 'bookings_eur'),
               (29, 'Asia-Pacific Bookings ($M)', 10, 21, 'bookings_apac'),
               (30, 'Rest of World Bookings ($M)', 12, 23, 'bookings_row')]
    for vr, lab, dau_r, abp_r, crkey in bk_rows:
        ws.cell(vr, 1).value = lab; ws.cell(vr, 1).font = FONT_BOLD
        _hist_link(vr, CR[crkey], NF_AMT)
        for tcol in TPL_F:
            cl = get_column_letter(tcol)
            ws.cell(vr, tcol).value = "=" + cl + str(dau_r) + "*" + cl + str(abp_r); ws.cell(vr, tcol).number_format = NF_AMT
    ws.cell(31, 1).value = 'Total Bookings ($M)'; ws.cell(31, 1).font = FONT_BOLD
    ws.cell(32, 1).value = '  Y/Y growth'
    ws.cell(33, 1).value = '  Canalyst reported Total Bookings ($M) -- anchor'
    _hist_link(33, CR['bookings_total'], NF_AMT)
    for c in TPL_H + TPL_F:
        cl = get_column_letter(c)
        ws.cell(31, c).value = "=" + cl + "27+" + cl + "28+" + cl + "29+" + cl + "30"; ws.cell(31, c).number_format = NF_AMT
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws.cell(32, c).value = "=IFERROR(" + cl + "31/" + p4 + "31-1,\"\")"; ws.cell(32, c).number_format = '0.0%'

    # --- dev-exchange / infra % of bookings (the two RBLX cost lines SaaS lacks) ---
    ws.cell(34, 1).value = 'Developer exchange % of bookings (input)'; ws.cell(34, 1).font = FONT_BOLD
    ws.cell(35, 1).value = 'Infrastructure % of bookings (input)'; ws.cell(35, 1).font = FONT_BOLD
    devx = _curve('dev_exchange_pct_of_bookings', 0.245, 0.235)
    infra = _curve('infra_pct_of_bookings', 0.110, 0.095)
    for i, tcol in enumerate(TPL_F):
        ws.cell(34, tcol).value = devx[i]; ws.cell(34, tcol).number_format = '0.0%'; ws.cell(34, tcol).font = FONT_INPUT
        ws.cell(35, tcol).value = infra[i]; ws.cell(35, tcol).number_format = '0.0%'; ws.cell(35, tcol).font = FONT_INPUT

    # --- Deferred revenue roll -> recognized revenue ---
    ws.cell(37, 1).value = 'DEFERRED REVENUE -> RECOGNIZED REVENUE'; ws.cell(37, 1).font = FONT_HEADER; ws.cell(37, 1).fill = FILL_HEADER
    ws.cell(38, 1).value = 'Deferred revenue balance ($M)'; ws.cell(38, 1).font = FONT_BOLD
    ws.cell(39, 1).value = '  Change in deferred revenue ($M)'
    ws.cell(40, 1).value = 'Days in quarter'
    ws.cell(41, 1).value = 'Quarterly revenue ($M) = Bookings x recognition ratio'; ws.cell(41, 1).font = FONT_BOLD
    ws.cell(42, 1).value = '  Y/Y revenue growth'
    ws.cell(43, 1).value = '  Canalyst reported revenue ($M) -- anchor'
    # SMOOTH recognition model (replaces the erratic k x TTM): revenue = bookings x recognition_ratio
    # (ratio rises 0.72 -> 0.82 as bookings growth decelerates and the 27mo deferral catches up).
    # Deferred-rev balance then ROLLS as beg + bookings - revenue (an output, not the driver). This
    # keeps revenue smooth (smooth bookings x smooth ratio) and ties cons, while Δdeferred-rev =
    # bookings - revenue = bookings x (1 - ratio) is smooth + positive (the Adj EBITDA add-back).
    ws.cell(36, 1).value = 'Revenue recognition ratio (rev/bookings, input)'  # input row near costs
    rec_ratio = _curve('revenue_recognition_ratio', 0.74, 0.82)
    # r40 days in quarter (kept for BS-days formulas)
    for c in TPL_H + TPL_F:
        ws.cell(40, c).value = 91; ws.cell(40, c).number_format = '#,##0'
    # hist recognition ratio (display) + revenue anchor
    rev_can = config.canalyst_row_maps.is_rows.get(232)
    if isinstance(rev_can, (tuple, list)):
        rev_can = rev_can[0]
    for i, can_c in enumerate(CAN_H):
        tcol = TPL_H[i]
        bk = can_ws.cell(CR['bookings_total'], can_c).value
        rv = can_ws.cell(rev_can, can_c).value if rev_can else None
        if isinstance(bk, (int, float)) and isinstance(rv, (int, float)) and bk:
            ws.cell(36, tcol).value = rv / bk; ws.cell(36, tcol).number_format = '0.0%'; ws.cell(36, tcol).font = FONT_INPUT
        if isinstance(rv, (int, float)):
            ws.cell(43, tcol).value = rv; ws.cell(43, tcol).number_format = NF_AMT; ws.cell(43, tcol).font = FONT_INPUT
    # forecast recognition ratio (input) + revenue
    for i, tcol in enumerate(TPL_F):
        ws.cell(36, tcol).value = rec_ratio[i]; ws.cell(36, tcol).number_format = '0.0%'; ws.cell(36, tcol).font = FONT_INPUT
    # revenue (r41) = bookings (r31) x recognition ratio (r36); Δdefrev (r39) = bookings - revenue
    for c in TPL_H + TPL_F:
        cl = get_column_letter(c)
        ws.cell(41, c).value = "=" + cl + "31*" + cl + "36"; ws.cell(41, c).number_format = NF_AMT
        ws.cell(39, c).value = "=" + cl + "31-" + cl + "41"; ws.cell(39, c).number_format = NF_AMT
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws.cell(42, c).value = "=IFERROR(" + cl + "41/" + p4 + "41-1,\"\")"; ws.cell(42, c).number_format = '0.0%'
    # deferred-rev balance (r38) = beg + bookings - revenue (roll); hist anchored to Canalyst
    _hist_link(38, CR['deferred_rev_bal'], NF_AMT)
    ws.cell(38, 1).value = 'Deferred revenue balance ($M)'; ws.cell(38, 1).font = FONT_BOLD
    for tcol in TPL_F:
        cl = get_column_letter(tcol); pl = get_column_letter(tcol - 1)
        ws.cell(38, tcol).value = "=" + pl + "38+" + cl + "39"; ws.cell(38, tcol).number_format = NF_AMT
    rev_can = config.canalyst_row_maps.is_rows.get(232)
    if isinstance(rev_can, (tuple, list)):
        rev_can = rev_can[0]
    if rev_can:
        for i, can_c in enumerate(CAN_H):
            tcol = TPL_H[i]; v = can_ws.cell(rev_can, can_c).value
            if isinstance(v, (int, float)):
                ws.cell(43, tcol).value = v; ws.cell(43, tcol).number_format = NF_AMT; ws.cell(43, tcol).font = FONT_INPUT

    # --- Cost % of revenue (same row contract as SaaS) ---
    ws.cell(45, 1).value = 'COST % OF REVENUE ASSUMPTIONS (FORECAST INPUTS)'; ws.cell(45, 1).font = FONT_HEADER; ws.cell(45, 1).fill = FILL_HEADER
    ws.cell(46, 1).value = 'COGS % of revenue (= Model r27)'
    ws.cell(47, 1).value = 'S&M % of revenue (= Model r41)'
    ws.cell(48, 1).value = 'R&D % of revenue (= Model r51)'
    ws.cell(49, 1).value = 'G&A % of revenue (= Model r56)'
    ws.cell(50, 1).value = 'SBC % of revenue (= Model r162)'
    ws.cell(51, 1).value = 'D&A % of revenue (= Model r64)'
    ws.cell(52, 1).value = 'CapEx % of revenue (= Model r215)'
    COST_LINK = {46: 27, 47: 41, 48: 51, 49: 56, 50: 162, 51: 64, 52: 215}
    for tcol in TPL_H:
        cl = get_column_letter(tcol)
        for br, mr in COST_LINK.items():
            ws.cell(br, tcol).value = "=Model!" + cl + str(mr); ws.cell(br, tcol).number_format = '0.0%'
    cost_curves = {46: ('cogs_pct_of_rev', 0.165, 0.150), 47: ('sm_pct_of_rev', 0.040, 0.035),
                   48: ('rd_pct_of_rev', 0.150, 0.120), 49: ('ga_pct_of_rev', 0.070, 0.055),
                   50: ('sbc_pct_of_rev', 0.180, 0.130), 51: ('da_pct_of_rev', 0.090, 0.075),
                   52: ('capex_pct_of_rev', 0.090, 0.070)}
    for br, (field, s, e) in cost_curves.items():
        vals = _curve(field, s, e)
        for i, tcol in enumerate(TPL_F):
            ws.cell(br, tcol).value = vals[i]; ws.cell(br, tcol).number_format = '0.0%'; ws.cell(br, tcol).font = FONT_INPUT

    # --- BS drivers (r54-59) ---
    ws.cell(54, 1).value = 'BALANCE SHEET DRIVERS (FORECAST INPUTS)'; ws.cell(54, 1).font = FONT_HEADER; ws.cell(54, 1).fill = FILL_HEADER
    ws.cell(55, 1).value = 'AR days (DSO) = AR x days/Q rev (Model)'
    ws.cell(56, 1).value = 'AP days = AP x days/Q rev (Model)'
    ws.cell(57, 1).value = 'Accrued days = Accrued x days/Q rev (Model)'
    ws.cell(58, 1).value = 'Prepaid % of revenue (annualized, Model)'
    ws.cell(59, 1).value = 'Deferred rev days = DefRev x days/Q rev (Model)'
    for tcol in TPL_H:
        cl = get_column_letter(tcol)
        ws.cell(55, tcol).value = "=IFERROR(Model!" + cl + "262*Build!" + cl + "40/Model!" + cl + "232,0)"; ws.cell(55, tcol).number_format = '0.0'
        ws.cell(56, tcol).value = "=IFERROR(Model!" + cl + "275*Build!" + cl + "40/Model!" + cl + "232,0)"; ws.cell(56, tcol).number_format = '0.0'
        ws.cell(57, tcol).value = "=IFERROR(Model!" + cl + "276*Build!" + cl + "40/Model!" + cl + "232,0)"; ws.cell(57, tcol).number_format = '0.0'
        ws.cell(58, tcol).value = "=IFERROR(Model!" + cl + "264/(Model!" + cl + "232*4),0)"; ws.cell(58, tcol).number_format = '0.0%'
        ws.cell(59, tcol).value = "=IFERROR(Model!" + cl + "279*Build!" + cl + "40/Model!" + cl + "232,0)"; ws.cell(59, tcol).number_format = '0.0'
    bs_curves = {55: ('ar_days', 12.0), 56: ('ap_days', 6.0), 57: ('accrued_days', 60.0),
                 58: ('prepaid_pct_of_rev', 0.04), 59: ('defrev_days', 280.0)}
    for br, (field, dv) in bs_curves.items():
        curve = getattr(config.build, field, {}) or config.build.sector_inputs.get(field, {}) or {}
        for i, tcol in enumerate(TPL_F):
            val = _curve_as_list(curve, FCST, default_curve_fn=lambda i, d=dv: d)[i] if curve else dv
            ws.cell(br, tcol).value = val; ws.cell(br, tcol).number_format = '0.0%' if br == 58 else '0.0'; ws.cell(br, tcol).font = FONT_INPUT

    # --- Capital allocation (r61-65) ---
    ws.cell(61, 1).value = 'CAPITAL ALLOCATION & OTHER'; ws.cell(61, 1).font = FONT_HEADER; ws.cell(61, 1).fill = FILL_HEADER
    ws.cell(62, 1).value = 'Share buyback ($M/qtr) (hist = -Model r329)'
    ws.cell(63, 1).value = 'Effective tax rate (forecast = input)'
    ws.cell(64, 1).value = 'Yield on cash (% per quarter)'
    ws.cell(65, 1).value = 'Option exercise proceeds ($M/qtr)'
    for tcol in TPL_H:
        cl = get_column_letter(tcol)
        ws.cell(62, tcol).value = "=-Model!" + cl + "329"; ws.cell(62, tcol).number_format = NF_AMT
    tax_c = _curve('effective_tax_rate', 0.12, 0.18)
    # Read the STANDARD BuildAssumptions.buyback_per_qtr field (as saas does), falling back to
    # sector_inputs. (Bug fix 2026-06-10: previously read only sector_inputs -> the config's
    # build.buyback_per_qtr was ignored -> Build r62 stayed 0 despite the wired $3B buyback.)
    buyk = (getattr(config.build, 'buyback_per_qtr', None)
            or config.build.sector_inputs.get('buyback_per_qtr', {}) or {})
    for i, tcol in enumerate(TPL_F):
        ws.cell(63, tcol).value = tax_c[i]; ws.cell(63, tcol).number_format = '0.0%'; ws.cell(63, tcol).font = FONT_INPUT
        ws.cell(62, tcol).value = (_curve_as_list(buyk, FCST, default_curve_fn=lambda i: 0.0)[i] if buyk else 0.0)
        ws.cell(62, tcol).number_format = NF_AMT; ws.cell(62, tcol).font = FONT_INPUT
        ws.cell(64, tcol).value = getattr(config.build, 'cash_yield_pct', 0.0) or 0.0; ws.cell(64, tcol).number_format = '0.0%'
        ws.cell(65, tcol).value = 0; ws.cell(65, tcol).number_format = NF_AMT

    # --- FCF margin (r67-68) ---
    ws.cell(67, 1).value = 'ADJUSTED FCF MARGIN'; ws.cell(67, 1).font = FONT_HEADER; ws.cell(67, 1).fill = FILL_HEADER
    ws.cell(68, 1).value = 'Adj FCF margin (% of revenue)'; ws.cell(68, 1).font = FONT_BOLD
    for c in TPL_H + TPL_F:
        cl = get_column_letter(c)
        ws.cell(68, c).value = "=IFERROR(Model!" + cl + "197/Model!" + cl + "232,0)"; ws.cell(68, c).number_format = '0.0%'

    ws.freeze_panes = 'B5'   # freeze label col + header rows (I4)
    return ws


def wire_gaming_platform_model_forecast(ws_model, ws_build, config, ctx):
    """Wire Model forecast cells for a bookings platform (RBLX).

    Delegates to wire_saas for the FULL forecast wiring (revenue r232 from Build revenue row,
    cost % of rev, tax, shares, BS roll, CF roll, cash roll, equity roll) — RBLX's below-revenue
    plumbing is identical to a SaaS company. Then overrides ONLY the two platform cost lines that
    SaaS lacks (and which wire_saas hard-sets to 0):
      - r236 developer exchange fees = bookings (Build r31) x dev_exchange% (Build r34)
      - r239 infrastructure & trust/safety = bookings (Build r31) x infra% (Build r35)
    The Adj EBITDA r70 deferred-revenue add-back is applied by build_3statement_model.py Step 6b-1b
    (config-driven, hist+forecast+annual), NOT here.
    """
    from sector_kpis.saas import wire_saas_model_forecast
    from openpyxl.utils import get_column_letter
    # Full SaaS-style wiring (BS/CF/cash/equity/IS) — fixes the FCF/CFO plumbing.
    wire_saas_model_forecast(ws_model, ws_build, config, ctx)
    # Override the two platform cost lines (wire_saas set r236/r239/r240 = 0), AND drive the BS
    # deferred-revenue (LT, Model r279) off the Build r38 bookings-deferral balance so the deferred-rev
    # change flowing to CFO (CF r309 = Δr279) is SMOOTH and consistent with the Adj EBITDA add-back —
    # instead of wire_saas's defrev_days formula which re-levels and spikes FCF. r278 (deferred-rev
    # current, held flat by wire_saas) + r279 (LT) = Build r38 total.
    NF = '#,##0.0;(#,##0.0)'
    BOOK_ROW = 31; DEVX_ROW = 34; INFRA_ROW = 35; DEFREV_BAL_ROW = 38
    # Deferred COST of revenue: RBLX defers the matched cost (dev-exchange + infra) alongside
    # deferred revenue, so a deferred-cost ASSET builds with the deferred-rev liability and its
    # growth is a USE of cash offsetting the (large) deferred-rev inflow. Without it, CFO captures
    # the gross deferred-rev build and FCF runs ~15% above cons. Drive the deferred-cost portion of
    # Other-current-assets (Model r265) off the Build deferred-rev balance (r38) x the disclosed
    # ratio (config 'deferred_cost_pct_of_defrev'; RBLX Canalyst r408/r409 hist ~15-21%, ~18%), so
    # Δr265 per quarter = ratio x Δ(deferred-rev bal), and route Δr265 into CFO via r306 (extends
    # wire_saas's prepaid-only Δr264). Non-deferred-cost portion of r265 stays at its last-actual
    # level (incremental build off the boundary). BS stays balanced: the asset build is matched by a
    # smaller cash build (CFO use), against the deferred-rev liability inflow.
    defcost_ratio = float((config.build.sector_inputs or {}).get('deferred_cost_pct_of_defrev', 0.0) or 0.0)
    devx_liab_x = float((config.build.sector_inputs or {}).get('dev_exchange_liability_x_devex', 0.0) or 0.0)
    for tpl_col in ctx['TPL_QTR_COLS_FCST']:
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        ws_model.cell(236, tpl_col).value = "=Build!" + cl + str(BOOK_ROW) + "*Build!" + cl + str(DEVX_ROW)
        ws_model.cell(239, tpl_col).value = "=Build!" + cl + str(BOOK_ROW) + "*Build!" + cl + str(INFRA_ROW)
        # deferred-rev LT (r279) = total bookings-deferral (Build r38) - deferred-rev current (r278)
        ws_model.cell(279, tpl_col).value = "=Build!" + cl + str(DEFREV_BAL_ROW) + "-" + cl + "278"
        for r in (236, 239, 279):
            ws_model.cell(r, tpl_col).number_format = NF
        if devx_liab_x > 0:
            # Developer-exchange liability (r277) = DevEx fees (r236) x ratio -> grows with bookings.
            # Its change is an operating cash SOURCE; fold Delta-r277 into CFO r308 (accrued & other
            # liabilities) alongside Delta-accrued (r276). wire_saas had r308 = (r276-prev) only.
            ws_model.cell(277, tpl_col).value = "=" + cl + "236*" + repr(devx_liab_x)
            ws_model.cell(308, tpl_col).value = (
                "=(" + cl + "276-" + pl + "276)+(" + cl + "277-" + pl + "277)")
            ws_model.cell(277, tpl_col).number_format = NF
            ws_model.cell(308, tpl_col).number_format = NF
        if defcost_ratio > 0:
            # r265 = prior r265 + ratio x Δ(Build deferred-rev balance)  -> Δr265 = ratio x ΔdefRev
            ws_model.cell(265, tpl_col).value = (
                "=" + pl + "265+" + repr(defcost_ratio) + "*(Build!" + cl + str(DEFREV_BAL_ROW)
                + "-Build!" + pl + str(DEFREV_BAL_ROW) + ")")
            # CFO r306 (prepaid & other assets) = -(ΔPrepaid r264 + ΔOther-current r265): both are
            # asset increases = cash uses. (wire_saas had set r306 = -(Δr264) only.)
            ws_model.cell(306, tpl_col).value = (
                "=-((" + cl + "264-" + pl + "264)+(" + cl + "265-" + pl + "265))")
            ws_model.cell(265, tpl_col).number_format = NF
            ws_model.cell(306, tpl_col).number_format = NF

"""Subscription internet sector KPI defaults — for SPOT, NFLX, ROKU, etc.

Per decision #1 (locked 2026-05-14), Build tab structure is per-company. This module
provides defaults for subscription-internet tickers where revenue is a function of:
  Premium revenue = Premium subscribers x Premium ARPU x months
  Ad revenue      = Ad-supported MAU x Ad ARPU x months
  Total revenue   = Premium + Ad

Canonical example: SPOT (Spotify Technology S.A.). Other candidates: NFLX, ROKU,
WBD-Max, DIS-D2C, DUOL (subscription consumer), MTCH.

KEY ARCHITECTURAL DIFFERENCE vs SaaS module:
  - SaaS hard-codes MNDY Canalyst rows (r34, r38, r42, r46, r320, etc.)
  - Subscription internet reads Canalyst rows from config.build.sector_inputs['canalyst_rows']
    because tickers in this sector have heterogeneous Canalyst layouts (SPOT has no cohort
    rows; NFLX has paid memberships split by region; etc.)
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition, BuildSection


DEFAULT_KPIS: list[KPIDefinition] = [
    # ===== Top-of-funnel: subscribers & MAU =====
    KPIDefinition(
        key='premium_subs',
        label='Premium subscribers (M, EoP)',
        units='M',
        number_format='#,##0.0',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Paid subscribers at end of period. Primary growth metric. SPOT: ~268M Q1 FY26.',
    ),
    KPIDefinition(
        key='premium_arpu',
        label='Premium ARPU (€ or $ per month)',
        units='€/mo',
        number_format='0.00',
        historical_source='derived',
        forecast_method='qq_growth',
        notes='Premium ARPU = Premium revenue / avg premium subs / months. Mix shift down (family/student tiers, intl) historically; rising post-price-hike eras.',
    ),
    KPIDefinition(
        key='ad_mau',
        label='Ad-supported MAU (M, EoP)',
        units='M',
        number_format='#,##0.0',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Monthly active users on the free ad-supported tier. Lower monetization, higher reach. SPOT: ~407M Q1 FY26.',
    ),
    KPIDefinition(
        key='ad_arpu_quarterly',
        label='Ad ARPU (€ or $ per MAU per quarter)',
        units='€/MAU/qtr',
        number_format='0.00',
        historical_source='derived',
        forecast_method='qq_growth',
        notes='Ad revenue / avg ad MAU. Programmatic / podcast / Marketplace 2.0 monetization.',
    ),
    KPIDefinition(
        key='total_mau',
        label='Total MAU (M, EoP)',
        units='M',
        number_format='#,##0.0',
        historical_source='derived',
        forecast_method='derived',
        notes='Premium subs + Ad-supported MAU. Top-of-funnel reach metric. SPOT FY26 target: 700M+.',
    ),
    # ===== Revenue split =====
    KPIDefinition(
        key='premium_revenue',
        label='Premium revenue (€M or $M)',
        units='$M',
        number_format='#,##0',
        historical_source='derived',
        forecast_method='derived',
        notes='Premium revenue = avg(BoP, EoP) subs x ARPU x 3 months. Anchor to Canalyst Premium rev.',
    ),
    KPIDefinition(
        key='ad_revenue',
        label='Ad revenue (€M or $M)',
        units='$M',
        number_format='#,##0',
        historical_source='derived',
        forecast_method='derived',
        notes='Ad revenue = avg(BoP, EoP) MAU x ad ARPU. Anchor to Canalyst ad rev.',
    ),
    KPIDefinition(
        key='total_revenue',
        label='Total revenue (€M or $M)',
        units='$M',
        number_format='#,##0',
        historical_source='derived',
        forecast_method='derived',
    ),
    # ===== Margin levers =====
    KPIDefinition(
        key='content_cost_pct',
        label='Content cost / royalties (% of revenue)',
        units='%',
        number_format='0.0%',
        historical_source='derived',
        forecast_method='hold_flat',
        notes='Biggest margin lever for subscription-internet. SPOT: ~73-75% of revenue. NFLX: ~50%. Trend = key thesis driver.',
    ),
    KPIDefinition(
        key='gross_margin',
        label='Gross margin (%)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
        notes='SPOT GM trajectory: 24% FY21 → 32% FY26E target. Mgmt LT target 35%+.',
    ),
]


SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(
        label='Premium subscribers & ARPU',
        kpi_keys=['premium_subs', 'premium_arpu', 'premium_revenue'],
        rationale='Premium is the high-margin growth engine. Forecast subs (Q/Q growth) x ARPU (post-price-hike trend).',
    ),
    BuildSection(
        label='Ad-supported MAU & ad ARPU',
        kpi_keys=['ad_mau', 'ad_arpu_quarterly', 'ad_revenue'],
        rationale='Ad tier is the funnel into Premium and a podcast/programmatic monetization vector.',
    ),
    BuildSection(
        label='Total revenue reconciliation',
        kpi_keys=['total_mau', 'total_revenue'],
        rationale='Total = Premium + Ad. Reconcile to Canalyst reported total revenue.',
    ),
    BuildSection(
        label='Content cost / gross margin path',
        kpi_keys=['content_cost_pct', 'gross_margin'],
        rationale='Single biggest swing factor for subscription-internet profitability.',
    ),
]


TYPICAL_GUIDANCE_METRICS = [
    'premium_subs',      # SPOT/NFLX guide subs each quarter
    'total_mau',         # SPOT specifically
    'revenue',           # always
    'gross_margin',      # SPOT guides GM
    'adj_op_income',     # SPOT/NFLX guide op income
]


VA_CONSENSUS_SCHEDULES = {
    'SCH/KV':  ['Revenue - Operating',
                'Net income - Operating',
                'EPS - Diluted - Operating',
                'Free cash flow - Operating'],
    'NMV/IS':  ['Gross profit/(loss) - Operating',
                'Operating profit/(loss) - Operating',
                'EBITDA - Operating'],
    # Optional ticker-specific KPI schedules pulled by orchestrator:
    'KPI/SUBS': ['Premium subscribers', 'MAU', 'Premium ARPU'],
}


SUGGESTED_PEERS = ['NFLX', 'ROKU', 'DUOL', 'MTCH', 'NYT', 'SIRI']


# =================================================================
# Build tab construction
# =================================================================
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from sector_kpis._share_forecast import wire_share_count_forecast


def _slowing(start, end, n):
    if n == 1:
        return [start]
    return [start + (end - start) * i / (n - 1) for i in range(n)]


def _forecast_period_names(time_axis):
    """Generate forecast period names. Mirrors saas.py implementation."""
    last = time_axis.last_reported_period
    if time_axis.reporting_frequency == 'quarterly':
        import re
        m = re.match(r'Q(\d)\s+FY(\d{2,4})', last)
        if not m:
            raise ValueError(f"Cannot parse last_reported_period '{last}'")
        q = int(m.group(1)); fy = int(m.group(2))
        out = []
        for _ in range(time_axis.forecast_periods):
            q += 1
            if q > 4: q = 1; fy += 1
            out.append(f"Q{q} FY{fy}")
        return out
    raise NotImplementedError(f"reporting_frequency={time_axis.reporting_frequency}")


def _curve_as_list(curve_dict, period_names, default_curve_fn=None):
    out = []
    for i, pname in enumerate(period_names):
        if pname in curve_dict:
            out.append(curve_dict[pname])
        elif default_curve_fn is not None:
            out.append(default_curve_fn(i))
        else:
            raise KeyError(f"Period '{pname}' not in curve_dict and no default provided")
    return out


def build_subscription_internet_build_tab(out_wb, can_ws, config, ctx):
    """Construct Build tab for a subscription-internet ticker (e.g. SPOT).

    Reads Canalyst row positions from `config.build.sector_inputs['canalyst_rows']` since
    different tickers in this sector have heterogeneous Canalyst layouts.

    Required canalyst_rows keys:
      premium_subs, premium_arpu, ad_mau, ad_revenue, premium_revenue, total_revenue,
      cogs_pct_canrow (% of revenue),
      sm_pct_canrow, rd_pct_canrow, ga_pct_canrow

    Build tab layout (rows):
      r1: title
      r3-4: period labels
      r5-19: Premium subscribers & ARPU section
      r21-33: Ad-supported MAU & ad ARPU section
      r35-43: Total revenue reconciliation
      r45-55: Content cost / Gross margin
      r57-64: Cost % of revenue (SG&A, etc.)
      r66-72: BS drivers
      r74-79: Capital allocation
      r81-85: FCF margin
    """
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_BOLD         = ctx['fonts']['FONT_BOLD']
    FONT_INPUT        = ctx['fonts']['FONT_INPUT']
    FONT_LINK         = ctx['fonts']['FONT_LINK']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    FILL_COLHEADER    = ctx['fills']['FILL_COLHEADER']
    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    ALL_QTR_COLS      = ctx['ALL_QTR_COLS']

    FCST_PERIODS = _forecast_period_names(config.time_axis)

    # Sector-specific canalyst row positions (config-driven for portability)
    can_rows = config.build.sector_inputs.get('canalyst_rows', {})
    if not can_rows:
        raise ValueError(
            "Subscription internet sector requires config.build.sector_inputs['canalyst_rows'] "
            "to specify Canalyst row positions for premium_subs, ad_mau, etc."
        )

    def _get_curve(field_name, default_start, default_end):
        d = config.build.sector_inputs.get(field_name)
        if not d:
            d = getattr(config.build, field_name, None)
        if d:
            return _curve_as_list(d, FCST_PERIODS,
                                  default_curve_fn=lambda i, s=default_start, e=default_end:
                                      _slowing(s, e, len(FCST_PERIODS))[i])
        return _slowing(default_start, default_end, len(FCST_PERIODS))

    if 'Build' in out_wb.sheetnames:
        del out_wb['Build']
    ws_build = out_wb.create_sheet('Build', index=2)

    ws_build.cell(1, 1).value = (
        f'{config.identity.company_name} ({config.identity.ticker}) - Build Tab '
        f'(Premium subs x ARPU + Ad MAU x ad ARPU)'
    )
    ws_build.cell(1, 1).font = FONT_HEADER
    ws_build.cell(1, 1).fill = FILL_HEADER

    # Period labels (link from Model row 3 & end-date from row 2)
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(3, c).value = f"=Model!{cl}3"
        ws_build.cell(3, c).font = FONT_LINK
        ws_build.cell(3, c).fill = FILL_COLHEADER
        ws_build.cell(4, c).value = f"=Model!{cl}2"
        ws_build.cell(4, c).number_format = 'yyyy-mm-dd'
        ws_build.cell(4, c).font = FONT_LINK

    # ============================================================
    # Section 1: PREMIUM SUBSCRIBERS & ARPU (rows 5-19)
    # ============================================================
    ws_build.cell(5, 1).value = 'PREMIUM SUBSCRIBERS & ARPU'
    ws_build.cell(5, 1).font = FONT_HEADER
    ws_build.cell(5, 1).fill = FILL_HEADER

    ws_build.cell(7, 1).value = 'Premium subscribers (M, EoP)'
    ws_build.cell(7, 1).font = FONT_BOLD
    ws_build.cell(8, 1).value = '  Q/Q growth (input)'
    ws_build.cell(9, 1).value = '  Y/Y growth'

    # Historical: pull from Canalyst
    can_row_subs = can_rows.get('premium_subs')
    if can_row_subs:
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row_subs, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws_build.cell(7, tpl_col).value = v
                ws_build.cell(7, tpl_col).number_format = '#,##0.0'
                ws_build.cell(7, tpl_col).font = FONT_INPUT

    # Forecast: Q/Q growth from config curve
    subs_qq = _get_curve('premium_subs_qq_growth', 0.025, 0.015)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        ws_build.cell(8, tpl_col).value = subs_qq[i]
        ws_build.cell(8, tpl_col).number_format = '0.0%'
        ws_build.cell(8, tpl_col).font = FONT_INPUT
        ws_build.cell(7, tpl_col).value = f"=ROUND({pl}7*(1+{cl}8),1)"
        ws_build.cell(7, tpl_col).number_format = '#,##0.0'

    # Q/Q + Y/Y growth formulas
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        if c > 11:
            pl = get_column_letter(c - 1)
            ws_build.cell(8, c).value = f"=IFERROR({cl}7/{pl}7-1,\"\")"
            ws_build.cell(8, c).number_format = '0.0%'
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(9, c).value = f"=IFERROR({cl}7/{p4}7-1,\"\")"
            ws_build.cell(9, c).number_format = '0.0%'

    # Re-write forecast Q/Q after the formula override
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(8, tpl_col).value = subs_qq[i]
        ws_build.cell(8, tpl_col).number_format = '0.0%'
        ws_build.cell(8, tpl_col).font = FONT_INPUT

    # Premium ARPU (€ / month)
    ws_build.cell(11, 1).value = 'Premium ARPU (€/$ per month)'
    ws_build.cell(11, 1).font = FONT_BOLD
    ws_build.cell(12, 1).value = '  Q/Q ARPU growth (input)'
    ws_build.cell(13, 1).value = '  Y/Y ARPU growth'

    # Historical ARPU: try direct Canalyst row, else derive from premium_rev / avg subs / 3
    can_row_prem_arpu = can_rows.get('premium_arpu')
    can_row_prem_rev = can_rows.get('premium_revenue')
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        if can_row_prem_arpu:
            v = can_ws.cell(can_row_prem_arpu, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws_build.cell(11, tpl_col).value = v
                ws_build.cell(11, tpl_col).number_format = '0.00'
                ws_build.cell(11, tpl_col).font = FONT_INPUT
                continue
        # Derive: avg of BoP+EoP subs * ARPU * 3 = rev → ARPU = rev / avg subs / 3
        if can_row_prem_rev and can_row_subs:
            rev = can_ws.cell(can_row_prem_rev, can_col).value
            eop_subs = can_ws.cell(can_row_subs, can_col).value
            bop_subs = can_ws.cell(can_row_subs, can_col - 1).value if can_col > 1 else eop_subs
            if (isinstance(rev, (int, float)) and isinstance(eop_subs, (int, float))
                and isinstance(bop_subs, (int, float)) and eop_subs > 0):
                avg_subs = (eop_subs + bop_subs) / 2
                if avg_subs > 0:
                    arpu = rev / avg_subs / 3
                    ws_build.cell(11, tpl_col).value = arpu
                    ws_build.cell(11, tpl_col).number_format = '0.00'
                    ws_build.cell(11, tpl_col).font = FONT_INPUT

    arpu_qq = _get_curve('premium_arpu_qq_growth', 0.005, 0.003)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        ws_build.cell(12, tpl_col).value = arpu_qq[i]
        ws_build.cell(12, tpl_col).number_format = '0.0%'
        ws_build.cell(12, tpl_col).font = FONT_INPUT
        ws_build.cell(11, tpl_col).value = f"={pl}11*(1+{cl}12)"
        ws_build.cell(11, tpl_col).number_format = '0.00'

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        if c > 11 and c <= 31:
            pl = get_column_letter(c - 1)
            ws_build.cell(12, c).value = f"=IFERROR({cl}11/{pl}11-1,\"\")"
            ws_build.cell(12, c).number_format = '0.0%'
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(13, c).value = f"=IFERROR({cl}11/{p4}11-1,\"\")"
            ws_build.cell(13, c).number_format = '0.0%'

    # Premium revenue computed = (BoP+EoP)/2 * ARPU * 3
    ws_build.cell(15, 1).value = 'Premium revenue (€M / $M) = avg subs x ARPU x 3'
    ws_build.cell(15, 1).font = FONT_BOLD
    ws_build.cell(16, 1).value = '  Canalyst reported Premium revenue — anchor'
    ws_build.cell(17, 1).value = '  Y/Y growth'
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        pl = get_column_letter(c - 1)
        if c == min(ALL_QTR_COLS):
            ws_build.cell(15, c).value = f"={cl}7*{cl}11*3"
        else:
            ws_build.cell(15, c).value = f"=({pl}7+{cl}7)/2*{cl}11*3"
        ws_build.cell(15, c).number_format = '#,##0'
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(17, c).value = f"=IFERROR({cl}15/{p4}15-1,\"\")"
            ws_build.cell(17, c).number_format = '0.0%'

    if can_row_prem_rev:
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row_prem_rev, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws_build.cell(16, tpl_col).value = v
                ws_build.cell(16, tpl_col).number_format = '#,##0'
                ws_build.cell(16, tpl_col).font = FONT_LINK

    # ============================================================
    # Section 2: AD-SUPPORTED MAU & AD ARPU (rows 21-33)
    # ============================================================
    ws_build.cell(21, 1).value = 'AD-SUPPORTED MAU & AD ARPU'
    ws_build.cell(21, 1).font = FONT_HEADER
    ws_build.cell(21, 1).fill = FILL_HEADER

    ws_build.cell(23, 1).value = 'Ad-supported MAU (M, EoP)'
    ws_build.cell(23, 1).font = FONT_BOLD
    ws_build.cell(24, 1).value = '  Q/Q growth (input)'
    ws_build.cell(25, 1).value = '  Y/Y growth'

    can_row_mau = can_rows.get('ad_mau')
    if can_row_mau:
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row_mau, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws_build.cell(23, tpl_col).value = v
                ws_build.cell(23, tpl_col).number_format = '#,##0.0'
                ws_build.cell(23, tpl_col).font = FONT_INPUT

    mau_qq = _get_curve('ad_mau_qq_growth', 0.020, 0.012)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        ws_build.cell(24, tpl_col).value = mau_qq[i]
        ws_build.cell(24, tpl_col).number_format = '0.0%'
        ws_build.cell(24, tpl_col).font = FONT_INPUT
        ws_build.cell(23, tpl_col).value = f"=ROUND({pl}23*(1+{cl}24),1)"
        ws_build.cell(23, tpl_col).number_format = '#,##0.0'

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        if c > 11 and c <= 31:
            pl = get_column_letter(c - 1)
            ws_build.cell(24, c).value = f"=IFERROR({cl}23/{pl}23-1,\"\")"
            ws_build.cell(24, c).number_format = '0.0%'
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(25, c).value = f"=IFERROR({cl}23/{p4}23-1,\"\")"
            ws_build.cell(25, c).number_format = '0.0%'

    # Re-write forecast Q/Q
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(24, tpl_col).value = mau_qq[i]
        ws_build.cell(24, tpl_col).number_format = '0.0%'
        ws_build.cell(24, tpl_col).font = FONT_INPUT

    # Ad ARPU
    ws_build.cell(27, 1).value = 'Ad ARPU (€/$ per MAU per quarter)'
    ws_build.cell(27, 1).font = FONT_BOLD
    ws_build.cell(28, 1).value = '  Q/Q ARPU growth (input)'

    # Historical ad ARPU: derive from ad_revenue / avg MAU
    can_row_ad_rev = can_rows.get('ad_revenue')
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        if can_row_ad_rev and can_row_mau:
            rev = can_ws.cell(can_row_ad_rev, can_col).value
            eop = can_ws.cell(can_row_mau, can_col).value
            bop = can_ws.cell(can_row_mau, can_col - 1).value if can_col > 1 else eop
            if (isinstance(rev, (int, float)) and isinstance(eop, (int, float))
                and isinstance(bop, (int, float)) and eop > 0 and bop > 0):
                avg_mau = (eop + bop) / 2
                if avg_mau > 0:
                    arpu = rev / avg_mau
                    ws_build.cell(27, tpl_col).value = arpu
                    ws_build.cell(27, tpl_col).number_format = '0.00'
                    ws_build.cell(27, tpl_col).font = FONT_INPUT

    ad_arpu_qq = _get_curve('ad_arpu_qq_growth', 0.010, 0.005)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        ws_build.cell(28, tpl_col).value = ad_arpu_qq[i]
        ws_build.cell(28, tpl_col).number_format = '0.0%'
        ws_build.cell(28, tpl_col).font = FONT_INPUT
        ws_build.cell(27, tpl_col).value = f"={pl}27*(1+{cl}28)"
        ws_build.cell(27, tpl_col).number_format = '0.00'

    # Ad revenue computed
    ws_build.cell(30, 1).value = 'Ad revenue (€M / $M) = avg MAU x ad ARPU'
    ws_build.cell(30, 1).font = FONT_BOLD
    ws_build.cell(31, 1).value = '  Canalyst reported Ad revenue — anchor'
    ws_build.cell(32, 1).value = '  Y/Y growth'
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        pl = get_column_letter(c - 1)
        if c == min(ALL_QTR_COLS):
            ws_build.cell(30, c).value = f"={cl}23*{cl}27"
        else:
            ws_build.cell(30, c).value = f"=({pl}23+{cl}23)/2*{cl}27"
        ws_build.cell(30, c).number_format = '#,##0'
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(32, c).value = f"=IFERROR({cl}30/{p4}30-1,\"\")"
            ws_build.cell(32, c).number_format = '0.0%'

    if can_row_ad_rev:
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row_ad_rev, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws_build.cell(31, tpl_col).value = v
                ws_build.cell(31, tpl_col).number_format = '#,##0'
                ws_build.cell(31, tpl_col).font = FONT_LINK

    # ============================================================
    # Section 3: TOTAL REVENUE RECONCILIATION (rows 35-43)
    # ============================================================
    ws_build.cell(35, 1).value = 'TOTAL REVENUE RECONCILIATION'
    ws_build.cell(35, 1).font = FONT_HEADER
    ws_build.cell(35, 1).fill = FILL_HEADER

    ws_build.cell(37, 1).value = 'Total MAU (M) = Premium subs + Ad MAU'
    ws_build.cell(38, 1).value = 'Total revenue (€M / $M) = Premium + Ad'
    ws_build.cell(38, 1).font = FONT_BOLD
    ws_build.cell(39, 1).value = '  Canalyst reported total revenue — anchor'
    ws_build.cell(40, 1).value = '  Y/Y total revenue growth'
    ws_build.cell(41, 1).value = '  Variance vs Canalyst (should be ~0%)'

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(37, c).value = f"={cl}7+{cl}23"
        ws_build.cell(37, c).number_format = '#,##0.0'
        ws_build.cell(38, c).value = f"={cl}15+{cl}30"
        ws_build.cell(38, c).number_format = '#,##0'
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(40, c).value = f"=IFERROR({cl}38/{p4}38-1,\"\")"
            ws_build.cell(40, c).number_format = '0.0%'
        ws_build.cell(41, c).value = f"=IFERROR({cl}38/{cl}39-1,0)"
        ws_build.cell(41, c).number_format = '0.0%'

    can_row_tot_rev = can_rows.get('total_revenue')
    if can_row_tot_rev:
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row_tot_rev, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws_build.cell(39, tpl_col).value = v
                ws_build.cell(39, tpl_col).number_format = '#,##0'
                ws_build.cell(39, tpl_col).font = FONT_LINK

    # ============================================================
    # Section 4: CONTENT COST & GROSS MARGIN (rows 45-55)
    # ============================================================
    ws_build.cell(45, 1).value = 'CONTENT COST / ROYALTIES & GROSS MARGIN'
    ws_build.cell(45, 1).font = FONT_HEADER
    ws_build.cell(45, 1).fill = FILL_HEADER

    ws_build.cell(47, 1).value = 'Total COGS / Content cost % of revenue (= Model r27)'
    ws_build.cell(47, 1).font = FONT_BOLD
    ws_build.cell(48, 1).value = '  Note: SPOT content cost ~73-75% rev. Mgmt LT target: 65-67%.'
    ws_build.cell(49, 1).value = 'Implied Gross Margin (%)'
    ws_build.cell(49, 1).font = FONT_BOLD

    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(47, tpl_col).value = f"=Model!{cl}27"
        ws_build.cell(47, tpl_col).number_format = '0.0%'

    cogs_pct = _get_curve('cogs_pct_of_rev', 0.72, 0.65)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(47, tpl_col).value = cogs_pct[i]
        ws_build.cell(47, tpl_col).number_format = '0.0%'
        ws_build.cell(47, tpl_col).font = FONT_INPUT

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(49, c).value = f"=1-{cl}47"
        ws_build.cell(49, c).number_format = '0.0%'

    # ============================================================
    # Section 5: OTHER COST % (rows 57-64)
    # ============================================================
    ws_build.cell(57, 1).value = 'OTHER COST % OF REVENUE ASSUMPTIONS'
    ws_build.cell(57, 1).font = FONT_HEADER
    ws_build.cell(57, 1).fill = FILL_HEADER

    ws_build.cell(58, 1).value = 'S&M % of revenue (= Model r41)'
    ws_build.cell(59, 1).value = 'R&D % of revenue (= Model r51)'
    ws_build.cell(60, 1).value = 'G&A % of revenue (= Model r56)'
    ws_build.cell(61, 1).value = 'SBC % of revenue (= Model r162)'
    ws_build.cell(62, 1).value = 'D&A % of revenue (= Model r64)'
    ws_build.cell(63, 1).value = 'CapEx % of revenue (= Model r215)'

    COST_PCT_LINK = {58: 41, 59: 51, 60: 56, 61: 162, 62: 64, 63: 215}
    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        for build_r, model_r in COST_PCT_LINK.items():
            ws_build.cell(build_r, tpl_col).value = f"=Model!{cl}{model_r}"
            ws_build.cell(build_r, tpl_col).number_format = '0.0%'

    sm_pct  = _get_curve('sm_pct_of_rev',  0.085, 0.070)
    rd_pct  = _get_curve('rd_pct_of_rev',  0.110, 0.095)
    ga_pct  = _get_curve('ga_pct_of_rev',  0.040, 0.032)
    sbc_pct = _get_curve('sbc_pct_of_rev', 0.030, 0.025)
    da_pct  = _get_curve('da_pct_of_rev',  0.005, 0.005)
    cap_pct = _get_curve('capex_pct_of_rev', 0.008, 0.008)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(58, tpl_col).value = sm_pct[i]
        ws_build.cell(58, tpl_col).number_format = '0.0%'
        ws_build.cell(58, tpl_col).font = FONT_INPUT
        ws_build.cell(59, tpl_col).value = rd_pct[i]
        ws_build.cell(59, tpl_col).number_format = '0.0%'
        ws_build.cell(59, tpl_col).font = FONT_INPUT
        ws_build.cell(60, tpl_col).value = ga_pct[i]
        ws_build.cell(60, tpl_col).number_format = '0.0%'
        ws_build.cell(60, tpl_col).font = FONT_INPUT
        ws_build.cell(61, tpl_col).value = sbc_pct[i]
        ws_build.cell(61, tpl_col).number_format = '0.0%'
        ws_build.cell(61, tpl_col).font = FONT_INPUT
        ws_build.cell(62, tpl_col).value = da_pct[i]
        ws_build.cell(62, tpl_col).number_format = '0.0%'
        ws_build.cell(62, tpl_col).font = FONT_INPUT
        ws_build.cell(63, tpl_col).value = cap_pct[i]
        ws_build.cell(63, tpl_col).number_format = '0.0%'
        ws_build.cell(63, tpl_col).font = FONT_INPUT

    # ============================================================
    # Section 6: BS DRIVERS (rows 66-72)
    # ============================================================
    ws_build.cell(66, 1).value = 'BALANCE SHEET DRIVERS'
    ws_build.cell(66, 1).font = FONT_HEADER
    ws_build.cell(66, 1).fill = FILL_HEADER

    ws_build.cell(67, 1).value = 'AR days (DSO)'
    ws_build.cell(68, 1).value = 'AP days'
    ws_build.cell(69, 1).value = 'Accrued days'
    ws_build.cell(70, 1).value = 'Prepaid % of revenue'
    ws_build.cell(71, 1).value = 'Deferred rev days'

    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(67, tpl_col).value = f"=IFERROR(Model!{cl}262*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
        ws_build.cell(67, tpl_col).number_format = '0.0'
        ws_build.cell(68, tpl_col).value = f"=IFERROR(Model!{cl}275*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
        ws_build.cell(68, tpl_col).number_format = '0.0'
        ws_build.cell(69, tpl_col).value = f"=IFERROR(Model!{cl}276*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
        ws_build.cell(69, tpl_col).number_format = '0.0'
        ws_build.cell(70, tpl_col).value = f"=IFERROR(Model!{cl}264/(Model!{cl}232*4),0)"
        ws_build.cell(70, tpl_col).number_format = '0.0%'
        ws_build.cell(71, tpl_col).value = f"=IFERROR(Model!{cl}279*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
        ws_build.cell(71, tpl_col).number_format = '0.0'

    # Defaults for forecast — SPOT-like values; can be overridden via standard BS curve fields.
    # 2026-05-21 fix: read from STANDARD field names (`ar_days`, `ap_days`, `accrued_days`,
    # `prepaid_pct_of_rev`, `deferred_days`) using first forecast period value. Fall back to
    # legacy `*_forecast` names then hard defaults. Prior code only checked legacy names →
    # SPOT prepaid_pct_of_rev=0.006 config edit was being ignored, hardcoded default 0.04
    # produced €779M Q2-26E prepaid vs €101M Q1-26 actual = €678M phantom asset growth.
    def _first_curve_val(curve_field, default):
        curve = getattr(config.build, curve_field, None)
        if isinstance(curve, dict) and curve:
            first_v = next(iter(curve.values()))
            if isinstance(first_v, (int, float)):
                return first_v
        if isinstance(curve, (int, float)):
            return curve
        return default
    bs_defaults = {
        67: _first_curve_val('ar_days', getattr(config.build, 'ar_days_forecast', 25.0)),
        68: _first_curve_val('ap_days', getattr(config.build, 'ap_days_forecast', 35.0)),
        69: _first_curve_val('accrued_days', getattr(config.build, 'accrued_days_forecast', 55.0)),
        70: _first_curve_val('prepaid_pct_of_rev', getattr(config.build, 'prepaid_pct_forecast', 0.04)),
        71: _first_curve_val('deferred_days', getattr(config.build, 'deferred_days_forecast', 10.0)),
    }
    for tpl_col in TPL_QTR_COLS_FCST:
        for build_r, val in bs_defaults.items():
            ws_build.cell(build_r, tpl_col).value = val
            ws_build.cell(build_r, tpl_col).number_format = '0.0%' if build_r == 70 else '0.0'
            ws_build.cell(build_r, tpl_col).font = FONT_INPUT

    # ============================================================
    # Section 7: CAPITAL ALLOCATION (rows 74-79)
    # ============================================================
    ws_build.cell(74, 1).value = 'CAPITAL ALLOCATION & OTHER'
    ws_build.cell(74, 1).font = FONT_HEADER
    ws_build.cell(74, 1).fill = FILL_HEADER

    ws_build.cell(75, 1).value = 'Share buyback ($M/qtr)'
    ws_build.cell(76, 1).value = 'Effective tax rate'
    ws_build.cell(77, 1).value = 'Yield on cash (% per quarter)'
    ws_build.cell(78, 1).value = 'Option exercise proceeds ($M/qtr)'

    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(75, tpl_col).value = f"=-Model!{cl}329"
        ws_build.cell(75, tpl_col).number_format = '#,##0.0;(#,##0.0)'

    # 2026-05-20 PM fix: forecast buyback values from config (was never written → Build r75 empty
    # → Model r329 = -None → buyback retirement never flows to share count → SPOT wrong-direction).
    bb_curve = getattr(config.build, 'buyback_per_qtr', {}) or {}
    fcst_periods = list(bb_curve.keys())
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        if i >= len(fcst_periods): break
        val = bb_curve.get(fcst_periods[i])
        if isinstance(val, (int, float)):
            ws_build.cell(75, tpl_col).value = float(val)
            ws_build.cell(75, tpl_col).number_format = '#,##0.0;(#,##0.0)'

    # 2026-05-21 fix: forecast effective_tax_rate to Build!r76 (was never written → Build r76 empty
    # → Model r124 = =Build!r76 = blank → Adj NI computed at 0% tax → +33% over cons SPOT).
    tax_curve = getattr(config.build, 'effective_tax_rate', {}) or {}
    tax_periods = list(tax_curve.keys())
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        if i >= len(tax_periods): break
        val = tax_curve.get(tax_periods[i])
        if isinstance(val, (int, float)):
            ws_build.cell(76, tpl_col).value = float(val)
            ws_build.cell(76, tpl_col).number_format = '0.00%'

    # ============================================================
    # Section 8: FCF MARGIN (rows 81-85)
    # ============================================================
    ws_build.cell(81, 1).value = 'ADJUSTED FCF MARGIN'
    ws_build.cell(81, 1).font = FONT_HEADER
    ws_build.cell(81, 1).fill = FILL_HEADER

    ws_build.cell(82, 1).value = 'Adj FCF margin (% of revenue)'
    ws_build.cell(82, 1).font = FONT_BOLD
    ws_build.cell(83, 1).value = '  Note: SPOT FY26 mgmt guide ~10-12%; LT target ~15%+.'

    can_row_fcf = can_rows.get('fcf_margin')
    if can_row_fcf:
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row_fcf, can_col).value
            if isinstance(v, (int, float)):
                ws_build.cell(82, tpl_col).value = v
                ws_build.cell(82, tpl_col).number_format = '0.0%'
                ws_build.cell(82, tpl_col).font = FONT_INPUT

    fcf_curve = _get_curve('fcf_margin_curve', 0.10, 0.15)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(82, tpl_col).value = fcf_curve[i]
        ws_build.cell(82, tpl_col).number_format = '0.0%'
        ws_build.cell(82, tpl_col).font = FONT_INPUT

    # Column widths
    ws_build.column_dimensions['A'].width = 55
    for c in ALL_QTR_COLS:
        ws_build.column_dimensions[get_column_letter(c)].width = 11
    ws_build.freeze_panes = 'C5'   # match consumer_brand layout (audit I4)

    return ws_build


# =================================================================
# Model tab forecast wiring (parallel to consumer_brand.wire_*)
# =================================================================

def wire_subscription_internet_model_forecast(ws_model, ws_build, config, ctx):
    """Wire Model tab forecast cells for subscription internet sector.

    Drives forecasts from Build tab curves:
      - Revenue (r232) <- Build r38 (Total revenue = Premium + Ad)
      - COGS / Opex (r233, r235, r237, r238) <- Build cost % rows × revenue
      - AR/AP/Accrued/Deferred from Build BS rows × days/period
      - CapEx (r311), D&A (r298), SBC (r300) from Build pct rows × revenue
      - Beg/End cash roll
      - All other rows: hold flat from prior column
    """
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    REPORTING_FREQ    = ctx.get('REPORTING_FREQ', 'quarterly')
    days_per_period   = {'quarterly': 91, 'semi_annual': 182, 'annual': 365}[REPORTING_FREQ]
    NF_AMT = '#,##0.0;(#,##0.0)'

    # Hard-coded Build row positions per build_subscription_internet_build_tab layout
    BUILD_ROWS = {
        'total_rev':     38,
        'cogs_pct':      47,
        'sm_pct':        58,
        'rd_pct':        59,
        'ga_pct':        60,
        'sbc_pct':       61,
        'da_pct':        62,
        'capex_pct':     63,
        'ar_days':       67,
        'ap_days':       68,
        'accrued_days':  69,
        'prepaid_pct':   70,
        'defrev_days':   71,
        'buyback':       75,
        'tax_rate':      76,
        'fcf_margin':    82,
    }

    HANDLED = {232, 233, 235, 236, 237, 238, 239, 240,
               243, 244, 245,   # 2026-06-05: the explicit zero-writes below were CLOBBERED by
                                # the hold-flat loop (these rows were missing from HANDLED) ->
                                # r243 held Q1-26's 248/qtr finance income flat (992/yr incl FV
                                # gains on the RETIRED exchangeables) -> FCF FY27 +13.7% vs cons
                                # (critique iter-3 catch, ~455M of non-cash NI in CFO).
               247, 254,
               252, 253,                                             # basic + diluted shares (wired below)
               259, 262, 263, 264, 275, 276, 279,
               267,
               287, 288, 289,                                       # 2026-05-21 fix: r289 Treasury added to HANDLED so explicit write at L919 (=prior+r329 buyback) isn't overwritten by hold-flat loop
               297, 298, 299, 300, 301, 302, 303,
               305, 306, 307, 308, 309,
               311, 312, 313, 314, 315, 316, 317,
               319, 320, 321, 322, 323, 324, 325, 326, 327, 328,
               329, 330, 331, 333, 335, 336}
    SUBTOTAL_ROWS = {234, 241, 242, 246, 248, 249, 250, 251,
                     266, 273, 284, 291, 293, 294,
                     310, 318, 332, 334, 337}
    SECTION_HEADER_ROWS = {258, 296}

    for tpl_col in TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)

        # Revenue = Build total revenue (Premium + Ad)
        ws_model.cell(232, tpl_col).value = f"=Build!{cl}{BUILD_ROWS['total_rev']}"
        ws_model.cell(232, tpl_col).number_format = NF_AMT

        # P&L: revenue × cost %
        ws_model.cell(233, tpl_col).value = f"={cl}232*Build!{cl}{BUILD_ROWS['cogs_pct']}"
        ws_model.cell(235, tpl_col).value = f"={cl}232*Build!{cl}{BUILD_ROWS['sm_pct']}"
        ws_model.cell(237, tpl_col).value = f"={cl}232*Build!{cl}{BUILD_ROWS['rd_pct']}"
        ws_model.cell(238, tpl_col).value = f"={cl}232*Build!{cl}{BUILD_ROWS['ga_pct']}"
        for r in (233, 235, 237, 238):
            ws_model.cell(r, tpl_col).number_format = NF_AMT
        # Other opex / Marketing / one-offs = 0 (bundled into G&A or COGS for SPOT)
        for r in (236, 239, 240):
            ws_model.cell(r, tpl_col).value = 0
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # 2026-06-05 (critique iter-3): r243 finance income = SUSTAINABLE cash yield, not 0
        # and not hold-flat. Hold-flat carried Q1-26's 248/qtr (incl FV gains on the RETIRED
        # exchangeables -> FCF FY27 +13.7% vs cons); zero killed the REAL interest on the
        # ~€8.7B cash+ST-investments (FCF FY26 -17.8% vs cons). cash_yield_pct (config) on
        # prior cash (r336) + prior ST investments (r261); FV swings still excluded.
        _cy = float(getattr(config.build, 'cash_yield_pct', 0.0) or 0.0)
        if _cy > 0:
            ws_model.cell(243, tpl_col).value = f"=({pl}336+{pl}261)*{_cy}/{4 if days_per_period == 91 else 2}"
        else:
            ws_model.cell(243, tpl_col).value = 0
        ws_model.cell(244, tpl_col).value = 0
        ws_model.cell(245, tpl_col).value = 0
        for r in (243, 244, 245):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # Tax: effective rate × EBT (Model r246 = EBT after financial inc/exp)
        ws_model.cell(247, tpl_col).value = f"=MAX(0,{cl}246*Build!{cl}{BUILD_ROWS['tax_rate']})"
        ws_model.cell(247, tpl_col).number_format = NF_AMT
        ws_model.cell(254, tpl_col).value = 0  # Post-tax adjustments

        # Cash: roll-forward
        ws_model.cell(335, tpl_col).value = f"={pl}336"  # Beg = prior End
        ws_model.cell(335, tpl_col).number_format = NF_AMT
        # 2026-05-21 fix: r336 End Cash formula was missing in forecast — template default = None
        # → forecast Cash dropped to 0 by Q2-26E → BS Check blew up €5K-€7K per quarter.
        ws_model.cell(336, tpl_col).value = f"={cl}335+{cl}334"  # End = Beg + Net Change
        ws_model.cell(336, tpl_col).number_format = NF_AMT
        ws_model.cell(259, tpl_col).value = f"={cl}336"  # Cash on BS = end cash
        ws_model.cell(259, tpl_col).number_format = NF_AMT

        # BS WC items: revenue × days
        ws_model.cell(262, tpl_col).value = (
            f"=Build!{cl}{BUILD_ROWS['ar_days']}/{days_per_period}*{cl}232"
        )
        ws_model.cell(275, tpl_col).value = (
            f"=Build!{cl}{BUILD_ROWS['ap_days']}/{days_per_period}*{cl}232"
        )
        ws_model.cell(276, tpl_col).value = (
            f"=Build!{cl}{BUILD_ROWS['accrued_days']}/{days_per_period}*{cl}232"
        )
        ws_model.cell(264, tpl_col).value = (
            f"={cl}232*4*Build!{cl}{BUILD_ROWS['prepaid_pct']}"
        )
        ws_model.cell(279, tpl_col).value = (
            f"=Build!{cl}{BUILD_ROWS['defrev_days']}/{days_per_period}*{cl}232"
        )
        ws_model.cell(263, tpl_col).value = 0  # Inventory (n/a for SPOT)
        for r in (262, 264, 275, 276, 279):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # CapEx / D&A / SBC: revenue × pct
        ws_model.cell(311, tpl_col).value = f"=-{cl}232*Build!{cl}{BUILD_ROWS['capex_pct']}"
        ws_model.cell(298, tpl_col).value = f"={cl}232*Build!{cl}{BUILD_ROWS['da_pct']}"
        ws_model.cell(300, tpl_col).value = f"={cl}232*Build!{cl}{BUILD_ROWS['sbc_pct']}"
        for r in (298, 300, 311):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # PP&E roll: BoP + Capex - D&A
        ws_model.cell(267, tpl_col).value = f"={pl}267-{cl}311-{cl}298"
        ws_model.cell(267, tpl_col).number_format = NF_AMT

        # Buyback (CF treasury repurchase)
        ws_model.cell(329, tpl_col).value = f"=-Build!{cl}{BUILD_ROWS['buyback']}"
        ws_model.cell(329, tpl_col).number_format = NF_AMT

        # 2026-05-21 FIX: r297 (NI in CF) must = r249 (IS NI), not 0. Same with WC delta rows
        # — they need to reflect period-over-period change in BS items, not zero.
        # Without these, forecast CFO = D&A + SBC only → forecast cash drops to zero by year 2.
        # Net loss → from IS row 249
        ws_model.cell(297, tpl_col).value = f"={cl}249"
        ws_model.cell(297, tpl_col).number_format = NF_AMT

        # WC delta: change in BS items (current - prior) for r305-r309
        # r305 AR: -(curr r262 - prior r262)  (AR increase = cash use)
        ws_model.cell(305, tpl_col).value = f"=-({cl}262-{pl}262)"
        # r306 Prepaid + other WC: -(curr r264 - prior r264) — Prepaid increase = cash use.
        # FIXED 2026-05-29 evening: was hardcoded to 0, but BS r264 grows with revenue (Build
        # multiplier). Without subtracting the WC change here, CFO overstated cash → BS check
        # drift -3.5/qtr accumulating across forecast (Q4-2031E -94M = 0.23% of assets).
        ws_model.cell(306, tpl_col).value = f"=-({cl}264-{pl}264)"
        # r307 AP: (curr r275 - prior r275)  (AP increase = cash source)
        ws_model.cell(307, tpl_col).value = f"={cl}275-{pl}275"
        # r308 Accrued: (curr r276 - prior r276)
        ws_model.cell(308, tpl_col).value = f"={cl}276-{pl}276"
        # r309 Deferred rev: (curr r279 - prior r279)
        ws_model.cell(309, tpl_col).value = f"={cl}279-{pl}279"
        for r in (305, 306, 307, 308, 309):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # Other CF items still zeroed (no material recurring activity assumed):
        for r in (299, 301, 302, 303,
                  312, 313, 314, 315, 316, 317,
                  319, 320, 321, 322, 323, 324, 325, 326, 327, 328,
                  330, 331, 333):
            ws_model.cell(r, tpl_col).value = 0
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # APIC / retained earnings / treasury
        # APIC grows with SBC (non-cash compensation creates equity)
        ws_model.cell(287, tpl_col).value = f"={pl}287+{cl}300"  # prior + SBC
        # Retained earnings grow with NI
        ws_model.cell(288, tpl_col).value = f"={pl}288+{cl}249"
        # 2026-05-21 fix: Treasury shares grow (more negative) with buyback retirement
        # Without this, equity stayed flat despite €250M/qtr buybacks → BS Check positive blowup.
        ws_model.cell(289, tpl_col).value = f"={pl}289+{cl}329"  # prior + CFF buyback (negative)
        for r in (287, 288, 289):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # Hold-flat everything else in 232-336 not in HANDLED/SUBTOTAL/HEADER
        for r in range(232, 337):
            if r in HANDLED: continue
            if r in SUBTOTAL_ROWS: continue
            if r in SECTION_HEADER_ROWS: continue
            ws_model.cell(r, tpl_col).value = f"={pl}{r}"
            ws_model.cell(r, tpl_col).number_format = NF_AMT

    # Share count forecast (r252 basic + r253 diluted) — buyback retirement + SBC dilution.
    # Without this, shares hold flat across forecast → FY30=FY31 multiples identical on Summary.
    # Per [[feedback_visual_inspection_audit_gap]].
    sbc_dil = getattr(config.build, 'sbc_dilution_per_qtr', 0.5)  # legacy fallback only
    wire_share_count_forecast(
        ws_model=ws_model,
        tpl_qtr_cols_fcst=TPL_QTR_COLS_FCST,
        tpl_qtr_cols_hist=ctx['TPL_QTR_COLS_HIST'],
        build_buyback_row=BUILD_ROWS['buyback'],
        sbc_dilution_per_qtr=sbc_dil,                      # legacy fallback
        build_sbc_pct_row=BUILD_ROWS.get('sbc_pct'),       # 2026-05-20 fix: prefer formula
        revenue_model_row=232,
    )

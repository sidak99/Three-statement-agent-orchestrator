"""E-commerce sector KPI defaults.

Canonical e-commerce metrics:
  - GMV (gross merchandise value)
  - Active buyers / customers
  - AOV (average order value)
  - Take rate (revenue / GMV)
  - Marketing efficiency (CAC / payback)
  - Shipping & fulfillment as % of revenue
  - Inventory turns

Stub — extend when the first e-commerce ticker is built. Use eBay / Etsy / Wayfair
trackers in `Alt-Data\\Earnings-grid\\Finance\\` as reference for which line items
each company reports.
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition


DEFAULT_KPIS: list[KPIDefinition] = [
    KPIDefinition(
        key='gmv',
        label='GMV ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10K / press_release',
        forecast_method='yy_growth',
        notes='Gross merchandise value. Primary revenue lever — revenue = GMV * take rate.',
    ),
    KPIDefinition(
        key='active_buyers',
        label='Active buyers (M)',
        units='M',
        number_format='#,##0.0',
        historical_source='10K / press_release',
        forecast_method='qq_growth',
        notes='TTM unique buyers. Watch trailing 12-month rolling figure.',
    ),
    KPIDefinition(
        key='gmv_per_buyer',
        label='GMV per active buyer ($)',
        units='$',
        number_format='"$"#,##0',
        historical_source='derived: gmv / active_buyers',
        forecast_method='qq_growth',
        notes='Cohort engagement metric. AOV * orders-per-buyer.',
    ),
    KPIDefinition(
        key='take_rate',
        label='Take rate (revenue / GMV)',
        units='%',
        number_format='0.00%',
        historical_source='derived',
        forecast_method='hold_flat',
        notes='Watch for ad-revenue mix shift and fee changes.',
    ),
    KPIDefinition(
        key='aov',
        label='Average order value',
        units='$',
        number_format='"$"#,##0',
        historical_source='derived: gmv / orders',
        forecast_method='qq_growth',
    ),
]


from ticker_config import BuildSection


SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(
        label='GMV, active buyers, AOV',
        kpi_keys=['gmv', 'active_buyers', 'gmv_per_buyer', 'aov'],
        rationale='GMV is the headline market lever; buyers + AOV decompose it.',
    ),
    BuildSection(
        label='Take rate + revenue derivation',
        kpi_keys=['take_rate'],
        rationale='Revenue = GMV * take rate. Watch ad-revenue mix shift.',
    ),
]


TYPICAL_GUIDANCE_METRICS = [
    'revenue',           # eBay et al. issue quarterly revenue guide
    # 'adj_op_income',   # some do, not universal
    # 'gmv',             # rare — most don't guide GMV explicitly
]


VA_CONSENSUS_SCHEDULES = {
    'SCH/KV':  ['Revenue - Operating',
                'Net income - Operating',
                'EPS - Diluted - Operating',
                'Free cash flow - Operating'],
    'NMV/IS':  ['Gross profit/(loss) - Operating',
                'Operating profit/(loss) - Operating',
                'EBITDA - Operating'],
    'NMV/SG':  None,  # Segment data (Marketplace vs Advertising). Need per-ticker mapping.
}


SUGGESTED_PEERS = ['EBAY', 'ETSY', 'W', 'AMZN', 'CHWY', 'BABA']


# =================================================================
# Build tab construction — Phase 2c stub
# =================================================================
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def wire_e_commerce_model_forecast(ws_model, ws_build, config, ctx):
    """E-commerce Model tab forecast wiring. Drives forecasts from Build tab curves
    (revenue from total channel/geo rev, margins from Build %-curves, BS from days curves).
    Mirrors consumer_brand approach -- both sectors have similar structure (revenue + opex + BS).
    """
    # Delegate to consumer_brand's wire function (logic is identical: margin curves x revenue,
    # BS days x revenue, capex/tax/buyback from Build). E-commerce-specific KPIs (GMV, take rate)
    # are captured in the Build tab via _render_split_section above, but the Model tab forecast
    # mechanics are the same.
    from . import consumer_brand
    consumer_brand.wire_consumer_brand_model_forecast(ws_model, ws_build, config, ctx)


def _add_cons_guide_rows(ws_build, ctx, start_row, anchor_row, kpi_name, kpi_label, num_fmt, config):
    """Add Consensus + Guidance + Firm-vs-Cons rows beneath a KPI data row.

    `start_row` = where to begin writing (next free row).
    `anchor_row` = the KPI's data row (referenced by Firm vs Cons % diff).
    Returns next_row after all inserted rows.

    Mirrors Model tab convention: green Consensus, orange Guidance, diff row.
    """
    from openpyxl.styles import Font
    from openpyxl.comments import Comment
    ALL_QTR_COLS = ctx['ALL_QTR_COLS']
    FONT_CONS = Font(name='Arial', size=8, color='FF008000', bold=True)   # green
    FONT_GUIDE = Font(name='Arial', size=8, color='FFFFC000', bold=True)  # orange
    FONT_DIFF = ctx['fonts']['FONT_FORMULA_PCT']

    cons_vals = config.consensus.kpi_values
    guide_vals = config.guidance.kpi_values

    nr = start_row
    has_cons = any(k[0] == kpi_name for k in cons_vals.keys())
    has_guide = any(k[0] == kpi_name for k in guide_vals.keys())

    if has_cons:
        cons_row = nr
        ws_build.cell(nr, 1).value = f'  Consensus ({kpi_label})'
        ws_build.cell(nr, 1).font = FONT_CONS
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            v = cons_vals.get((kpi_name, cl))
            if isinstance(v, (int, float)):
                ws_build.cell(nr, c).value = v
                ws_build.cell(nr, c).number_format = num_fmt
                ws_build.cell(nr, c).font = FONT_CONS
        nr += 1
        ws_build.cell(nr, 1).value = '  Firm vs Cons (%)'
        ws_build.cell(nr, 1).font = FONT_DIFF
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            ws_build.cell(nr, c).value = f"=IFERROR({cl}{anchor_row}/{cl}{cons_row}-1,\"\")"
            ws_build.cell(nr, c).number_format = '0.0%'
            ws_build.cell(nr, c).font = FONT_DIFF
        nr += 1

    if has_guide:
        ws_build.cell(nr, 1).value = f'  Guidance ({kpi_label})'
        ws_build.cell(nr, 1).font = FONT_GUIDE
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            low = guide_vals.get((kpi_name, cl, 'low'))
            high = guide_vals.get((kpi_name, cl, 'high'))
            mid = guide_vals.get((kpi_name, cl, 'mid'))
            if mid is None and low is not None and high is not None:
                mid = (low + high) / 2
            if mid is not None:
                ws_build.cell(nr, c).value = mid
                ws_build.cell(nr, c).number_format = num_fmt
                ws_build.cell(nr, c).font = FONT_GUIDE
                if low is not None and high is not None:
                    is_pct = '%' in num_fmt
                    if is_pct:
                        ws_build.cell(nr, c).comment = Comment(f'Guide range: {low*100:.1f}% - {high*100:.1f}%', 'build')
                    else:
                        ws_build.cell(nr, c).comment = Comment(f'Guide range: {low:,.0f} - {high:,.0f}', 'build')
        nr += 1

    return nr


def _render_ecommerce_kpi_section(ws_build, can_ws, ctx, fcst_period_names, start_row, kpi_cfg, _curr_unit, config=None):
    """Render marketplace KPI sections (Buyers / GMS/Buyer / Take rate / Revenue derivation).

    Section layout (all rows in Build tab, hist linked from Pasted_financials, fcst from curves):
      A. ACTIVE BUYERS BUILD (Total / New / Reactivated / Repeat / Habitual)
      B. ENGAGEMENT (LTM GMS / buyer + Y/Y growth input)
      C. GMS DERIVATION (Active Buyers x LTM GMS/buyer / 4 = quarterly GMS)
      D. TAKE RATE DECOMP (Transaction fee % + Payment proc % + Other fees %)
      E. SELLER-SIDE (Active Sellers x per-seller spend = Seller Services rev)
      F. REVENUE DERIVATION (Marketplace + Seller Services = Total)

    Returns (next_row, derived_total_revenue_row).
    """
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_BOLD         = ctx['fonts']['FONT_BOLD']
    FONT_LINK         = ctx['fonts']['FONT_LINK']
    FONT_HIST_INPUT   = ctx['fonts']['FONT_HIST_INPUT']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']
    FONT_FORMULA_PCT  = ctx['fonts']['FONT_FORMULA_PCT']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    ALL_QTR_COLS      = ctx['ALL_QTR_COLS']
    PYO               = ctx.get('PREV_YEAR_OFFSET', 4)

    def _section_header(row, label):
        ws_build.cell(row, 1).value = label
        ws_build.cell(row, 1).font = FONT_HEADER
        ws_build.cell(row, 1).fill = FILL_HEADER
        for c in range(2, 12):
            ws_build.cell(row, c).fill = FILL_HEADER

    def _hist_from_canalyst(row, can_row, num_fmt):
        """Populate hist cols by linking to Pasted_financials (Canalyst data layer)."""
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            can_cl = get_column_letter(can_col)
            ws_build.cell(row, tpl_col).value = f"=Pasted_financials!{can_cl}{can_row}"
            ws_build.cell(row, tpl_col).number_format = num_fmt
            ws_build.cell(row, tpl_col).font = FONT_HIST_INPUT

    def _yy_input_row(label_row, data_row, num_fmt='0.0%'):
        """Y/Y growth INPUT row (hist = derived; fcst = analyst input from curve)."""
        ws_build.cell(label_row, 1).value = '  Y/Y growth (input)'
        for c in TPL_QTR_COLS_HIST:
            if c - PYO < TPL_QTR_COLS_HIST[0]: continue
            cl = get_column_letter(c)
            prev = get_column_letter(c - PYO)
            ws_build.cell(label_row, c).value = f"=IFERROR({cl}{data_row}/{prev}{data_row}-1,\"\")"
            ws_build.cell(label_row, c).number_format = num_fmt
            ws_build.cell(label_row, c).font = FONT_FORMULA_PCT

    nr = start_row

    # ===== A. ACTIVE BUYERS BUILD =====
    _section_header(nr, 'A. ACTIVE BUYERS BUILD (cohort dynamics)')
    nr += 2

    buyers_row = None
    if kpi_cfg.active_buyers_row:
        buyers_row = nr
        ws_build.cell(nr, 1).value = 'Total Active Buyers (M)  [KPI #1]'
        ws_build.cell(nr, 1).font = FONT_BOLD
        _hist_from_canalyst(nr, kpi_cfg.active_buyers_row, '#,##0.0')
        # Forecast: prev_year * (1 + yy_curve)
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            cl = get_column_letter(tpl_col)
            prev = get_column_letter(tpl_col - PYO)
            pn = fcst_period_names[i] if i < len(fcst_period_names) else None
            yy = kpi_cfg.active_buyers_yy.get(pn) if pn else None
            input_ref = f"$Z${nr+1}"  # placeholder
            ws_build.cell(nr, tpl_col).value = f"=IFERROR({prev}{nr}*(1+{cl}{nr+1}),0)"
            ws_build.cell(nr, tpl_col).number_format = '#,##0.0'
            ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1
        # Y/Y input row
        _yy_input_row(nr, buyers_row)
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            pn = fcst_period_names[i] if i < len(fcst_period_names) else None
            yy = kpi_cfg.active_buyers_yy.get(pn) if pn else None
            if yy is not None:
                ws_build.cell(nr, tpl_col).value = yy
                ws_build.cell(nr, tpl_col).number_format = '0.0%'
                ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1
        # KPI #1 — Active Buyers: Consensus + Firm vs Cons (no Guidance — mgmt doesn't guide buyers)
        if config is not None:
            nr = _add_cons_guide_rows(ws_build, ctx, nr, buyers_row, 'active_buyers', 'M buyers', '#,##0.0', config)

    # New / Reactivated / Repeat / Habitual buyer counts (hist only; informational)
    for label_str, can_row_attr in [
        ('  New buyers (M)', 'new_buyers_row'),
        ('  Reactivated buyers (M)', 'reactivated_buyers_row'),
        ('  Repeat buyers (M)', 'repeat_buyers_row'),
        ('  Habitual buyers (M)', 'habitual_buyers_row'),
    ]:
        can_row = getattr(kpi_cfg, can_row_attr, None)
        if can_row:
            ws_build.cell(nr, 1).value = label_str
            ws_build.cell(nr, 1).font = Font(name='Calibri', size=9, italic=True, color='808080')
            _hist_from_canalyst(nr, can_row, '#,##0.0')
            nr += 1
    nr += 1  # gap

    # ===== B. ENGAGEMENT (GMS / buyer) =====
    _section_header(nr, 'B. ENGAGEMENT - LTM GMS per Active Buyer')
    nr += 2

    # LTM GMS / buyer (engagement metric — info row, used for analyst tracking)
    gms_buyer_ltm_row = None
    if kpi_cfg.gms_per_buyer_ltm_row:
        gms_buyer_ltm_row = nr
        ws_build.cell(nr, 1).value = f'LTM GMS per Active Buyer ({_curr_unit[0]})'
        ws_build.cell(nr, 1).font = FONT_BOLD
        _hist_from_canalyst(nr, kpi_cfg.gms_per_buyer_ltm_row, '#,##0.0')
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            prev = get_column_letter(tpl_col - PYO)
            ws_build.cell(nr, tpl_col).value = f"=IFERROR({prev}{nr}*(1+{cl}{nr+1}),0)"
            ws_build.cell(nr, tpl_col).number_format = '#,##0.0'
            ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1
        _yy_input_row(nr, gms_buyer_ltm_row)
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            pn = fcst_period_names[i] if i < len(fcst_period_names) else None
            yy = kpi_cfg.gms_per_buyer_ltm_yy.get(pn) if pn else None
            if yy is not None:
                ws_build.cell(nr, tpl_col).value = yy
                ws_build.cell(nr, tpl_col).number_format = '0.0%'
                ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 2

    # Quarterly GMS/buyer (drives GMS derivation -- ties cleanly to Canalyst hist)
    # Uses gms_per_buyer_qtr_row from Canalyst; forecast applies same Y/Y as LTM (engagement growth applies to quarterly too)
    gms_buyer_qtr_row = None
    if kpi_cfg.gms_per_buyer_qtr_row:
        gms_buyer_qtr_row = nr
        ws_build.cell(nr, 1).value = f'Quarterly GMS per Active Buyer ({_curr_unit[0]}, drives derivation)'
        ws_build.cell(nr, 1).font = FONT_BOLD
        _hist_from_canalyst(nr, kpi_cfg.gms_per_buyer_qtr_row, '#,##0.0')
        # Forecast: prev_year_same_qtr * (1 + LTM yy) -- engagement Y/Y applies to quarterly too
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            prev = get_column_letter(tpl_col - PYO)
            yy_ref = f"{cl}{gms_buyer_ltm_row+1}" if gms_buyer_ltm_row else "0"  # use LTM Y/Y curve
            ws_build.cell(nr, tpl_col).value = f"=IFERROR({prev}{nr}*(1+{yy_ref}),0)"
            ws_build.cell(nr, tpl_col).number_format = '#,##0.0'
            ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1
    nr += 1

    # ===== C. GMS DERIVATION =====
    _section_header(nr, 'C. GMS DERIVATION (Active Buyers x Quarterly GMS/Buyer)')
    nr += 2

    gms_row = None
    if buyers_row and gms_buyer_qtr_row:
        gms_row = nr
        ws_build.cell(nr, 1).value = f'Quarterly GMS ({_curr_unit})  [= Buyers x Q GMS/buyer]'
        ws_build.cell(nr, 1).font = FONT_BOLD
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            ws_build.cell(nr, c).value = f"=IFERROR({cl}{buyers_row}*{cl}{gms_buyer_qtr_row},0)"
            ws_build.cell(nr, c).number_format = '#,##0'
            ws_build.cell(nr, c).font = FONT_FORMULA_PCT
        nr += 1
        # Sanity check vs Canalyst hist GMS row
        if kpi_cfg.gms_row:
            ws_build.cell(nr, 1).value = '  Canalyst GMS (sanity check -- should tie hist)'
            ws_build.cell(nr, 1).font = Font(name='Calibri', size=9, italic=True, color='808080')
            _hist_from_canalyst(nr, kpi_cfg.gms_row, '#,##0')
            nr += 1
        # KPI #2 — GMS: Consensus + Guidance + Firm vs Cons
        if config is not None:
            nr = _add_cons_guide_rows(ws_build, ctx, nr, gms_row, 'gms', '$M GMS', '#,##0', config)
    nr += 1

    # ===== D. TAKE RATE DECOMPOSITION =====
    _section_header(nr, 'D. TAKE RATE DECOMPOSITION (% of GMS)')
    nr += 2

    take_rate_rows = {}
    for label_str, can_row_attr, curve_attr in [
        ('Transaction fee %', 'transaction_fee_pct_row', 'transaction_fee_pct'),
        ('Payment processing %', 'payment_processing_pct_row', 'payment_processing_pct'),
        ('Other fees % (Ads + Shipping + Pattern)', 'other_fees_pct_row', 'other_fees_pct'),
    ]:
        can_row = getattr(kpi_cfg, can_row_attr, None)
        curve = getattr(kpi_cfg, curve_attr, {})
        # 2026-06-02: a take-rate COMPONENT may be specified by a forecast CURVE alone (no Canalyst hist
        # %-row), e.g. EBAY's transaction-take-rate ex-advertising = (revenue - ad revenue) / GMV, which
        # is a DERIVED rate with no single Canalyst row. In that case render the row with a blank hist
        # tail (cosmetic — hist revenue r232 is IS-mapped, not Build-driven) and the forecast curve.
        if can_row or curve:
            take_rate_rows[curve_attr] = nr
            ws_build.cell(nr, 1).value = label_str + ('' if can_row else '  [derived: forecast-curve only]')
            ws_build.cell(nr, 1).font = FONT_BOLD
            if can_row:
                _hist_from_canalyst(nr, can_row, '0.0%')
            # Forecast: from curve OR hold last hist
            last_hist_cl = get_column_letter(TPL_QTR_COLS_HIST[-1])
            for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                pn = fcst_period_names[i] if i < len(fcst_period_names) else None
                v = curve.get(pn) if pn else None
                if v is None:
                    ws_build.cell(nr, tpl_col).value = f"={last_hist_cl}{nr}"
                else:
                    ws_build.cell(nr, tpl_col).value = v
                ws_build.cell(nr, tpl_col).number_format = '0.0%'
                ws_build.cell(nr, tpl_col).font = FONT_FORECAST
            nr += 1
    nr += 1

    # ===== E. SELLER-SIDE (per-seller spend x active sellers) =====
    _section_header(nr, 'E. SELLER SERVICES BUILD')
    nr += 2

    sellers_row = None
    seller_spend_row = None
    if kpi_cfg.active_sellers_row:
        sellers_row = nr
        ws_build.cell(nr, 1).value = 'Active Sellers (000s)'
        ws_build.cell(nr, 1).font = FONT_BOLD
        _hist_from_canalyst(nr, kpi_cfg.active_sellers_row, '#,##0.0')
        # Forecast Y/Y
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            prev = get_column_letter(tpl_col - PYO)
            ws_build.cell(nr, tpl_col).value = f"=IFERROR({prev}{nr}*(1+{cl}{nr+1}),0)"
            ws_build.cell(nr, tpl_col).number_format = '#,##0.0'
            ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1
        _yy_input_row(nr, sellers_row)
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            pn = fcst_period_names[i] if i < len(fcst_period_names) else None
            yy = kpi_cfg.active_sellers_yy.get(pn) if pn else 0  # default 0% if not provided
            ws_build.cell(nr, tpl_col).value = yy if yy is not None else 0
            ws_build.cell(nr, tpl_col).number_format = '0.0%'
            ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1

    if kpi_cfg.seller_services_per_seller_row:
        seller_spend_row = nr
        ws_build.cell(nr, 1).value = f'Seller Services per Active Seller ({_curr_unit[0]})'
        ws_build.cell(nr, 1).font = FONT_BOLD
        _hist_from_canalyst(nr, kpi_cfg.seller_services_per_seller_row, '#,##0.0')
        # Forecast Y/Y
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            prev = get_column_letter(tpl_col - PYO)
            ws_build.cell(nr, tpl_col).value = f"=IFERROR({prev}{nr}*(1+{cl}{nr+1}),0)"
            ws_build.cell(nr, tpl_col).number_format = '#,##0.0'
            ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1
        _yy_input_row(nr, seller_spend_row)
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            pn = fcst_period_names[i] if i < len(fcst_period_names) else None
            yy = kpi_cfg.seller_services_per_seller_yy.get(pn) if pn else 0
            ws_build.cell(nr, tpl_col).value = yy if yy is not None else 0
            ws_build.cell(nr, tpl_col).number_format = '0.0%'
            ws_build.cell(nr, tpl_col).font = FONT_FORECAST
        nr += 1
    nr += 1

    # ===== F. REVENUE DERIVATION =====
    _section_header(nr, 'F. REVENUE DERIVATION (Marketplace + Seller Services)')
    nr += 2

    mp_rev_row = None
    if gms_row:
        # Marketplace Revenue = GMS x (transaction + payment + other take rate)
        mp_rev_row = nr
        ws_build.cell(nr, 1).value = f'Marketplace Revenue ({_curr_unit})  [GMS x take rate]  [KPI #3]'
        ws_build.cell(nr, 1).font = FONT_BOLD
        sum_parts = '+'.join(f"{{cl}}{r}" for r in take_rate_rows.values())
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            tr_sum = '+'.join(f"{cl}{r}" for r in take_rate_rows.values())
            ws_build.cell(nr, c).value = f"=IFERROR({cl}{gms_row}*({tr_sum}),0)"
            ws_build.cell(nr, c).number_format = '#,##0'
            ws_build.cell(nr, c).font = FONT_FORMULA_PCT
        nr += 1
        # KPI #3 — Marketplace Revenue: Consensus + Firm vs Cons
        if config is not None:
            nr = _add_cons_guide_rows(ws_build, ctx, nr, mp_rev_row, 'marketplace_revenue', '$M MP Rev', '#,##0', config)

    ss_rev_row = None
    if sellers_row and seller_spend_row:
        ss_rev_row = nr
        ws_build.cell(nr, 1).value = f'Seller Services Revenue ({_curr_unit})  [Sellers x per-seller spend / 1000]'
        ws_build.cell(nr, 1).font = FONT_BOLD
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            ws_build.cell(nr, c).value = f"=IFERROR({cl}{sellers_row}*{cl}{seller_spend_row}/1000,0)"
            ws_build.cell(nr, c).number_format = '#,##0'
            ws_build.cell(nr, c).font = FONT_FORMULA_PCT
        nr += 1

    total_rev_row = None
    if mp_rev_row or ss_rev_row:
        total_rev_row = nr
        ws_build.cell(nr, 1).value = f'Total channel revenue ({_curr_unit})  [tie: marketplace + seller services]'
        ws_build.cell(nr, 1).font = FONT_BOLD
        parts = []
        if mp_rev_row: parts.append(f"{{cl}}{mp_rev_row}")
        if ss_rev_row: parts.append(f"{{cl}}{ss_rev_row}")
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            sum_str = '+'.join(p.replace('{cl}', cl) for p in parts)
            ws_build.cell(nr, c).value = f"=IFERROR({sum_str},0)"
            ws_build.cell(nr, c).number_format = '#,##0'
            ws_build.cell(nr, c).font = FONT_FORMULA_PCT
        nr += 1
        # Implied take rate row (for sanity check)
        if gms_row:
            take_rate_anchor_row = nr
            ws_build.cell(nr, 1).value = '  Implied total take rate  [KPI #4]'
            ws_build.cell(nr, 1).font = FONT_BOLD
            for c in ALL_QTR_COLS:
                cl = get_column_letter(c)
                ws_build.cell(nr, c).value = f"=IFERROR({cl}{total_rev_row}/{cl}{gms_row},0)"
                ws_build.cell(nr, c).number_format = '0.0%'
                ws_build.cell(nr, c).font = FONT_FORMULA_PCT
            nr += 1
            # KPI #4 — Take Rate: Consensus + Guidance + Firm vs Cons
            if config is not None:
                nr = _add_cons_guide_rows(ws_build, ctx, nr, take_rate_anchor_row, 'take_rate', 'Take rate %', '0.0%', config)
        # KPI #5 — Total Revenue: Consensus + Firm vs Cons (standard adj_ebit etc. in Model tab)
        if config is not None and total_rev_row:
            nr = _add_cons_guide_rows(ws_build, ctx, nr, total_rev_row, 'revenue', '$M Total Rev', '#,##0', config)

    return nr + 2, total_rev_row


def build_ecommerce_build_tab(out_wb, can_ws, config, ctx):
    """E-commerce Build tab. Renders:
      1. Channel + Geography revenue splits (if configured) -- same helper as consumer_brand
      2. Margin assumptions (COGS / S&M / Marketing / R&D / G&A / SBC / D&A)
      3. Balance sheet drivers (AR / Inv / AP / Accrued / Prepaid / DefRev days)
      4. Capital allocation + tax (Capex / Tax / Buyback)
      5. Adjusted FCF margin (if SaaS-style explicit guide)

    All sections show HIST values linked from Model + FORECAST inputs from config.build.
    """
    from . import consumer_brand   # Reuse same renderers (Build tab structure is identical)
    FONT_HEADER    = ctx['fonts']['FONT_HEADER']
    FONT_LINK      = ctx['fonts']['FONT_LINK']
    FILL_HEADER    = ctx['fills']['FILL_HEADER']
    FILL_COLHEADER = ctx['fills']['FILL_COLHEADER']
    ALL_QTR_COLS   = ctx['ALL_QTR_COLS']

    if 'Build' in out_wb.sheetnames:
        del out_wb['Build']
    ws_build = out_wb.create_sheet('Build', index=2)

    # Title
    ws_build.cell(1, 1).value = (
        f'{config.identity.company_name} ({config.identity.ticker}) - Build Tab '
        f'(E-commerce: GMV/take rate + revenue mix + margin/BS/Capex)')
    ws_build.cell(1, 1).font = FONT_HEADER
    ws_build.cell(1, 1).fill = FILL_HEADER
    ws_build.merge_cells('A1:R1')

    # Period labels
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(3, c).value = f"=Model!{cl}3"
        ws_build.cell(3, c).font = FONT_LINK
        ws_build.cell(3, c).fill = FILL_COLHEADER
        ws_build.cell(4, c).value = f"=Model!{cl}2"
        ws_build.cell(4, c).number_format = 'yyyy-mm-dd'
        ws_build.cell(4, c).font = FONT_LINK

    fcst_period_names = consumer_brand._consumer_brand_fcst_period_names(config.time_axis)
    _curr_sym = {'USD': '$', 'EUR': '€', 'GBP': '£', 'JPY': '¥', 'CHF': 'CHF '}.get(
        config.identity.reporting_currency, config.identity.reporting_currency + ' ')
    _curr_unit = f'{_curr_sym}M'

    next_row = 5
    brand_total_row = None

    # ===== Section 1: E-commerce KPI build (Active Buyers x GMS/Buyer x Take Rate) =====
    # This is the PROPER marketplace decomposition. If config.ecommerce_kpis is provided, render it
    # FIRST so its derived "Total channel revenue" row is what Build_ROW_MAP picks up for r232 driving.
    if config.ecommerce_kpis is not None:
        next_row, kpi_total_rev_row = _render_ecommerce_kpi_section(
            ws_build, can_ws, ctx, fcst_period_names, next_row, config.ecommerce_kpis, _curr_unit, config,
        )
        if kpi_total_rev_row:
            brand_total_row = kpi_total_rev_row  # so geography split (if any) can ride on it

    # ===== Section 2: Channel / Geo splits (fallback if no ecommerce_kpis OR for additional decomp) =====
    if config.channel_segments and config.ecommerce_kpis is None:
        next_row, _, brand_total_row = consumer_brand._render_split_section(
            ws_build, can_ws, ctx, fcst_period_names,
            start_row=next_row, title='CHANNEL REVENUE MIX',
            segments=config.channel_segments,
            parent_total_row=None,
            total_label=f'Total channel revenue ({_curr_unit})',
        )
    if config.geography_segments:
        next_row, _, _ = consumer_brand._render_split_section(
            ws_build, can_ws, ctx, fcst_period_names,
            start_row=next_row, title='GEOGRAPHIC REVENUE MIX',
            segments=config.geography_segments,
            parent_total_row=brand_total_row,
            total_label=f'Total geographic revenue ({_curr_unit})  [tie: should match channel total]',
        )

    # ===== Sections 7-9: Margin / BS / Capex / FCF (standard, via consumer_brand renderer) =====
    next_row = consumer_brand._render_curve_inputs(
        ws_build, ctx, fcst_period_names, next_row, config.build,
    )

    # Layout
    ws_build.column_dimensions['A'].width = 52
    ws_build.column_dimensions['B'].width = 2.85
    for c in range(3, 55):
        ws_build.column_dimensions[get_column_letter(c)].width = 10
    ws_build.freeze_panes = 'C5'

    return ws_build

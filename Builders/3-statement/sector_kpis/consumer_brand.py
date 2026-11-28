"""Consumer brand sector KPI defaults.

Canonical consumer-brand metrics (apparel / footwear / beauty / CPG):
  - Net sales (often by region or channel: DTC vs Wholesale)
  - Units sold
  - ASP (average selling price)
  - DTC mix (% of revenue)
  - Inventory days
  - Gross margin (heavily influenced by FX + sourcing)
  - SG&A as % of revenue
  - Marketing spend as % of revenue

Reference tracker: `Alt-Data\\Earnings-grid\\Finance\\ONON\\1Q26\\` (On Holding AG).
ONON is a CHF reporter — see the FX-reporter note in the earnings-grid skill.

Stub — extend when the first consumer-brand ticker is built.
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition


DEFAULT_KPIS: list[KPIDefinition] = [
    KPIDefinition(
        key='net_sales_dtc',
        label='Net sales - DTC channel',
        units='$M',
        number_format='#,##0',
        historical_source='10K segment / press_release',
        forecast_method='yy_growth',
    ),
    KPIDefinition(
        key='net_sales_wholesale',
        label='Net sales - Wholesale channel',
        units='$M',
        number_format='#,##0',
        historical_source='10K segment / press_release',
        forecast_method='yy_growth',
    ),
    KPIDefinition(
        key='units_sold',
        label='Units sold (M)',
        units='M',
        number_format='#,##0.0',
        historical_source='10K / press_release',
        forecast_method='yy_growth',
        notes='Pair growth with ASP to decompose price vs volume drivers.',
    ),
    KPIDefinition(
        key='asp',
        label='ASP per unit ($)',
        units='$',
        number_format='"$"#,##0',
        historical_source='derived: net_sales / units',
        forecast_method='qq_growth',
    ),
    KPIDefinition(
        key='dtc_mix',
        label='DTC % of total net sales',
        units='%',
        number_format='0.0%',
        historical_source='derived',
        forecast_method='qq_growth',
        notes='Mix shift toward DTC is gross-margin-accretive.',
    ),
    KPIDefinition(
        key='gross_margin_pct',
        label='Gross margin %',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='yy_growth',
        notes='Watch FX, sourcing, freight, and DTC mix.',
    ),
    KPIDefinition(
        key='marketing_pct_of_rev',
        label='Marketing expense % of revenue',
        units='%',
        number_format='0.0%',
        historical_source='10K',
        forecast_method='hold_flat',
    ),
]


from ticker_config import BuildSection


SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(
        label='Channel revenue mix',
        kpi_keys=['net_sales_dtc', 'net_sales_wholesale'],
        rationale='DTC vs Wholesale split. Mix shift toward DTC is GM-accretive.',
    ),
    BuildSection(
        label='Units, ASP, DTC mix',
        kpi_keys=['units_sold', 'asp', 'dtc_mix'],
        rationale='Decomposition: revenue = units * ASP, with channel-level differences in ASP.',
    ),
    BuildSection(
        label='Margin assumptions',
        kpi_keys=['gross_margin_pct', 'marketing_pct_of_rev'],
        rationale='GM driven by sourcing/FX/freight; marketing % is the largest controllable opex.',
    ),
]


TYPICAL_GUIDANCE_METRICS = [
    'net_sales',         # most consumer brands guide net sales (constant-currency + reported)
    'gross_margin',      # often as a %
    'adj_ebitda_margin', # common
    # adj_op_income — less common
]


VA_CONSENSUS_SCHEDULES = {
    'SCH/KV':  ['Revenue - Operating',
                'Net income - Operating',
                'EPS - Diluted - Operating',
                'Free cash flow - Operating'],
    'NMV/IS':  ['Gross profit/(loss) - Operating',
                'Operating profit/(loss) - Operating',
                'EBITDA - Operating'],
    'NMV/REC': None,  # Reconciliation — required for non-GAAP product GM
    'NMV/SG':  None,  # Segment data — channel splits
}


SUGGESTED_PEERS = ['ONON', 'WWW', 'NKE', 'LULU', 'DECK', 'CROX']


# =================================================================
# Build tab construction
# =================================================================
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from sector_kpis._share_forecast import wire_share_count_forecast


def build_consumer_brand_build_tab(out_wb, can_ws, config, ctx):
    """Consumer brand Build tab.

    Renders up to three revenue-split sections (all share the same helper):
      1. BRAND REVENUE MIX (forecast: Y/Y growth per brand)
      2. CHANNEL REVENUE MIX (forecast: % of brand total)
      3. GEOGRAPHIC REVENUE MIX (forecast: % of brand total)

    Margin / BS drivers / Capital allocation / FCF margin sections remain stubs
    pending Phase 2c+ deep tuning.
    """
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_LINK         = ctx['fonts']['FONT_LINK']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    FILL_COLHEADER    = ctx['fills']['FILL_COLHEADER']
    ALL_QTR_COLS      = ctx['ALL_QTR_COLS']

    if 'Build' in out_wb.sheetnames:
        del out_wb['Build']
    ws_build = out_wb.create_sheet('Build', index=2)

    ws_build.cell(1, 1).value = (
        f'{config.identity.company_name} ({config.identity.ticker}) - Build Tab '
        f'(Consumer brand: revenue mix by brand / channel / geography + margin & FCF drivers)')
    ws_build.cell(1, 1).font = FONT_HEADER
    ws_build.cell(1, 1).fill = FILL_HEADER
    ws_build.merge_cells('A1:R1')

    # Period labels (link from Model row 3, end date from row 2)
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(3, c).value = f"=Model!{cl}3"
        ws_build.cell(3, c).font = FONT_LINK
        ws_build.cell(3, c).fill = FILL_COLHEADER
        ws_build.cell(4, c).value = f"=Model!{cl}2"
        ws_build.cell(4, c).number_format = 'yyyy-mm-dd'
        ws_build.cell(4, c).font = FONT_LINK

    fcst_period_names = _consumer_brand_fcst_period_names(config.time_axis)

    # Currency token for labels (e.g. '$M' or '€M')
    _curr_sym = {'USD': '$', 'EUR': '€', 'GBP': '£', 'JPY': '¥', 'CHF': 'CHF '}.get(
        config.identity.reporting_currency, config.identity.reporting_currency + ' ')
    _curr_unit = f'{_curr_sym}M'

    next_row = 5
    brand_total_row = None
    channel_total_row = None
    units_total_row = None

    # 0. (optional) Installed-base units × ASP total-revenue driver (2026-06-29, SONO). When set,
    #    total revenue = total products-sold × blended ASP (grounded in an install-base flywheel:
    #    new-household + expansion + replacement), and the product/brand categories below render as
    #    MIX-% of this total instead of each on a blended Y/Y rate. No-op when units_asp_drivers=None.
    _uad = getattr(config.build, 'units_asp_drivers', None)
    if _uad:
        next_row, units_total_row = _render_units_asp_section(
            ws_build, can_ws, ctx, fcst_period_names, start_row=next_row, drivers=_uad,
        )

    # 1. Brand / product-category revenue mix
    if config.brand_segments:
        _brand_title = getattr(config.build, 'brand_section_title', '') or 'BRAND REVENUE MIX'
        next_row, _, brand_total_row = _render_split_section(
            ws_build, can_ws, ctx, fcst_period_names,
            start_row=next_row,
            title=_brand_title,
            segments=config.brand_segments,
            # mix mode when the units×ASP total drives the top line; else None → per-category Y/Y
            parent_total_row=units_total_row,
            total_label=f'Total brand revenue ({_curr_unit})',
        )

    # 2. Channel revenue mix (forecast as % of brand total)
    if config.channel_segments:
        next_row, _, channel_total_row = _render_split_section(
            ws_build, can_ws, ctx, fcst_period_names,
            start_row=next_row,
            title='CHANNEL REVENUE MIX',
            segments=config.channel_segments,
            parent_total_row=brand_total_row,  # forecast = parent * mix %
            total_label=f'Total channel revenue ({_curr_unit})  [tie: should match brand total]',
        )

    # 3. Geographic revenue mix (forecast as % of brand total)
    # GAP A (2026-06-26): when build.derive_geography_from_channel is set AND there is no brand cut
    # (brand_total_row is None) but a channel cut DOES drive the top line, anchor geography to the
    # CHANNEL total in MIX mode (geo_seg = channel_total x geo_mix%) so geography can NEVER desync from
    # the channel revenue. Otherwise fall back to the prior behaviour (brand_total_row -> mix mode when a
    # brand cut exists, else Y/Y). No-op for tickers without the flag.
    _geo_parent = brand_total_row
    if getattr(config.build, 'derive_geography_from_channel', False) and channel_total_row:
        _geo_parent = channel_total_row
    geo_data_rows = None
    if config.geography_segments:
        next_row, geo_data_rows, _ = _render_split_section(
            ws_build, can_ws, ctx, fcst_period_names,
            start_row=next_row,
            title='GEOGRAPHIC REVENUE MIX',
            segments=config.geography_segments,
            parent_total_row=_geo_parent,
            total_label=f'Total geographic revenue ({_curr_unit})  [tie: should match channel/brand total]',
        )

    # 3b. Geographic Adj EBITDA (segment-margin build — per feedback-segment-margin-build memory)
    # Only renders if at least one geography_segment has ebitda_canalyst_row set.
    seg_total_row_geo = None
    seg_corp_row_geo = None
    if config.geography_segments and geo_data_rows and any(
        getattr(seg, 'ebitda_canalyst_row', 0) for seg in config.geography_segments
    ):
        next_row, seg_total_row_geo, seg_corp_row_geo = _render_segment_ebitda_section(
            ws_build, can_ws, ctx, fcst_period_names,
            start_row=next_row,
            title='GEOGRAPHIC ADJ EBITDA (segment-margin build)',
            segments=config.geography_segments,
            segment_rev_rows=geo_data_rows,
            curr_unit=_curr_unit,
        )

    # Same for brand_segments if they have segment EBITDA disclosed
    # (e.g. PUIG divisional: Fragrance & Fashion / Make-up / Skincare each report Adj EBITDA)
    if config.brand_segments and any(
        getattr(seg, 'ebitda_canalyst_row', 0) for seg in config.brand_segments
    ):
        # Need to know which row holds brand revenue for each segment -- from section 1
        # _render_split_section returns data_rows but we didn't capture for brand_segments above.
        # Re-derive: render a brand-EBITDA-only section using brand_rev_rows mapping built here.
        brand_rev_rows = {}
        # Search Build tab rows above for brand revenue rows by label match
        for seg in config.brand_segments:
            target_label = seg.label or f'{seg.name} revenue ({_curr_unit})'
            for r in range(1, next_row):
                v = ws_build.cell(r, 1).value
                if isinstance(v, str) and v.strip().startswith(target_label.split(' (')[0]):
                    brand_rev_rows[seg.name] = r
                    break
        if brand_rev_rows:
            next_row, seg_total_row_brand, seg_corp_row_brand = _render_segment_ebitda_section(
                ws_build, can_ws, ctx, fcst_period_names,
                start_row=next_row,
                title='DIVISIONAL ADJ EBITDA (segment-margin build)',
                segments=config.brand_segments,
                segment_rev_rows=brand_rev_rows,
                curr_unit=_curr_unit,
            )
            # If geography didn't already set seg_total_row, use brand
            if seg_total_row_geo is None:
                seg_total_row_geo = seg_total_row_brand
                seg_corp_row_geo = seg_corp_row_brand

    # 3c. Segment GAAP OPERATING-INCOME build (2026-06-09, MZTI). Renders when a brand_segment
    # discloses segment operating income/margin (oi_canalyst_row / oi_margin_forecast_curve).
    # The 'Consolidated GAAP operating income' row drives Model r103 in segment_oi_up mode.
    if config.brand_segments and any(
        getattr(seg, 'oi_margin_forecast_curve', None) or getattr(seg, 'oi_canalyst_row', 0)
        for seg in config.brand_segments
    ):
        brand_rev_rows_oi = {}
        for seg in config.brand_segments:
            target_label = seg.label or f'{seg.name} revenue ({_curr_unit})'
            stem = target_label.split(' (')[0]
            for r in range(1, next_row):
                v = ws_build.cell(r, 1).value
                if isinstance(v, str) and v.strip().startswith(stem):
                    brand_rev_rows_oi[seg.name] = r
                    break
        if brand_rev_rows_oi:
            next_row, _, _, _ = _render_segment_oi_section(
                ws_build, can_ws, ctx, fcst_period_names,
                start_row=next_row,
                title='SEGMENT OPERATING INCOME (segment-margin build)',
                segments=config.brand_segments,
                segment_rev_rows=brand_rev_rows_oi,
                corp_curve=getattr(config.build, 'segment_corp_overhead_curve', {}) or {},
                curr_unit=_curr_unit,
            )

    # 4. Margin / BS / Capital allocation / FCF sections
    next_row = _render_curve_inputs(
        ws_build, ctx, fcst_period_names, next_row, config.build,
    )

    # Layout
    ws_build.column_dimensions['A'].width = 52
    ws_build.column_dimensions['B'].width = 2.85
    for c in range(3, 55):
        ws_build.column_dimensions[get_column_letter(c)].width = 10
    ws_build.freeze_panes = 'C5'

    return ws_build


def _render_curve_inputs(ws_build, ctx, fcst_period_names, start_row: int, build_assumptions):
    """Render Margin / BS-driver / Capital allocation / FCF sections from BuildAssumptions.

    Each non-empty curve in `build_assumptions` gets one row: label in col A,
    forecast values in TPL_FCST_COLS, hist cols left blank (analyst can compare to
    Model tab directly). Returns next_row after all sections.
    """
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_BOLD         = ctx['fonts']['FONT_BOLD']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']  # RED — for forecast input assumptions
    FONT_FORMULA_PCT  = ctx['fonts']['FONT_FORMULA_PCT']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']

    # Per-curve hist formula linking to Model tab (so analyst sees hist trajectory in Build).
    # Mirrors MNDY's Build tab convention. Each entry: (field, label, num_format, model_hist_formula)
    # where model_hist_formula is a string template with {cl} placeholder (col letter) producing
    # the Model-tab-derived hist value.
    SECTIONS = [
        ('MARGIN ASSUMPTIONS (% of revenue)', [
            ('cogs_pct_of_rev',      'COGS % of revenue',         '0.0%',  '=IFERROR(Model!{cl}24/Model!{cl}10,"")'),
            ('sm_pct_of_rev',        'S&M % of revenue',          '0.0%',  '=IFERROR(Model!{cl}38/Model!{cl}10,"")'),
            ('marketing_pct_of_rev', 'Marketing % of revenue',    '0.0%',  '=IFERROR(Model!{cl}43/Model!{cl}10,"")'),
            ('rd_pct_of_rev',        'R&D % of revenue',          '0.0%',  '=IFERROR(Model!{cl}48/Model!{cl}10,"")'),
            ('ga_pct_of_rev',        'SG&A % of revenue',         '0.0%',  '=IFERROR(Model!{cl}53/Model!{cl}10,"")'),
            ('other_opex_pct_of_rev','Other opex % of revenue',   '0.0%',  '=IFERROR(Model!{cl}58/Model!{cl}10,"")'),
            ('sbc_pct_of_rev',       'SBC % of revenue',          '0.0%',  '=IFERROR(Model!{cl}159/Model!{cl}10,"")'),
            ('da_pct_of_rev',        'D&A % of revenue',          '0.0%',  '=IFERROR(Model!{cl}61/Model!{cl}10,"")'),
        ]),
        ('BALANCE SHEET DRIVERS', [
            ('ar_days',              'AR days',                   '0.0',   '=IFERROR(Model!{cl}262*91/Model!{cl}10,"")'),
            ('inventory_days',       'Inventory days (vs COGS)',  '0.0',   '=IFERROR(Model!{cl}263*91/Model!{cl}24,"")'),
            ('ap_days',              'AP days (vs COGS)',         '0.0',   '=IFERROR(Model!{cl}275*91/Model!{cl}24,"")'),
            ('accrued_days',         'Accrued days (vs revenue)', '0.0',   '=IFERROR(Model!{cl}276*91/Model!{cl}10,"")'),
            ('prepaid_pct_of_rev',   'Prepaid % of revenue',      '0.0%',  '=IFERROR(Model!{cl}264/Model!{cl}10,"")'),
        ]),
        ('CAPITAL ALLOCATION & TAX', [
            ('capex_pct_of_rev',     'Capex % of revenue',        '0.0%',  '=IFERROR(-Model!{cl}311/Model!{cl}10,"")'),
            ('effective_tax_rate',   'Effective tax rate',        '0.0%',  '=IFERROR(Model!{cl}247/Model!{cl}246,"")'),
            # Buyback: sum config-specified Model CF rows (default [329]). Per-ticker because
            # ETSY uses r329+r330, KTB uses r327, MNDY uses r329 etc.
            ('buyback_per_qtr',      'Buyback per period ($M)',   '#,##0',
             '=-(' + '+'.join(f'Model!{{cl}}{r}' for r in (getattr(build_assumptions, 'buyback_model_rows', None) or [329])) + ')'),
        ]),
        ('ADJUSTED FCF MARGIN', [
            ('fcf_margin',           'Adjusted FCF margin',       '0.0%',  '=IFERROR((Model!{cl}310+Model!{cl}311+Model!{cl}314)/Model!{cl}10,"")'),
        ]),
    ]

    for section_title, curves in SECTIONS:
        # Skip section if all curves are empty OR all-zero.
        # Per [[feedback-sanity-check-build-tab]]: a dict of {period: 0.0} is treated as "bundled
        # elsewhere" and must not render (would show "S&M % of revenue = 0.0%" which is a code smell).
        def _is_meaningful(field):
            v = getattr(build_assumptions, field, None)
            if not v:  # None or empty dict
                return False
            if isinstance(v, dict):
                return any(val for val in v.values())  # at least one non-zero
            return bool(v)
        non_empty = [(field, label, fmt, hist_f) for field, label, fmt, hist_f in curves
                     if _is_meaningful(field)]
        if not non_empty:
            continue

        # Section header
        ws_build.cell(start_row, 1).value = section_title
        ws_build.cell(start_row, 1).font = FONT_HEADER
        ws_build.cell(start_row, 1).fill = FILL_HEADER
        for c in range(2, 12):
            ws_build.cell(start_row, c).fill = FILL_HEADER
        start_row += 1

        for field, label, num_fmt, hist_formula_tpl in non_empty:
            curve = getattr(build_assumptions, field)
            ws_build.cell(start_row, 1).value = label
            ws_build.cell(start_row, 1).font = FONT_BOLD
            # Hist non-GAAP tax-rate override: for tax-volatile names (e.g. EBAY) the GAAP-derived
            # effective rate (Model r247/r246) goes negative in discrete-benefit years and inflates
            # the re-derived hist non-GAAP NI. When config sets hist_nongaap_tax_rate, the hist cells
            # of the 'effective_tax_rate' row use that disclosed non-GAAP constant instead.
            _hist_tax_override = (
                getattr(build_assumptions, 'hist_nongaap_tax_rate', None)
                if field == 'effective_tax_rate' else None)
            # 2026-06-04: a per-period DICT override is applied at the Model r124 layer
            # (build_3statement_model writes the literal rate into r124 for matching periods);
            # the Build hist row keeps the GAAP-derived formula so the analyst still sees the
            # raw hist trajectory. Writing the dict itself crashed openpyxl (ETSY rebuild).
            if isinstance(_hist_tax_override, dict):
                _hist_tax_override = None
            # Historical cells: formula linking back to Model tab (analyst sees hist trajectory)
            for tpl_col in TPL_QTR_COLS_HIST:
                cl = get_column_letter(tpl_col)
                if _hist_tax_override is not None:
                    ws_build.cell(start_row, tpl_col).value = _hist_tax_override
                    ws_build.cell(start_row, tpl_col).font = FONT_FORECAST
                else:
                    ws_build.cell(start_row, tpl_col).value = hist_formula_tpl.format(cl=cl)
                    ws_build.cell(start_row, tpl_col).font = FONT_FORMULA_PCT
                ws_build.cell(start_row, tpl_col).number_format = num_fmt
            # Forecast cells from curve
            for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
                val = curve.get(period_name) if period_name else None
                if val is not None:
                    ws_build.cell(start_row, tpl_col).value = val
                    ws_build.cell(start_row, tpl_col).number_format = num_fmt
                    ws_build.cell(start_row, tpl_col).font = FONT_FORECAST
            start_row += 1
        start_row += 1  # gap between sections

    return start_row


def _render_segment_ebitda_section(
    ws_build, can_ws, ctx, fcst_period_names,
    start_row: int,
    title: str,
    segments: list,
    segment_rev_rows: dict,           # {seg.name: build_tab_row_holding_segment_revenue}
    curr_unit: str = '$M',
) -> tuple:                          # (next_row, seg_total_row, corp_overhead_row)
    """Render segment-margin Adj EBITDA section. Per feedback-segment-margin-build memory.

    For each segment that has ebitda_canalyst_row set:
      - EBITDA $ row: hist from Canalyst, forecast = segment_revenue × forecast_margin
      - Margin % row: hist from Canalyst (or computed), forecast = input curve (or hold flat)
    Then:
      - Total segments EBITDA row (sum)
      - Corporate overhead row (hist; held flat for forecast)

    Returns: next_row after the section.
    """
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_BOLD         = ctx['fonts']['FONT_BOLD']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']
    FONT_FORMULA_PCT  = ctx['fonts']['FONT_FORMULA_PCT']
    FONT_HIST_INPUT   = ctx['fonts']['FONT_HIST_INPUT']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']

    next_row = start_row
    # Section header
    ws_build.cell(next_row, 1).value = title
    ws_build.cell(next_row, 1).font = FONT_HEADER
    ws_build.cell(next_row, 1).fill = FILL_HEADER
    for c in range(2, 12):
        ws_build.cell(next_row, c).fill = FILL_HEADER
    next_row += 2

    segment_ebitda_rows: dict[str, int] = {}
    for seg in segments:
        if not getattr(seg, 'ebitda_canalyst_row', 0):
            continue
        ebitda_row = next_row
        margin_row = next_row + 1
        rev_row = segment_rev_rows.get(seg.name)
        if not rev_row:
            continue
        segment_ebitda_rows[seg.name] = ebitda_row

        # Labels
        ws_build.cell(ebitda_row, 1).value = f'  {seg.name} Adj EBITDA ({curr_unit})'
        ws_build.cell(ebitda_row, 1).font = FONT_BOLD
        ws_build.cell(margin_row, 1).value = f'    {seg.name} Adj EBITDA margin %'

        # Hist EBITDA values from Canalyst
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(seg.ebitda_canalyst_row, can_col).value
            if isinstance(v, (int, float)):
                ws_build.cell(ebitda_row, tpl_col).value = v
                ws_build.cell(ebitda_row, tpl_col).number_format = '#,##0'
                ws_build.cell(ebitda_row, tpl_col).font = FONT_HIST_INPUT

        # Hist margin: prefer Canalyst-disclosed margin row if available; else compute
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            cl = get_column_letter(tpl_col)
            if seg.ebitda_margin_canalyst_row:
                v = can_ws.cell(seg.ebitda_margin_canalyst_row, can_col).value
                if isinstance(v, (int, float)):
                    ws_build.cell(margin_row, tpl_col).value = v
                    ws_build.cell(margin_row, tpl_col).number_format = '0.0%'
                    ws_build.cell(margin_row, tpl_col).font = FONT_HIST_INPUT
            else:
                # Compute hist margin = EBITDA / segment revenue
                ws_build.cell(margin_row, tpl_col).value = (
                    f"=IFERROR({cl}{ebitda_row}/{cl}{rev_row},\"\")")
                ws_build.cell(margin_row, tpl_col).number_format = '0.0%'
                ws_build.cell(margin_row, tpl_col).font = FONT_FORMULA_PCT

        # Forecast: EBITDA = segment_rev × margin; margin from curve or hold flat
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            cl = get_column_letter(tpl_col)
            ws_build.cell(ebitda_row, tpl_col).value = f"={cl}{rev_row}*{cl}{margin_row}"
            ws_build.cell(ebitda_row, tpl_col).number_format = '#,##0'
            ws_build.cell(ebitda_row, tpl_col).font = FONT_FORECAST
            # Margin: from curve or hold last hist
            period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
            curve = getattr(seg, 'ebitda_margin_forecast_curve', {})
            margin_val = curve.get(period_name) if period_name else None
            if margin_val is not None:
                ws_build.cell(margin_row, tpl_col).value = margin_val
            else:
                last_hist_cl = get_column_letter(TPL_QTR_COLS_HIST[-1])
                ws_build.cell(margin_row, tpl_col).value = f"={last_hist_cl}{margin_row}"
            ws_build.cell(margin_row, tpl_col).number_format = '0.0%'
            ws_build.cell(margin_row, tpl_col).font = FONT_FORECAST

        next_row += 3   # ebitda + margin + blank

    # Total segments EBITDA (sum of segment EBITDA rows)
    if segment_ebitda_rows:
        total_row = next_row
        ws_build.cell(total_row, 1).value = f'Total segment Adj EBITDA ({curr_unit})'
        ws_build.cell(total_row, 1).font = FONT_BOLD
        all_cols = TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST
        for tpl_col in all_cols:
            cl = get_column_letter(tpl_col)
            terms = [f"{cl}{r}" for r in segment_ebitda_rows.values()]
            ws_build.cell(total_row, tpl_col).value = f"=SUM({','.join(terms)})"
            ws_build.cell(total_row, tpl_col).number_format = '#,##0'
            ws_build.cell(total_row, tpl_col).font = FONT_BOLD
        next_row = total_row + 2

        # Corporate / unallocated overhead row (hist computed; forecast scales with revenue).
        # Per [[feedback-segment-to-consolidated-tie]]: holding corp flat at last hist $ caused
        # monotonic drift between bottom-up (segment sum + flat corp) and top-down (consolidated).
        # Fix: compute hist corp as % of revenue, forecast as that % × revenue. Eliminates the
        # drift caused by growing revenue while corp is held in absolute dollars.
        corp_row = next_row
        corp_pct_row = next_row + 1  # auxiliary row showing corp as % of rev (hist + held flat in fcst)
        ws_build.cell(corp_row, 1).value = (
            f'Corporate / unallocated overhead ({curr_unit})  '
            f'[hist: Model r70 - sum-of-segments; fcst: corp_%_of_rev x revenue]'
        )
        ws_build.cell(corp_row, 1).font = FONT_BOLD
        ws_build.cell(corp_pct_row, 1).value = '  Corp overhead % of revenue (held flat from last hist)'
        ws_build.cell(corp_pct_row, 1).font = FONT_FORMULA_PCT

        # Find the brand-total revenue row (parent of segment_rev_rows). For our purposes
        # we'll reference Model!{cl}10 (total revenue display) which is fine for any ticker.
        # Hist: corporate = Model!r70 (Adj EBITDA display) - total_segment_row
        for tpl_col in TPL_QTR_COLS_HIST:
            cl = get_column_letter(tpl_col)
            ws_build.cell(corp_row, tpl_col).value = f"=Model!{cl}70-{cl}{total_row}"
            ws_build.cell(corp_row, tpl_col).number_format = '#,##0'
            ws_build.cell(corp_row, tpl_col).font = FONT_FORMULA_PCT
            # Corp % of revenue (hist actual)
            ws_build.cell(corp_pct_row, tpl_col).value = f"=IFERROR({cl}{corp_row}/Model!{cl}10,0)"
            ws_build.cell(corp_pct_row, tpl_col).number_format = '0.00%'
            ws_build.cell(corp_pct_row, tpl_col).font = FONT_FORMULA_PCT

        last_hist_cl = get_column_letter(TPL_QTR_COLS_HIST[-1])
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            # Forecast: corp = corp_pct (held flat from last hist) × revenue
            ws_build.cell(corp_row, tpl_col).value = f"={cl}{corp_pct_row}*Model!{cl}10"
            ws_build.cell(corp_row, tpl_col).number_format = '#,##0'
            ws_build.cell(corp_row, tpl_col).font = FONT_FORECAST
            # Forecast corp_pct = last hist value (held flat)
            ws_build.cell(corp_pct_row, tpl_col).value = f"={last_hist_cl}{corp_pct_row}"
            ws_build.cell(corp_pct_row, tpl_col).number_format = '0.00%'
            ws_build.cell(corp_pct_row, tpl_col).font = FONT_FORECAST
        next_row += 1  # account for the new corp_pct_row
        next_row = corp_row + 2

        return next_row + 1, total_row, corp_row
    return next_row + 1, None, None


def _render_segment_oi_section(
    ws_build, can_ws, ctx, fcst_period_names,
    start_row: int,
    title: str,
    segments: list,
    segment_rev_rows: dict,           # {seg.name: build_tab_row_holding_segment_revenue}
    corp_curve: dict,                 # {period_name: corp_overhead_$} or {} to hold last-hist %
    curr_unit: str = '$M',
) -> tuple:                           # (next_row, seg_total_row, corp_row, consolidated_row)
    """Render a segment GAAP OPERATING-INCOME section (rev × OI margin), for companies that
    disclose segment operating income/margin (MZTI: Retail/Foodservice). Mirrors
    _render_segment_ebitda_section but at the OI level and adds a 'Consolidated GAAP operating
    income' row (= Total segment OI - corporate overhead) that DRIVES Model r103 in
    consolidated_drive_mode='segment_oi_up'. Segments with oi_margin_forecast_curve set are
    rendered; a segment with no oi_canalyst_row (e.g. an M&A leg with no history) is forecast-only.
    """
    FONT_HEADER = ctx['fonts']['FONT_HEADER']; FONT_BOLD = ctx['fonts']['FONT_BOLD']
    FONT_FORECAST = ctx['fonts']['FONT_FORECAST']; FONT_FORMULA_PCT = ctx['fonts']['FONT_FORMULA_PCT']
    FONT_HIST_INPUT = ctx['fonts']['FONT_HIST_INPUT']; FILL_HEADER = ctx['fills']['FILL_HEADER']
    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']; TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']

    segs = [s for s in segments if getattr(s, 'oi_margin_forecast_curve', None)
            or getattr(s, 'oi_canalyst_row', 0)]
    if not segs:
        return start_row, None, None, None

    next_row = start_row
    ws_build.cell(next_row, 1).value = title
    ws_build.cell(next_row, 1).font = FONT_HEADER; ws_build.cell(next_row, 1).fill = FILL_HEADER
    for c in range(2, 12):
        ws_build.cell(next_row, c).fill = FILL_HEADER
    next_row += 2

    oi_rows: dict[str, int] = {}
    for seg in segs:
        rev_row = segment_rev_rows.get(seg.name)
        if not rev_row:
            continue
        oi_row = next_row; margin_row = next_row + 1
        oi_rows[seg.name] = oi_row
        ws_build.cell(oi_row, 1).value = f'  {seg.name} operating income ({curr_unit})'
        ws_build.cell(oi_row, 1).font = FONT_BOLD
        ws_build.cell(margin_row, 1).value = f'    {seg.name} operating margin %'
        # Hist OI $ + margin from Canalyst (skip if no hist row — e.g. M&A leg)
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]; cl = get_column_letter(tpl_col)
            if getattr(seg, 'oi_canalyst_row', 0):
                v = can_ws.cell(seg.oi_canalyst_row, can_col).value
                if isinstance(v, (int, float)):
                    ws_build.cell(oi_row, tpl_col).value = v
                    ws_build.cell(oi_row, tpl_col).number_format = '#,##0'
                    ws_build.cell(oi_row, tpl_col).font = FONT_HIST_INPUT
            if getattr(seg, 'oi_margin_canalyst_row', 0):
                v = can_ws.cell(seg.oi_margin_canalyst_row, can_col).value
                if isinstance(v, (int, float)):
                    ws_build.cell(margin_row, tpl_col).value = v
                    ws_build.cell(margin_row, tpl_col).number_format = '0.0%'
                    ws_build.cell(margin_row, tpl_col).font = FONT_HIST_INPUT
            elif getattr(seg, 'oi_canalyst_row', 0):
                ws_build.cell(margin_row, tpl_col).value = f"=IFERROR({cl}{oi_row}/{cl}{rev_row},\"\")"
                ws_build.cell(margin_row, tpl_col).number_format = '0.0%'
                ws_build.cell(margin_row, tpl_col).font = FONT_FORMULA_PCT
        # Forecast: OI = segment_rev × margin; margin from curve or hold flat
        last_hist_cl = get_column_letter(TPL_QTR_COLS_HIST[-1])
        curve = getattr(seg, 'oi_margin_forecast_curve', {}) or {}
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            cl = get_column_letter(tpl_col)
            ws_build.cell(oi_row, tpl_col).value = f"={cl}{rev_row}*{cl}{margin_row}"
            ws_build.cell(oi_row, tpl_col).number_format = '#,##0'
            ws_build.cell(oi_row, tpl_col).font = FONT_FORECAST
            pname = fcst_period_names[i] if i < len(fcst_period_names) else None
            mval = curve.get(pname) if pname else None
            if mval is not None:
                ws_build.cell(margin_row, tpl_col).value = mval
            else:
                ws_build.cell(margin_row, tpl_col).value = f"={last_hist_cl}{margin_row}"
            ws_build.cell(margin_row, tpl_col).number_format = '0.0%'
            ws_build.cell(margin_row, tpl_col).font = FONT_FORECAST
        next_row += 3

    if not oi_rows:
        return next_row + 1, None, None, None

    # Total segment operating income
    total_row = next_row
    ws_build.cell(total_row, 1).value = f'Total segment operating income ({curr_unit})'
    ws_build.cell(total_row, 1).font = FONT_BOLD
    for tpl_col in TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        terms = [f"{cl}{r}" for r in oi_rows.values()]
        ws_build.cell(total_row, tpl_col).value = f"=SUM({','.join(terms)})"
        ws_build.cell(total_row, tpl_col).number_format = '#,##0'
        ws_build.cell(total_row, tpl_col).font = FONT_BOLD
    next_row = total_row + 2

    # Corporate / unallocated overhead: hist = Model r103 - Σ segment OI; forecast = config curve
    # ($ abs per period) else held-flat % of revenue.
    corp_row = next_row; corp_pct_row = next_row + 1
    ws_build.cell(corp_row, 1).value = (
        f'Corporate / unallocated overhead ({curr_unit})  '
        f'[hist: Model r103 - sum-of-segments; fcst: curve or held %]')
    ws_build.cell(corp_row, 1).font = FONT_BOLD
    ws_build.cell(corp_pct_row, 1).value = '  Corp overhead % of revenue'
    ws_build.cell(corp_pct_row, 1).font = FONT_FORMULA_PCT
    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        # Corp overhead is a POSITIVE expense = how much Σ segment OI exceeds consolidated GAAP OI.
        # Consolidated = Σ segment OI − corp, so corp = Σ segment OI − consolidated (Model r103).
        ws_build.cell(corp_row, tpl_col).value = f"={cl}{total_row}-Model!{cl}103"
        ws_build.cell(corp_row, tpl_col).number_format = '#,##0'
        ws_build.cell(corp_pct_row, tpl_col).value = f"=IFERROR({cl}{corp_row}/Model!{cl}10,0)"
        ws_build.cell(corp_pct_row, tpl_col).number_format = '0.00%'
    last_hist_cl = get_column_letter(TPL_QTR_COLS_HIST[-1])
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pname = fcst_period_names[i] if i < len(fcst_period_names) else None
        cval = corp_curve.get(pname) if (corp_curve and pname) else None
        if cval is not None:
            ws_build.cell(corp_row, tpl_col).value = cval
            ws_build.cell(corp_pct_row, tpl_col).value = f"=IFERROR({cl}{corp_row}/Model!{cl}10,0)"
        else:
            ws_build.cell(corp_row, tpl_col).value = f"={cl}{corp_pct_row}*Model!{cl}10"
            ws_build.cell(corp_pct_row, tpl_col).value = f"={last_hist_cl}{corp_pct_row}"
        ws_build.cell(corp_row, tpl_col).number_format = '#,##0'
        ws_build.cell(corp_row, tpl_col).font = FONT_FORECAST
        ws_build.cell(corp_pct_row, tpl_col).number_format = '0.00%'
    next_row = corp_pct_row + 2

    # Consolidated GAAP operating income = Total segment OI - corporate overhead (DRIVES Model r103)
    cons_row = next_row
    # NB: do NOT start this label with '=' — openpyxl treats a leading '=' as a FORMULA and emits
    # an invalid <f> element that makes Excel's COM loader reject the whole workbook (the UI silently
    # repairs it). Root-caused 2026-06-09 (the MZTI "COM-unopenable" quirk). Keep it plain text.
    ws_build.cell(cons_row, 1).value = f'Consolidated GAAP operating income ({curr_unit})  [= sum segment OI - corp; drives Model r103]'
    ws_build.cell(cons_row, 1).font = FONT_BOLD
    for tpl_col in TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(cons_row, tpl_col).value = f"={cl}{total_row}-{cl}{corp_row}"
        ws_build.cell(cons_row, tpl_col).number_format = '#,##0'
        ws_build.cell(cons_row, tpl_col).font = FONT_BOLD
    return cons_row + 2, total_row, corp_row, cons_row


def _render_units_asp_section(
    ws_build, can_ws, ctx, fcst_period_names,
    start_row: int,
    drivers,                  # UnitsASPDrivers
) -> tuple:
    """Render an INSTALLED-BASE units × ASP total-revenue driver section.

    Total revenue is driven bottoms-up as: total products-sold × blended ASP (rev$M =
    units × ASP / units_scale_divisor). The unit-growth curve is grounded in an install-base
    flywheel decomposition (new-household adds + existing-household expansion + replacement on
    the aging installed base), documented in the methodology; ASP carries premiumization/mix.

    Per-category units need NOT be disclosed — the returned 'Total revenue (units × ASP)' row
    becomes the parent total for the product/brand category split (rendered in MIX mode).

    Returns: (next_row_after_section, total_revenue_row).
    """
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_BOLD         = ctx['fonts']['FONT_BOLD']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']
    FONT_FORMULA_PCT  = ctx['fonts']['FONT_FORMULA_PCT']
    FONT_HIST_INPUT   = ctx['fonts']['FONT_HIST_INPUT']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    PYO               = ctx.get('PREV_YEAR_OFFSET', 4)
    div               = float(getattr(drivers, 'units_scale_divisor', 1000.0) or 1.0)

    next_row = start_row
    ws_build.cell(next_row, 1).value = 'INSTALLED-BASE REVENUE DRIVERS (total units × ASP)'
    ws_build.cell(next_row, 1).font = FONT_HEADER
    ws_build.cell(next_row, 1).fill = FILL_HEADER
    for c in range(2, 12):
        ws_build.cell(next_row, c).fill = FILL_HEADER
    next_row += 2

    def _load_hist(row_idx, can_row, num_fmt):
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row, can_col).value if can_row else None
            if isinstance(v, (int, float)):
                ws_build.cell(row_idx, tpl_col).value = v
                ws_build.cell(row_idx, tpl_col).number_format = num_fmt
                ws_build.cell(row_idx, tpl_col).font = FONT_HIST_INPUT

    def _yy_forecast(data_row, input_row, curve, num_fmt):
        # input row: forecast Y/Y growth from curve (hist input cols show realized Y/Y)
        for c_h in TPL_QTR_COLS_HIST:
            cl = get_column_letter(c_h); prev_cl = get_column_letter(c_h - PYO)
            ws_build.cell(input_row, c_h).value = f'=IFERROR({cl}{data_row}/{prev_cl}{data_row}-1,"")'
            ws_build.cell(input_row, c_h).number_format = '0.0%'
            ws_build.cell(input_row, c_h).font = FONT_FORMULA_PCT
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
            yy = curve.get(period_name) if period_name else None
            if yy is None:
                yy = 0.0
            ws_build.cell(input_row, tpl_col).value = yy
            ws_build.cell(input_row, tpl_col).number_format = '0.0%'
            ws_build.cell(input_row, tpl_col).font = FONT_FORECAST
            cl = get_column_letter(tpl_col); prev_cl = get_column_letter(tpl_col - PYO)
            ws_build.cell(data_row, tpl_col).value = f'=IFERROR({prev_cl}{data_row}*(1+{cl}{input_row}),0)'
            ws_build.cell(data_row, tpl_col).number_format = num_fmt
            ws_build.cell(data_row, tpl_col).font = FONT_FORECAST

    # Optional install-base reference rows (hist-only context; justify the unit-growth curve).
    for ref in (getattr(drivers, 'install_base_ref_rows', None) or []):
        can_row, label = ref[0], ref[1]
        num_fmt = ref[2] if len(ref) > 2 else '#,##0.0'
        ws_build.cell(next_row, 1).value = f'  {label}'
        ws_build.cell(next_row, 1).font = FONT_BOLD
        _load_hist(next_row, can_row, num_fmt)
        next_row += 1
    if getattr(drivers, 'install_base_ref_rows', None):
        next_row += 1

    # Products sold
    units_row = next_row
    ws_build.cell(units_row, 1).value = drivers.units_label
    ws_build.cell(units_row, 1).font = FONT_BOLD
    _load_hist(units_row, drivers.units_canalyst_row, drivers.units_number_format)
    units_in_row = units_row + 1
    ws_build.cell(units_in_row, 1).value = '  Y/Y growth (input) — install-base: new+expansion+replacement'
    _yy_forecast(units_row, units_in_row, drivers.units_yy_curve or {}, drivers.units_number_format)

    # ASP
    asp_row = units_in_row + 1
    ws_build.cell(asp_row, 1).value = drivers.asp_label
    ws_build.cell(asp_row, 1).font = FONT_BOLD
    _load_hist(asp_row, drivers.asp_canalyst_row, drivers.asp_number_format)
    asp_in_row = asp_row + 1
    ws_build.cell(asp_in_row, 1).value = '  Y/Y growth (input) — premiumization / mix'
    _yy_forecast(asp_row, asp_in_row, drivers.asp_yy_curve or {}, drivers.asp_number_format)

    # Total revenue = units × ASP / divisor  (hist + forecast both as the identity, so it ties)
    total_row = asp_in_row + 1
    ws_build.cell(total_row, 1).value = f'{drivers.total_label}  [= units × ASP / {div:g}; drives category mix]'
    ws_build.cell(total_row, 1).font = FONT_BOLD
    for tpl_col in TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(total_row, tpl_col).value = f'=IFERROR({cl}{units_row}*{cl}{asp_row}/{div:g},0)'
        ws_build.cell(total_row, tpl_col).number_format = '#,##0'
        ws_build.cell(total_row, tpl_col).font = (FONT_FORECAST if tpl_col in TPL_QTR_COLS_FCST else FONT_BOLD)

    return total_row + 2, total_row


def _render_split_section(
    ws_build, can_ws, ctx, fcst_period_names,
    start_row: int,
    title: str,
    segments: list,
    parent_total_row,                 # int or None
    total_label: str,
) -> tuple:
    """Render one revenue-split section (brand / channel / geography).

    For each segment:
      - Header row + Y/Y or % of total input row (toggled by which forecast curve is populated)
      - Hist values loaded from Canalyst row
      - Forecast values computed from input row
      - Optional notes row (italic grey)
    Followed by:
      - Total row (SUM of segment rows)
      - Mix % subsection (each segment / total)

    Forecast modes:
      - Y/Y growth (parent_total_row=None): forecast = prev_year_same_period * (1 + Y/Y growth)
        Uses seg.forecast_yy_curve.
      - % of parent total (parent_total_row=<row>): forecast = parent_total * mix_pct
        Uses seg.forecast_mix_curve.

    Returns: (next_row_after_section, dict[seg.name -> data_row], total_row)
    """
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_BOLD         = ctx['fonts']['FONT_BOLD']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']  # RED — for forecast input assumptions
    FONT_FORMULA_PCT  = ctx['fonts']['FONT_FORMULA_PCT']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']
    FONT_HIST_INPUT   = ctx['fonts']['FONT_HIST_INPUT']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    ALL_QTR_COLS      = ctx['ALL_QTR_COLS']
    PYO               = ctx.get('PREV_YEAR_OFFSET', 4)  # 4 for quarterly, 2 for semi-annual

    use_mix_mode = parent_total_row is not None
    input_row_label = '  % of total revenue (input)' if use_mix_mode else '  Y/Y growth (input)'
    input_number_format = '0.0%'

    # Section header
    next_row = start_row
    ws_build.cell(next_row, 1).value = title
    ws_build.cell(next_row, 1).font = FONT_HEADER
    ws_build.cell(next_row, 1).fill = FILL_HEADER
    for c in range(2, 12):
        ws_build.cell(next_row, c).fill = FILL_HEADER
    next_row += 2

    data_rows: dict[str, int] = {}

    for seg in segments:
        # Volume x price/mix mode (2026-06-06 MZTI — generic CPG): Y/Y mode only, triggered by
        # either vpm curve being populated. Renders data + volume + price/mix + implied-Y/Y rows.
        vpm_mode = (not use_mix_mode) and bool(
            getattr(seg, 'forecast_volume_yy_curve', None) or
            getattr(seg, 'forecast_price_mix_curve', None))
        abs_curve = getattr(seg, 'forecast_abs_curve', {}) or {}

        data_row = next_row
        input_row = next_row + 1          # Y/Y input row (or volume row in vpm mode)
        pm_row = next_row + 2 if vpm_mode else None
        yy_row = next_row + 3 if vpm_mode else None
        data_rows[seg.name] = data_row

        ws_build.cell(data_row, 1).value = (
            seg.label or f'{seg.name} revenue ({ctx.get("CURR_UNIT", "$M")})')
        ws_build.cell(data_row, 1).font = FONT_BOLD
        if vpm_mode:
            ws_build.cell(input_row, 1).value = '  Volume growth (lbs/units, input)'
            ws_build.cell(pm_row, 1).value = '  Price/mix growth (input)'
            ws_build.cell(yy_row, 1).value = '  Implied Y/Y growth'
        else:
            ws_build.cell(input_row, 1).value = input_row_label

        # Hist values from Canalyst (canalyst_row=0 → no Canalyst source, e.g. M&A leg like
        # Bachan's: hist contribution to THIS company is factually $0 pre-acquisition — write 0
        # so segment totals/mix are correct and the R1 latest-hist coverage check is satisfied).
        _mix_row = getattr(seg, 'hist_mix_canalyst_row', 0)
        if seg.canalyst_row:
            for i, can_col in enumerate(CAN_QTR_COLS_HIST):
                tpl_col = TPL_QTR_COLS_HIST[i]
                v = can_ws.cell(seg.canalyst_row, can_col).value
                if _mix_row and isinstance(v, (int, float)):
                    # Mix-derived hist: segment $ = total revenue x segment mix% (UTZ two-segment).
                    m = can_ws.cell(_mix_row, can_col).value
                    v = (v * m) if isinstance(m, (int, float)) else None
                if isinstance(v, (int, float)):
                    ws_build.cell(data_row, tpl_col).value = v
                    ws_build.cell(data_row, tpl_col).number_format = '#,##0'
                    ws_build.cell(data_row, tpl_col).font = FONT_HIST_INPUT
        else:
            for tpl_col in TPL_QTR_COLS_HIST:
                ws_build.cell(data_row, tpl_col).value = 0.0
                ws_build.cell(data_row, tpl_col).number_format = '#,##0'
                ws_build.cell(data_row, tpl_col).font = FONT_HIST_INPUT

        # Forecast values
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            cl = get_column_letter(tpl_col)
            period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
            if period_name is not None and period_name in abs_curve:
                # Absolute-revenue override (M&A leg with no prior-year base)
                ws_build.cell(data_row, tpl_col).value = abs_curve[period_name]
            elif use_mix_mode:
                # forecast = parent_total * mix_pct
                ws_build.cell(data_row, tpl_col).value = (
                    f"=IFERROR({cl}{parent_total_row}*{cl}{input_row},0)")
            elif vpm_mode:
                # forecast = prev_year_same * (1 + volume_yy) * (1 + price_mix)
                prev4_cl = get_column_letter(tpl_col - PYO)
                ws_build.cell(data_row, tpl_col).value = (
                    f"=IFERROR({prev4_cl}{data_row}*(1+{cl}{input_row})*(1+{cl}{pm_row}),0)")
            else:
                # forecast = prev_year_same * (1 + Y/Y growth)
                prev4_cl = get_column_letter(tpl_col - PYO)
                ws_build.cell(data_row, tpl_col).value = (
                    f"=IFERROR({prev4_cl}{data_row}*(1+{cl}{input_row}),0)")
            ws_build.cell(data_row, tpl_col).number_format = '#,##0'
            ws_build.cell(data_row, tpl_col).font = FONT_FORECAST

        # Input row: hist (derived) + forecast (input from curve)
        if use_mix_mode:
            # Hist: mix % = seg / parent_total
            for c in TPL_QTR_COLS_HIST:
                cl = get_column_letter(c)
                ws_build.cell(input_row, c).value = (
                    f"=IFERROR({cl}{data_row}/{cl}{parent_total_row},\"\")")
                ws_build.cell(input_row, c).number_format = input_number_format
                ws_build.cell(input_row, c).font = FONT_FORMULA_PCT
            # Forecast: input from forecast_mix_curve
            for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
                mix_val = seg.forecast_mix_curve.get(period_name) if period_name else None
                if mix_val is None:
                    # Fallback: hold last hist mix
                    last_hist_cl = get_column_letter(TPL_QTR_COLS_HIST[-1])
                    ws_build.cell(input_row, tpl_col).value = (
                        f"={last_hist_cl}{input_row}")
                else:
                    ws_build.cell(input_row, tpl_col).value = mix_val
                ws_build.cell(input_row, tpl_col).number_format = input_number_format
                ws_build.cell(input_row, tpl_col).font = FONT_FORECAST
        elif vpm_mode:
            # --- Volume row: hist from Canalyst volume-growth row; forecast from curve ---
            vol_can_row = getattr(seg, 'volume_growth_canalyst_row', 0)
            if vol_can_row:
                for i, can_col in enumerate(CAN_QTR_COLS_HIST):
                    tpl_col = TPL_QTR_COLS_HIST[i]
                    v = can_ws.cell(vol_can_row, can_col).value
                    if isinstance(v, (int, float)):
                        ws_build.cell(input_row, tpl_col).value = v
                        ws_build.cell(input_row, tpl_col).number_format = input_number_format
                        ws_build.cell(input_row, tpl_col).font = FONT_HIST_INPUT
            for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
                vol_val = seg.forecast_volume_yy_curve.get(period_name) if period_name else None
                if vol_val is None:
                    # hold prior forecast cell (continuity; first fcst col holds 0 if no curve at all)
                    prev_cl = get_column_letter(tpl_col - 1)
                    ws_build.cell(input_row, tpl_col).value = (
                        f"=IFERROR({prev_cl}{input_row},0)" if i > 0 else 0.0)
                else:
                    ws_build.cell(input_row, tpl_col).value = vol_val
                ws_build.cell(input_row, tpl_col).number_format = input_number_format
                ws_build.cell(input_row, tpl_col).font = FONT_FORECAST
            # --- Price/mix row: hist = implied residual (1+rev_yy)/(1+vol_yy)-1; forecast from curve ---
            for idx_c, c in enumerate(TPL_QTR_COLS_HIST):
                if c - PYO < TPL_QTR_COLS_HIST[0]:
                    continue
                cl = get_column_letter(c)
                prev4_cl = get_column_letter(c - PYO)
                ws_build.cell(pm_row, c).value = (
                    f"=IFERROR(({cl}{data_row}/{prev4_cl}{data_row})/(1+{cl}{input_row})-1,\"\")")
                ws_build.cell(pm_row, c).number_format = input_number_format
                ws_build.cell(pm_row, c).font = FONT_FORMULA_PCT
            for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
                pm_val = seg.forecast_price_mix_curve.get(period_name) if period_name else None
                if pm_val is None:
                    prev_cl = get_column_letter(tpl_col - 1)
                    ws_build.cell(pm_row, tpl_col).value = (
                        f"=IFERROR({prev_cl}{pm_row},0)" if i > 0 else 0.0)
                else:
                    ws_build.cell(pm_row, tpl_col).value = pm_val
                ws_build.cell(pm_row, tpl_col).number_format = input_number_format
                ws_build.cell(pm_row, tpl_col).font = FONT_FORECAST
            # --- Implied Y/Y row (formula across hist + forecast) ---
            for c in ALL_QTR_COLS:
                if c - PYO < TPL_QTR_COLS_HIST[0]:
                    continue
                cl = get_column_letter(c)
                prev4_cl = get_column_letter(c - PYO)
                ws_build.cell(yy_row, c).value = (
                    f"=IFERROR({cl}{data_row}/{prev4_cl}{data_row}-1,\"\")")
                ws_build.cell(yy_row, c).number_format = input_number_format
                ws_build.cell(yy_row, c).font = FONT_FORMULA_PCT
        else:
            # Y/Y growth mode: hist Y/Y formula
            for c in TPL_QTR_COLS_HIST:
                if c - PYO < TPL_QTR_COLS_HIST[0]:
                    continue
                cl = get_column_letter(c)
                prev4_cl = get_column_letter(c - PYO)
                ws_build.cell(input_row, c).value = (
                    f"=IFERROR({cl}{data_row}/{prev4_cl}{data_row}-1,\"\")")
                ws_build.cell(input_row, c).number_format = input_number_format
                ws_build.cell(input_row, c).font = FONT_FORMULA_PCT
            # Forecast Y/Y inputs
            for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                period_name = fcst_period_names[i] if i < len(fcst_period_names) else None
                yy_val = seg.forecast_yy_curve.get(period_name) if period_name else None
                if yy_val is None:
                    cl = get_column_letter(tpl_col)
                    prev4_cl = get_column_letter(tpl_col - PYO)
                    ws_build.cell(input_row, tpl_col).value = (
                        f"=IFERROR({cl}{data_row}/{prev4_cl}{data_row}-1,\"\")")
                else:
                    ws_build.cell(input_row, tpl_col).value = yy_val
                ws_build.cell(input_row, tpl_col).number_format = input_number_format
                ws_build.cell(input_row, tpl_col).font = FONT_FORECAST

        # Notes
        _note_row = (yy_row + 1) if vpm_mode else (input_row + 1)
        if seg.notes:
            ws_build.cell(_note_row, 1).value = f'  Note: {seg.notes}'
            ws_build.cell(_note_row, 1).font = Font(
                name='Calibri', size=9, italic=True, color='808080')

        next_row += 6 if vpm_mode else 4  # vpm: data+vol+pm+yy+note+blank; else data+input+note+blank

    # Total row
    total_row = next_row
    ws_build.cell(total_row, 1).value = total_label
    ws_build.cell(total_row, 1).font = FONT_BOLD
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        sum_parts = '+'.join(f"{cl}{r}" for r in data_rows.values())
        ws_build.cell(total_row, c).value = f"=IFERROR({sum_parts},0)"
        ws_build.cell(total_row, c).number_format = '#,##0'
        ws_build.cell(total_row, c).font = FONT_FORMULA_PCT

    next_row += 2

    # Mix % subsection
    ws_build.cell(next_row, 1).value = f'{title.split(" ")[0].title()} mix %'
    ws_build.cell(next_row, 1).font = FONT_HEADER
    ws_build.cell(next_row, 1).fill = FILL_HEADER
    for c in range(2, 12):
        ws_build.cell(next_row, c).fill = FILL_HEADER
    next_row += 1

    for seg in segments:
        data_row = data_rows[seg.name]
        ws_build.cell(next_row, 1).value = f'  {seg.name} % of total'
        for c in ALL_QTR_COLS:
            cl = get_column_letter(c)
            ws_build.cell(next_row, c).value = (
                f"=IFERROR({cl}{data_row}/{cl}{total_row},0)")
            ws_build.cell(next_row, c).number_format = '0.0%'
            ws_build.cell(next_row, c).font = FONT_FORMULA_PCT
        next_row += 1

    next_row += 2  # gap before next section

    return next_row, data_rows, total_row


def wire_consumer_brand_model_forecast(ws_model, ws_build, config, ctx):
    """Wire Model tab forecast cells for the consumer brand sector.

    Drives forecasts from Build tab curves:
      - Revenue (r232) <- Build's 'Total brand revenue' row
      - COGS / Opex (r233, r235-r240) <- Build margin rows * revenue
      - Tax (r247) <- MAX(0, EBT * effective tax rate)
      - AR / Inventory / AP / Accrued / Prepaid <- Build BS-driver rows
      - CapEx (r311), D&A (r298), SBC (r300) <- Build capital allocation rows
      - Beg/End cash roll forward
      - All other rows: hold flat from prior column (conservative fallback)
    """
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    REPORTING_FREQ    = ctx.get('REPORTING_FREQ', 'quarterly')
    days_per_period   = {'quarterly': 91, 'semi_annual': 182, 'annual': 365}[REPORTING_FREQ]
    NF_AMT = '#,##0.0;(#,##0.0)'  # standard $ amount number format

    # Find Build tab row positions by label-search (one pass, cached)
    label_rows: dict[str, int] = {}
    target_labels = {
        'total_brand_rev':    'total brand revenue',
        'total_channel_rev':  'total channel revenue',
        'total_geo_rev':      'total geographic revenue',
        'cogs_pct':           'cogs % of revenue',
        'sm_pct':             's&m % of revenue',
        'marketing_pct':      'marketing % of revenue',
        'rd_pct':             'r&d % of revenue',
        'ga_pct':             'sg&a % of revenue',
        'other_opex_pct':     'other opex % of revenue',
        'sbc_pct':            'sbc % of revenue',
        'da_pct':             'd&a % of revenue',
        'ar_days':            'ar days',
        'inventory_days':     'inventory days',
        'ap_days':            'ap days',
        'accrued_days':       'accrued days',
        'prepaid_pct':        'prepaid % of revenue',
        'capex_pct':          'capex % of revenue',
        'tax_rate':           'effective tax rate',
        'buyback':            'buyback per period',
        'fcf_margin':         'adjusted fcf margin',
    }
    for r in range(1, 200):
        v = ws_build.cell(r, 1).value
        if not v: continue
        v_lower = str(v).lower()
        for key, needle in target_labels.items():
            if key not in label_rows and needle in v_lower:
                label_rows[key] = r

    def build_ref(key: str, col_letter: str) -> str | None:
        """Build a Build!<cell> reference string if the row exists."""
        if key not in label_rows: return None
        return f"Build!{col_letter}{label_rows[key]}"

    # Rows we'll force-write below (so don't hold-flat them)
    HANDLED = {232, 233, 235, 236, 237, 238, 239, 240,
               243,                                                  # interest expense (when config sets debt_interest_rate)
               244,                                                  # other income (cash yield) when config sets cash_yield_pct
               245,                                                  # FX/other (2026-05-22 — was missing, hold-flat overwrote fx_forecast_value)
               247, 254,                                             # tax, post-tax adj (zeroed in forecast)
               252, 253,                                             # basic + diluted shares (wired below)
               259, 262, 263, 264, 275, 276,                         # Cash, AR, inventory, prepaid, AP, accrued
               267,                                                  # PP&E roll-forward
               280,                                                  # LT debt (when config sets debt_paydown_per_period)
               287, 288, 289,                                        # APIC, retained earnings, treasury (2026-05-21 r289 added — was held-flat, broke C5 audit check)
               297, 298, 299, 300, 301, 302, 303,                   # NI->CF, D&A, prov, SBC, excess tax, DTL, ΔInventory
               305, 306, 307, 308, 309,                              # WC changes
               311, 312, 313, 314, 315, 316, 317,                   # all CFI items (capex r311 + others zeroed)
               319, 320, 321, 322, 323, 324, 325, 326, 327, 328,    # all CFF items (zeroed except r329 buyback)
               329, 330, 331, 333, 335, 336}                        # buyback, FX, cash
    # 2026-06-06 (MZTI): deferred-tax channel's BS counterpart row gets a custom roll formula
    # in the CFO block — exclude it from the hold-flat loop or it gets overwritten to '=prior'.
    if getattr(config.build, 'deferred_tax_per_period', None) or {}:
        HANDLED = HANDLED | {getattr(config.build, 'deferred_tax_bs_row', 283) or 283}
    # 2026-06-15 (EBAY): matched float liability (e.g. "Due to customers") is custom-wired to track its
    # float asset 1:1 — exclude from the hold-flat loop or it gets overwritten to '=prior' (frozen),
    # re-introducing the one-sided float drain. (Mirror of the deferred-tax exclusion above.)
    _mfl_h = getattr(config.build, 'matched_float_liability', None) or {}
    if _mfl_h.get('liability_row'):
        HANDLED = HANDLED | {_mfl_h['liability_row']}
    # 2026-06-17 (GEV): contract-liability (progress collections) is custom-grown with TTM revenue
    # below — exclude from the hold-flat loop or it gets overwritten to '=prior' (frozen). (Mirror of
    # the matched-float / deferred-tax exclusions above.)
    _clf_h = getattr(config.build, 'contract_liability_forecast', None) or {}
    if _clf_h.get('bs_row'):
        HANDLED = HANDLED | {_clf_h['bs_row']}
    # Hold-flat for everything else in 232-336 except subtotal/formula rows
    SUBTOTAL_ROWS = {234, 241, 242, 246, 248, 249, 250, 251,
                     266, 273, 284, 291, 293, 294,
                     310, 318, 332, 334, 337}
    # Section-header rows (r258 Balance sheet, r296 Cash flow statement) must reference
    # row 3 in EVERY col, NOT prior-col carry-forward. Excluded from hold-flat loop.
    SECTION_HEADER_ROWS = {258, 296}

    for tpl_col in TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)

        # Revenue from Build — fallback chain: brand total → channel total → geo total → hold-flat
        rev_src_row = (label_rows.get('total_brand_rev')
                       or label_rows.get('total_channel_rev')
                       or label_rows.get('total_geo_rev'))
        if rev_src_row:
            ws_model.cell(232, tpl_col).value = f"=Build!{cl}{rev_src_row}"
        else:
            ws_model.cell(232, tpl_col).value = f"={pl}232"
        ws_model.cell(232, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # P&L opex: revenue × margin curve.
        # If the Build row is missing (curve was empty/all-zero, skipped per
        # [[feedback-sanity-check-build-tab]]), write 0 instead of holding-flat — the cost is
        # bundled into another line (typically ga_pct), so holding hist non-zero values would
        # double-count. Exception: cogs_pct must always exist (every business has COGS).
        BUNDLED_DEFAULT_ZERO = {'sm_pct', 'marketing_pct', 'rd_pct'}
        for row, key in [(233, 'cogs_pct'), (235, 'sm_pct'), (236, 'marketing_pct'),
                         (237, 'rd_pct'), (238, 'ga_pct')]:
            ref = build_ref(key, cl)
            if ref:
                ws_model.cell(row, tpl_col).value = f"={cl}232*{ref}"
            elif key in BUNDLED_DEFAULT_ZERO:
                # Bundled into ga_pct — zero out forecast so we don't double-count hist value.
                ws_model.cell(row, tpl_col).value = 0
            else:
                # Standard hold-flat for non-bundled rows (cogs_pct, ga_pct should always exist)
                ws_model.cell(row, tpl_col).value = f"={pl}{row}"
            ws_model.cell(row, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Other opex (r239): drive from other_opex_pct_of_rev when provided (a RECURRING material
        # line like EBAY's transaction losses ~4.5% of rev); else 0 (episodic for most tickers).
        # Leaving it 0 while the actual is material drops the cost + overstates GAAP OI (EBAY defect).
        other_opex_ref = build_ref('other_opex_pct', cl)
        ws_model.cell(239, tpl_col).value = f"={cl}232*{other_opex_ref}" if other_opex_ref else 0
        ws_model.cell(239, tpl_col).number_format = NF_AMT
        ws_model.cell(240, tpl_col).value = 0
        ws_model.cell(240, tpl_col).number_format = NF_AMT

        # Tax: MAX(0, EBT × tax_rate)
        tax_ref = build_ref('tax_rate', cl)
        if tax_ref:
            ws_model.cell(247, tpl_col).value = f"=MAX(0,{cl}246*{tax_ref})"
        else:
            ws_model.cell(247, tpl_col).value = f"={pl}247"
        ws_model.cell(247, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # Other income (r244) — cash + ST inv interest yield. Uses BoP balances to avoid
        # circularity (r244 → r249 → r336 → r259).
        # Modes: 'hold_flat' (default — propagates hist last period; OK when hist last is clean)
        #        'zero' (explicit zero — use when hist contained one-off losses that won't recur)
        #        'yield' (forces cash yield calc regardless of cash_yield_pct)
        # Explicit value override: `other_income_forecast_value` (float) — sets r244 to exact value
        # every forecast period. Use when hist last period is unrepresentative of true run-rate
        # (e.g. PUIG H2-25 -€45M was largest hist drag; 3-yr avg -€21M is more honest).
        _cash_yield = getattr(config.build, 'cash_yield_pct', 0.0) or 0.0
        _oi_mode = getattr(config.build, 'other_income_forecast_mode', 'hold_flat')
        _oi_value = getattr(config.build, 'other_income_forecast_value', None)
        if _oi_value is not None:
            ws_model.cell(244, tpl_col).value = _oi_value
        elif _oi_mode == 'zero':
            ws_model.cell(244, tpl_col).value = 0
        elif _cash_yield > 0:
            ws_model.cell(244, tpl_col).value = f"=({pl}259+{pl}261)*{_cash_yield}/4"
        else:
            ws_model.cell(244, tpl_col).value = f"={pl}244"
        ws_model.cell(244, tpl_col).number_format = NF_AMT
        # r245 FX — same logic + explicit `fx_forecast_value` override available.
        _fx_mode = getattr(config.build, 'fx_forecast_mode', 'hold_flat')
        _fx_value = getattr(config.build, 'fx_forecast_value', None)
        if _fx_value is not None:
            ws_model.cell(245, tpl_col).value = _fx_value
            ws_model.cell(245, tpl_col).number_format = NF_AMT
        elif _fx_mode == 'zero':
            ws_model.cell(245, tpl_col).value = 0
            ws_model.cell(245, tpl_col).number_format = NF_AMT

        # r254 Post-tax adjustments (equity method, disc ops) — zero out in forecast.
        # Hist captures one-time items (Lee divestiture gain for KTB, Depop loss for ETSY); do not
        # extrapolate. Analyst can override per-period in the cell.
        ws_model.cell(254, tpl_col).value = 0
        ws_model.cell(254, tpl_col).number_format = NF_AMT

        # Debt amortization (r280 LT debt) — drives interest expense decline + CFF outflow.
        # For levered tickers (KTB Helly $1.4B debt, BIRK post-LBO, PUIG IPO debt) cons
        # NI growth in late years is driven by debt paydown reducing interest expense.
        # Without this wiring, debt holds flat → my NI under-shoots cons FY28+ by 20-30%.
        _paydown_curve = getattr(config.build, 'debt_paydown_per_period', {}) or {}
        # Resolve paydown amount for this period
        _fcst_period_names = _consumer_brand_fcst_period_names(config.time_axis)
        ALL_QTR_COLS_period = ctx.get('TPL_QTR_COLS_FCST', [])
        _idx = ALL_QTR_COLS_period.index(tpl_col) if tpl_col in ALL_QTR_COLS_period else -1
        _paydown = 0.0
        if _idx >= 0 and _idx < len(_fcst_period_names):
            _paydown = _paydown_curve.get(_fcst_period_names[_idx], 0.0) or 0.0

        if _paydown > 0:
            # r280 = MAX(0, prior - paydown). Can't pay below zero.
            ws_model.cell(280, tpl_col).value = f"=MAX(0,{pl}280-{_paydown})"
            ws_model.cell(280, tpl_col).number_format = NF_AMT
            # r319 (Repayment of LT debt CFF) = -actual_paydown (= -(prior - current)).
            # Using MIN with actual amount to handle the "floored at zero" case.
            ws_model.cell(319, tpl_col).value = f"=-({pl}280-{cl}280)"
            ws_model.cell(319, tpl_col).number_format = NF_AMT
        else:
            # Hold debt flat from hist; r319 stays 0 (set in CFF zero-loop below).
            ws_model.cell(280, tpl_col).value = f"={pl}280"
            ws_model.cell(280, tpl_col).number_format = NF_AMT

        # Interest expense (r243) — applied to average of BoP + EoP LT debt.
        # Negative sign (expense reduces EBT).
        _rate = getattr(config.build, 'debt_interest_rate', 0.0) or 0.0
        if _rate > 0:
            # Quarterly portion of annual rate
            _period_rate = _rate / (4 if REPORTING_FREQ == 'quarterly' else 2 if REPORTING_FREQ == 'semi_annual' else 1)
            ws_model.cell(243, tpl_col).value = f"=-(({pl}280+{cl}280)/2)*{_period_rate}"
            ws_model.cell(243, tpl_col).number_format = NF_AMT
        else:
            ws_model.cell(243, tpl_col).value = f"={pl}243"
            ws_model.cell(243, tpl_col).number_format = NF_AMT

        # Balance sheet drivers
        ar_ref = build_ref('ar_days', cl)
        if ar_ref:
            ws_model.cell(262, tpl_col).value = f"={ar_ref}*{cl}232/{days_per_period}"
            ws_model.cell(262, tpl_col).number_format = NF_AMT
        inv_ref = build_ref('inventory_days', cl)
        if inv_ref:
            # Inventory denominated in COGS
            ws_model.cell(263, tpl_col).value = f"={inv_ref}*{cl}233/{days_per_period}"
        else:
            # No inventory days curve — hold flat
            ws_model.cell(263, tpl_col).value = f"={pl}263"
        ws_model.cell(263, tpl_col).number_format = NF_AMT
        prep_ref = build_ref('prepaid_pct', cl)
        if prep_ref:
            ws_model.cell(264, tpl_col).value = f"={prep_ref}*{cl}232"
            ws_model.cell(264, tpl_col).number_format = NF_AMT
        ap_ref = build_ref('ap_days', cl)
        if ap_ref:
            ws_model.cell(275, tpl_col).value = f"={ap_ref}*{cl}233/{days_per_period}"
            ws_model.cell(275, tpl_col).number_format = NF_AMT
        acc_ref = build_ref('accrued_days', cl)
        if acc_ref:
            ws_model.cell(276, tpl_col).value = f"={acc_ref}*{cl}232/{days_per_period}"
            ws_model.cell(276, tpl_col).number_format = NF_AMT
        # Matched float liability (e.g. eBay "Due to customers"): track its matched float asset 1:1 so
        # the float nets to ~0 in operating CFO (config-driven; see BuildAssumptions.matched_float_liability).
        _mfl = getattr(config.build, 'matched_float_liability', None) or {}
        if _mfl.get('liability_row') and _mfl.get('asset_row'):
            ws_model.cell(_mfl['liability_row'], tpl_col).value = f"={cl}{_mfl['asset_row']}"
            ws_model.cell(_mfl['liability_row'], tpl_col).number_format = NF_AMT
        # Contract-liability progress-collection growth: balance ≈ days/365 × TTM revenue (customer
        # advances scale with the order book, not quarterly revenue → smooth, no seasonal swing). Its Δ
        # (wired to cf_row in the WC block) is the progress-collection CFO inflow. Config-driven, default-off.
        _clf = getattr(config.build, 'contract_liability_forecast', None) or {}
        if _clf.get('bs_row') and _clf.get('days_curve'):
            _cbr = _clf['bs_row']
            _clf_names = _consumer_brand_fcst_period_names(config.time_axis)
            _ci = TPL_QTR_COLS_FCST.index(tpl_col)
            _cpn = _clf_names[_ci] if _ci < len(_clf_names) else None
            _cd = _clf['days_curve'].get(_cpn) if _cpn else None
            if _cd:
                _q1 = get_column_letter(tpl_col - 1); _q2 = get_column_letter(tpl_col - 2); _q3 = get_column_letter(tpl_col - 3)
                ws_model.cell(_cbr, tpl_col).value = f"={_cd}/365*({cl}232+{_q1}232+{_q2}232+{_q3}232)"
                ws_model.cell(_cbr, tpl_col).number_format = NF_AMT

        # PP&E roll-forward: prior + capex - D&A (capex is positive amount; D&A is positive)
        capex_ref_pos = build_ref('capex_pct', cl)
        da_ref_pos = build_ref('da_pct', cl)
        ppe_terms = [f"{pl}267"]
        if capex_ref_pos:
            ppe_terms.append(f"{capex_ref_pos}*{cl}232")
        if da_ref_pos:
            ppe_terms.append(f"-{da_ref_pos}*{cl}232")
        ws_model.cell(267, tpl_col).value = f"={'+'.join(ppe_terms).replace('+-', '-')}"
        ws_model.cell(267, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # CFO: NI link + non-cash add-backs (D&A + SBC).
        # Zero out r299 (prov for doubtful), r301 (excess tax benefits), r302 (deferred taxes):
        # holding them flat at non-zero hist values leaks cash without offsetting BS movement.
        # (Analyst can override per-ticker if these are material.)
        ws_model.cell(297, tpl_col).value = f"={cl}249"     # GAAP NI from IS
        ws_model.cell(297, tpl_col).number_format = NF_AMT
        # 2026-06-06 (MZTI): recurring deferred-tax non-cash channel — r302 = configured amount
        # with the SAME amount added to the deferred_tax_bs_row roll below (BS stays tied).
        _dtx_curve = getattr(config.build, 'deferred_tax_per_period', {}) or {}
        _dtx_bs_row = getattr(config.build, 'deferred_tax_bs_row', 283) or 283
        _dtx_active = bool(_dtx_curve)
        _dtx_zero_rows = [299, 301] if _dtx_active else [299, 301, 302]
        for _r in _dtx_zero_rows:
            ws_model.cell(_r, tpl_col).value = 0
            ws_model.cell(_r, tpl_col).number_format = NF_AMT
        if _dtx_active:
            _fcst_names_dtx = _consumer_brand_fcst_period_names(config.time_axis)
            _i_dtx = TPL_QTR_COLS_FCST.index(tpl_col)
            _pname_dtx = _fcst_names_dtx[_i_dtx] if _i_dtx < len(_fcst_names_dtx) else None
            _dtx_amt = _dtx_curve.get(_pname_dtx)
            if _dtx_amt is None and _i_dtx > 0:
                ws_model.cell(302, tpl_col).value = f"={pl}302"
            else:
                ws_model.cell(302, tpl_col).value = float(_dtx_amt or 0.0)
            ws_model.cell(302, tpl_col).number_format = NF_AMT
            # BS counterpart: liability roll = prior + r302 (overrides the hold-flat written by
            # the generic loop — this row's forecast formula is '=prior' before this point)
            _exist_dtx = ws_model.cell(_dtx_bs_row, tpl_col).value
            ws_model.cell(_dtx_bs_row, tpl_col).value = f"={pl}{_dtx_bs_row}+{cl}302"
            ws_model.cell(_dtx_bs_row, tpl_col).number_format = NF_AMT
        da_ref = build_ref('da_pct', cl)
        if da_ref:
            ws_model.cell(298, tpl_col).value = f"={da_ref}*{cl}232"
            ws_model.cell(298, tpl_col).number_format = NF_AMT
        sbc_ref = build_ref('sbc_pct', cl)
        if sbc_ref:
            ws_model.cell(300, tpl_col).value = f"={sbc_ref}*{cl}232"
            ws_model.cell(300, tpl_col).number_format = NF_AMT

        # CapEx (negative cash flow) — uses combined capex_pct curve
        capex_ref = build_ref('capex_pct', cl)
        if capex_ref:
            ws_model.cell(311, tpl_col).value = f"=-{capex_ref}*{cl}232"
            ws_model.cell(311, tpl_col).number_format = NF_AMT

        # Recurring dividends (2026-06-06 MZTI — generic channel; see BuildAssumptions.
        # dividend_per_period). Written BEFORE the zero-loop so the configured row is excluded.
        _div_row = getattr(config.build, 'dividend_model_row', 0) or 0
        _div_curve = getattr(config.build, 'dividend_per_period', {}) or {}
        _div_active = bool(_div_row and _div_curve)

        # Other CFI items (r312-r317) and CFF items (most zeroed; r319 debt repayment + r329 buyback
        # are explicitly wired above). Holding hist values flat leaks cash without offsetting BS movements.
        for _r in [312, 313, 314, 315, 316, 317,
                   320, 321, 322, 323, 324, 325, 326, 327, 328, 330, 331,
                   309]:
            if _div_active and _r == _div_row:
                continue
            ws_model.cell(_r, tpl_col).value = 0
            ws_model.cell(_r, tpl_col).number_format = NF_AMT

        if _div_active:
            _fcst_names = _consumer_brand_fcst_period_names(config.time_axis)
            _i = TPL_QTR_COLS_FCST.index(tpl_col)
            _pname = _fcst_names[_i] if _i < len(_fcst_names) else None
            _div_amt = _div_curve.get(_pname)
            if _div_amt is None and _i > 0:
                # hold prior forecast cell when curve doesn't cover the period
                ws_model.cell(_div_row, tpl_col).value = f"={pl}{_div_row}"
            else:
                ws_model.cell(_div_row, tpl_col).value = -abs(_div_amt or 0.0)
            ws_model.cell(_div_row, tpl_col).number_format = NF_AMT

        # Buyback (CFF row 329, negative cash flow). Always emit as formula
        # (audit_model_comprehensive M rule requires r329 forecast to be a formula).
        # Tickers without buyback (PUIG, etc) get =0 — still 0 value, just formula-form.
        buyback_ref = build_ref('buyback', cl)
        if buyback_ref:
            ws_model.cell(329, tpl_col).value = f"=-{buyback_ref}"
        else:
            ws_model.cell(329, tpl_col).value = "=0"
        ws_model.cell(329, tpl_col).number_format = NF_AMT

        # FX adjustment (r333) — zero out in forecast (hist may have non-zero from translation
        # gains/losses, but holding flat leaks cash without offsetting BS movement)
        ws_model.cell(333, tpl_col).value = 0
        ws_model.cell(333, tpl_col).number_format = NF_AMT

        # APIC roll forward: prior + SBC (offsets SBC in CFO so BS ties)
        if sbc_ref:
            ws_model.cell(287, tpl_col).value = f"={pl}287+{cl}300"
        else:
            ws_model.cell(287, tpl_col).value = f"={pl}287"
        ws_model.cell(287, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # Retained earnings roll forward: prior + NI (proper GAAP — buyback goes to treasury, NOT RE)
        # 2026-05-21 fix: was `prior + NI - buyback` which mixed treasury accounting into RE,
        # breaking audit_model_comprehensive check C4 (RE r288 = prior + NI). Split correctly now.
        # 2026-06-06 (MZTI): + dividends when configured — GAAP: dividends declared reduce RE.
        # The CF row holds the negative amount, so adding the ref subtracts from RE.
        if _div_active:
            ws_model.cell(288, tpl_col).value = f"={pl}288+{cl}249+{cl}{_div_row}"
        else:
            ws_model.cell(288, tpl_col).value = f"={pl}288+{cl}249"
        ws_model.cell(288, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # Treasury roll forward: prior + buyback (r329 is negative cash outflow → treasury grows
        # more negative). Audit check C5 expects r289 = prior + r329 exactly.
        # 2026-05-21 fix: was hold-flat (mixed with RE above). Now properly tracks buyback retirement
        # on equity side, with cash side already handled via CFF chain.
        ws_model.cell(289, tpl_col).value = f"={pl}289+{cl}329"
        ws_model.cell(289, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # Cash on BS = ending cash from CF statement MINUS restricted cash (which is
        # shown as a separate BS line at r260). r336 represents TOTAL cash incl restricted
        # per ASC 230, so subtracting r260 avoids double-counting on the asset side.
        # Without the subtraction, forecast BS Check r294 fails by Σ restricted cash every period
        # (ETSY 2026-05-19: -$7.59M every forecast period).
        ws_model.cell(259, tpl_col).value = f"={cl}336-{cl}260"
        ws_model.cell(259, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # CFO working capital changes (signs: asset growth = cash outflow; liab growth = cash inflow)
        _wc_changes = [
            (303, f"=-({cl}263-{pl}263)"),   # ΔInventory (using "Other non-cash" row)
            (305, f"=-({cl}262-{pl}262)"),   # ΔAR
            (306, f"=-({cl}264-{pl}264)"),   # ΔPrepaid
            (307, f"={cl}275-{pl}275"),      # ΔAP
            (308, f"={cl}276-{pl}276"),      # ΔAccrued
        ]
        if _mfl.get('liability_row') and _mfl.get('cfo_row'):
            # Δ float liability (source) — offsets the matched float-asset ΔAR (r305) so the float nets ~0
            _lr = _mfl['liability_row']
            _wc_changes.append((_mfl['cfo_row'], f"={cl}{_lr}-{pl}{_lr}"))
        if _clf.get('bs_row') and _clf.get('cf_row'):
            # Δ contract-liability (progress-collection CFO inflow) → cf_row feeds operating CFO.
            _cbr = _clf['bs_row']
            _wc_changes.append((_clf['cf_row'], f"={cl}{_cbr}-{pl}{_cbr}"))
        for _r, _formula in _wc_changes:
            ws_model.cell(_r, tpl_col).value = _formula
            ws_model.cell(_r, tpl_col).number_format = NF_AMT

        # Beg/End cash roll forward.
        # BoP cash (r335) seeds from the prior period's BS cash basis (r259 + r260 restricted),
        # NOT the CF-statement ending cash (r336). For normal tickers these are EQUAL at every
        # boundary (r259+r260 = r336, since forecast r259 = r336-r260 and hist BS cash+restricted
        # ties to CF ending cash) -> algebraically identical, no change. For managed-payments /
        # payments-float names (e.g. EBAY) the CF statement reconciles "cash + restricted" INCL.
        # customer funds (Canalyst r1070) while the BS cash line excludes them (r1112); seeding
        # from r336 there double-counts customer funds in forecast BS cash -> constant A1 BS gap.
        # Seeding from r259+r260 re-bases the forecast cash chain to the BS basis so A1 AND A2 tie.
        ws_model.cell(335, tpl_col).value = f"={pl}259+{pl}260"
        ws_model.cell(335, tpl_col).number_format = NF_AMT
        ws_model.cell(336, tpl_col).value = f"={cl}335+{cl}334"
        ws_model.cell(336, tpl_col).number_format = NF_AMT

        # Hold flat for all remaining rows -- EXCLUDING section-header rows which must
        # reference row 3 ($3) per-col so the period label appears in every column.
        for r in range(232, 337):
            if r in HANDLED or r in SUBTOTAL_ROWS or r in SECTION_HEADER_ROWS:
                continue
            ws_model.cell(r, tpl_col).value = f"={pl}{r}"
            ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # Section-header rows: wire =<col>$3 explicitly (overrides any template carry-forward)
        for r in SECTION_HEADER_ROWS:
            ws_model.cell(r, tpl_col).value = f"={cl}$3"

    # ============================================================
    # Share count forecast (r252 basic + r253 diluted) — buyback retirement + SBC dilution
    # Without this, shares hold flat across all 23 forecast quarters → Summary tab FY30=FY31
    # multiples identical, EPS gap vs cons compounds. Per [[feedback_visual_inspection_audit_gap]].
    # ============================================================
    sbc_dil = getattr(config.build, 'sbc_dilution_per_qtr', 0.5)  # legacy fallback only
    wire_share_count_forecast(
        ws_model=ws_model,
        tpl_qtr_cols_fcst=TPL_QTR_COLS_FCST,
        tpl_qtr_cols_hist=ctx['TPL_QTR_COLS_HIST'],
        build_buyback_row=label_rows.get('buyback'),   # None ok — helper handles no-buyback case
        sbc_dilution_per_qtr=sbc_dil,                  # legacy fallback if Build sbc_pct row missing
        build_sbc_pct_row=label_rows.get('sbc_pct'),   # 2026-05-20 fix: prefer formula sbc%×rev/price
        revenue_model_row=232,
    )

    # ============================================================
    # Bottom-up driving mode override (per [[feedback-segment-to-consolidated-tie]])
    # If config.build.consolidated_drive_mode == 'segment_up', back-solve r238 SG&A so
    # Model Adj EBITDA = Σ segment Adj EBITDA + corp overhead.
    # Plug: r238 = Revenue - COGS - other_opex - (target_EBITDA - D&A_dollars)
    # ============================================================
    drive_mode = getattr(config.build, 'consolidated_drive_mode', 'top_down')
    if drive_mode == 'segment_up':
        # Find seg_total + corp_overhead rows in Build tab by label search
        seg_total_row = None
        seg_corp_row = None
        for r in range(1, ws_build.max_row + 1):
            v = ws_build.cell(r, 1).value
            if not isinstance(v, str): continue
            vl = v.lower().strip()
            if 'total segment adj ebitda' in vl: seg_total_row = r
            elif 'corporate / unallocated overhead' in vl: seg_corp_row = r
        if seg_total_row is None or seg_corp_row is None:
            print(f"    [WARN] consolidated_drive_mode='segment_up' but couldn't find Build segment EBITDA rows. Falling back to top_down.")
        else:
            print(f"    [segment_up] Back-solving Model r238 SG&A as plug + direct r70 EBITDA link to "
                  f"Build r{seg_total_row} (segments) + Build r{seg_corp_row} (corp overhead).")
            for tpl_col in TPL_QTR_COLS_FCST:
                cl = get_column_letter(tpl_col)
                # (1) Adj EBITDA (display row r70): DIRECT LINK to Build for visual clarity.
                # Analyst clicks r70 and immediately sees the segment-up build.
                # Per [[feedback-segment-to-consolidated-tie]] user request 2026-05-16.
                ws_model.cell(70, tpl_col).value = (
                    f"=Build!{cl}{seg_total_row}+Build!{cl}{seg_corp_row}"
                )
                ws_model.cell(70, tpl_col).number_format = NF_AMT
                # (2) Adj EBITDA - company reported (r71) — also link (analyst-friendly)
                ws_model.cell(71, tpl_col).value = f"={cl}70"
                ws_model.cell(71, tpl_col).number_format = NF_AMT
                # (3) SG&A back-solve plug: r238 = Revenue - COGS - other_opex - (EBITDA - D&A - SBC)
                # Adj EBITDA = EBIT + D&A + SBC (added back in r70 display formula).
                # target_EBITDA = Build!{cl}{seg_total} + Build!{cl}{seg_corp}
                # target_EBIT = target_EBITDA - D&A_dollars - SBC_dollars
                # r238 SG&A plug: r232 - r233 - r235 - r236 - r237 - r239 - r240 - target_EBIT
                #                 = r232 - r233 - (other_opex) - target_EBITDA + r298 + r300
                # Where r298 = D&A $ (forecast), r300 = SBC $ (forecast).
                # This keeps the IS data block (r232-r242) internally consistent.
                ws_model.cell(238, tpl_col).value = (
                    f"={cl}232-{cl}233-{cl}235-{cl}236-{cl}237-{cl}239-{cl}240"
                    f"-(Build!{cl}{seg_total_row}+Build!{cl}{seg_corp_row})"
                    f"+{cl}298+{cl}300"
                )
                ws_model.cell(238, tpl_col).number_format = NF_AMT

    elif drive_mode == 'segment_oi_up':
        # Segments disclose GAAP OPERATING INCOME. Drive Model r103 (GAAP OI, =r242) from the
        # Build 'Consolidated GAAP operating income' row by back-solving r238 SG&A. Since
        # r242 = r232 - r233 - r235 - r236 - r237 - r238 - r239 - r240 (GAAP OI = rev - all opex),
        # set r238 = (rev - COGS - other_opex) - target_OI. r70/r91 then DERIVE from r103 (no r70
        # override). target_OI is the disclosed segment OI build (rev x OI margin) - corp overhead.
        cons_oi_row = None
        for r in range(1, ws_build.max_row + 1):
            v = ws_build.cell(r, 1).value
            if isinstance(v, str) and 'consolidated gaap operating income' in v.lower():
                cons_oi_row = r
                break
        if cons_oi_row is None:
            print(f"    [WARN] consolidated_drive_mode='segment_oi_up' but no Build 'Consolidated GAAP "
                  f"operating income' row found. Falling back to top_down.")
        else:
            print(f"    [segment_oi_up] Back-solving Model r238 SG&A so r103 (GAAP OI) = Build r{cons_oi_row} "
                  f"(sum segment OI - corp overhead).")
            for tpl_col in TPL_QTR_COLS_FCST:
                cl = get_column_letter(tpl_col)
                ws_model.cell(238, tpl_col).value = (
                    f"={cl}232-{cl}233-{cl}235-{cl}236-{cl}237-{cl}239-{cl}240"
                    f"-Build!{cl}{cons_oi_row}"
                )
                ws_model.cell(238, tpl_col).number_format = NF_AMT


def _consumer_brand_fcst_period_names(time_axis) -> list[str]:
    """Generate FY-period-name keys for forecast periods.

    Quarterly: 'Q2 FY26', 'Q3 FY26', 'Q4 FY26', 'Q1 FY27', ...
    Mirrors the parser in saas.py — kept local to avoid a cross-module import.
    """
    last = time_axis.last_reported_period.strip()
    n = time_axis.forecast_periods
    parts = last.split()
    if len(parts) != 2:
        return []
    period_token, fy_token = parts
    fy = int(fy_token.replace('FY', ''))

    freq = time_axis.reporting_frequency
    if freq == 'quarterly':
        # period_token like 'Q1', 'Q2' ...
        q = int(period_token[1:])
        result = []
        for _ in range(n):
            q += 1
            if q > 4:
                q = 1
                fy += 1
            result.append(f'Q{q} FY{fy}')
        return result
    elif freq == 'semi_annual':
        h = int(period_token[1:])
        result = []
        for _ in range(n):
            h += 1
            if h > 2:
                h = 1
                fy += 1
            result.append(f'H{h} FY{fy}')
        return result
    elif freq == 'annual':
        result = []
        for _ in range(n):
            fy += 1
            result.append(f'FY{fy}')
        return result
    return []


# =====================================================================================
# Phase G3 (2026-05-30): alternative revenue method callback for multi-methodology
# cross-check. Used by `audit_revenue_cross_check.py`.
#
# Primary method (used in Model r10): channel decomposition (B2B + DTC) Y/Y curves OR
# brand segment buildup. Whatever the build wires into Model r232/r10.
#
# Alternative method: geographic decomposition (Americas + EMEA + APAC) Y/Y curves.
# These two decompositions should sum to the same consolidated revenue. The existing
# `audit_segment_cross_consistency.py` already catches divergence between them, but the
# callback here formalizes the pattern as a sector-level G3 contract.
# =====================================================================================
def compute_alternative_revenue(cfg, ws_build, ws_model, model_col):
    """Return geographic-decomposition revenue total at the given Model col.

    Returns None if no geographic_segments present (single-cut consumer ticker).

    Uses each segment's `label` field (the actual Build tab label like 'U.S. revenue ($M)')
    when set, falling back to segment.name otherwise. Matches by stripped lowercase prefix
    (label up to the first paren/space) so 'U.S. revenue ($M)' is found via 'u.s. revenue'.
    """
    geo_segs = getattr(cfg, 'geography_segments', None) or getattr(cfg, 'geographic_segments', None)
    if not geo_segs:
        return None
    if ws_build is None:
        return None

    total = 0.0
    found = 0
    for seg in geo_segs:
        # Build the target label prefix from seg.label (preferred) or seg.name
        seg_label = getattr(seg, 'label', None) or seg.name
        # Strip currency suffix like ' ($M)', ' (EUR M)', ' (CHF M)' for matching
        target = seg_label.lower().split('(')[0].strip()
        # Trim trailing 'revenue' is fine — keep both 'u.s. revenue' or 'international revenue'

        match_row = None
        for r in range(1, min(ws_build.max_row + 1, 250)):
            lbl = ws_build.cell(r, 1).value
            if not isinstance(lbl, str):
                continue
            lbl_l = lbl.lower()
            # Exclude memo/note rows + ratio rows + total rows
            if 'note:' in lbl_l or 'note ' in lbl_l:
                continue
            if any(x in lbl_l for x in ['total', '%', 'mix', 'y/y', '(input', 'pct']):
                continue
            # Match: build label must START with target string (avoids matching notes that
            # mention the segment name elsewhere in the row label).
            if lbl_l.strip().startswith(target):
                match_row = r
                break
        if match_row is None:
            return None  # one segment can't be matched — abort

        v = ws_build.cell(match_row, model_col).value
        if not isinstance(v, (int, float)) or v <= 0:
            return None  # value missing or zero — can't cross-check at this col
        total += v
        found += 1
    if found < len(geo_segs):
        return None
    return total


# ---------------------------------------------------------------------------
# 'Shared mobility' sector delegate (LIME, 2026-06-23): the builder resolves the
# Build-tab fn + Model-forecast-wiring fn by sector name. SECTOR_MODULES maps
# 'Shared mobility' -> consumer_brand, so these aliases let the name-based getattr
# (wire_shared_mobility_model_forecast / build_shared_mobility_build_tab) find the
# consumer_brand implementations. Top-down revenue (brand_segments sum) + contribution
# margin engine. Pending a dedicated shared_mobility module.
# ---------------------------------------------------------------------------
wire_shared_mobility_model_forecast = wire_consumer_brand_model_forecast
build_shared_mobility_build_tab = build_consumer_brand_build_tab

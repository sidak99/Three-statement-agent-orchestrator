"""Generic, parameterized Build Tab section library for SaaS sector tickers.

Per [[feedback-generic-sector-agnostic-design]] (2026-05-18):
- NO per-ticker hardcoded logic
- Each section function is GENERIC + PARAMETERIZED via `**kwargs` from config
- Section sequence + parameters declared in `config.build_plan.sections[i].builder_fn` + `.builder_params`
- Adding a new ticker = config edit only. Zero code in this file.

Each section function signature:
    def section_fn(sctx, **kwargs) -> dict

Returns a dict:
    {
        'last_row': int,                   # row of last data line written
        'anchor_rows': {                   # named rows downstream sections may reference
            'customer_count': 7,
            'arpu_value':     13,
            ...
        }
    }

Shared context `sctx` keys:
- ws_build:       openpyxl Worksheet (output Build tab)
- can_ws:         openpyxl Worksheet (Canalyst Model tab â€” source of hist data)
- config:         TickerConfig
- cols:           dict with CAN_QTR_COLS_HIST, TPL_QTR_COLS_HIST, TPL_QTR_COLS_FCST, ALL_QTR_COLS
- fonts:          dict with FONT_HEADER, FONT_BOLD, FONT_INPUT, FONT_LINK, FONT_FORECAST, ...
- fills:          dict with FILL_HEADER, FILL_COLHEADER
- current_row:    int â€” the row this section should start writing to
- fcst_periods:   list[str] â€” forecast period names (e.g. 'Q2 FY26', ..., 'Q4 FY31')
- anchor_rows:    dict â€” accumulated named rows from prior sections in this build
                  e.g. {'customer_count': 7, 'arpu_value': 13}

Downstream sections reference rows by NAME via sctx['anchor_rows']['<name>'],
NOT by hardcoded row numbers in config. Configs declare section sequence + params;
row positions are derived from rendering order â€” generic.
"""
from __future__ import annotations
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, PatternFill, Alignment


# =================================================================
# Helpers
# =================================================================

def _slowing(start, end, n):
    """Linear interpolation start â†’ end across n steps."""
    if n == 1: return [start]
    return [start + (end - start) * i / (n - 1) for i in range(n)]


def _curve_as_list(curve_dict, period_names, default_curve_fn=None):
    """Convert dict[period_name, float] â†’ list[float] in period_names order."""
    out = []
    for i, pname in enumerate(period_names):
        if pname in curve_dict:
            out.append(curve_dict[pname])
        elif default_curve_fn is not None:
            out.append(default_curve_fn(i))
        else:
            raise KeyError(f"Period '{pname}' not in curve_dict and no default provided")
    return out


def _write_section_header(sctx, row, label):
    """Write section header (uppercase label, header font + fill, spans 12 cols)."""
    ws = sctx['ws_build']
    fonts = sctx['fonts']; fills = sctx['fills']
    cell = ws.cell(row, 1)
    cell.value = label.upper() if isinstance(label, str) else label
    cell.font = fonts['FONT_HEADER']
    cell.fill = fills['FILL_HEADER']
    cell.alignment = Alignment(horizontal='left', vertical='center')
    for c in range(2, 12):
        ws.cell(row, c).fill = fills['FILL_HEADER']
    return row + 1


def _write_period_growth_formulas(sctx, row_value, row_qq, row_yy, is_pct=False):
    """Standard Q/Q and Y/Y growth formula rows beneath a value row.
    is_pct=True for ratio rows where growth = absolute delta in pp, not % growth."""
    ws = sctx['ws_build']
    fonts = sctx['fonts']
    ALL_QTR_COLS = sctx['cols']['ALL_QTR_COLS']
    fmt = '0.0%'
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        if c > 11:
            pl = get_column_letter(c - 1)
            if is_pct:
                ws.cell(row_qq, c).value = f"=IFERROR({cl}{row_value}-{pl}{row_value},\"\")"
            else:
                ws.cell(row_qq, c).value = f"=IFERROR({cl}{row_value}/{pl}{row_value}-1,\"\")"
            ws.cell(row_qq, c).number_format = fmt
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            if is_pct:
                ws.cell(row_yy, c).value = f"=IFERROR({cl}{row_value}-{p4}{row_value},\"\")"
            else:
                ws.cell(row_yy, c).value = f"=IFERROR({cl}{row_value}/{p4}{row_value}-1,\"\")"
            ws.cell(row_yy, c).number_format = fmt


# =================================================================
# SECTION: cohort_kpis_section
# =================================================================

def cohort_kpis_section(sctx, label: str, cohort_specs: list[dict]) -> dict:
    """Render N cohort customer count rows (each with Q/Q + Y/Y growth).

    Args:
        label: section header text
        cohort_specs: list of dicts, each with:
            - name (str): row label e.g. 'Customers with 10+ users (#)'
            - canalyst_row (int): Canalyst row to read hist from
            - qq_curve (dict[str, float]): forecast Q/Q growth curve per period
            - num_format (str, optional): cell format, default '#,##0'
            - anchor_name (str, optional): name for sctx['anchor_rows'][<name>]
              so downstream sections can reference this cohort's value row

    Returns: {'last_row': int, 'anchor_rows': {<anchor_name>: <value_row>, ...}}
    """
    ws = sctx['ws_build']
    can_ws = sctx['can_ws']
    fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    ALL_QTR_COLS = sctx['cols']['ALL_QTR_COLS']
    fcst_periods = sctx['fcst_periods']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, label)
    r += 1   # blank row after header
    anchor_rows = {}

    for cohort in cohort_specs:
        name = cohort['name']
        can_row = cohort['canalyst_row']
        qq_curve = cohort['qq_curve']
        num_format = cohort.get('num_format', '#,##0')

        row_value = r
        row_qq    = r + 1
        row_yy    = r + 2

        # Labels
        ws.cell(row_value, 1).value = name
        ws.cell(row_value, 1).font = fonts['FONT_BOLD']
        ws.cell(row_qq, 1).value = '  Q/Q growth (input)'
        ws.cell(row_yy, 1).value = '  Y/Y growth'

        # Historical: read from Canalyst row. If the LATEST hist quarter is blank (Canalyst
        # panels lag the most-recent print by 1-2 weeks), fall back to `latest_quarter_override`
        # sourced from the press release / guide (same pattern as ndr_section).
        latest_override = cohort.get('latest_quarter_override')
        n_hist = len(CAN_QTR_COLS_HIST)
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row, can_col).value
            is_latest = (i == n_hist - 1)
            if isinstance(v, (int, float)) and v != 0:
                ws.cell(row_value, tpl_col).value = v
                ws.cell(row_value, tpl_col).number_format = num_format
                ws.cell(row_value, tpl_col).font = fonts['FONT_INPUT']
            elif is_latest and latest_override is not None:
                ws.cell(row_value, tpl_col).value = latest_override
                ws.cell(row_value, tpl_col).number_format = num_format
                ws.cell(row_value, tpl_col).font = fonts['FONT_INPUT']
                from openpyxl.comments import Comment
                ws.cell(row_value, tpl_col).comment = Comment(
                    f'Latest-quarter override (Canalyst r{can_row} blank for this period; '
                    f'sourced from press release / guide).', 'SaaS-build')

        # Forecast: Q/Q growth input, value computed from prior * (1+Q/Q)
        qq_list = _curve_as_list(qq_curve, fcst_periods,
                                  default_curve_fn=lambda i: _slowing(0.02, 0.01, len(fcst_periods))[i])
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            cl = get_column_letter(tpl_col)
            pl = get_column_letter(tpl_col - 1)
            ws.cell(row_qq, tpl_col).value = qq_list[i]
            ws.cell(row_qq, tpl_col).number_format = '0.0%'
            ws.cell(row_qq, tpl_col).font = fonts['FONT_INPUT']
            ws.cell(row_value, tpl_col).value = f"=ROUND({pl}{row_value}*(1+{cl}{row_qq}),1)"
            ws.cell(row_value, tpl_col).number_format = num_format

        # Q/Q + Y/Y growth formulas for hist + forecast (where applicable)
        _write_period_growth_formulas(sctx, row_value, row_qq, row_yy, is_pct=False)

        # Re-apply forecast Q/Q input (the generic helper overwrites with formula; restore for forecast)
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            ws.cell(row_qq, tpl_col).value = qq_list[i]
            ws.cell(row_qq, tpl_col).number_format = '0.0%'
            ws.cell(row_qq, tpl_col).font = fonts['FONT_INPUT']

        # Record anchor row for downstream sections
        anchor_name = cohort.get('anchor_name', f'cohort_{cohort["canalyst_row"]}_value')
        anchor_rows[anchor_name] = row_value

        r += 3   # advance past this cohort's 3 rows

    return {'last_row': r - 1, 'anchor_rows': anchor_rows}


# =================================================================
# SECTION: ndr_section
# =================================================================

def ndr_section(sctx, label: str, ndrs: list[dict]) -> dict:
    """Render N NDR (Net Dollar Retention) rows.

    Args:
        ndrs: list of dicts:
            - name (str): row label
            - canalyst_row (int): Canalyst row for hist
            - forecast_curve (dict): forecast NDR per period (1.10 = 110% NDR)
            - anchor_name (str, optional): for sctx['anchor_rows']
    """
    ws = sctx['ws_build']
    can_ws = sctx['can_ws']
    fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    fcst_periods = sctx['fcst_periods']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, label)
    r += 1
    anchor_rows = {}

    for ndr in ndrs:
        name = ndr['name']
        can_row = ndr['canalyst_row']
        curve = ndr.get('forecast_curve', {})

        ws.cell(r, 1).value = name
        ws.cell(r, 1).font = fonts['FONT_BOLD']

        # Hist: read from Canalyst. NRR values are stored as decimals (1.03 = 103%).
        # If Canalyst hasn't backfilled the LATEST quarter (common for recent prints — they
        # take 1-2 weeks to update), use config's `latest_quarter_override` value sourced
        # from the press release / shareholder letter / 10-Q / earnings transcript.
        latest_override = ndr.get('latest_quarter_override')
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row, can_col).value
            is_latest = (i == len(CAN_QTR_COLS_HIST) - 1)
            if isinstance(v, (int, float)):
                ws.cell(r, tpl_col).value = v
                ws.cell(r, tpl_col).number_format = '0.0%'
                ws.cell(r, tpl_col).font = fonts['FONT_INPUT']
            elif is_latest and latest_override is not None:
                ws.cell(r, tpl_col).value = latest_override
                ws.cell(r, tpl_col).number_format = '0.0%'
                ws.cell(r, tpl_col).font = fonts['FONT_INPUT']
                # Add a comment to flag the analyst-source override
                from openpyxl.comments import Comment
                ws.cell(r, tpl_col).comment = Comment(
                    f'Latest quarter override from press release / shareholder letter.\n'
                    f'Canalyst r{can_row} has no value for this period yet.', 'HUBS-build')

        # Forecast
        fcst_list = _curve_as_list(curve, fcst_periods,
                                   default_curve_fn=lambda i: _slowing(1.05, 1.05, len(fcst_periods))[i])
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            ws.cell(r, tpl_col).value = fcst_list[i]
            ws.cell(r, tpl_col).number_format = '0.0%'
            ws.cell(r, tpl_col).font = fonts['FONT_INPUT']

        anchor_name = ndr.get('anchor_name', f'ndr_{can_row}')
        anchor_rows[anchor_name] = r

        r += 1

    return {'last_row': r - 1, 'anchor_rows': anchor_rows}


# =================================================================
# SECTION: arpu_direct_section
# =================================================================

def arpu_direct_section(sctx, label: str, canalyst_row_arpu: int,
                        growth_curve: dict, num_format: str = '"$"#,##0',
                        anchor_name: str = 'arpu_value') -> dict:
    """ARPU as a SINGLE reported value (HUBS pattern: r66 Avg Sub Rev per Customer).

    Forecast: prior period Ã— (1 + Q/Q growth).

    Sets sctx['anchor_rows'][anchor_name] = ARPU value row, for downstream sections
    (e.g. customers_arpu_to_revenue_section) to reference.
    """
    ws = sctx['ws_build']
    can_ws = sctx['can_ws']
    fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    fcst_periods = sctx['fcst_periods']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, label)
    r += 1

    row_value = r
    row_qq    = r + 1
    row_yy    = r + 2

    ws.cell(row_value, 1).value = label.split(' (')[0]   # use label without parens for row name
    ws.cell(row_value, 1).font = fonts['FONT_BOLD']
    ws.cell(row_qq, 1).value = '  Q/Q ARPU growth (input)'
    ws.cell(row_yy, 1).value = '  Y/Y ARPU growth'

    # Hist
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(canalyst_row_arpu, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws.cell(row_value, tpl_col).value = v
            ws.cell(row_value, tpl_col).number_format = num_format
            ws.cell(row_value, tpl_col).font = fonts['FONT_INPUT']

    # Forecast
    qq_list = _curve_as_list(growth_curve, fcst_periods,
                              default_curve_fn=lambda i: _slowing(0.01, 0.005, len(fcst_periods))[i])
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        ws.cell(row_qq, tpl_col).value = qq_list[i]
        ws.cell(row_qq, tpl_col).number_format = '0.0%'
        ws.cell(row_qq, tpl_col).font = fonts['FONT_INPUT']
        ws.cell(row_value, tpl_col).value = f"={pl}{row_value}*(1+{cl}{row_qq})"
        ws.cell(row_value, tpl_col).number_format = num_format

    _write_period_growth_formulas(sctx, row_value, row_qq, row_yy, is_pct=False)
    # Restore forecast Q/Q
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws.cell(row_qq, tpl_col).value = qq_list[i]
        ws.cell(row_qq, tpl_col).number_format = '0.0%'
        ws.cell(row_qq, tpl_col).font = fonts['FONT_INPUT']

    return {'last_row': r + 2, 'anchor_rows': {anchor_name: row_value}}


# =================================================================
# SECTION: customers_arpu_to_revenue_section (HUBS pattern)
# =================================================================

def customers_arpu_to_revenue_section(sctx, label: str,
                                       customer_anchor: str = 'customer_count',
                                       arpu_anchor: str = 'arpu_value',
                                       anchor_canalyst_row: int = None) -> dict:
    """Quarterly revenue = avg(BoP+EoP customers) Ã— ARPU_LTM / 4 / 1_000_000.

    Both customer count and ARPU LTM are in RAW units (customers as integers, ARPU
    in $ per customer). Divide by 1M to express revenue in $M.

    Args:
        customer_anchor: name of anchor in sctx['anchor_rows'] for customer count row
        arpu_anchor: name of anchor in sctx['anchor_rows'] for ARPU value row
        anchor_canalyst_row: optional Canalyst row for reported revenue (cross-check)
    """
    ws = sctx['ws_build']
    can_ws = sctx['can_ws']
    fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    ALL_QTR_COLS = sctx['cols']['ALL_QTR_COLS']

    # Resolve anchor rows from upstream sections (via sctx['anchor_rows']).
    customer_row = sctx.get('anchor_rows', {}).get(customer_anchor)
    arpu_row     = sctx.get('anchor_rows', {}).get(arpu_anchor)
    if not customer_row or not arpu_row:
        raise ValueError(
            f"customers_arpu_to_revenue_section requires anchors '{customer_anchor}' and "
            f"'{arpu_anchor}' set by upstream sections. Got anchor_rows="
            f"{sctx.get('anchor_rows', {})}"
        )

    r = sctx['current_row']
    r = _write_section_header(sctx, r, label)
    r += 1

    row_avg     = r       # Avg customers (BoP+EoP)/2
    row_revenue = r + 1   # Quarterly rev = Avg Ã— ARPU_LTM / 4 / 1M
    row_yoy     = r + 2   # Y/Y revenue growth
    row_anchor  = r + 3   # Canalyst reported revenue (for cross-check)

    ws.cell(row_avg, 1).value     = 'Avg customers (BoP+EoP)/2'
    ws.cell(row_revenue, 1).value = 'Quarterly revenue ($M) = Avg customers Ã— ARPU LTM / 4 / 1M'
    ws.cell(row_revenue, 1).font = fonts['FONT_BOLD']
    ws.cell(row_yoy, 1).value     = '  Y/Y revenue growth'
    ws.cell(row_anchor, 1).value  = '  Canalyst reported revenue ($M) -- anchor'

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        pl = get_column_letter(c - 1)
        # Avg customers â€” first hist col fallback to 95% of value (proxy BoP)
        if c == min(ALL_QTR_COLS):
            ws.cell(row_avg, c).value = f"={cl}{customer_row}*0.95"
        else:
            ws.cell(row_avg, c).value = f"=({pl}{customer_row}+{cl}{customer_row})/2"
        ws.cell(row_avg, c).number_format = '#,##0'
        # Quarterly revenue ($M) = (avg customers raw) Ã— (ARPU LTM in $) / 4 / 1_000_000
        # ARPU LTM is annualized â€” divide by 4 for quarterly contribution.
        # Result expressed in $M (divide by 1M).
        ws.cell(row_revenue, c).value = f"={cl}{row_avg}*{cl}{arpu_row}/4/1000000"
        ws.cell(row_revenue, c).number_format = '#,##0.0;(#,##0.0)'
        # Y/Y formula
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws.cell(row_yoy, c).value = f"=IFERROR({cl}{row_revenue}/{p4}{row_revenue}-1,\"\")"
            ws.cell(row_yoy, c).number_format = '0.0%'

    # Anchor: load Canalyst reported revenue at hist cols
    if anchor_canalyst_row:
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(anchor_canalyst_row, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws.cell(row_anchor, tpl_col).value = v
                ws.cell(row_anchor, tpl_col).number_format = '#,##0.0'
                ws.cell(row_anchor, tpl_col).font = fonts['FONT_LINK']

    return {'last_row': row_anchor, 'anchor_rows': {'quarterly_revenue': row_revenue}}


# =================================================================
# SECTION: kpi_display_section
# =================================================================

def kpi_display_section(sctx, label: str, items: list[dict]) -> dict:
    """Generic informational KPI display rows. No forecast â€” just hist values from Canalyst.

    items: list of dicts:
        - label (str): row name
        - canalyst_row (int): Canalyst source row
        - format (str, optional): cell format, default '#,##0'
    """
    ws = sctx['ws_build']
    can_ws = sctx['can_ws']
    fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, label)
    r += 1

    for item in items:
        ws.cell(r, 1).value = item['label']
        fmt = item.get('format', '#,##0')
        can_row = item['canalyst_row']
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            v = can_ws.cell(can_row, can_col).value
            if isinstance(v, (int, float)):
                ws.cell(r, tpl_col).value = v
                ws.cell(r, tpl_col).number_format = fmt
                ws.cell(r, tpl_col).font = fonts['FONT_LINK']
        r += 1

    return {'last_row': r - 1, 'anchor_rows': {}}


# =================================================================
# SECTION: cost_pcts_section â€” sector-standard
# =================================================================

def cost_pcts_section(sctx, **kwargs) -> dict:
    """COGS/S&M/R&D/G&A/SBC/D&A/CapEx % rows.
    Hist: pulled from Model tab links (=Model!{cl}{model_row}).
    Forecast: pulled from config.build cost % curves.
    Generic â€” no per-ticker logic; works for any SaaS ticker."""
    ws = sctx['ws_build']
    config = sctx['config']
    fonts = sctx['fonts']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    fcst_periods = sctx['fcst_periods']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, 'COST % OF REVENUE ASSUMPTIONS (FORECAST INPUTS)')

    # Standard Model row references for each cost line (sector-standard for SaaS)
    rows_def = [
        ('COGS % of revenue (= Model r27)',   27, 'cogs_pct_of_rev',  (0.105, 0.095)),
        ('S&M % of revenue (= Model r41)',    41, 'sm_pct_of_rev',    (0.49,  0.40)),
        ('R&D % of revenue (= Model r51)',    51, 'rd_pct_of_rev',    (0.25,  0.22)),
        ('G&A % of revenue (= Model r56)',    56, 'ga_pct_of_rev',    (0.11,  0.08)),
        ('SBC % of revenue (= Model r162)',  162, 'sbc_pct_of_rev',   (0.14,  0.11)),
        ('D&A % of revenue (= Model r64)',    64, 'da_pct_of_rev',    (0.011, 0.011)),
        ('CapEx % of revenue (= Model r215)',215, 'capex_pct_of_rev', (0.018, 0.014)),
    ]
    for label, model_row, curve_field, defaults in rows_def:
        ws.cell(r, 1).value = label
        # Hist: link from Model
        for tpl_col in TPL_QTR_COLS_HIST:
            cl = get_column_letter(tpl_col)
            ws.cell(r, tpl_col).value = f"=Model!{cl}{model_row}"
            ws.cell(r, tpl_col).number_format = '0.0%'
        # Forecast: from config
        curve = getattr(config.build, curve_field, {})
        if curve:
            fcst_list = _curve_as_list(curve, fcst_periods,
                                       default_curve_fn=lambda i, d=defaults: _slowing(d[0], d[1], len(fcst_periods))[i])
        else:
            fcst_list = _slowing(defaults[0], defaults[1], len(fcst_periods))
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            ws.cell(r, tpl_col).value = fcst_list[i]
            ws.cell(r, tpl_col).number_format = '0.0%'
            ws.cell(r, tpl_col).font = fonts['FONT_INPUT']
        r += 1

    return {'last_row': r - 1, 'anchor_rows': {}}


# =================================================================
# SECTION: bs_days_section â€” sector-standard
# =================================================================

def bs_days_section(sctx, ar_days_default: tuple = (40.0, 40.0),
                    ap_days_default: tuple = (30.0, 30.0),
                    accrued_days_default: tuple = (60.0, 60.0),
                    prepaid_pct_default: tuple = (0.05, 0.05),
                    defrev_days_default: tuple = (100.0, 100.0)) -> dict:
    """AR / AP / Accrued / Prepaid / DefRev days.
    Hist: computed from Model BS rows Ã— days_per_period / Model revenue.
    Forecast: from config.build BS days curves or defaults."""
    ws = sctx['ws_build']
    config = sctx['config']
    fonts = sctx['fonts']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    fcst_periods = sctx['fcst_periods']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, 'BALANCE SHEET DRIVERS (FORECAST INPUTS)')

    bs_rows = [
        ('AR days (DSO)',                'ar_days',           ar_days_default,    'ar'),
        ('AP days',                       'ap_days',           ap_days_default,    'ap'),
        ('Accrued days',                  'accrued_days',      accrued_days_default,'accrued'),
        ('Prepaid % of revenue (annualized)', 'prepaid_pct_of_rev', prepaid_pct_default, 'prepaid'),
        ('Deferred revenue days',         'defrev_days',       defrev_days_default,'defrev'),
    ]
    for label, curve_field, defaults, kind in bs_rows:
        ws.cell(r, 1).value = label
        # Hist: link from Model with days/revenue formula
        for tpl_col in TPL_QTR_COLS_HIST:
            cl = get_column_letter(tpl_col)
            if kind == 'ar':
                ws.cell(r, tpl_col).value = f"=IFERROR(Model!{cl}262*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
                ws.cell(r, tpl_col).number_format = '0.0'
            elif kind == 'ap':
                ws.cell(r, tpl_col).value = f"=IFERROR(Model!{cl}275*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
                ws.cell(r, tpl_col).number_format = '0.0'
            elif kind == 'accrued':
                ws.cell(r, tpl_col).value = f"=IFERROR(Model!{cl}276*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
                ws.cell(r, tpl_col).number_format = '0.0'
            elif kind == 'prepaid':
                ws.cell(r, tpl_col).value = f"=IFERROR(Model!{cl}264/(Model!{cl}232*4),0)"
                ws.cell(r, tpl_col).number_format = '0.0%'
            elif kind == 'defrev':
                ws.cell(r, tpl_col).value = f"=IFERROR(Model!{cl}279*(Model!{cl}2-Model!{cl}1+1)/Model!{cl}232,0)"
                ws.cell(r, tpl_col).number_format = '0.0'
        # Forecast
        curve = getattr(config.build, curve_field, {})
        if curve:
            fcst_list = _curve_as_list(curve, fcst_periods,
                                       default_curve_fn=lambda i, d=defaults: _slowing(d[0], d[1], len(fcst_periods))[i])
        else:
            fcst_list = _slowing(defaults[0], defaults[1], len(fcst_periods))
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            ws.cell(r, tpl_col).value = fcst_list[i]
            ws.cell(r, tpl_col).number_format = '0.0%' if kind == 'prepaid' else '0.0'
            ws.cell(r, tpl_col).font = fonts['FONT_INPUT']
        r += 1

    return {'last_row': r - 1, 'anchor_rows': {}}


# =================================================================
# SECTION: capital_alloc_section â€” sector-standard
# =================================================================

def capital_alloc_section(sctx, **kwargs) -> dict:
    """Buyback / Tax / Yield / Option exercises rows."""
    ws = sctx['ws_build']
    config = sctx['config']
    fonts = sctx['fonts']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    fcst_periods = sctx['fcst_periods']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, 'CAPITAL ALLOCATION & OTHER')

    rows = [
        ('Share buyback ($M/qtr)',     'buyback_per_qtr',     None,        '#,##0.0;(#,##0.0)'),
        ('Effective tax rate',          'effective_tax_rate',  (0.22, 0.22), '0.0%'),
    ]
    for label, curve_field, defaults, num_format in rows:
        ws.cell(r, 1).value = label
        # Buyback hist: =-Model!{cl}329
        if curve_field == 'buyback_per_qtr':
            for tpl_col in TPL_QTR_COLS_HIST:
                cl = get_column_letter(tpl_col)
                ws.cell(r, tpl_col).value = f"=-Model!{cl}329"
                ws.cell(r, tpl_col).number_format = num_format
        # Tax rate hist: use FIRST forecast curve value as constant hist rate (mgmt's
        # stated non-GAAP tax rate is typically constant across years; matches forecast start).
        # Without this, Model r124 hist references empty Build r53 cells → 0% tax → inflated Adj NI.
        if curve_field == 'effective_tax_rate':
            curve_for_first = getattr(config.build, curve_field, {})
            first_rate = next(iter(curve_for_first.values()), defaults[0] if defaults else 0.15)
            for tpl_col in TPL_QTR_COLS_HIST:
                ws.cell(r, tpl_col).value = first_rate
                ws.cell(r, tpl_col).number_format = num_format
        # Forecast
        curve = getattr(config.build, curve_field, {})
        if curve:
            if defaults:
                fcst_list = _curve_as_list(curve, fcst_periods,
                                           default_curve_fn=lambda i, d=defaults: _slowing(d[0], d[1], len(fcst_periods))[i])
            else:
                fcst_list = [curve.get(p, 0.0) for p in fcst_periods]
        else:
            fcst_list = _slowing(defaults[0], defaults[1], len(fcst_periods)) if defaults else [0.0] * len(fcst_periods)
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            ws.cell(r, tpl_col).value = fcst_list[i]
            ws.cell(r, tpl_col).number_format = num_format
            ws.cell(r, tpl_col).font = fonts['FONT_INPUT']
        r += 1

    # Yield on cash + Option exercises â€” placeholders (rows 64, 65 in legacy layout)
    for label in ['Yield on cash (% per quarter)', 'Option exercise proceeds ($M/qtr)']:
        ws.cell(r, 1).value = label
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            ws.cell(r, tpl_col).value = 0.01 if 'Yield' in label else 10
            ws.cell(r, tpl_col).number_format = '0.00%' if 'Yield' in label else '#,##0.0;(#,##0.0)'
            ws.cell(r, tpl_col).font = fonts['FONT_INPUT']
        r += 1

    return {'last_row': r - 1, 'anchor_rows': {}}


# =================================================================
# SECTION: fcf_margin_section â€” sector-standard
# =================================================================

def fcf_margin_section(sctx, mgmt_note: str = '', **kwargs) -> dict:
    """Adj FCF margin row + optional mgmt note row.
    Hist: from Canalyst (sector module knows the row). Forecast: config.build.fcf_margin curve."""
    ws = sctx['ws_build']
    config = sctx['config']
    can_ws = sctx['can_ws']
    fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    fcst_periods = sctx['fcst_periods']

    r = sctx['current_row']
    r = _write_section_header(sctx, r, 'ADJUSTED FCF MARGIN')

    ws.cell(r, 1).value = 'Adj FCF margin (% of revenue)'
    ws.cell(r, 1).font = fonts['FONT_BOLD']

    # Hist: from Canalyst FCF margin row (sector-standard: MNDY = r408; configurable via sector_inputs)
    fcf_can_row = config.build.sector_inputs.get('canalyst_rows', {}).get('fcf_margin', 408)
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(fcf_can_row, can_col).value
        if isinstance(v, (int, float)):
            ws.cell(r, tpl_col).value = v
            ws.cell(r, tpl_col).number_format = '0.0%'
            ws.cell(r, tpl_col).font = fonts['FONT_INPUT']

    # Forecast
    fcf_curve = config.build.fcf_margin
    if fcf_curve:
        fcst_list = _curve_as_list(fcf_curve, fcst_periods,
                                   default_curve_fn=lambda i: _slowing(0.20, 0.30, len(fcst_periods))[i])
    else:
        fcst_list = _slowing(0.20, 0.30, len(fcst_periods))
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws.cell(r, tpl_col).value = fcst_list[i]
        ws.cell(r, tpl_col).number_format = '0.0%'
        ws.cell(r, tpl_col).font = fonts['FONT_INPUT']

    r += 1
    if mgmt_note:
        ws.cell(r, 1).value = f"  Note: {mgmt_note}"
        ws.cell(r, 1).font = fonts.get('FONT_LINK', fonts['FONT_INPUT'])
        r += 1

    return {'last_row': r - 1, 'anchor_rows': {}}


# =================================================================
# SECTION: consumption_revenue_bridge_section (SNOW / consumption-SaaS pattern)
# =================================================================

def consumption_revenue_bridge_section(sctx, label: str,
                                       customer_anchor: str,
                                       nrr_curve: dict,
                                       new_cust_annual_rev_curve: dict,
                                       anchor_canalyst_row: int,
                                       nrr_canalyst_row: int = None) -> dict:
    """TOTAL revenue via NRR bridge (consumption SaaS, per CP1-agreed decomposition):

      quarterly_rev_t = rev_{t-4} x NRR_t  +  (net adds over trailing yr) x new-cust AOV / 4

    Existing-base expansion is captured by blended NRR applied to prior-year same-quarter
    revenue; new-logo contribution = trailing-year net customer adds x avg annualized revenue
    per new customer. Calibrate nrr_curve + new_cust_annual_rev_curve so the aggregate lands at
    the mgmt guide + archetype half-beat. Hist = Canalyst total revenue (anchor_canalyst_row).

    Args:
      customer_anchor: anchor name (sctx['anchor_rows']) for the EoP customer-count row
      nrr_curve: dict[period -> blended NRR] (e.g. 1.23 -> 1.18)
      new_cust_annual_rev_curve: dict[period -> avg annualized $M revenue per net-new customer]
      anchor_canalyst_row: Canalyst total-revenue row (hist load + cross-check)
    """
    ws = sctx['ws_build']; can_ws = sctx['can_ws']; fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    fcst_periods = sctx['fcst_periods']

    cust_row = sctx.get('anchor_rows', {}).get(customer_anchor)
    if not cust_row:
        raise ValueError(f"consumption_revenue_bridge_section requires anchor '{customer_anchor}'")

    r = sctx['current_row']
    r = _write_section_header(sctx, r, label)
    r += 1
    row_nrr   = r        # blended NRR (input)
    row_aov   = r + 1    # new-customer annualized rev ($M) (input)
    row_rev   = r + 2    # Quarterly revenue ($M) =  <- scanner anchor (BUILD_ROW_MAP['revenue'])
    row_yoy   = r + 3
    row_anchor= r + 4    # Canalyst reported total revenue (cross-check)

    ws.cell(row_nrr, 1).value = '  Net revenue retention (blended, input)'
    ws.cell(row_aov, 1).value = '  New-customer annualized rev ($M/cust, input)'
    ws.cell(row_rev, 1).value = 'Quarterly revenue ($M) = prior-yr x NRR + new-logo adds'
    ws.cell(row_rev, 1).font = fonts['FONT_BOLD']
    ws.cell(row_yoy, 1).value = '  Y/Y revenue growth'
    ws.cell(row_anchor, 1).value = '  Canalyst reported total revenue ($M) -- anchor'

    nrr_list = _curve_as_list(nrr_curve, fcst_periods, default_curve_fn=lambda i: 1.20)
    aov_list = _curve_as_list(new_cust_annual_rev_curve, fcst_periods, default_curve_fn=lambda i: 0.10)

    # Hist: load Canalyst total revenue into row_rev + anchor; reported NRR into row_nrr;
    # computed Y/Y into row_yoy; IMPLIED historical new-customer AOV into row_aov (validates
    # the forecast bridge inputs against history + gives R1 coverage at the latest hist Q).
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        cl = get_column_letter(tpl_col)
        v = can_ws.cell(anchor_canalyst_row, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws.cell(row_rev, tpl_col).value = v
            ws.cell(row_rev, tpl_col).number_format = '#,##0.0'
            ws.cell(row_rev, tpl_col).font = fonts['FONT_LINK']
            ws.cell(row_anchor, tpl_col).value = v
            ws.cell(row_anchor, tpl_col).number_format = '#,##0.0'
            ws.cell(row_anchor, tpl_col).font = fonts['FONT_LINK']
        # Reported NRR (hist) from Canalyst
        if nrr_canalyst_row:
            nrr_v = can_ws.cell(nrr_canalyst_row, can_col).value
            if isinstance(nrr_v, (int, float)) and nrr_v != 0:
                ws.cell(row_nrr, tpl_col).value = nrr_v
                ws.cell(row_nrr, tpl_col).number_format = '0.0%'
                ws.cell(row_nrr, tpl_col).font = fonts['FONT_LINK']
        # Hist Y/Y + implied historical new-customer AOV (formula refs prior-yr rev/cust)
        if tpl_col - 4 >= min(TPL_QTR_COLS_HIST):
            p4 = get_column_letter(tpl_col - 4)
            ws.cell(row_yoy, tpl_col).value = f"=IFERROR({cl}{row_rev}/{p4}{row_rev}-1,\"\")"
            ws.cell(row_yoy, tpl_col).number_format = '0.0%'
            # implied AOV = (rev_t - rev_{t-4} x NRR_t) x 4 / trailing-yr net adds
            ws.cell(row_aov, tpl_col).value = (
                f"=IFERROR(({cl}{row_rev}-{p4}{row_rev}*{cl}{row_nrr})*4/"
                f"({cl}{cust_row}-{p4}{cust_row}),\"\")"
            )
            ws.cell(row_aov, tpl_col).number_format = '#,##0.000'

    # Forecast: NRR bridge
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col); pl = get_column_letter(tpl_col - 1)
        p4 = get_column_letter(tpl_col - 4)   # prior-year same quarter
        p4c = get_column_letter(tpl_col - 4)
        ws.cell(row_nrr, tpl_col).value = nrr_list[i]
        ws.cell(row_nrr, tpl_col).number_format = '0.0%'
        ws.cell(row_nrr, tpl_col).font = fonts['FONT_INPUT']
        ws.cell(row_aov, tpl_col).value = aov_list[i]
        ws.cell(row_aov, tpl_col).number_format = '#,##0.000'
        ws.cell(row_aov, tpl_col).font = fonts['FONT_INPUT']
        # rev_t = rev_{t-4} x NRR_t + (customers_t - customers_{t-4}) x AOV_t / 4
        ws.cell(row_rev, tpl_col).value = (
            f"={p4}{row_rev}*{cl}{row_nrr}"
            f"+({cl}{cust_row}-{p4c}{cust_row})*{cl}{row_aov}/4"
        )
        ws.cell(row_rev, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        if tpl_col - 4 >= 11:
            ws.cell(row_yoy, tpl_col).value = f"=IFERROR({cl}{row_rev}/{p4}{row_rev}-1,\"\")"
            ws.cell(row_yoy, tpl_col).number_format = '0.0%'

    return {'last_row': row_anchor, 'anchor_rows': {'quarterly_revenue': row_rev}}


# =================================================================
# SECTION: arr_to_revenue_section (Total-ARR driven, DBNR + net-new-logo)
# =================================================================

def arr_to_revenue_section(sctx, label: str,
                           arr_canalyst_row: int,
                           dbnr_anchor: str,
                           dbnr_curve: dict,
                           net_new_logo_arr_curve: dict,
                           arr_latest_quarter_override: float = None,
                           anchor_canalyst_row: int = None) -> dict:
    """TOTAL-ARR driven revenue build (the canonical SaaS ARR mechanic):

      EoP ARR_t  = ARR_{t-4} x DBNR_t  +  net-new-logo ARR_t          (forecast)
      Avg ARR_t  = (BoP ARR + EoP ARR) / 2                            (BoP = prior-period EoP)
      Revenue_t  = Avg ARR_t x days_in_period / 365

    Existing-base expansion + contraction is captured by the LTM dollar-based net retention
    rate applied to prior-YEAR same-quarter ARR (DBNR is an LTM metric, hence the t-4 base);
    new-logo land is the net-new-logo ARR input curve. Calibrate dbnr_curve +
    net_new_logo_arr_curve so EoP-ARR growth tracks the guide/cons trajectory + archetype
    half-beat (per [[feedback-track-record-before-tune]]).

    Hist: EoP Total ARR loaded from Canalyst arr_canalyst_row (e.g. Implied ARR r229).
    Some Canalyst panels lag the LATEST reported quarter's ARR (1-2 weeks to backfill); supply
    `arr_latest_quarter_override` (sourced from the press release / guide) to fill that one cell
    so the forecast chain's first BoP is continuous.

    Args:
      arr_canalyst_row: Canalyst row carrying EoP Total ARR ($M).
      dbnr_anchor: anchor name (sctx['anchor_rows']) of the DBNR row rendered by an upstream
                   ndr_section (forecast DBNR is READ from there, so the input lives in one place).
      dbnr_curve: dict[period -> DBNR] used ONLY as the hist/forecast fallback if the anchor is
                  absent (kept for self-containment + audit visibility).
      net_new_logo_arr_curve: dict[period -> net-new-logo ARR ($M added in the quarter)].
      arr_latest_quarter_override: optional $M EoP ARR for the latest hist col if Canalyst is blank.
      anchor_canalyst_row: Canalyst total-revenue row (hist load into the revenue row + cross-check).
    """
    ws = sctx['ws_build']; can_ws = sctx['can_ws']; fonts = sctx['fonts']
    CAN_QTR_COLS_HIST = sctx['cols']['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = sctx['cols']['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = sctx['cols']['TPL_QTR_COLS_FCST']
    ALL_QTR_COLS = sctx['cols']['ALL_QTR_COLS']
    fcst_periods = sctx['fcst_periods']

    # Resolve the DBNR row rendered upstream (so forecast DBNR is read from one place).
    dbnr_row = sctx.get('anchor_rows', {}).get(dbnr_anchor)

    r = sctx['current_row']
    r = _write_section_header(sctx, r, label)
    r += 1
    row_arr     = r        # EoP Total ARR ($M)
    row_arr_yy  = r + 1    # Y/Y ARR growth
    row_newlogo = r + 2    # net-new-logo ARR ($M, input)
    row_bop     = r + 3    # BoP Total ARR ($M) = prior EoP
    row_avg     = r + 4    # Avg ARR ($M) = (BoP+EoP)/2
    row_days    = r + 5    # Days in period
    row_rev     = r + 6    # Quarterly revenue ($M) =   <- scanner anchor for BUILD_ROW_MAP['revenue']
    row_rev_yy  = r + 7    # Y/Y revenue growth
    row_anchor  = r + 8    # Canalyst reported total revenue (cross-check)

    ws.cell(row_arr, 1).value     = 'EoP Total ARR ($M)'
    ws.cell(row_arr, 1).font = fonts['FONT_BOLD']
    ws.cell(row_arr_yy, 1).value  = '  Y/Y ARR growth'
    ws.cell(row_newlogo, 1).value = '  Net-new-logo ARR ($M/qtr, input)'
    ws.cell(row_bop, 1).value     = 'BoP Total ARR ($M)'
    ws.cell(row_avg, 1).value     = 'Avg ARR ($M) = (BoP + EoP) / 2'
    ws.cell(row_days, 1).value    = 'Days in period'
    ws.cell(row_rev, 1).value     = 'Quarterly revenue ($M) = Avg ARR x days/365'
    ws.cell(row_rev, 1).font = fonts['FONT_BOLD']
    ws.cell(row_rev_yy, 1).value  = '  Y/Y revenue growth'
    ws.cell(row_anchor, 1).value  = '  Canalyst reported total revenue ($M) -- anchor'

    dbnr_list = _curve_as_list(dbnr_curve, fcst_periods, default_curve_fn=lambda i: 1.15)
    newlogo_list = _curve_as_list(net_new_logo_arr_curve, fcst_periods, default_curve_fn=lambda i: 0.0)

    # Hist: EoP ARR from Canalyst + latest-quarter override; revenue + anchor from Canalyst.
    n_hist = len(CAN_QTR_COLS_HIST)
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        cl = get_column_letter(tpl_col)
        is_latest = (i == n_hist - 1)
        arr_v = can_ws.cell(arr_canalyst_row, can_col).value
        if isinstance(arr_v, (int, float)) and arr_v != 0:
            ws.cell(row_arr, tpl_col).value = arr_v
            ws.cell(row_arr, tpl_col).number_format = '#,##0.0'
            ws.cell(row_arr, tpl_col).font = fonts['FONT_LINK']
        elif is_latest and arr_latest_quarter_override is not None:
            ws.cell(row_arr, tpl_col).value = arr_latest_quarter_override
            ws.cell(row_arr, tpl_col).number_format = '#,##0.0'
            ws.cell(row_arr, tpl_col).font = fonts['FONT_INPUT']
            from openpyxl.comments import Comment
            ws.cell(row_arr, tpl_col).comment = Comment(
                f'Latest-quarter EoP ARR override (Canalyst r{arr_canalyst_row} blank for this period; '
                f'sourced from press release / guide).', 'GTLB-build')
        # Revenue (hist) from Canalyst total revenue + anchor cross-check
        if anchor_canalyst_row:
            rv = can_ws.cell(anchor_canalyst_row, can_col).value
            if isinstance(rv, (int, float)) and rv != 0:
                ws.cell(row_rev, tpl_col).value = rv
                ws.cell(row_rev, tpl_col).number_format = '#,##0.0'
                ws.cell(row_rev, tpl_col).font = fonts['FONT_LINK']
                ws.cell(row_anchor, tpl_col).value = rv
                ws.cell(row_anchor, tpl_col).number_format = '#,##0.0'
                ws.cell(row_anchor, tpl_col).font = fonts['FONT_LINK']

    # Hist Y/Y ARR + revenue growth (formula)
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        if c - 4 >= min(ALL_QTR_COLS):
            p4 = get_column_letter(c - 4)
            ws.cell(row_arr_yy, c).value = f"=IFERROR({cl}{row_arr}/{p4}{row_arr}-1,\"\")"
            ws.cell(row_arr_yy, c).number_format = '0.0%'
            ws.cell(row_rev_yy, c).value = f"=IFERROR({cl}{row_rev}/{p4}{row_rev}-1,\"\")"
            ws.cell(row_rev_yy, c).number_format = '0.0%'

    # Forecast: EoP ARR = ARR_{t-4} x DBNR_t + net-new-logo_t; revenue = avg ARR x days/365.
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col); pl = get_column_letter(tpl_col - 1)
        p4 = get_column_letter(tpl_col - 4)
        # net-new-logo input
        ws.cell(row_newlogo, tpl_col).value = newlogo_list[i]
        ws.cell(row_newlogo, tpl_col).number_format = '#,##0.0'
        ws.cell(row_newlogo, tpl_col).font = fonts['FONT_INPUT']
        # EoP ARR: reference the upstream DBNR row if available, else write the curve value inline.
        if dbnr_row:
            dbnr_ref = f"{cl}{dbnr_row}"
        else:
            # fallback: write DBNR as an inline literal (still references prior-yr ARR + new-logo)
            dbnr_ref = str(dbnr_list[i])
        ws.cell(row_arr, tpl_col).value = (
            f"={p4}{row_arr}*{dbnr_ref}+{cl}{row_newlogo}"
        )
        ws.cell(row_arr, tpl_col).number_format = '#,##0.0'
        ws.cell(row_arr, tpl_col).font = fonts['FONT_FORECAST'] if 'FONT_FORECAST' in fonts else fonts['FONT_INPUT']

    # BoP / Avg / Days / Revenue formulas for ALL cols (hist + forecast)
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c); pl = get_column_letter(c - 1)
        if c == min(ALL_QTR_COLS):
            ws.cell(row_bop, c).value = f"={cl}{row_arr}*0.95"   # proxy BoP for first col
        else:
            ws.cell(row_bop, c).value = f"={pl}{row_arr}"
        ws.cell(row_bop, c).number_format = '#,##0.0'
        ws.cell(row_avg, c).value = f"=({cl}{row_bop}+{cl}{row_arr})/2"
        ws.cell(row_avg, c).number_format = '#,##0.0'
        ws.cell(row_days, c).value = f"=Model!{cl}2-Model!{cl}1+1"
        ws.cell(row_days, c).number_format = '0'

    # Revenue row: HIST keeps the Canalyst reported value (already written above); FORECAST
    # = Avg ARR x days/365. Only write the formula for forecast cols (leave hist as the link).
    for tpl_col in TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        ws.cell(row_rev, tpl_col).value = f"={cl}{row_avg}*{cl}{row_days}/365"
        ws.cell(row_rev, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        ws.cell(row_rev, tpl_col).font = fonts['FONT_FORECAST'] if 'FONT_FORECAST' in fonts else fonts['FONT_INPUT']

    return {'last_row': row_anchor, 'anchor_rows': {'quarterly_revenue': row_rev, 'total_arr': row_arr}}


# =================================================================
# SECTION_REGISTRY â€” name â†’ function
# =================================================================

SECTION_REGISTRY = {
    'cohort_kpis_section': cohort_kpis_section,
    'ndr_section': ndr_section,
    'arpu_direct_section': arpu_direct_section,
    'customers_arpu_to_revenue_section': customers_arpu_to_revenue_section,
    'consumption_revenue_bridge_section': consumption_revenue_bridge_section,
    'arr_to_revenue_section': arr_to_revenue_section,
    'kpi_display_section': kpi_display_section,
    'cost_pcts_section': cost_pcts_section,
    'bs_days_section': bs_days_section,
    'capital_alloc_section': capital_alloc_section,
    'fcf_margin_section': fcf_margin_section,
}

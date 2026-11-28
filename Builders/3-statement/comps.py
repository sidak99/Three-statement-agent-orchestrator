"""Comps tab construction (opt-in, per decision #13).

Sector-agnostic — operates on `config.comps.peer_data` populated by the orchestrator's
Stage 4b VA scrape. Follows `comps-analysis/SKILL.md` conventions:
  - Times New Roman 11pt data, 12pt headers
  - Dark blue #1F4E79 + light blue #D9E1F2 + light grey #F2F2F2 + white palette
  - 5 operating metrics + 5 valuation metrics
  - Statistics block per metric: Max, 75th, Median, 25th, Min
  - Formulas over hardcodes — every margin/multiple is =cell/cell

Visual style is DISTINCT from the Model tab's Arial 8 + semantic blue/red/green/orange
palette, because Comps is a different analytical product.
"""
from __future__ import annotations
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


# Comps-specific styling (per comps-analysis SKILL)
COMPS_FONT_TITLE        = Font(name='Times New Roman', size=14, bold=True, color='1F4E79')
COMPS_FONT_SECTION      = Font(name='Times New Roman', size=12, bold=True, color='FFFFFF')
COMPS_FONT_COLHEADER    = Font(name='Times New Roman', size=11, bold=True, color='000000')
COMPS_FONT_DATA_FORMULA = Font(name='Times New Roman', size=11, color='000000')
COMPS_FONT_DATA_INPUT   = Font(name='Times New Roman', size=11, color='0000FF')
COMPS_FONT_STAT_LABEL   = Font(name='Times New Roman', size=11, bold=True, color='000000')

COMPS_FILL_SECTION   = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')
COMPS_FILL_COLHEAD   = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
COMPS_FILL_STATS     = PatternFill(start_color='F2F2F2', end_color='F2F2F2', fill_type='solid')


# Operating metrics -- label uses {cur} placeholder resolved per ticker at render time.
OP_METRICS_SPEC = {
    'revenue':           ('Revenue (LTM, {cur}M)',  '#,##0',  False),
    'revenue_growth_yy': ('Revenue Y/Y growth',     '0.0%',   True),
    'gross_margin':      ('Gross margin',            '0.0%',   True),
    'ebitda_margin':     ('Adj EBITDA margin',       '0.0%',   True),
    'fcf_margin':        ('FCF margin',              '0.0%',   True),
}

# Valuation metrics -- multiples are NTM (next-twelve-months / 1-year forward).
# Mkt Cap and EV are spot (current), not period-based.
VAL_METRICS_SPEC = {
    'market_cap':       ('Market Cap ({cur}M)',       '#,##0',  False),
    'enterprise_value': ('Enterprise Value ({cur}M)', '#,##0',  False),
    'ev_revenue':       ('EV / NTM Revenue',          '0.0"x"', False),
    'ev_ebitda':        ('EV / NTM Adj EBITDA',       '0.0"x"', False),
    'pe_ratio':         ('NTM P/E',                   '0.0"x"', False),
}


# Currency code -> display token for header labels.
_CURRENCY_TOKEN = {
    'USD': '$',
    'EUR': '€',     # euro sign
    'GBP': '£',
    'JPY': '¥',
    'CHF': 'CHF ',
    'CAD': 'C$',
    'AUD': 'A$',
    'SEK': 'SEK ',
    'NOK': 'NOK ',
    'DKK': 'DKK ',
}


def build_comps_tab(out_wb, config):
    """Construct the Comps tab if config.comps.enabled. No-op otherwise.

    Layout:
      Row 1: Title — "<Focal ticker> + peers Comparable Company Analysis"
      Row 2: Peer ticker list
      Row 3: "As of <date> | All figures in USD millions except per-share + ratios"
      Row 5: Section banner — "Operating Statistics"
      Row 6: Column headers (Company | metric_1 | ... | metric_N)
      Row 7..7+N: Focal ticker (row 7), then peers
      Row blank
      Row stats: Max, 75th, Median, 25th, Min
      Row blank
      Row: Section banner — "Valuation Multiples"
      ... same pattern ...
    """
    if not config.comps.enabled:
        return None

    if 'Comps' in out_wb.sheetnames:
        del out_wb['Comps']
    # Insert Comps tab AFTER the existing Methodology / Scenarios / etc. Put it last for now.
    ws = out_wb.create_sheet('Comps')

    focal = config.identity.ticker
    peers = list(config.comps.peers)
    all_companies = [focal] + peers
    op_keys = config.comps.operating_metrics or list(OP_METRICS_SPEC.keys())
    val_keys = config.comps.valuation_metrics or list(VAL_METRICS_SPEC.keys())

    # Currency token for header labels -- e.g. '$' for USD, '€' for EUR, 'CHF ' for CHF
    cur_code = (config.identity.reporting_currency or 'USD').upper()
    cur_tok = _CURRENCY_TOKEN.get(cur_code, f'{cur_code} ')

    # ----- Header rows 1-3 -----
    ws.cell(1, 1).value = f"{config.identity.company_name} ({focal}) and peers — Comparable Company Analysis"
    ws.cell(1, 1).font = COMPS_FONT_TITLE
    ws.merge_cells(start_row=1, start_column=1, end_row=1,
                    end_column=1 + max(len(op_keys), len(val_keys)))

    ws.cell(2, 1).value = "Peers: " + " • ".join(peers) if peers else "Peers: (none configured)"
    ws.cell(2, 1).font = Font(name='Times New Roman', size=10, italic=True, color='595959')

    snapshot = config.consensus.snapshot_date or 'N/A'
    ws.cell(3, 1).value = (
        f"As of {snapshot} | All figures in {config.identity.reporting_currency} millions "
        f"except per-share amounts and ratios"
    )
    ws.cell(3, 1).font = Font(name='Times New Roman', size=10, italic=True, color='595959')

    # ----- Helper to write one section (operating or valuation) -----
    def _write_section(start_row, section_label, metric_keys, metrics_spec):
        # Section banner row
        ws.cell(start_row, 1).value = section_label
        ws.cell(start_row, 1).font = COMPS_FONT_SECTION
        for c in range(1, 2 + len(metric_keys)):
            ws.cell(start_row, c).fill = COMPS_FILL_SECTION
        ws.cell(start_row, 1).fill = COMPS_FILL_SECTION

        # Column headers row
        hr = start_row + 1
        ws.cell(hr, 1).value = 'Company'
        ws.cell(hr, 1).font = COMPS_FONT_COLHEADER
        ws.cell(hr, 1).fill = COMPS_FILL_COLHEAD
        ws.cell(hr, 1).alignment = Alignment(horizontal='left')
        for i, mk in enumerate(metric_keys):
            c = 2 + i
            ws.cell(hr, c).value = metrics_spec[mk][0].format(cur=cur_tok)
            ws.cell(hr, c).font = COMPS_FONT_COLHEADER
            ws.cell(hr, c).fill = COMPS_FILL_COLHEAD
            ws.cell(hr, c).alignment = Alignment(horizontal='center')

        # Data rows — one per company
        for i, company in enumerate(all_companies):
            r = hr + 1 + i
            ws.cell(r, 1).value = company
            ws.cell(r, 1).font = COMPS_FONT_DATA_FORMULA
            for j, mk in enumerate(metric_keys):
                c = 2 + j
                v = config.comps.peer_data.get((company, mk))
                if v is None:
                    ws.cell(r, c).value = None  # leave blank if no data
                elif metrics_spec[mk][2]:  # is_pct
                    ws.cell(r, c).value = v
                    ws.cell(r, c).number_format = metrics_spec[mk][1]
                    ws.cell(r, c).font = COMPS_FONT_DATA_INPUT
                else:
                    ws.cell(r, c).value = v
                    ws.cell(r, c).number_format = metrics_spec[mk][1]
                    ws.cell(r, c).font = COMPS_FONT_DATA_INPUT
                ws.cell(r, c).alignment = Alignment(horizontal='center')

        # Blank row, then statistics block (Max / 75th / Median / 25th / Min)
        data_first_row = hr + 1
        data_last_row = hr + len(all_companies)
        stats_start = data_last_row + 2

        # Skip statistics for non-comparable metrics (size-only like Revenue, MktCap, EV)
        # Per comps-analysis SKILL: columns that DON'T need statistics: Revenue, EBITDA, MktCap, EV, NI
        non_stat_keys = {'revenue', 'market_cap', 'enterprise_value'}

        stat_labels = [('Maximum',   'MAX'),
                       ('75th %',    'QUARTILE_3'),
                       ('Median',    'MEDIAN'),
                       ('25th %',    'QUARTILE_1'),
                       ('Minimum',   'MIN')]
        for si, (label, fn) in enumerate(stat_labels):
            r = stats_start + si
            ws.cell(r, 1).value = label
            ws.cell(r, 1).font = COMPS_FONT_STAT_LABEL
            ws.cell(r, 1).fill = COMPS_FILL_STATS
            for j, mk in enumerate(metric_keys):
                c = 2 + j
                col_letter = get_column_letter(c)
                rng = f"{col_letter}{data_first_row}:{col_letter}{data_last_row}"
                if mk in non_stat_keys:
                    ws.cell(r, c).value = None
                else:
                    if fn == 'MAX':
                        ws.cell(r, c).value = f"=IFERROR(MAX({rng}),\"\")"
                    elif fn == 'QUARTILE_3':
                        ws.cell(r, c).value = f"=IFERROR(QUARTILE({rng},3),\"\")"
                    elif fn == 'MEDIAN':
                        ws.cell(r, c).value = f"=IFERROR(MEDIAN({rng}),\"\")"
                    elif fn == 'QUARTILE_1':
                        ws.cell(r, c).value = f"=IFERROR(QUARTILE({rng},1),\"\")"
                    elif fn == 'MIN':
                        ws.cell(r, c).value = f"=IFERROR(MIN({rng}),\"\")"
                    ws.cell(r, c).number_format = metrics_spec[mk][1]
                    ws.cell(r, c).font = COMPS_FONT_DATA_FORMULA
                ws.cell(r, c).fill = COMPS_FILL_STATS
                ws.cell(r, c).alignment = Alignment(horizontal='center')

        return stats_start + len(stat_labels)  # next available row

    # ----- Operating section starts at row 5 -----
    next_row = _write_section(5, 'Operating Statistics & Financial Metrics',
                              op_keys, OP_METRICS_SPEC)

    # ----- Valuation section -----
    next_row = _write_section(next_row + 2, 'Valuation Multiples',
                              val_keys, VAL_METRICS_SPEC)

    # Column widths
    ws.column_dimensions['A'].width = 24
    for c in range(2, 2 + max(len(op_keys), len(val_keys))):
        ws.column_dimensions[get_column_letter(c)].width = 18

    # Freeze panes at B7 (lock column A + the title/subtitle/banner rows)
    ws.freeze_panes = 'B7'

    return ws

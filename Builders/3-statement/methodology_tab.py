"""Methodology tab generator -- inserts into output workbook at Step 7.

Auto-built from CONFIG fields:
  - DCF rationale_notes
  - Scenarios.bull/base/bear descriptions
  - Channel/Brand/Geography/Ecommerce KPI notes
  - Guidance source_press_releases
  - Consensus snapshot_date + broker_panel_note

Sections (single tab, vertical scroll):
  1. Guidance ladder (3 horizons: current FY, mgmt commentary, LT framework)
  2. Driver decomposition (revenue formula + each line item -> driver)
  3. Bull/Base/Bear scenarios with named drivers + assumption_overrides
  4. Sanity check log (passes/fails from audit + assumption_sanity_check)
  5. Sources (press releases, transcripts, VA snapshot date)

Output: new "Methodology" tab in the .xlsx, positioned after Scenarios tab.
"""
from __future__ import annotations
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


HEADER_FILL = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')
SUBSECTION_FILL = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
FONT_TITLE = Font(name='Calibri', size=16, bold=True, color='FFFFFF')
FONT_SECTION = Font(name='Calibri', size=14, bold=True, color='FFFFFF')
FONT_SUBSECTION = Font(name='Calibri', size=11, bold=True, color='1F4E79')
FONT_BODY = Font(name='Calibri', size=10)
FONT_BODY_BOLD = Font(name='Calibri', size=10, bold=True)
FONT_NOTE = Font(name='Calibri', size=9, italic=True, color='808080')


def _add_section_header(ws, row, text, level=1):
    """Add a section header. Level 1 = main, 2 = subsection."""
    cell = ws.cell(row, 1)
    cell.value = text
    if level == 1:
        cell.font = FONT_SECTION
        cell.fill = HEADER_FILL
        for c in range(2, 8):
            ws.cell(row, c).fill = HEADER_FILL
    else:
        cell.font = FONT_SUBSECTION
        cell.fill = SUBSECTION_FILL
    return row + 1


def _add_body(ws, row, text, bold=False, indent=0):
    cell = ws.cell(row, 1 + indent)
    cell.value = text
    cell.font = FONT_BODY_BOLD if bold else FONT_BODY
    cell.alignment = Alignment(wrap_text=True, vertical='top')
    return row + 1


def _add_kv(ws, row, key, value, indent=0):
    ws.cell(row, 1 + indent).value = key
    ws.cell(row, 1 + indent).font = FONT_BODY_BOLD
    ws.cell(row, 2 + indent).value = value
    ws.cell(row, 2 + indent).font = FONT_BODY
    ws.cell(row, 2 + indent).alignment = Alignment(wrap_text=True, vertical='top')
    return row + 1


def build_methodology_tab(out_wb, config):
    """Build the Methodology tab in the output workbook.

    Position: after Scenarios tab (index 5 typically).
    """
    if 'Methodology' in out_wb.sheetnames:
        del out_wb['Methodology']
    ws = out_wb.create_sheet('Methodology')

    # Column widths
    ws.column_dimensions['A'].width = 35
    ws.column_dimensions['B'].width = 90
    for c in range(3, 10):
        ws.column_dimensions[get_column_letter(c)].width = 12

    # Title row
    ws.cell(1, 1).value = f"{config.identity.company_name} ({config.identity.ticker}) -- Methodology Brief"
    ws.cell(1, 1).font = FONT_TITLE
    ws.cell(1, 1).fill = HEADER_FILL
    for c in range(2, 8):
        ws.cell(1, c).fill = HEADER_FILL

    row = 3

    # ============================================================
    # 1. Guidance Ladder
    # ============================================================
    row = _add_section_header(ws, row, '1. Guidance Ladder (3 horizons)')
    row += 1
    row = _add_section_header(ws, row, 'Near (current FY guide)', level=2)
    # Pull guidance from CONFIG.guidance.values
    g = config.guidance.values
    fy_plus_1_col = 'BM'  # default for quarterly tickers; PUIG uses BK
    # Detect FY+1 col by checking which has values
    for try_col in ['BM', 'BK', 'BL']:
        if any(k[1] == try_col for k in g.keys()):
            fy_plus_1_col = try_col
            break

    guide_metrics = [
        ('Revenue', 'revenue'),
        ('Adj EBITDA $', 'adj_ebitda'),
        ('Adj EBITDA margin', 'adj_ebitda_margin'),
        ('Adj op income', 'adj_op_income'),
        ('Adj FCF', 'adj_fcf'),
    ]
    for label, mkey in guide_metrics:
        lo = g.get((mkey, fy_plus_1_col, 'low'))
        hi = g.get((mkey, fy_plus_1_col, 'high'))
        mid = g.get((mkey, fy_plus_1_col, 'mid'))
        if lo is None and hi is None and mid is None: continue
        if mid is not None:
            val_str = f"~{mid:.2f}" if abs(mid) < 1 else f"~{mid:,.0f}"
        elif lo is not None and hi is not None:
            if abs(lo) < 1:
                val_str = f"{lo*100:.1f}-{hi*100:.1f}%"
            else:
                val_str = f"{lo:,.0f}-{hi:,.0f}"
        else:
            val_str = f"{lo or hi}"
        row = _add_kv(ws, row, f"  {label}:", val_str)

    row += 1
    row = _add_section_header(ws, row, 'Medium (FY+2 to FY+3 framework)', level=2)
    row = _add_body(ws, row, '(Pull from Investor Day decks + mgmt commentary on the call. See sources.)', indent=0)

    row += 1
    row = _add_section_header(ws, row, 'Long (FY+5 onwards steady state)', level=2)
    if config.dcf:
        row = _add_kv(ws, row, '  Terminal FCF margin:', f'{config.dcf.terminal_fcf_margin*100:.1f}%')
        row = _add_kv(ws, row, '  Terminal SBC margin:', f'{config.dcf.terminal_sbc_margin*100:.1f}%')
        row = _add_kv(ws, row, '  Perp growth:', f'{config.dcf.perp_growth_rate*100:.2f}%')

    row += 2

    # ============================================================
    # 2. Driver Decomposition
    # ============================================================
    row = _add_section_header(ws, row, '2. Driver Decomposition')
    row += 1
    row = _add_body(ws, row, 'Each forecast line item should be driven by a named operating driver, not an arbitrary assumption.')
    row += 1

    # Channel/Brand/Geography segments
    if config.brand_segments:
        row = _add_section_header(ws, row, 'Brand segments', level=2)
        for seg in config.brand_segments:
            row = _add_kv(ws, row, f'  {seg.name}:', seg.notes or '(no notes)')
        row += 1

    if config.channel_segments:
        row = _add_section_header(ws, row, 'Channel segments', level=2)
        for seg in config.channel_segments:
            row = _add_kv(ws, row, f'  {seg.name}:', seg.notes or '(no notes)')
        row += 1

    if config.geography_segments:
        row = _add_section_header(ws, row, 'Geography segments', level=2)
        for seg in config.geography_segments:
            row = _add_kv(ws, row, f'  {seg.name}:', seg.notes or '(no notes)')
        row += 1

    if config.ecommerce_kpis is not None and config.ecommerce_kpis.notes:
        row = _add_section_header(ws, row, 'E-commerce KPI notes', level=2)
        for n in config.ecommerce_kpis.notes:
            row = _add_body(ws, row, f"  - {n}")
        row += 1

    row += 1

    # ============================================================
    # 3. Bull / Base / Bear Scenarios
    # ============================================================
    row = _add_section_header(ws, row, '3. Bull / Base / Bear Scenarios')
    row += 1
    if config.scenarios:
        for case_name, case in [('Bull', config.scenarios.bull),
                                 ('Base', config.scenarios.base),
                                 ('Bear', config.scenarios.bear)]:
            row = _add_section_header(ws, row, f'{case_name}: {case.name}', level=2)
            row = _add_body(ws, row, case.description, indent=0)
            if case.assumption_overrides:
                row = _add_body(ws, row, f'Overrides {len(case.assumption_overrides)} forecast curves:', bold=True, indent=0)
                for curve_name in case.assumption_overrides:
                    row = _add_body(ws, row, f"  - {curve_name}", indent=0)
            row += 1
    row += 1

    # ============================================================
    # 4. Sanity Check Log
    # ============================================================
    row = _add_section_header(ws, row, '4. Sanity Check Framework')
    row += 1
    row = _add_body(ws, row, 'Run after every build (zero failures required):')
    row = _add_body(ws, row, '  - audit_model_build_wiring.py (wiring + required-row coverage)')
    row = _add_body(ws, row, '  - assumption_sanity_check_generic.py (forecast vs guide + hist range)')
    row += 1

    # ============================================================
    # 5. Sources
    # ============================================================
    row = _add_section_header(ws, row, '5. Sources')
    row += 1
    row = _add_section_header(ws, row, 'Press releases / IR materials', level=2)
    for url in config.guidance.source_press_releases:
        row = _add_body(ws, row, f'  - {url}', indent=0)
    row += 1

    row = _add_section_header(ws, row, 'Consensus snapshot', level=2)
    if config.consensus.source:
        row = _add_kv(ws, row, '  Consensus provider:', config.consensus.source)
        ws.cell(row - 1, 2).data_type = 's'
    row = _add_kv(ws, row, '  Snapshot date:', config.consensus.snapshot_date or '(none)')
    row = _add_kv(ws, row, '  Schedules pulled:', ', '.join(config.consensus.schedules) or '(none)')
    row = _add_kv(ws, row, '  Broker panel note:', config.consensus.broker_panel_note or '(none)')
    row += 1

    # DCF rationale
    if config.dcf and config.dcf.rationale_notes:
        row = _add_section_header(ws, row, 'DCF rationale', level=2)
        for note in config.dcf.rationale_notes:
            row = _add_body(ws, row, f'  - {note}', indent=0)

    ws.freeze_panes = 'A3'
    return ws


if __name__ == '__main__':
    import sys
    sys.path.insert(0, r'C:\Users\SidSingh\Alt-Data\Builders\3-statement')
    sys.path.insert(0, r'C:\Users\SidSingh\Alt-Data\Builders\3-statement\config_examples')
    import importlib
    ticker = sys.argv[1].upper() if len(sys.argv) > 1 else 'ONON'
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    from openpyxl import load_workbook
    out_path = str(cfg.identity.output_path)
    wb = load_workbook(out_path)
    build_methodology_tab(wb, cfg)
    wb.save(out_path)
    print(f"Methodology tab built and saved into {out_path}")

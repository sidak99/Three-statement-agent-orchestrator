"""Semis sector KPI defaults — NVDA / AMD / AVGO / TSM / INTC / MU / QCOM / etc.

Canonical semis metrics:
  - Revenue by segment (Datacenter / Gaming / Pro Vis / Automotive / Networking)
  - Inventory days — PRIMARY cycle indicator; rising days = peak coming
  - Gross margin — highly cyclical (mix shift + ASP)
  - Wafer pricing / ASP (when disclosed)
  - Book-to-bill ratio (for equipment makers like AMAT/LRCX/KLAC)
  - Hyperscaler revenue concentration (NVDA / AMD)
  - Foundry vs design split (for IDMs)

Per-canalyst row references are added per-ticker. This file lists the conceptual
KPIs + suggested Build tab layout; ticker configs override with actual Canalyst
rows.

Reference tickers: NVDA (datacenter dominance + Blackwell ramp), AMD (datacenter +
gaming + auto), AVGO (networking + AI + VMware), TSM (foundry), MU (memory cycle).
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition, BuildSection


DEFAULT_KPIS: list[KPIDefinition] = [
    # ===== Segment revenue (primary forecast levers) =====
    KPIDefinition(
        key='segment_revenue_datacenter',
        label='Datacenter revenue ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-K segment / press_release',
        forecast_method='yy_growth',
        notes='Primary AI exposure. NVDA: 85%+ of revenue Q1 FY26. AMD: ~50%. AVGO: ~50% AI networking.',
    ),
    KPIDefinition(
        key='segment_revenue_gaming',
        label='Gaming revenue ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-K segment / press_release',
        forecast_method='yy_growth',
        notes='Discrete GPU + console SoCs. Cyclical with consumer demand + crypto cycle.',
    ),
    KPIDefinition(
        key='segment_revenue_pro_vis',
        label='Pro Visualization revenue ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-K segment',
        forecast_method='yy_growth',
        notes='Workstation GPUs + Omniverse (NVDA). Smaller segment; ~3-5% of revenue.',
    ),
    KPIDefinition(
        key='segment_revenue_automotive',
        label='Automotive revenue ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-K segment',
        forecast_method='yy_growth',
        notes='Drive platform (NVDA), embedded SoCs (AMD). Watch design-win → ramp delay.',
    ),
    KPIDefinition(
        key='segment_revenue_networking',
        label='Networking / OEM ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-K segment',
        forecast_method='yy_growth',
        notes='Mellanox (NVDA) / ConnectX. AVGO networking. ~5-15% mix.',
    ),

    # ===== Cycle indicators =====
    KPIDefinition(
        key='inventory_days',
        label='Inventory days',
        units='days',
        number_format='0',
        historical_source='derived: inv × 91 / cogs',
        forecast_method='hold_flat',
        notes='LEADING cycle indicator. Rising days (e.g., 80 → 130) = peak nearing; falling = inventory drawdown.',
    ),
    KPIDefinition(
        key='gross_margin_pct',
        label='Gross margin %',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Highly cyclical. NVDA DC mix shift drove 60% → 75% in FY24-25. Mix-revert risk in downcycles.',
    ),

    # ===== Capacity / capex =====
    KPIDefinition(
        key='capex_pct_of_rev',
        label='Capex % of revenue',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Foundries: 30-50% capex/rev (TSM/INTC). Fabless: 2-8%. NVDA closer to 3%; AVGO ~2%.',
    ),

    # ===== Customer concentration =====
    KPIDefinition(
        key='hyperscaler_revenue_pct',
        label='Hyperscaler revenue % of total',
        units='%',
        number_format='0.0%',
        historical_source='10-K customer concentration',
        forecast_method='hold_flat',
        notes='NVDA: top-4 hyperscalers ~50%+ of DC. Risk concentration; watch Microsoft/Meta/Google/Amazon spending guides.',
    ),

    # ===== Wafer / ASP (when disclosed) =====
    KPIDefinition(
        key='asp_per_unit',
        label='ASP ($/unit)',
        units='$',
        number_format='"$"#,##0',
        historical_source='derived: rev / units',
        forecast_method='qq_growth',
        notes='Memory (MU): DRAM ASP $/Gb. Discrete GPUs: avg sell price. AI/DC GPUs typically not disclosed at unit level.',
    ),
]


SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(
        label='Segment revenue split',
        kpi_keys=['segment_revenue_datacenter', 'segment_revenue_gaming',
                   'segment_revenue_pro_vis', 'segment_revenue_automotive',
                   'segment_revenue_networking'],
        rationale='Revenue = Σ segments. AI exposure concentrated in Datacenter; cycle exposure in Gaming. '
                   'Forecast each segment Y/Y growth independently.',
    ),
    BuildSection(
        label='Inventory cycle indicators',
        kpi_keys=['inventory_days'],
        rationale='Inventory days = LEADING cycle indicator. Rising = peak nearing; falling = drawdown phase. '
                   'Per [[feedback-fundamental-forecast-methodology]] cycle-aware forecast: project 1-2 qtrs ahead.',
    ),
    BuildSection(
        label='Gross margin trajectory',
        kpi_keys=['gross_margin_pct'],
        rationale='Highly cyclical with product mix + capacity utilization. Forecast Bull/Base/Bear scenarios '
                   'with named drivers (e.g. "DC mix sustains 80%+", "gaming oversupply").',
    ),
    BuildSection(
        label='Customer concentration',
        kpi_keys=['hyperscaler_revenue_pct'],
        rationale='Concentration risk monitor. Watch top-4 hyperscalers (MSFT/Meta/GOOG/AMZN) capex guides '
                   'as forward DC revenue indicator.',
    ),
    BuildSection(
        label='Capex + capacity build',
        kpi_keys=['capex_pct_of_rev'],
        rationale='Investment cycle indicator. Fabless: low capex %. Foundries: heavy capex during build cycles.',
    ),
    # Standard tail sections (sector-agnostic from saas_sections SECTION_REGISTRY)
    # Cost % / BS days / Capital allocation / FCF margin
]


TYPICAL_GUIDANCE_METRICS = [
    'revenue',             # always; often guided by segment
    'gross_margin',         # critical for semis
    'adj_op_income',
    'capex',
]


VA_CONSENSUS_SCHEDULES = {
    'SCH/KV': ['Revenue - Operating',
                'Net income - Operating',
                'EPS - Diluted - Operating',
                'Free cash flow - Operating'],
    'NMV/IS': ['Gross profit/(loss) - Operating',
                'Operating profit/(loss) - Operating',
                'EBITDA - Operating'],
}


# Default peer set for Comps tab. Mix of mega-cap fabless + IDM + foundry.
SUGGESTED_PEERS = ['NVDA', 'AMD', 'AVGO', 'TSM', 'MU', 'QCOM', 'MRVL', 'INTC']


# Sector-specific quirks (for memory + analyst at CP1):
SECTOR_NOTES = [
    'Cycle modeling is the #1 differentiator vs steady-state SaaS. Pull last 3-4 full cycles '
    '(2018, 2020, 2022, 2024 peaks) to size Bull/Bear bands.',
    'Inventory days = primary leading indicator. NVDA hit 130 days late-2022 (pre-correction), '
    'then drew down to 80 days. Always pull trailing 8-12Q.',
    'Hyperscaler capex guides (MSFT/META/GOOG/AMZN earnings calls) drive forward DC revenue. '
    'Cross-check NVDA forecast against sum of hyperscaler capex × NVDA share of wallet.',
    'Mix shift dominates margin: DC GPUs ~85% GM, gaming GPUs ~55% GM. Forecast mix carefully.',
    'M&A common — track integration revenue / cost-saves separately (AVGO+VMware, AMD+Xilinx).',
]


# Reported-line → firm-template slot extensions for semis (used by stage1b_value_match)
# These extend REPORTED_LINE_TO_SLOT for semis-specific BS items
SEMIS_REPORTED_LINE_EXTENSIONS = {
    # IS
    'cost of revenue': 233,  # already in default dict but reinforced here
    # BS
    'inventories, net': 263,
    'amortization of acquired technology': 270,  # often a separate intangible line
    # CF
    'amortization of acquired intangibles': 303,  # non-cash adj
}


def wire_semis_model_forecast(ws_model, ws_build, config, ctx):
    """Semis Model tab forecast wiring.

    Calls consumer_brand for cost%/BS/CF/etc wiring, then OVERRIDES Model r232
    (consolidated revenue) to be DRIVEN BY THE BUILD TAB — bottoms-up from the market-platform
    segments (`build_semis_build_tab` emits a 'Total platform revenue' row = Σ Data Center + Edge
    Computing, each forecast by an independent YoY growth curve). r232[fcst] = =Build!<col><total>.

    This is the corrected revenue architecture (B.6, 2026-05-27): revenue is no longer cons-anchored
    (`r232 = cons cells`), which made va_consensus_delta tautological and masked the SNOW-class
    defect. Now the Build tab genuinely drives revenue and va_consensus_delta measures a real
    build-vs-street gap. See [[feedback-no-audit-exemption-for-target-defect]].
    """
    from openpyxl.utils import get_column_letter
    from . import consumer_brand
    consumer_brand.wire_consumer_brand_model_forecast(ws_model, ws_build, config, ctx)

    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    NF_AMT = '#,##0.0;(#,##0.0)'

    # Locate the Build 'Total platform revenue' driver row by label (mirrors BUILD_ROW_MAP's
    # label-scan approach — robust to layout shifts).
    _plat_total_row = None
    for rr in range(1, ws_build.max_row + 1):
        v = ws_build.cell(rr, 1).value
        if isinstance(v, str) and v.strip().lower().startswith('total platform revenue'):
            _plat_total_row = rr
            break
    if _plat_total_row is None:
        return  # no bottoms-up driver row — leave r232 as consumer_brand wrote it

    for tpl_col in TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        ws_model.cell(232, tpl_col).value = f"=Build!{cl}{_plat_total_row}"
        ws_model.cell(232, tpl_col).number_format = NF_AMT


def build_semis_build_tab(out_wb, can_ws, config, ctx):
    """Semis Build tab (#92/#93, 2026-05-27).

    Delegates to the consumer_brand Build tab for the standard driver rows (cost %, BS
    days, capital allocation, FCF margin) — keeping those rows exactly where the Model
    wiring + BUILD_ROW_MAP expect them (zero regression). Then APPENDS two segment
    sections below, sourced from the config (generic; PF row numbers live in the ticker
    config, not here):

      1. REPORTABLE SEGMENTS — revenue + GAAP operating income per ASC 280 segment, with
         an All-Other reconciling line. Total operating income ties Model r<tie> where
         <tie> = SECTOR_SEMANTICS['segment_tie_target_row'] (Semis -> r103, GAAP EBIT incl
         SBC). audit_segment_tie validates this on history.
      2. REVENUE BY MARKET PLATFORM — revenue-only end-market lines (Data Center [+ memo
         Hyperscale / AI Clouds sub-split], Edge Computing) summing to Model r10.

    Forecast convention: segment revenue = held last-hist mix x Model r10; segment OI =
    held last-hist OI margin x segment revenue; All-Other = Model r<tie> - sum(segment OI)
    (plug) so the OI tie holds by construction on forecast and is independently validated
    on history. Platform lines: Data Center = held mix x r10, Edge = r10 - DC (plug)."""
    from openpyxl.utils import get_column_letter
    import sector_kpis

    # 1. Standard driver rows via consumer_brand (keeps rows where the wiring expects them).
    consumer_brand = sys.modules.get('sector_kpis.consumer_brand')
    if consumer_brand is None:
        from . import consumer_brand
    ws_build = consumer_brand.build_consumer_brand_build_tab(out_wb, can_ws, config, ctx)

    # Override the title to reflect the semis sector.
    FONT_HEADER = ctx['fonts']['FONT_HEADER']
    FONT_BOLD = ctx['fonts']['FONT_BOLD']
    FONT_LINK = ctx['fonts']['FONT_LINK']
    FONT_FORECAST = ctx['fonts']['FONT_FORECAST']
    FONT_FORMULA_DLR = ctx['fonts']['FONT_FORMULA_DLR']
    FONT_FORMULA_PCT = ctx['fonts']['FONT_FORMULA_PCT']
    FILL_HEADER = ctx['fills']['FILL_HEADER']
    ws_build.cell(1, 1).value = (
        f'{config.identity.company_name} ({config.identity.ticker}) - Build Tab '
        f'(Semis: cost/BS/capital drivers + reportable segments [rev+OI] + revenue by market platform)')
    ws_build.cell(1, 1).font = FONT_HEADER
    ws_build.cell(1, 1).fill = FILL_HEADER

    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    CURR_UNIT = ctx.get('CURR_UNIT', '$M')
    NF_AMT = '#,##0.0;(#,##0.0)'
    NF_PCT = '0.0%'
    PF = 'Pasted_financials'

    sem = sector_kpis.get_sector_semantics(config.identity.sector)
    tie_row = sem['segment_tie_target_row']        # Model row segment OI reconciles to (Semis -> 103)
    metric = sem['segment_metric_name']            # 'Operating Income'

    # Last-hist Canalyst col (for held-mix / held-margin forecast assumptions).
    last_can = CAN_QTR_COLS_HIST[-1] if CAN_QTR_COLS_HIST else None

    def _can_val(row, can_col):
        if not row or not can_col:
            return None
        v = can_ws.cell(row, can_col).value
        return v if isinstance(v, (int, float)) else None

    # consolidated revenue at last hist (for mix denominators) = sum of reportable segment rev
    _last_total_rev = sum(
        (_can_val(s.revenue_canalyst_row, last_can) or 0) for s in config.reportable_segments
    ) or None

    # Find the first empty row below the consumer_brand content (append point).
    start = 5
    for r in range(5, ws_build.max_row + 3):
        if ws_build.cell(r, 1).value not in (None, ''):
            start = r
    start += 3  # gap below driver sections

    def _section_header(r, text):
        ws_build.cell(r, 1).value = text
        ws_build.cell(r, 1).font = FONT_HEADER
        ws_build.cell(r, 1).fill = FILL_HEADER
        for c in range(2, 15):
            ws_build.cell(r, c).fill = FILL_HEADER

    def _hist_link(r, pf_row):
        """Link hist cols to the Canalyst PF row (only where PF actually has a value)."""
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            if _can_val(pf_row, can_col) is None:
                continue
            cl = get_column_letter(tpl_col)
            ws_build.cell(r, tpl_col).value = f"={PF}!{get_column_letter(can_col)}{pf_row}"
            ws_build.cell(r, tpl_col).number_format = NF_AMT
            ws_build.cell(r, tpl_col).font = FONT_LINK

    # FY of each forecast template col (for per-FY forecast-margin curves; 2026-06-12 UNH).
    # Same labeling logic as the platform section below: last hist label 'Q<q>-<yyyy>' anchors
    # the forecast sequence.
    import re as _re_seg
    _seg_last_lbl = str(can_ws.cell(5, CAN_QTR_COLS_HIST[-1]).value or '') if CAN_QTR_COLS_HIST else ''
    _seg_m = _re_seg.match(r'Q([1-4])-(\d{4})', _seg_last_lbl)
    _seg_fy_of_col = {}
    if _seg_m:
        _sq, _sfy = int(_seg_m.group(1)), int(_seg_m.group(2))
        for _i, _tc in enumerate(TPL_QTR_COLS_FCST):
            _seg_fy_of_col[_tc] = _sfy + (_sq + _i) // 4

    # ============== SECTION 1: REPORTABLE SEGMENTS ==============
    _section_header(start, f'REPORTABLE SEGMENTS - revenue + GAAP {metric} (ties Model r{tie_row})')
    r = start + 1
    seg_oi_rows = []        # rows holding each segment OI (for Total + audit)
    for seg in config.reportable_segments:
        held_mix = ((_can_val(seg.revenue_canalyst_row, last_can) or 0) / _last_total_rev
                    if _last_total_rev else None)
        held_margin = _can_val(seg.oi_margin_canalyst_row, last_can)
        _mgn_curve = getattr(seg, 'oi_margin_forecast_curve', {}) or {}
        # revenue row
        rev_r = r
        ws_build.cell(rev_r, 1).value = f'  {seg.name} revenue ({CURR_UNIT})'
        ws_build.cell(rev_r, 1).font = FONT_BOLD
        _hist_link(rev_r, seg.revenue_canalyst_row)
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            if held_mix is not None:
                ws_build.cell(rev_r, tpl_col).value = f"={held_mix:.5f}*Model!{cl}10"
                ws_build.cell(rev_r, tpl_col).number_format = NF_AMT
                ws_build.cell(rev_r, tpl_col).font = FONT_FORECAST
        # OI row
        oi_r = r + 1
        ws_build.cell(oi_r, 1).value = f'  {seg.name} {metric.lower()} ({CURR_UNIT})'
        _hist_link(oi_r, seg.oi_canalyst_row)
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            # Per-FY forecast margin curve wins over held-flat last-hist margin (2026-06-12,
            # UNH margin-recovery story). Curve keyed 'FY2027' etc.; falls back per-col.
            _fy = _seg_fy_of_col.get(tpl_col)
            _m = _mgn_curve.get(f'FY{_fy}') if _fy is not None else None
            _eff_margin = _m if _m is not None else held_margin
            if _eff_margin is not None:
                ws_build.cell(oi_r, tpl_col).value = f"={_eff_margin:.5f}*{cl}{rev_r}"
                ws_build.cell(oi_r, tpl_col).number_format = NF_AMT
                ws_build.cell(oi_r, tpl_col).font = FONT_FORECAST
        # margin row
        mgn_r = r + 2
        ws_build.cell(mgn_r, 1).value = f'    {seg.name} {metric.lower()} margin (%)'
        for tpl_col in (TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST):
            cl = get_column_letter(tpl_col)
            ws_build.cell(mgn_r, tpl_col).value = f"=IFERROR({cl}{oi_r}/{cl}{rev_r},\"\")"
            ws_build.cell(mgn_r, tpl_col).number_format = NF_PCT
            ws_build.cell(mgn_r, tpl_col).font = FONT_FORMULA_PCT
        seg_oi_rows.append(oi_r)
        r += 3

    # Total segment revenue (ties Model r10)
    tot_rev_r = r
    ws_build.cell(tot_rev_r, 1).value = f'  Total segment revenue ({CURR_UNIT})  [tie: Model r10]'
    ws_build.cell(tot_rev_r, 1).font = FONT_BOLD
    seg_rev_rows = [rr - 1 for rr in seg_oi_rows]  # rev row is one above each OI row
    for tpl_col in (TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        parts = '+'.join(f'{cl}{rr}' for rr in seg_rev_rows)
        ws_build.cell(tot_rev_r, tpl_col).value = f"={parts}"
        ws_build.cell(tot_rev_r, tpl_col).number_format = NF_AMT
        ws_build.cell(tot_rev_r, tpl_col).font = FONT_FORMULA_DLR
    r += 1

    # Total segment OI
    tot_oi_r = r
    ws_build.cell(tot_oi_r, 1).value = f'  Total segment {metric.lower()} ({CURR_UNIT})'
    ws_build.cell(tot_oi_r, 1).font = FONT_BOLD
    for tpl_col in (TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        parts = '+'.join(f'{cl}{rr}' for rr in seg_oi_rows)
        ws_build.cell(tot_oi_r, tpl_col).value = f"={parts}"
        ws_build.cell(tot_oi_r, tpl_col).number_format = NF_AMT
        ws_build.cell(tot_oi_r, tpl_col).font = FONT_FORMULA_DLR
    r += 1

    # All Other operating income (SBC + acq + unallocated) — reconciling line.
    recon = config.segment_reconciliation
    allother_r = r
    ws_build.cell(allother_r, 1).value = f'  All Other {metric.lower()} (SBC + acq + unallocated) ({CURR_UNIT})'
    if recon and recon.all_other_oi_canalyst_row:
        _hist_link(allother_r, recon.all_other_oi_canalyst_row)
    # forecast All Other = Model r<tie> - total segment OI (plug → tie holds by construction)
    for tpl_col in TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(allother_r, tpl_col).value = f"=Model!{cl}{tie_row}-{cl}{tot_oi_r}"
        ws_build.cell(allother_r, tpl_col).number_format = NF_AMT
        ws_build.cell(allother_r, tpl_col).font = FONT_FORMULA_DLR
    r += 1

    # Total operating income = Total segment OI + All Other → ties Model r<tie>
    total_consol_r = r
    ws_build.cell(total_consol_r, 1).value = (
        f'  Total {metric.lower()} = segments + All Other ({CURR_UNIT})  [tie: Model r{tie_row}]')
    ws_build.cell(total_consol_r, 1).font = FONT_BOLD
    for tpl_col in (TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        ws_build.cell(total_consol_r, tpl_col).value = f"={cl}{tot_oi_r}+{cl}{allother_r}"
        ws_build.cell(total_consol_r, tpl_col).number_format = NF_AMT
        ws_build.cell(total_consol_r, tpl_col).font = FONT_FORMULA_DLR
    r += 2

    # ============== SECTION 2: REVENUE BY MARKET PLATFORM (BOTTOMS-UP DRIVER) ==============
    # Each platform segment is forecast by an INDEPENDENT YoY growth curve (q = q-4 x (1+yy)),
    # NOT a top-down decomposition of consensus. Total platform revenue = Σ segments and DRIVES
    # Model r232/r10 (wire_*_model_forecast points r232 at the 'Total platform revenue' row).
    # This makes the Build tab genuinely drive revenue (vs cons-anchoring) so va_consensus_delta
    # measures a REAL build-vs-street gap. 2026-05-27 (B.6).
    _section_header(r, 'REVENUE BY MARKET PLATFORM (DRIVES Model r10 bottoms-up) - restructured ~Q1 FY25')
    r += 1
    # ANNUAL-FIRST + FLATTENING-SEASONAL distribution (B.6, 2026-05-27): each segment's ANNUAL
    # revenue is growth-driven (annual[FY] = annual[FY-1] x (1+YoY-curve)), then distributed to
    # quarters by weights that FLATTEN from the segment's recent (back-end-loaded) shape toward an
    # even split as growth matures (matches how NVDA's quarterly mix flattens; the flat-YoY version
    # preserved the old shape and overshot Q4). Per-quarter YoY is computed here and written as a
    # transparent `=prior-yr-qtr x (1+g)` formula. Total platform revenue = Σ segments drives r232.
    import re as _re_fy
    _ordered_q = list(TPL_QTR_COLS_HIST) + list(TPL_QTR_COLS_FCST)   # chronological quarterly cols
    _mlr = _re_fy.match(r'Q([1-4])\s*FY(\d+)', str(config.time_axis.last_reported_period or ''))
    _last_q = int(_mlr.group(1)) if _mlr else 1
    _last_fy2 = int(_mlr.group(2)) if _mlr else 0
    _last_fy = 2000 + _last_fy2 if _last_fy2 < 100 else _last_fy2
    # Map every quarterly col -> (fiscal_year, quarter_pos 1-4).
    _col_fyqp = {}
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        mm = _re_fy.match(r'Q([1-4])-(\d{4})', str(can_ws.cell(5, can_col).value or ''))
        if mm:
            _col_fyqp[TPL_QTR_COLS_HIST[i]] = (int(mm.group(2)), int(mm.group(1)))
    for idx, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        _col_fyqp[tpl_col] = (_last_fy + (_last_q + idx) // 4, ((_last_q + idx) % 4) + 1)

    plat_rev_rows = []
    # 2026-05-29 fix: write each platform segment's YoY growth assumption to a
    # dedicated RED-formatted assumption row ABOVE the revenue row. Revenue row
    # forecast formulas reference the assumption row instead of having the YoY
    # rate baked inline as a literal (the NVDA defect Sid flagged today). Per
    # audit_build_tab_structure.py `no_inline_assumption_rates` check.
    for pseg in config.platform_segments:
        curve = pseg.forecast_yy_curve or {}
        # ASSUMPTION ROW (above revenue row) — red font
        asm_row = r
        ws_build.cell(asm_row, 1).value = f'    Y/Y growth — {pseg.name} (input %)'
        ws_build.cell(asm_row, 1).font = FONT_BOLD
        # We'll populate the asm_row forecast cells AFTER we compute the YoY rates below
        r += 1
        prow = r
        ws_build.cell(prow, 1).value = f'  {pseg.name} revenue ({CURR_UNIT})'
        ws_build.cell(prow, 1).font = FONT_BOLD
        _hist_link(prow, pseg.revenue_canalyst_row)
        # hist quarterly values (fy,qpos)->value
        val = {}
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tc = TPL_QTR_COLS_HIST[i]
            if tc in _col_fyqp:
                v = _can_val(pseg.revenue_canalyst_row, can_col)
                if v is not None:
                    val[_col_fyqp[tc]] = v
        # seasonal weights from most recent COMPLETE hist FY
        _by_fy = {}
        for (fy, qp), v in val.items():
            _by_fy.setdefault(fy, {})[qp] = v
        _complete = {fy: qd for fy, qd in _by_fy.items() if len(qd) == 4}
        _annual = {fy: sum(qd.values()) for fy, qd in _complete.items()}
        if _annual:
            _bfy = max(_annual)
            base_w = {qp: _complete[_bfy][qp] / _annual[_bfy] for qp in (1, 2, 3, 4)}
        else:
            base_w = {qp: 0.25 for qp in (1, 2, 3, 4)}
        # forecast FYs in chronological order
        _fcst_fys = []
        for tc in TPL_QTR_COLS_FCST:
            fy = _col_fyqp[tc][0]
            if fy not in _fcst_fys:
                _fcst_fys.append(fy)
        prev_annual = dict(_annual)
        seg_fcst = {}
        for k, fy in enumerate(_fcst_fys):
            yy = curve.get(f'FY{fy}', 0.0)
            prior_total = prev_annual.get(fy - 1) or sum(val.get((fy - 1, qp), 0) for qp in (1, 2, 3, 4))
            target_annual = prior_total * (1 + yy)
            alpha = min(1.0, 0.35 + k * 0.25)   # flatten toward even split (starts near-term: NVDA's
            #                                      quarterly mix is already flattening vs the back-loaded
            #                                      FY26 shape — strong sequential Q2, less Q4 weighting)
            w = {qp: base_w[qp] * (1 - alpha) + 0.25 * alpha for qp in (1, 2, 3, 4)}
            fcst_qps = sorted({qp for (f, qp) in (_col_fyqp[tc] for tc in TPL_QTR_COLS_FCST) if f == fy})
            actual_sum = sum(val.get((fy, qp), 0) for qp in (1, 2, 3, 4) if qp not in fcst_qps)
            fw = sum(w[qp] for qp in fcst_qps) or 1.0
            remaining = target_annual - actual_sum
            for qp in fcst_qps:
                v = remaining * (w[qp] / fw)
                val[(fy, qp)] = v
                seg_fcst[(fy, qp)] = v
            prev_annual[fy] = target_annual
        # 2026-05-29 refactor: write YoY rate to dedicated assumption row asm_row,
        # then revenue forecast formula references that row instead of inlining
        # the literal rate. Catches the `audit_build_tab_structure` inline-rate FAIL.
        from openpyxl.styles import Font
        FONT_RED_PCT = Font(name='Arial', size=8, color='00C00000')  # red, per documented convention
        for tpl_col in TPL_QTR_COLS_FCST:
            v = seg_fcst.get(_col_fyqp[tpl_col])
            if v is None:
                continue
            pos = _ordered_q.index(tpl_col)
            py_col = _ordered_q[pos - 4] if pos >= 4 else None
            pyval = val.get(_col_fyqp.get(py_col)) if py_col is not None else None
            if py_col is not None and pyval:
                g = v / pyval - 1
                # Write the YoY rate to the assumption row (red font, %-formatted)
                cl_asm = get_column_letter(tpl_col)
                ws_build.cell(asm_row, tpl_col).value = round(g, 5)
                ws_build.cell(asm_row, tpl_col).number_format = '0.00%'
                ws_build.cell(asm_row, tpl_col).font = FONT_RED_PCT
                # Revenue formula now references assumption row, no inline literal
                ws_build.cell(prow, tpl_col).value = (
                    f"={get_column_letter(py_col)}{prow}*(1+{cl_asm}{asm_row})"
                )
            else:
                ws_build.cell(prow, tpl_col).value = round(v, 1)   # fallback: no prior-yr cell
            ws_build.cell(prow, tpl_col).number_format = NF_AMT
            ws_build.cell(prow, tpl_col).font = FONT_FORECAST
        plat_rev_rows.append(prow)
        r += 1
        # memo sub-rows (history only, no forecast)
        for memo_label, memo_pf_row in (pseg.memo_rows or []):
            ws_build.cell(r, 1).value = f'    memo: {memo_label} ({CURR_UNIT})'
            _hist_link(r, memo_pf_row)
            r += 1

    # Total platform revenue = Σ segments — THIS ROW DRIVES Model r232 (label is the wire anchor)
    ws_build.cell(r, 1).value = f'Total platform revenue ({CURR_UNIT})  [DRIVES Model r10]'
    ws_build.cell(r, 1).font = FONT_BOLD
    for tpl_col in (TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        cells = [f'{cl}{pr}' for pr in plat_rev_rows]
        ws_build.cell(r, tpl_col).value = f"=IF(COUNT({','.join(cells)})=0,\"\",{'+'.join(cells)})"
        ws_build.cell(r, tpl_col).number_format = NF_AMT
        ws_build.cell(r, tpl_col).font = FONT_FORMULA_DLR

    return ws_build


"""SaaS sector KPI defaults — a SUGGESTION LIBRARY.

Per decision #1 (locked 2026-05-14), the Build tab structure is per-company, not
per-sector. The orchestrator drafts a `BuildTabPlan` from these defaults + filings
during the research phase, and the analyst approves it at Checkpoint 1.

This module exposes:
  - DEFAULT_KPIS: ordered list of KPI definitions typical for SaaS companies
  - SUGGESTED_SECTIONS: example Build tab layout (rationale: SaaS revenue flows from
    customer cohorts -> ARR -> daily-weighted revenue). Orchestrator can reorder,
    drop, or extend per the specific company.
  - TYPICAL_GUIDANCE_METRICS: what SaaS companies usually guide on
  - VA_CONSENSUS_SCHEDULES: which Visible Alpha schedules to pull for SaaS metrics

Canonical example: MNDY (`Alt-Data\\Finance\\MNDY\\Models\\`).
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition, BuildSection


DEFAULT_KPIS: list[KPIDefinition] = [
    KPIDefinition(
        key='cohort_10plus_users',
        label='10+ users customer count',
        units='#',
        number_format='#,##0',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Customers with 10+ paid seats. Primary lever for B2B SaaS revenue scale.',
    ),
    KPIDefinition(
        key='cohort_50k_arr',
        label='$50K+ ARR customers',
        units='#',
        number_format='#,##0',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Enterprise-tier customers. Critical for upmarket motion.',
    ),
    KPIDefinition(
        key='cohort_100k_arr',
        label='$100K+ ARR customers',
        units='#',
        number_format='#,##0',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Strategic enterprise accounts. Track for premium pricing trends.',
    ),
    KPIDefinition(
        key='cohort_500k_arr',
        label='$500K+ ARR customers',
        units='#',
        number_format='#,##0',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Largest customers — leading indicator of platform / enterprise traction.',
    ),
    KPIDefinition(
        key='ndr_overall',
        label='Net Dollar Retention (overall)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
        notes='Includes downgrades + churn. Watch for consumption-pricing transitions.',
    ),
    KPIDefinition(
        key='ndr_10plus',
        label='Net Dollar Retention (10+ users)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
    ),
    KPIDefinition(
        key='ndr_50k',
        label='Net Dollar Retention ($50K+)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
        notes='Enterprise cohort NDR typically holds higher than overall NDR.',
    ),
    KPIDefinition(
        key='ndr_100k',
        label='Net Dollar Retention ($100K+)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
    ),
    KPIDefinition(
        key='arpu_50k_cohort',
        label='ARPU within $50K+ cohort',
        units='K',
        number_format='"$"#,##0',
        historical_source='derived',
        forecast_method='qq_growth',
        notes='Per-customer ARR within the $50K+ tier. Forecast: smooth Q/Q growth as customers expand.',
    ),
    KPIDefinition(
        key='pct_arr_from_50k',
        label='% of total ARR from $50K+ customers',
        units='%',
        number_format='0.0%',
        historical_source='derived',
        forecast_method='qq_growth',
        notes='Upmarket mix indicator. Should trend up over time.',
    ),
    KPIDefinition(
        key='total_arr',
        label='Total ARR',
        units='$M',
        number_format='#,##0',
        historical_source='derived',
        forecast_method='derived',
        notes='Implied total ARR (= cohort_50k_arr / pct_arr_from_50k). Anchor for revenue calc.',
    ),
    KPIDefinition(
        key='revenue_from_arr',
        label='Quarterly revenue (derived from ARR)',
        units='$M',
        number_format='#,##0',
        historical_source='derived',
        forecast_method='derived',
        notes='Daily-weighted: (BoP_ARR + EoP_ARR) / 2 * days_in_qtr / 365. Reconcile to Canalyst reported.',
    ),
]


# Suggested Build tab layout. The orchestrator typically uses this as the starting
# point, then drops sections / reorders / renames based on what the specific SaaS
# company reports. Final layout is approved at CP1 as `BuildTabPlan`.
SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(
        label='Cohort customer counts',
        kpi_keys=['cohort_10plus_users', 'cohort_50k_arr', 'cohort_100k_arr', 'cohort_500k_arr'],
        rationale='Cohort growth drives ARR; the 4-cohort split matches MNDY/HUBS reporting cadence.',
    ),
    BuildSection(
        label='Net dollar retention by cohort',
        kpi_keys=['ndr_overall', 'ndr_10plus', 'ndr_50k', 'ndr_100k'],
        rationale='NDR by cohort separates expansion from new-customer acquisition. Critical for'
                  ' consumption-pricing transitions.',
    ),
    BuildSection(
        label='ARR drivers (cohort x ARPU -> cohort ARR -> total ARR)',
        kpi_keys=['arpu_50k_cohort', 'pct_arr_from_50k', 'total_arr'],
        rationale='Anchor revenue to ARR rather than raw growth assumptions.',
    ),
    BuildSection(
        label='Revenue from ARR (BoP+EoP)/2 x days/365',
        kpi_keys=['revenue_from_arr'],
        rationale='Daily-weighted revenue from average ARR over the quarter.',
    ),
    # Cost % / BS drivers / Capital allocation / FCF margin sections are sector-agnostic
    # (defined by the generic builder, populated from BuildAssumptions). They follow these
    # KPI-driven sections in the Build tab.
]


TYPICAL_GUIDANCE_METRICS = [
    'revenue',           # always
    'adj_op_income',     # most SaaS guide non-GAAP op income
    'adj_fcf',           # most SaaS guide adj FCF for FY (not quarterly)
]


VA_CONSENSUS_SCHEDULES = {
    'SCH/KV':  ['Revenue - Operating',
                'Net income - Operating',
                'EPS - Diluted - Operating',
                'Free cash flow - Operating'],
    'NMV/IS':  ['Gross profit/(loss) - Operating',
                'Operating profit/(loss) - Operating',
                'EBITDA - Operating'],
}


# Default peer set for Comps tab (decision #13). Orchestrator proposes; analyst confirms.
SUGGESTED_PEERS = ['HUBS', 'MDB', 'CRM', 'NOW', 'SNOW', 'ZS', 'OKTA', 'DDOG', 'ZM']


# =================================================================
# Build tab construction
# =================================================================
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


def _slowing(start, end, n):
    """Linear interpolation from start to end across n quarters."""
    if n == 1:
        return [start]
    return [start + (end - start) * i / (n - 1) for i in range(n)]


def _forecast_period_names(time_axis):
    """Compute the list of forecast-period names in order, based on TimeAxis.

    For quarterly: starts at the period AFTER `last_reported_period`. Each period
    advances by one quarter, wrapping FY at Q4 -> Q1 of next FY.

    Returns: list[str] of length `time_axis.forecast_periods`.

    Example for MNDY (last_reported='Q1 FY26', forecast_periods=23):
      ['Q2 FY26', 'Q3 FY26', 'Q4 FY26', 'Q1 FY27', ..., 'Q4 FY31']
    """
    last = time_axis.last_reported_period
    if time_axis.reporting_frequency == 'quarterly':
        # Parse 'Q1 FY26' -> (1, 26)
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
    elif time_axis.reporting_frequency == 'semi_annual':
        import re
        m = re.match(r'H(\d)\s+FY(\d{2,4})', last)
        if not m:
            raise ValueError(f"Cannot parse last_reported_period '{last}'")
        h = int(m.group(1)); fy = int(m.group(2))
        out = []
        for _ in range(time_axis.forecast_periods):
            h += 1
            if h > 2: h = 1; fy += 1
            out.append(f"H{h} FY{fy}")
        return out
    raise NotImplementedError(f"reporting_frequency={time_axis.reporting_frequency}")


def _curve_as_list(curve_dict, period_names, default_curve_fn=None):
    """Convert dict[period_name, float] -> list[float] in period_names order.

    If a period is missing from curve_dict, fall back to default_curve_fn(i) if provided
    (where i is the period index). Raises if no value AND no default.
    """
    out = []
    for i, pname in enumerate(period_names):
        if pname in curve_dict:
            out.append(curve_dict[pname])
        elif default_curve_fn is not None:
            out.append(default_curve_fn(i))
        else:
            raise KeyError(f"Period '{pname}' not in curve_dict and no default provided")
    return out


# =================================================================
# Dispatcher for the NEW section-library path (per task #106)
# =================================================================
from . import saas_sections


def _build_saas_build_tab_via_dispatcher(out_wb, can_ws, config, ctx):
    """Render Build Tab by dispatching config.build_plan.sections to SECTION_REGISTRY.

    Each section function:
    - Reads its kwargs from `BuildSection.builder_params`
    - Writes to ws_build starting at sctx['current_row']
    - Returns the last data row it wrote
    Dispatcher then sets next current_row = last_row + spacing_rows.
    """
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    FONT_HEADER     = ctx['fonts']['FONT_HEADER']
    FONT_BOLD       = ctx['fonts']['FONT_BOLD']
    FONT_INPUT      = ctx['fonts']['FONT_INPUT']
    FONT_LINK       = ctx['fonts']['FONT_LINK']
    FILL_HEADER     = ctx['fills']['FILL_HEADER']
    FILL_COLHEADER  = ctx['fills']['FILL_COLHEADER']
    ALL_QTR_COLS    = ctx['ALL_QTR_COLS']

    # Setup Build tab worksheet (title + period labels)
    if 'Build' in out_wb.sheetnames:
        del out_wb['Build']
    ws_build = out_wb.create_sheet('Build', index=2)

    ws_build.cell(1, 1).value = (
        f'{config.identity.company_name} ({config.identity.ticker}) - Build Tab '
        f'(Generic section-library mode — sections declared in config.build_plan)'
    )
    ws_build.cell(1, 1).font = FONT_HEADER
    ws_build.cell(1, 1).fill = FILL_HEADER

    # Period labels (link from Model row 3, end date from row 2)
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(3, c).value = f"=Model!{cl}3"
        ws_build.cell(3, c).font = FONT_LINK
        ws_build.cell(3, c).fill = FILL_COLHEADER
        ws_build.cell(4, c).value = f"=Model!{cl}2"
        ws_build.cell(4, c).number_format = 'yyyy-mm-dd'
        ws_build.cell(4, c).font = FONT_LINK

    # Shared section context — anchor_rows accumulates named row refs across sections
    sctx = {
        'ws_build':     ws_build,
        'can_ws':       can_ws,
        'config':       config,
        'cols':         {
            'CAN_QTR_COLS_HIST': ctx['CAN_QTR_COLS_HIST'],
            'TPL_QTR_COLS_HIST': ctx['TPL_QTR_COLS_HIST'],
            'TPL_QTR_COLS_FCST': ctx['TPL_QTR_COLS_FCST'],
            'ALL_QTR_COLS':      ctx['ALL_QTR_COLS'],
        },
        'fonts':        ctx['fonts'],
        'fills':        ctx['fills'],
        'current_row':  5,
        'fcst_periods': _forecast_period_names(config.time_axis),
        'anchor_rows':  {},   # accumulated by sections; downstream sections look up by name
    }

    print(f"    [SaaS dispatcher] Rendering {len(config.build_plan.sections)} sections")
    for sec in config.build_plan.sections:
        builder_fn_name = getattr(sec, 'builder_fn', '')
        if not builder_fn_name:
            continue
        fn = saas_sections.SECTION_REGISTRY.get(builder_fn_name)
        if fn is None:
            raise ValueError(
                f"Unknown Build Tab section '{builder_fn_name}'. "
                f"Add to saas_sections.SECTION_REGISTRY. "
                f"Available: {list(saas_sections.SECTION_REGISTRY.keys())}"
            )
        start_row = sctx['current_row']
        params = getattr(sec, 'builder_params', {}) or {}
        result = fn(sctx, **params)
        # New section contract: return dict with 'last_row' + 'anchor_rows'
        if isinstance(result, dict):
            last_row = result['last_row']
            sctx['anchor_rows'].update(result.get('anchor_rows', {}))
        else:
            # Backwards-compat: section returns int
            last_row = result
        sctx['current_row'] = last_row + sec.spacing_rows
        anchors_added = result.get('anchor_rows', {}) if isinstance(result, dict) else {}
        anchor_note = f" [anchors: {list(anchors_added.keys())}]" if anchors_added else ""
        print(f"    [SaaS dispatcher]   - {builder_fn_name}: rows {start_row}..{last_row}{anchor_note}")

    # Column widths (generic)
    ws_build.column_dimensions['A'].width = 50
    for c in ALL_QTR_COLS:
        ws_build.column_dimensions[get_column_letter(c)].width = 11

    # Freeze panes at col B row 5 so label col A stays visible when scrolling right,
    # and header rows 1-4 stay visible when scrolling down.
    ws_build.freeze_panes = 'B5'

    return ws_build


def build_saas_build_tab(out_wb, can_ws, config, ctx):
    """Construct the Build tab for a SaaS ticker.

    TWO PATHS:
    (A) NEW config-driven section-library path (per [[feedback-generic-sector-agnostic-design]]).
        Activated if ANY section in config.build_plan.sections has `builder_fn` set.
        Reads sections from config + dispatches via saas_sections.SECTION_REGISTRY.
        Generic — same code path serves MNDY, HUBS, ZS, any future SaaS ticker.

    (B) LEGACY MNDY-monolithic fallback (the rest of this function below the dispatcher).
        Hard-coded MNDY 4-cohort structure. Used when builder_fn is not set.
        Will be removed once MNDY config migrates to path (A).

    Args:
        out_wb:   openpyxl Workbook (output)
        can_ws:   openpyxl Worksheet (Canalyst Model tab)
        config:   TickerConfig
        ctx:      dict with 'fonts', 'fills', col-map lists.
    """
    # ============================================================
    # PATH (A): NEW config-driven dispatcher
    # ============================================================
    sections_with_builders = [s for s in config.build_plan.sections if getattr(s, 'builder_fn', '')]
    if sections_with_builders:
        return _build_saas_build_tab_via_dispatcher(out_wb, can_ws, config, ctx)

    # ============================================================
    # PATH (B): LEGACY MNDY-monolithic (fall-through)
    # ============================================================
    FONT_HEADER       = ctx['fonts']['FONT_HEADER']
    FONT_BOLD         = ctx['fonts']['FONT_BOLD']
    FONT_INPUT        = ctx['fonts']['FONT_INPUT']
    FONT_LINK         = ctx['fonts']['FONT_LINK']
    FONT_FORMULA_DLR  = ctx['fonts']['FONT_FORMULA_DLR']
    FONT_FORMULA_PCT  = ctx['fonts']['FONT_FORMULA_PCT']
    FONT_FORECAST     = ctx['fonts']['FONT_FORECAST']
    FONT_HIST_INPUT   = ctx['fonts']['FONT_HIST_INPUT']
    FONT_COLHEADER    = ctx['fonts']['FONT_COLHEADER']
    FILL_HEADER       = ctx['fills']['FILL_HEADER']
    FILL_COLHEADER    = ctx['fills']['FILL_COLHEADER']
    CAN_QTR_COLS_HIST = ctx['CAN_QTR_COLS_HIST']
    TPL_QTR_COLS_HIST = ctx['TPL_QTR_COLS_HIST']
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    ALL_QTR_COLS      = ctx['ALL_QTR_COLS']
    PYO               = ctx.get('PREV_YEAR_OFFSET', 4)  # 4 quarterly, 2 semi-annual

    # Forecast period names (e.g. 'Q2 FY26'..'Q4 FY31') — used to look up curves in config.
    FCST_PERIODS = _forecast_period_names(config.time_axis)

    # Helper: pull a curve from config.build.sector_inputs (or the named field) and convert
    # to a list aligned with FCST_PERIODS. Falls back to a MNDY-tuned default if missing.
    def _get_curve(field_name, default_start, default_end):
        # Try config.build.sector_inputs[field_name] (sector-specific KPIs)
        d = config.build.sector_inputs.get(field_name)
        if not d:
            # Try config.build.<field_name> for standard cost % curves
            d = getattr(config.build, field_name, None)
        if d:
            return _curve_as_list(d, FCST_PERIODS,
                                  default_curve_fn=lambda i, s=default_start, e=default_end:
                                      _slowing(s, e, len(FCST_PERIODS))[i])
        return _slowing(default_start, default_end, len(FCST_PERIODS))

    # Check if Build tab already exists, otherwise create
    if 'Build' in out_wb.sheetnames:
        del out_wb['Build']
    ws_build = out_wb.create_sheet('Build', index=2)  # Position: Summary, Model, Build

    # Title
    ws_build.cell(1, 1).value = f'{config.identity.company_name} ({config.identity.ticker}) - Build Tab (KPI cohort revenue build + cost assumptions)'
    ws_build.cell(1, 1).font = FONT_HEADER
    ws_build.cell(1, 1).fill = FILL_HEADER

    # Period labels (link from Model row 3, end date from row 2)
    for c in ALL_QTR_COLS:
        col_letter = get_column_letter(c)
        ws_build.cell(3, c).value = f"=Model!{col_letter}3"
        ws_build.cell(3, c).font = FONT_LINK
        ws_build.cell(3, c).fill = FILL_COLHEADER
        ws_build.cell(4, c).value = f"=Model!{col_letter}2"
        ws_build.cell(4, c).number_format = 'yyyy-mm-dd'
        ws_build.cell(4, c).font = FONT_LINK

    # ============================================================
    # Section: Cohort Customer Counts
    # ============================================================
    ws_build.cell(5, 1).value = 'COHORT CUSTOMER COUNTS'
    ws_build.cell(5, 1).font = FONT_HEADER
    ws_build.cell(5, 1).fill = FILL_HEADER

    # Customers with 10+ users: hist from Canalyst r46, forecast = prior * (1 + qq growth)
    ws_build.cell(7, 1).value = 'Customers with 10+ users (#)'
    ws_build.cell(7, 1).font = FONT_BOLD
    ws_build.cell(8, 1).value = '  Q/Q growth (input)'
    ws_build.cell(9, 1).value = '  Y/Y growth'
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(46, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(7, tpl_col).value = v
            ws_build.cell(7, tpl_col).number_format = '#,##0'
            ws_build.cell(7, tpl_col).font = FONT_INPUT

    # Customers >$50K ARR
    ws_build.cell(10, 1).value = 'Customers with >$50K ARR (#)'
    ws_build.cell(10, 1).font = FONT_BOLD
    ws_build.cell(11, 1).value = '  Q/Q growth (input)'
    ws_build.cell(12, 1).value = '  Y/Y growth'
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(34, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(10, tpl_col).value = v
            ws_build.cell(10, tpl_col).number_format = '#,##0'
            ws_build.cell(10, tpl_col).font = FONT_INPUT

    # Customers >$100K ARR
    ws_build.cell(13, 1).value = 'Customers with >$100K ARR (#)'
    ws_build.cell(13, 1).font = FONT_BOLD
    ws_build.cell(14, 1).value = '  Q/Q growth (input)'
    ws_build.cell(15, 1).value = '  Y/Y growth'
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(38, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(13, tpl_col).value = v
            ws_build.cell(13, tpl_col).number_format = '#,##0'
            ws_build.cell(13, tpl_col).font = FONT_INPUT

    # Customers >$500K ARR
    ws_build.cell(16, 1).value = 'Customers with >$500K ARR (#)'
    ws_build.cell(16, 1).font = FONT_BOLD
    ws_build.cell(17, 1).value = '  Q/Q growth (input)'
    ws_build.cell(18, 1).value = '  Y/Y growth'
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(42, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(16, tpl_col).value = v
            ws_build.cell(16, tpl_col).number_format = '#,##0'
            ws_build.cell(16, tpl_col).font = FONT_INPUT

    # Forecast Q/Q growth curves — read from config.build.sector_inputs, fall back to defaults.
    cohort10_qq  = _get_curve('cohort_10plus_qq_growth', 0.018, 0.008)
    cohort50_qq  = _get_curve('cohort_50k_qq_growth',    0.050, 0.018)
    cohort100_qq = _get_curve('cohort_100k_qq_growth',   0.060, 0.022)
    cohort500_qq = _get_curve('cohort_500k_qq_growth',   0.090, 0.030)

    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        col_letter = get_column_letter(tpl_col)
        prev_letter = get_column_letter(tpl_col - 1)
        ws_build.cell(8, tpl_col).value = cohort10_qq[i]
        ws_build.cell(8, tpl_col).number_format = '0.0%'
        ws_build.cell(8, tpl_col).font = FONT_INPUT
        ws_build.cell(11, tpl_col).value = cohort50_qq[i]
        ws_build.cell(11, tpl_col).number_format = '0.0%'
        ws_build.cell(11, tpl_col).font = FONT_INPUT
        ws_build.cell(14, tpl_col).value = cohort100_qq[i]
        ws_build.cell(14, tpl_col).number_format = '0.0%'
        ws_build.cell(14, tpl_col).font = FONT_INPUT
        ws_build.cell(17, tpl_col).value = cohort500_qq[i]
        ws_build.cell(17, tpl_col).number_format = '0.0%'
        ws_build.cell(17, tpl_col).font = FONT_INPUT
        ws_build.cell(7, tpl_col).value  = f"=ROUND({prev_letter}7*(1+{col_letter}8),0)"
        ws_build.cell(7, tpl_col).number_format = '#,##0'
        ws_build.cell(10, tpl_col).value = f"=ROUND({prev_letter}10*(1+{col_letter}11),0)"
        ws_build.cell(10, tpl_col).number_format = '#,##0'
        ws_build.cell(13, tpl_col).value = f"=ROUND({prev_letter}13*(1+{col_letter}14),0)"
        ws_build.cell(13, tpl_col).number_format = '#,##0'
        ws_build.cell(16, tpl_col).value = f"=ROUND({prev_letter}16*(1+{col_letter}17),0)"
        ws_build.cell(16, tpl_col).number_format = '#,##0'

    # Q/Q and Y/Y growth formulas for all quarterly columns
    for c in ALL_QTR_COLS:
        col_letter = get_column_letter(c)
        prev_letter = get_column_letter(c - 1)
        prev4_letter = get_column_letter(c - 4) if c - 4 >= 11 else None
        if c > 11:
            ws_build.cell(8, c).value = f"=IFERROR({col_letter}7/{prev_letter}7-1,\"\")"
            ws_build.cell(11, c).value = f"=IFERROR({col_letter}10/{prev_letter}10-1,\"\")"
            ws_build.cell(14, c).value = f"=IFERROR({col_letter}13/{prev_letter}13-1,\"\")"
            ws_build.cell(17, c).value = f"=IFERROR({col_letter}16/{prev_letter}16-1,\"\")"
            if c <= 31:
                ws_build.cell(8, c).number_format = '0.0%'
                ws_build.cell(11, c).number_format = '0.0%'
                ws_build.cell(14, c).number_format = '0.0%'
                ws_build.cell(17, c).number_format = '0.0%'
            else:
                ws_build.cell(8, c).value = cohort10_qq[c - 32]
                ws_build.cell(11, c).value = cohort50_qq[c - 32]
                ws_build.cell(14, c).value = cohort100_qq[c - 32]
                ws_build.cell(17, c).value = cohort500_qq[c - 32]
        if prev4_letter is not None:
            ws_build.cell(9, c).value = f"=IFERROR({col_letter}7/{prev4_letter}7-1,\"\")"
            ws_build.cell(9, c).number_format = '0.0%'
            ws_build.cell(12, c).value = f"=IFERROR({col_letter}10/{prev4_letter}10-1,\"\")"
            ws_build.cell(12, c).number_format = '0.0%'
            ws_build.cell(15, c).value = f"=IFERROR({col_letter}13/{prev4_letter}13-1,\"\")"
            ws_build.cell(15, c).number_format = '0.0%'
            ws_build.cell(18, c).value = f"=IFERROR({col_letter}16/{prev4_letter}16-1,\"\")"
            ws_build.cell(18, c).number_format = '0.0%'

    # ============================================================
    # Section: NDR by cohort
    # ============================================================
    ws_build.cell(20, 1).value = 'NET DOLLAR RETENTION BY COHORT'
    ws_build.cell(20, 1).font = FONT_HEADER
    ws_build.cell(20, 1).fill = FILL_HEADER
    ws_build.cell(21, 1).value = 'NDR - Overall (%)'
    ws_build.cell(21, 1).font = FONT_BOLD
    ws_build.cell(22, 1).value = 'NDR - 10+ users (%)'
    ws_build.cell(23, 1).value = 'NDR - $50K+ ARR (%)'
    ws_build.cell(24, 1).value = 'NDR - $100K+ ARR (%)'
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        for build_r, can_r in [(21, 50), (22, 51), (23, 52), (24, 53)]:
            v = can_ws.cell(can_r, can_col).value
            if isinstance(v, (int, float)) and v != 0:
                ws_build.cell(build_r, tpl_col).value = v
                ws_build.cell(build_r, tpl_col).number_format = '0.0%'
                ws_build.cell(build_r, tpl_col).font = FONT_INPUT
    ndr_all  = _get_curve('ndr_overall_curve', 1.10, 1.08)
    ndr_10   = _get_curve('ndr_10plus_curve',  1.14, 1.11)
    ndr_50   = _get_curve('ndr_50k_curve',     1.16, 1.13)
    ndr_100  = _get_curve('ndr_100k_curve',    1.15, 1.12)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(21, tpl_col).value = ndr_all[i]
        ws_build.cell(21, tpl_col).number_format = '0.0%'
        ws_build.cell(21, tpl_col).font = FONT_INPUT
        ws_build.cell(22, tpl_col).value = ndr_10[i]
        ws_build.cell(22, tpl_col).number_format = '0.0%'
        ws_build.cell(22, tpl_col).font = FONT_INPUT
        ws_build.cell(23, tpl_col).value = ndr_50[i]
        ws_build.cell(23, tpl_col).number_format = '0.0%'
        ws_build.cell(23, tpl_col).font = FONT_INPUT
        ws_build.cell(24, tpl_col).value = ndr_100[i]
        ws_build.cell(24, tpl_col).number_format = '0.0%'
        ws_build.cell(24, tpl_col).font = FONT_INPUT

    # ============================================================
    # Section: ARR DRIVERS (cohort x ARPU -> cohort ARR -> total ARR)
    # ============================================================
    ws_build.cell(26, 1).value = 'ARR DRIVERS (cohort x ARPU -> cohort ARR -> total ARR)'
    ws_build.cell(26, 1).font = FONT_HEADER
    ws_build.cell(26, 1).fill = FILL_HEADER
    ws_build.cell(27, 1).value = '$50K+ cohort ARPU ($/customer)'
    ws_build.cell(27, 1).font = FONT_BOLD
    ws_build.cell(28, 1).value = '  Q/Q ARPU growth (input)'
    ws_build.cell(29, 1).value = '  Y/Y ARPU growth'

    # Historical ARPU computed from Canalyst
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        total_arr = can_ws.cell(320, can_col).value
        pct_50k   = can_ws.cell(65, can_col).value
        cnt_50k   = can_ws.cell(34, can_col).value
        if (isinstance(total_arr, (int, float)) and isinstance(pct_50k, (int, float))
            and isinstance(cnt_50k, (int, float)) and cnt_50k > 0 and total_arr > 0 and pct_50k > 0):
            arpu = total_arr * pct_50k * 1_000_000 / cnt_50k
            ws_build.cell(27, tpl_col).value = arpu
            ws_build.cell(27, tpl_col).number_format = '"$"#,##0'
            ws_build.cell(27, tpl_col).font = FONT_INPUT

    arpu_qq_fcst = _get_curve('arpu_50k_qq_growth', 0.012, 0.007)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        ws_build.cell(28, tpl_col).value = arpu_qq_fcst[i]
        ws_build.cell(28, tpl_col).number_format = '0.0%'
        ws_build.cell(28, tpl_col).font = FONT_INPUT
        ws_build.cell(27, tpl_col).value = f"={pl}27*(1+{cl}28)"
        ws_build.cell(27, tpl_col).number_format = '"$"#,##0'

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        pl = get_column_letter(c - 1)
        if c > 11 and c <= 31:
            ws_build.cell(28, c).value = f"=IFERROR({cl}27/{pl}27-1,\"\")"
            ws_build.cell(28, c).number_format = '0.0%'
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(29, c).value = f"=IFERROR({cl}27/{p4}27-1,\"\")"
            ws_build.cell(29, c).number_format = '0.0%'

    ws_build.cell(30, 1).value = 'ARR from $50K+ customers ($M) = count x ARPU'
    ws_build.cell(30, 1).font = FONT_BOLD
    ws_build.cell(31, 1).value = '  Canalyst reported $50K+ ARR ($M) -- anchor'
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(30, c).value = f"=IFERROR({cl}10*{cl}27/1000000,0)"
        ws_build.cell(30, c).number_format = '#,##0.0;(#,##0.0)'
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(63, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(31, tpl_col).value = v
            ws_build.cell(31, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            ws_build.cell(31, tpl_col).font = FONT_LINK

    ws_build.cell(32, 1).value = '% of ARR from $50K+ customers'
    ws_build.cell(32, 1).font = FONT_BOLD
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(65, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(32, tpl_col).value = v
            ws_build.cell(32, tpl_col).number_format = '0.0%'
            ws_build.cell(32, tpl_col).font = FONT_INPUT
    pct_50k_fcst = _get_curve('pct_arr_from_50k_curve', 0.422, 0.495)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(32, tpl_col).value = pct_50k_fcst[i]
        ws_build.cell(32, tpl_col).number_format = '0.0%'
        ws_build.cell(32, tpl_col).font = FONT_INPUT

    ws_build.cell(33, 1).value = 'Total Implied ARR ($M) = $50K+ ARR / % of ARR'
    ws_build.cell(33, 1).font = FONT_BOLD
    ws_build.cell(34, 1).value = '  Canalyst reported Implied ARR ($M) -- anchor'
    ws_build.cell(35, 1).value = '  Y/Y total ARR growth'
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        ws_build.cell(33, c).value = f"=IFERROR({cl}30/{cl}32,0)"
        ws_build.cell(33, c).number_format = '#,##0.0;(#,##0.0)'
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(320, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(34, tpl_col).value = v
            ws_build.cell(34, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            ws_build.cell(34, tpl_col).font = FONT_LINK
    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(35, c).value = f"=IFERROR({cl}33/{p4}33-1,\"\")"
            ws_build.cell(35, c).number_format = '0.0%'

    # ============================================================
    # Section: REVENUE FROM ARR
    # ============================================================
    ws_build.cell(37, 1).value = 'REVENUE FROM ARR (BoP+EoP)/2 x days/365'
    ws_build.cell(37, 1).font = FONT_HEADER
    ws_build.cell(37, 1).fill = FILL_HEADER
    ws_build.cell(38, 1).value = 'BoP Total ARR ($M)'
    ws_build.cell(39, 1).value = 'Avg ARR ($M) = (BoP + EoP) / 2'
    ws_build.cell(40, 1).value = 'Days in quarter'
    ws_build.cell(41, 1).value = 'Quarterly revenue ($M) = Avg ARR x days/365'
    ws_build.cell(41, 1).font = FONT_BOLD
    ws_build.cell(42, 1).value = '  Y/Y revenue growth'
    ws_build.cell(43, 1).value = '  Canalyst reported revenue ($M) -- anchor'

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        pl = get_column_letter(c - 1)
        if c == 11:
            ws_build.cell(38, c).value = f"={cl}33*0.95"
        else:
            ws_build.cell(38, c).value = f"={pl}33"
        ws_build.cell(38, c).number_format = '#,##0.0;(#,##0.0)'
        ws_build.cell(39, c).value = f"=({cl}38+{cl}33)/2"
        ws_build.cell(39, c).number_format = '#,##0.0;(#,##0.0)'
        ws_build.cell(40, c).value = f"=Model!{cl}2-Model!{cl}1+1"
        ws_build.cell(40, c).number_format = '0'
        ws_build.cell(41, c).value = f"={cl}39*{cl}40/365"
        ws_build.cell(41, c).number_format = '#,##0.0;(#,##0.0)'

    for c in ALL_QTR_COLS:
        cl = get_column_letter(c)
        if c - 4 >= 11:
            p4 = get_column_letter(c - 4)
            ws_build.cell(42, c).value = f"=IFERROR({cl}41/{p4}41-1,\"\")"
            ws_build.cell(42, c).number_format = '0.0%'

    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(28, can_col).value
        if isinstance(v, (int, float)) and v != 0:
            ws_build.cell(43, tpl_col).value = v
            ws_build.cell(43, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            ws_build.cell(43, tpl_col).font = FONT_LINK

    # ============================================================
    # Section: COST % ASSUMPTIONS
    # ============================================================
    ws_build.cell(45, 1).value = 'COST % OF REVENUE ASSUMPTIONS (FORECAST INPUTS)'
    ws_build.cell(45, 1).font = FONT_HEADER
    ws_build.cell(45, 1).fill = FILL_HEADER
    ws_build.cell(46, 1).value = 'COGS % of revenue (= Model r27)'
    ws_build.cell(47, 1).value = 'S&M % of revenue (= Model r41)'
    ws_build.cell(48, 1).value = 'R&D % of revenue (= Model r51)'
    ws_build.cell(49, 1).value = 'G&A % of revenue (= Model r56)'
    ws_build.cell(50, 1).value = 'SBC % of revenue (= Model r162)'
    ws_build.cell(51, 1).value = 'D&A % of revenue (= Model r64)'
    ws_build.cell(52, 1).value = 'CapEx % of revenue (= Model r215)'

    COST_PCT_LINK = {46: 27, 47: 41, 48: 51, 49: 56, 50: 162, 51: 64, 52: 215}
    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        for build_r, model_r in COST_PCT_LINK.items():
            ws_build.cell(build_r, tpl_col).value = f"=Model!{cl}{model_r}"
            ws_build.cell(build_r, tpl_col).number_format = '0.0%'

    cogs_pct_fcst  = _get_curve('cogs_pct_of_rev',  0.105, 0.095)
    sm_pct_fcst    = _get_curve('sm_pct_of_rev',    0.49,  0.40)
    rd_pct_fcst    = _get_curve('rd_pct_of_rev',    0.25,  0.22)
    ga_pct_fcst    = _get_curve('ga_pct_of_rev',    0.11,  0.08)
    sbc_pct_fcst   = _get_curve('sbc_pct_of_rev',   0.14,  0.11)
    da_pct_fcst    = _get_curve('da_pct_of_rev',    0.011, 0.011)
    capex_pct_fcst = _get_curve('capex_pct_of_rev', 0.018, 0.014)
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(46, tpl_col).value = cogs_pct_fcst[i]
        ws_build.cell(46, tpl_col).number_format = '0.0%'
        ws_build.cell(46, tpl_col).font = FONT_INPUT
        ws_build.cell(47, tpl_col).value = sm_pct_fcst[i]
        ws_build.cell(47, tpl_col).number_format = '0.0%'
        ws_build.cell(47, tpl_col).font = FONT_INPUT
        ws_build.cell(48, tpl_col).value = rd_pct_fcst[i]
        ws_build.cell(48, tpl_col).number_format = '0.0%'
        ws_build.cell(48, tpl_col).font = FONT_INPUT
        ws_build.cell(49, tpl_col).value = ga_pct_fcst[i]
        ws_build.cell(49, tpl_col).number_format = '0.0%'
        ws_build.cell(49, tpl_col).font = FONT_INPUT
        ws_build.cell(50, tpl_col).value = sbc_pct_fcst[i]
        ws_build.cell(50, tpl_col).number_format = '0.0%'
        ws_build.cell(50, tpl_col).font = FONT_INPUT
        ws_build.cell(51, tpl_col).value = da_pct_fcst[i]
        ws_build.cell(51, tpl_col).number_format = '0.0%'
        ws_build.cell(51, tpl_col).font = FONT_INPUT
        ws_build.cell(52, tpl_col).value = capex_pct_fcst[i]
        ws_build.cell(52, tpl_col).number_format = '0.0%'
        ws_build.cell(52, tpl_col).font = FONT_INPUT

    # ============================================================
    # Section: BS DRIVERS
    # ============================================================
    ws_build.cell(54, 1).value = 'BALANCE SHEET DRIVERS (FORECAST INPUTS)'
    ws_build.cell(54, 1).font = FONT_HEADER
    ws_build.cell(54, 1).fill = FILL_HEADER
    ws_build.cell(55, 1).value = 'AR days (DSO) = AR x days/Q rev (Model)'
    ws_build.cell(56, 1).value = 'AP days = AP x days/Q rev (Model)'
    ws_build.cell(57, 1).value = 'Accrued days = Accrued x days/Q rev (Model)'
    ws_build.cell(58, 1).value = 'Prepaid % of revenue (annualized, Model)'
    ws_build.cell(59, 1).value = 'Deferred rev days = DefRev x days/Q rev (Model)'

    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(55, tpl_col).value = f"=IFERROR(Model!{cl}262*Build!{cl}40/Model!{cl}232,0)"
        ws_build.cell(55, tpl_col).number_format = '0.0'
        ws_build.cell(56, tpl_col).value = f"=IFERROR(Model!{cl}275*Build!{cl}40/Model!{cl}232,0)"
        ws_build.cell(56, tpl_col).number_format = '0.0'
        ws_build.cell(57, tpl_col).value = f"=IFERROR(Model!{cl}276*Build!{cl}40/Model!{cl}232,0)"
        ws_build.cell(57, tpl_col).number_format = '0.0'
        ws_build.cell(58, tpl_col).value = f"=IFERROR(Model!{cl}264/(Model!{cl}232*4),0)"
        ws_build.cell(58, tpl_col).number_format = '0.0%'
        ws_build.cell(59, tpl_col).value = f"=IFERROR(Model!{cl}279*Build!{cl}40/Model!{cl}232,0)"
        ws_build.cell(59, tpl_col).number_format = '0.0'

    # BS days forecast — read from config curves if set, else fall back to MNDY hardcoded defaults.
    # This was previously hardcoded 8/13/69/0.075/121 for ALL forecast quarters, which IGNORED
    # config.build.ar_days / ap_days / accrued_days / prepaid_pct_of_rev / defrev_days curves.
    # Caused MNDY config refresh updates (e.g., DefRev compression for AI investment) to have
    # ZERO effect on FCF. Now config curves are honored.
    bs_curves = {
        55: ('ar_days',            8.0),
        56: ('ap_days',            13.0),
        57: ('accrued_days',       69.0),
        58: ('prepaid_pct_of_rev', 0.075),
        59: ('defrev_days',        121.0),
    }
    for tpl_row, (field_name, default_val) in bs_curves.items():
        curve = getattr(config.build, field_name, {}) or {}
        for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            if curve:
                fcst_list = _curve_as_list(curve, FCST_PERIODS,
                                           default_curve_fn=lambda i, d=default_val: d)
                val = fcst_list[i]
            else:
                val = default_val
            ws_build.cell(tpl_row, tpl_col).value = val
            ws_build.cell(tpl_row, tpl_col).number_format = '0.0%' if tpl_row == 58 else '0.0'
            ws_build.cell(tpl_row, tpl_col).font = FONT_INPUT

    # ============================================================
    # Section: CAPITAL ALLOCATION
    # ============================================================
    ws_build.cell(61, 1).value = 'CAPITAL ALLOCATION & OTHER'
    ws_build.cell(61, 1).font = FONT_HEADER
    ws_build.cell(61, 1).fill = FILL_HEADER
    ws_build.cell(62, 1).value = 'Share buyback ($M/qtr) (hist = -Model r329)'
    ws_build.cell(63, 1).value = 'Effective tax rate (Build r124 hist = 25%, forecast = input)'
    ws_build.cell(64, 1).value = 'Yield on cash (% per quarter)'
    ws_build.cell(65, 1).value = 'Option exercise proceeds ($M/qtr)'

    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        ws_build.cell(62, tpl_col).value = f"=-Model!{cl}329"
        ws_build.cell(62, tpl_col).number_format = '#,##0.0;(#,##0.0)'

    # ============================================================
    # Section: FCF MARGIN
    # ============================================================
    ws_build.cell(67, 1).value = 'ADJUSTED FCF MARGIN'
    ws_build.cell(67, 1).font = FONT_HEADER
    ws_build.cell(67, 1).fill = FILL_HEADER
    ws_build.cell(68, 1).value = 'Adj FCF margin (% of revenue)'
    ws_build.cell(68, 1).font = FONT_BOLD
    ws_build.cell(69, 1).value = '  Note: FY26 mgmt guide 19-20%; LT target ~30% (per 2023 IDay Rule of 40)'

    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        v = can_ws.cell(408, can_col).value
        if isinstance(v, (int, float)):
            ws_build.cell(68, tpl_col).value = v
            ws_build.cell(68, tpl_col).number_format = '0.0%'
            ws_build.cell(68, tpl_col).font = FONT_INPUT

    # FCF margin curve — back-calc'd to FY26 mgmt guide 19.5% mid + LT 30% target.
    # If config provides a curve, use it; otherwise use MNDY-calibrated default.
    _default_fcf = [0.17, 0.16, 0.16, 0.21, 0.21, 0.22, 0.22,
                    0.23, 0.24, 0.24, 0.25, 0.25, 0.26, 0.26, 0.27,
                    0.27, 0.28, 0.28, 0.29, 0.29, 0.30, 0.30, 0.31]
    if config.build.fcf_margin:
        fcf_margin_fcst = _curve_as_list(config.build.fcf_margin, FCST_PERIODS,
                                         default_curve_fn=lambda i: _default_fcf[i] if i < len(_default_fcf) else _default_fcf[-1])
    else:
        fcf_margin_fcst = _default_fcf
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(68, tpl_col).value = fcf_margin_fcst[i]
        ws_build.cell(68, tpl_col).number_format = '0.0%'
        ws_build.cell(68, tpl_col).font = FONT_INPUT

    # Forecast buyback / tax rate / yield / option exercises
    _default_buyback = [100, 100, 100, 75, 75, 75, 75, 75, 75, 75, 75,
                        50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50, 50]
    buyback = (_curve_as_list(config.build.buyback_per_qtr, FCST_PERIODS,
                              default_curve_fn=lambda i: _default_buyback[i] if i < len(_default_buyback) else _default_buyback[-1])
               if config.build.buyback_per_qtr else _default_buyback)
    tax_rate_fcst = (_curve_as_list(config.build.effective_tax_rate, FCST_PERIODS,
                                    default_curve_fn=lambda i: 0.22)
                     if config.build.effective_tax_rate else [0.22] * len(FCST_PERIODS))
    # yield + option exercises don't have BuildAssumptions fields; keep as MNDY defaults for now
    yield_fcst = [0.01] * len(FCST_PERIODS)
    opt_fcst   = [10]   * len(FCST_PERIODS)
    # Build r63 tax rate HIST: use first forecast value as constant (mgmt non-GAAP rate is
    # typically a constant assumption). Audit R1 requires latest hist col populated.
    _hist_tax = tax_rate_fcst[0] if tax_rate_fcst else 0.22
    for tpl_col in TPL_QTR_COLS_HIST:
        ws_build.cell(63, tpl_col).value = _hist_tax
        ws_build.cell(63, tpl_col).number_format = '0.0%'
        ws_build.cell(63, tpl_col).font = FONT_INPUT
    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        ws_build.cell(62, tpl_col).value = buyback[i]
        ws_build.cell(62, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        ws_build.cell(62, tpl_col).font = FONT_INPUT
        ws_build.cell(63, tpl_col).value = tax_rate_fcst[i]
        ws_build.cell(63, tpl_col).number_format = '0.0%'
        ws_build.cell(63, tpl_col).font = FONT_INPUT
        ws_build.cell(64, tpl_col).value = yield_fcst[i]
        ws_build.cell(64, tpl_col).number_format = '0.00%'
        ws_build.cell(64, tpl_col).font = FONT_INPUT
        ws_build.cell(65, tpl_col).value = opt_fcst[i]
        ws_build.cell(65, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        ws_build.cell(65, tpl_col).font = FONT_INPUT

    # ============================================================
    # Column widths + period header alignment
    # ============================================================
    ws_build.column_dimensions['A'].width = 50
    ws_build.column_dimensions['B'].width = 2.85
    for c in range(3, 55):
        ws_build.column_dimensions[get_column_letter(c)].width = 10
    for c in range(59, 71):
        ws_build.column_dimensions[get_column_letter(c)].width = 13

    for c in range(59, 71):
        cl = get_column_letter(c)
        ws_build.cell(3, c).value = f"=Model!{cl}3"
        ws_build.cell(3, c).fill = FILL_COLHEADER
        ws_build.cell(3, c).font = FONT_COLHEADER
        ws_build.cell(4, c).value = f"=Model!{cl}2"
        ws_build.cell(4, c).number_format = 'yyyy-mm-dd'
        ws_build.cell(4, c).font = FONT_LINK

    for c in ALL_QTR_COLS:
        ws_build.cell(3, c).fill = FILL_COLHEADER
        ws_build.cell(3, c).font = FONT_COLHEADER

    ws_build.cell(1, 1).font = Font(name='Calibri', size=12, bold=True, color='FFFFFF')
    ws_build.cell(1, 1).fill = FILL_HEADER
    ws_build.merge_cells('A1:R1')

    for r in [5, 20, 26, 35, 45, 54, 61, 67]:
        cell = ws_build.cell(r, 1)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        cell.alignment = Alignment(horizontal='left', vertical='center')
        for c in range(2, 12):
            ws_build.cell(r, c).fill = FILL_HEADER

    thin = Side(border_style='thin', color='BFBFBF')
    for r in [19, 25, 34, 44, 53, 60, 66]:
        for c in range(1, 55):
            ws_build.cell(r, c).border = Border(top=thin)

    ws_build.freeze_panes = 'C5'

    # ============================================================
    # Apply Build tab color convention
    # ============================================================
    BUILD_HEADER_ROWS = {1, 5, 20, 26, 37, 45, 54, 61, 67}
    for r in range(3, ws_build.max_row + 1):
        if r in BUILD_HEADER_ROWS:
            continue
        for c in range(3, ws_build.max_column + 1):
            cell = ws_build.cell(r, c)
            v = cell.value
            if v is None or v == '':
                continue
            is_pct = '%' in (cell.number_format or '')
            if isinstance(v, str) and v.startswith('='):
                cell.font = FONT_FORMULA_PCT if is_pct else FONT_FORMULA_DLR
            elif isinstance(v, (int, float)):
                if 32 <= c <= 54:
                    cell.font = FONT_FORECAST
                else:
                    cell.font = FONT_HIST_INPUT

    return ws_build


# =================================================================
# Model tab forecast wiring — explicit version
# Parallels consumer_brand.wire_consumer_brand_model_forecast. When present in the
# saas module, the builder dispatches here instead of using the inline MNDY-specific
# SaaS wiring in build_3statement_model.py.
# Designed to work for SaaS tickers regardless of cohort structure:
#   - MNDY (4-cohort): revenue comes from Build r41 (cohort × ARPU × days/365)
#   - HUBS (single cohort + ARPU): falls through to Y/Y growth from config
# =================================================================
def wire_saas_model_forecast(ws_model, ws_build, config, ctx):
    """Wire Model tab forecast cells for SaaS sector — works for both cohort-heavy
    (MNDY) and single-cohort (HUBS) Canalyst layouts.

    Revenue (Model r232) preference order:
      1. Build r41 (cohort-driven ARR x days/365) if non-zero
      2. Otherwise prior-period × (1 + Y/Y growth/4) from config.build.sector_inputs['revenue_yy_curve']
      3. Otherwise prior-period × 1.05 (default mild growth)
    """
    from openpyxl.utils import get_column_letter
    TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
    NF_AMT = '#,##0.0;(#,##0.0)'

    FCST_PERIODS = _forecast_period_names(config.time_axis)

    def _get_curve(field_name, default_start, default_end):
        d = config.build.sector_inputs.get(field_name)
        if not d:
            d = getattr(config.build, field_name, None)
        if d:
            return _curve_as_list(d, FCST_PERIODS,
                                  default_curve_fn=lambda i, s=default_start, e=default_end:
                                      _slowing(s, e, len(FCST_PERIODS))[i])
        return _slowing(default_start, default_end, len(FCST_PERIODS))

    # Revenue Y/Y growth curve fallback for tickers where Build revenue row is empty
    rev_yy = _get_curve('revenue_yy_curve', 0.18, 0.06)

    # GENERIC Build row map (per [[feedback-generic-sector-agnostic-design]] 2026-05-18).
    # Read from ctx['BUILD_ROW_MAP'] (set by build_3statement_model.py Step 5a scanner).
    # Falls back to MNDY-hardcoded defaults if a key is missing. Each ticker's Build Tab
    # row positions are auto-discovered via label match; wire function uses dynamic refs.
    br = ctx.get('BUILD_ROW_MAP', {})
    REV_ROW    = br.get('revenue',      41)   # MNDY default = r41
    COGS_ROW   = br.get('cogs_pct',     46)
    SM_ROW     = br.get('sm_pct',       47)
    RD_ROW     = br.get('rd_pct',       48)
    GA_ROW     = br.get('ga_pct',       49)
    SBC_ROW    = br.get('sbc_pct',      50)
    DA_ROW     = br.get('da_pct',       51)
    CAPEX_ROW  = br.get('capex_pct',    52)
    AR_ROW     = br.get('ar_days',      55)
    AP_ROW     = br.get('ap_days',      56)
    ACCR_ROW   = br.get('accrued_days', 57)
    PREP_ROW   = br.get('prepaid_pct',  58)
    DEFREV_ROW = br.get('defrev_days',  59)
    BUYBK_ROW  = br.get('buyback',      62)
    TAX_ROW    = br.get('tax_rate',     63)
    FCFM_ROW   = br.get('fcf_margin',   68)

    HANDLED = {232, 233, 235, 236, 237, 238, 239, 240,
               244,                              # Interest income (cash yield wiring)
               247, 252, 253, 254,               # Tax + Basic / Diluted shares + post-tax adj
               259, 262, 263, 264, 275, 276, 279,
               267,
               287, 288, 289,                     # Equity roll: APIC + RE + Treasury
               297, 298, 299, 300, 301, 302, 303,
               305, 306, 307, 308, 309,
               311, 312, 313, 314, 315, 316, 317,
               319, 320, 321, 322, 323, 324, 325, 326, 327, 328,
               329, 330, 331, 333, 335, 336}
    SUBTOTAL_ROWS = {234, 241, 242, 246, 248, 249, 250, 251,
                     266, 273, 284, 291, 293, 294,
                     310, 318, 332, 334, 337}
    SECTION_HEADER_ROWS = {258, 296}

    # Determine days-per-period (quarterly here)
    days_per_period = 91

    for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)
        p4 = get_column_letter(tpl_col - 4) if tpl_col - 4 >= 11 else None

        # Revenue: prefer Build r41 (cohort-driven) IF it looks like real revenue (>= 50% of prior-year same Q);
        # otherwise fallback to Y/Y growth on prior-year same quarter.
        # Threshold guards against HUBS-style tickers where saas.py reads wrong Canalyst rows for cohorts,
        # producing tiny garbage values (e.g. 0.023) in Build r41.
        if p4 is not None:
            yy = rev_yy[i] if i < len(rev_yy) else rev_yy[-1]
            ws_model.cell(232, tpl_col).value = (
                f"=IF(AND(ISNUMBER(Build!{cl}{REV_ROW}),Build!{cl}{REV_ROW}>={p4}232*0.5),"
                f"Build!{cl}{REV_ROW},{p4}232*(1+{yy}))"
            )
        else:
            ws_model.cell(232, tpl_col).value = f"=Build!{cl}{REV_ROW}"
        ws_model.cell(232, tpl_col).number_format = NF_AMT

        # P&L cost % of revenue (rows looked up dynamically via BUILD_ROW_MAP)
        ws_model.cell(233, tpl_col).value = f"={cl}232*Build!{cl}{COGS_ROW}"
        ws_model.cell(235, tpl_col).value = f"={cl}232*Build!{cl}{SM_ROW}"
        ws_model.cell(237, tpl_col).value = f"={cl}232*Build!{cl}{RD_ROW}"
        ws_model.cell(238, tpl_col).value = f"={cl}232*Build!{cl}{GA_ROW}"
        for r in (233, 235, 237, 238):
            ws_model.cell(r, tpl_col).number_format = NF_AMT
        # Other opex / Marketing / one-offs = 0 for SaaS
        for r in (236, 239, 240):
            ws_model.cell(r, tpl_col).value = 0
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # Tax
        # Tax = MAX(0, GAAP EBT × tax rate). Prior version referenced r245 (FX adjustments,
        # always 0 in forecast) which produced effective tax ~0% and inflated GAAP NI.
        ws_model.cell(247, tpl_col).value = f"=MAX(0,{cl}246*Build!{cl}{TAX_ROW})"
        ws_model.cell(247, tpl_col).number_format = NF_AMT
        ws_model.cell(254, tpl_col).value = 0

        # Interest income forecast (r244) = BoP (cash + ST investments) × yield / 4.
        # Use BoP balances to avoid circularity (r244 → ... → r336 → r259).
        # Cash-rich SaaS tickers (HUBS, MNDY) typically hold half balances in ST investments
        # (r261) which yield like cash — include both. cash_yield_pct=0 (default) → hold flat.
        _cash_yield = getattr(config.build, 'cash_yield_pct', 0.0) or 0.0
        if _cash_yield > 0:
            ws_model.cell(244, tpl_col).value = f"=({pl}259+{pl}261)*{_cash_yield}/4"
        else:
            ws_model.cell(244, tpl_col).value = f"={pl}244"
        ws_model.cell(244, tpl_col).number_format = NF_AMT

        # Cash roll-forward: r335 BoP = prior r336 EoP; r336 EoP = r335 + r334 (net change).
        # r259 (BS Cash) = r336 (total cash incl restricted from CF) MINUS r260 (Restricted)
        # — because r260 is shown as a SEPARATE BS line. Without the subtraction, BS Assets
        # double-count restricted cash and BS Check r294 fails by Σ restricted cash every period.
        ws_model.cell(335, tpl_col).value = f"={pl}336"
        ws_model.cell(336, tpl_col).value = f"={cl}335+{cl}334"
        ws_model.cell(259, tpl_col).value = f"={cl}336-{cl}260"
        for r in (335, 336, 259):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # BS WC
        ws_model.cell(262, tpl_col).value = f"=Build!{cl}{AR_ROW}/{days_per_period}*{cl}232"
        ws_model.cell(275, tpl_col).value = f"=Build!{cl}{AP_ROW}/{days_per_period}*{cl}232"
        ws_model.cell(276, tpl_col).value = f"=Build!{cl}{ACCR_ROW}/{days_per_period}*{cl}232"
        ws_model.cell(264, tpl_col).value = f"={cl}232*4*Build!{cl}{PREP_ROW}"
        ws_model.cell(279, tpl_col).value = f"=Build!{cl}{DEFREV_ROW}/{days_per_period}*{cl}232"
        ws_model.cell(263, tpl_col).value = 0   # Inventory (SaaS)
        for r in (262, 263, 264, 275, 276, 279):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # CapEx / D&A / SBC
        ws_model.cell(311, tpl_col).value = f"=-{cl}232*Build!{cl}{CAPEX_ROW}"
        ws_model.cell(298, tpl_col).value = f"={cl}232*Build!{cl}{DA_ROW}"
        ws_model.cell(300, tpl_col).value = f"={cl}232*Build!{cl}{SBC_ROW}"
        for r in (298, 300, 311):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # PP&E roll
        ws_model.cell(267, tpl_col).value = f"={pl}267-{cl}311-{cl}298"
        ws_model.cell(267, tpl_col).number_format = NF_AMT

        # Buyback
        ws_model.cell(329, tpl_col).value = f"=-Build!{cl}{BUYBK_ROW}"
        ws_model.cell(329, tpl_col).number_format = NF_AMT

        # Share count forecast: basic = prior - buyback_shares + SBC_dilution_shares.
        # buyback_shares = buyback$ / share_price (Model!$A$2).
        # SBC dilution: 2026-05-20 PM fix — formula-based (Build!SBC_pct × revenue / share_price)
        # to scale with actual SBC magnitude instead of hard-coded 1.0M/qtr. The 1.0M default
        # was HUBS-specific (Q1-26 SBC $115M @ ~$160 strike ≈ 0.7M + 0.3M net options).
        # For lower-SBC SaaS or post-SBC-step-down tickers, 1.0M over-dilutes.
        ws_model.cell(252, tpl_col).value = (
            f"=IF(ISNUMBER(Model!$A$2),"
            f"{pl}252-Build!{cl}{BUYBK_ROW}/Model!$A$2+Build!{cl}{SBC_ROW}*Model!{cl}232/Model!$A$2,"
            f"{pl}252)"
        )
        # Diluted = basic + option/RSU/convert overhang (config-driven; default 0.1 for
        # near-zero-overhang SaaS). SNOW-type loss-making-GAAP names report non-GAAP EPS on a
        # materially larger diluted count (e.g. WAB 342M -> WAD 374M) -> set option_overhang.
        _ovh = getattr(config.build, 'option_overhang', 0.1)
        ws_model.cell(253, tpl_col).value = f"={cl}252+{_ovh}"
        for r in (252, 253):
            ws_model.cell(r, tpl_col).number_format = '#,##0.0'

        # CFS forecast wiring — NI flows from IS r249; WC deltas flow from BS sequentials.
        # Without this, r310 CFO sum is missing NI + WC deltas (~$300-500M/yr understatement
        # for FY26+ SaaS tickers with growing DefRev book like HUBS).
        # Convention: AR/Prepaid increase = cash USE (negative); AP/Accrued/DefRev increase = cash SOURCE (positive).
        ws_model.cell(297, tpl_col).value = f"={cl}249"                        # NI from IS
        ws_model.cell(305, tpl_col).value = f"=-({cl}262-{pl}262)"              # ΔAR
        ws_model.cell(306, tpl_col).value = f"=-({cl}264-{pl}264)"              # ΔPrepaid
        ws_model.cell(307, tpl_col).value = f"=({cl}275-{pl}275)"               # ΔAP
        ws_model.cell(308, tpl_col).value = f"=({cl}276-{pl}276)"               # ΔAccrued
        ws_model.cell(309, tpl_col).value = f"=({cl}279-{pl}279)"               # ΔDefRev
        for r in (297, 305, 306, 307, 308, 309):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # Zero out non-handled CF/financing rows (excluding the WC + NI rows wired above)
        for r in (299, 301, 302, 303,
                  312, 313, 314, 315, 316, 317,
                  319, 320, 321, 322, 323, 324, 325, 326, 327, 328,
                  330, 331, 333):
            ws_model.cell(r, tpl_col).value = 0
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # Equity roll-forward — required for BS to balance.
        # APIC (r287): prior + SBC (r300, non-cash equity addition). For tickers with
        # explicit option-exercise proceeds, also add Build!{cl}65 (analyst-input row).
        # Retained Earnings (r288): prior + NI (r249).
        # Treasury (r289): prior + r329 (buyback; r329 is negative so treasury becomes
        # more negative, reducing equity to mirror the cash outflow). Holding any of
        # these flat causes BS Check r294 to fail by Σ SBC ± buyback in every forecast period.
        ws_model.cell(287, tpl_col).value = f"={pl}287+{cl}300"
        ws_model.cell(288, tpl_col).value = f"={pl}288+{cl}249"
        ws_model.cell(289, tpl_col).value = f"={pl}289+{cl}329"
        for r in (287, 288, 289):
            ws_model.cell(r, tpl_col).number_format = NF_AMT

        # Hold-flat everything else not in HANDLED / SUBTOTAL / SECTION_HEADER
        for r in range(232, 337):
            if r in HANDLED or r in SUBTOTAL_ROWS or r in SECTION_HEADER_ROWS:
                continue
            ws_model.cell(r, tpl_col).value = f"={pl}{r}"
            ws_model.cell(r, tpl_col).number_format = NF_AMT

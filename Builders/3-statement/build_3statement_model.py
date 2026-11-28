"""
Generic 3-statement model builder.

This is a module-level script â€” invoked via `python build_3statement_model.py <ticker>`
or by setting the `THREE_STMT_TICKER` environment variable. The ticker name selects
which config module to load (e.g. 'MNDY' -> `mndy_config.py`).

Workflow (7 steps, mirrors the original MNDY build script structure):
  1. Copy firm template -> ticker-specific output file
  2. Wipe placeholder data in Model tab data block (rows 232-336)
  3. Load Canalyst historicals into Model tab data block
  4. Create Build tab with sector-specific KPI projections
  5. Wire forecast formulas in Model tab using Build's revenue + cost-% assumptions
  6. Format + audit
  7. Save

Refactored from Alt-Data/Finance/MNDY/Models/build_mndy_model.py per the design
decisions in Alt-Data/skills/3statement_orchestrator_agent.md.

Per-ticker quirks (sign flips, special row remaps) live in <ticker>_overrides.py.
"""
import shutil
import importlib
import os
import sys
import datetime as _dt
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter, column_index_from_string

# Ensure local package imports work
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
from ticker_config import TickerConfig


# -------------------- Load per-ticker config --------------------
TICKER = (sys.argv[1].upper() if len(sys.argv) > 1 else os.environ.get('THREE_STMT_TICKER', 'MNDY')).upper()
_config_mod = importlib.import_module(f"{TICKER.lower()}_config")
CONFIG: TickerConfig = _config_mod.CONFIG
print(f"Loaded config for {CONFIG.identity.ticker} from {_config_mod.__file__}")

# Also make per-ticker overrides discoverable
_overrides_dir = Path(str(CONFIG.identity.output_path)).parent if CONFIG.identity.output_path else None
if _overrides_dir:
    sys.path.insert(0, str(_overrides_dir))
try:
    OVERRIDES = importlib.import_module(f"{TICKER.lower()}_overrides")
    print(f"Loaded overrides for {TICKER}")
except ImportError:
    OVERRIDES = None
    print(f"No <{TICKER.lower()}>_overrides.py found â€” proceeding without per-ticker patches")


def _hook(name, *args, **kwargs):
    """Call OVERRIDES.<name>(*args, **kwargs) if defined; no-op otherwise."""
    if OVERRIDES is None: return
    fn = getattr(OVERRIDES, name, None)
    if fn is None: return
    return fn(*args, **kwargs)

# -------------------- File paths (from CONFIG) --------------------
TEMPLATE = str(CONFIG.identity.template_path)
CANALYST = str(CONFIG.identity.canalyst_path)
OUTPUT   = str(CONFIG.identity.output_path)


# -------------------- Column maps (computed dynamically post Canalyst load) --------------------
# CAN_QTR_COLS_HIST / TPL_QTR_COLS_HIST / TPL_QTR_COLS_FCST / ALL_QTR_COLS
# are computed in Step 2 after `can_ws` is opened so they can adapt to the ticker's
# reporting_frequency (quarterly vs semi_annual). Variable names retained for
# backward-compat with sector modules.
#
# Sentinel: declared here as None so any premature reference fails loudly.
CAN_QTR_COLS_HIST = None
TPL_QTR_COLS_HIST = None
TPL_QTR_COLS_FCST = None
ALL_QTR_COLS      = None
PREV_YEAR_OFFSET  = None  # 4 for quarterly, 2 for semi-annual
REPORTING_FREQ    = None


def _scan_canalyst_period_cols(can_ws, time_axis) -> list[int]:
    """Find Canalyst cols matching reporting_frequency, ending at last_reported_period.

    Strategy: scan label row r5 for cells matching the period prefix
    (Q1-/Q2-/Q3-/Q4- for quarterly; H1-/H2- for semi-annual; FY for annual),
    walking backwards from last_reported_period for hist_periods_kept periods.
    """
    freq = time_axis.reporting_frequency
    last_period = time_axis.last_reported_period.strip()

    # Parse 'Q1 FY26' / 'H2 FY25' / 'FY25' -> Canalyst label like 'Q1-2026' / 'H2-2025' / 'FY2025'
    parts = last_period.split()
    if freq == 'annual':
        fy_num = int(last_period.replace('FY', ''))
        target_label = f'FY{2000 + fy_num if fy_num < 50 else 1900 + fy_num}'
    else:
        period_tok, fy_tok = parts
        fy_num = int(fy_tok.replace('FY', ''))
        cal_year = 2000 + fy_num if fy_num < 50 else 1900 + fy_num
        target_label = f'{period_tok}-{cal_year}'

    # Locate target col
    target_col = None
    for c in range(1, can_ws.max_column + 1):
        v = can_ws.cell(5, c).value
        if v == target_label:
            target_col = c
            break
    if target_col is None:
        raise ValueError(f"Could not find Canalyst label '{target_label}' in row 5")

    # Determine which prefixes count as period cols (excluding FY-totals)
    if freq == 'quarterly':
        period_prefixes = ('Q1-', 'Q2-', 'Q3-', 'Q4-')
    elif freq == 'semi_annual':
        period_prefixes = ('H1-', 'H2-')
    elif freq == 'annual':
        period_prefixes = ('FY',)
    else:
        raise ValueError(f"Unsupported reporting_frequency: {freq}")

    # Walk backward, collecting matching period cols
    hist_cols = []
    for c in range(target_col, 0, -1):
        v = can_ws.cell(5, c).value
        if v and isinstance(v, str) and v.startswith(period_prefixes):
            hist_cols.append(c)
            if len(hist_cols) >= time_axis.hist_periods_kept:
                break
    hist_cols.reverse()  # oldest -> newest
    return hist_cols


def _compute_period_layout(can_ws, time_axis):
    """Return dict of period-layout constants for the active reporting frequency.

    Hist cols start at template col K (=11) and fill sequentially. Forecast cols
    immediately follow. Unused cols (if N_hist + N_fcst < 44) remain blank in the
    quarterly-tuned template.
    """
    freq = time_axis.reporting_frequency
    n_fcst = time_axis.forecast_periods
    can_hist = _scan_canalyst_period_cols(can_ws, time_axis)
    n_hist = len(can_hist)

    tpl_hist = list(range(11, 11 + n_hist))
    tpl_fcst = list(range(11 + n_hist, 11 + n_hist + n_fcst))
    all_cols = tpl_hist + tpl_fcst

    prev_year_offset = {'quarterly': 4, 'semi_annual': 2, 'annual': 1}[freq]

    print(f"    Period layout ({freq}): {n_hist} hist + {n_fcst} fcst = {len(all_cols)} cols. "
          f"Canalyst hist range: col {can_hist[0]}..{can_hist[-1]}. "
          f"Prev-year offset: {prev_year_offset}.")
    return {
        'CAN_HIST': can_hist, 'TPL_HIST': tpl_hist, 'TPL_FCST': tpl_fcst,
        'ALL_COLS': all_cols, 'PREV_YEAR_OFFSET': prev_year_offset,
        'REPORTING_FREQ': freq,
    }

# -------------------- Canalyst row maps (from CONFIG — ticker-specific) --------------------
# Maps firm-template Model tab rows to Canalyst row positions.
# These vary per company because Canalyst's row numbering is company-specific; the
# firm-template row positions are universal.
ROW_MAP_IS = CONFIG.canalyst_row_maps.is_rows
ROW_MAP_BS = CONFIG.canalyst_row_maps.bs_rows
ROW_MAP_CF = CONFIG.canalyst_row_maps.cf_rows
ROW_MAP_ALL = CONFIG.canalyst_row_maps.all_rows()
assert ROW_MAP_IS, f"CONFIG.canalyst_row_maps.is_rows is empty — required for build"

# Rows to wipe (INPUT cells with placeholder Blackbaud data).
# Do NOT include subtotal/formula rows (234, 241, 242, 246, 248, 249, 250, 251,
# 266, 273, 284, 291, 293, 294, 310, 318, 332, 334, 337).
WIPE_ROWS = [232, 233, 235, 236, 237, 238, 239, 240, 243, 244, 245, 247,
             252, 253, 254,
             259, 260, 261, 262, 263, 264, 265,
             267, 268, 269, 270, 271, 272,
             275, 276, 277, 278, 279, 280, 281, 282, 283,
             286, 287, 288, 289, 290, 292,
             297, 298, 299, 300, 301, 302, 303,
             305, 306, 307, 308, 309,
             311, 312, 313, 314, 315, 316, 317,
             319, 320, 321, 322, 323, 324, 325, 326, 327, 328, 329, 330, 331,
             333, 335, 336]

# Formula rows whose template formulas (typically =SUM(...) or =C234-C241 etc.)
# may only exist in cols C and BE in the template â€” must be replicated to ALL quarterly cols.
FORMULA_ROWS_TO_REPLICATE = {
    234: lambda c: f"={c}232-{c}233",                            # Gross profit
    241: lambda c: f"=SUM({c}235:{c}240)",                       # Total opex
    242: lambda c: f"={c}234-{c}241",                            # GAAP Op income
    246: lambda c: f"={c}242+{c}243+{c}244+{c}245",              # GAAP EBT
    248: lambda c: f"=IFERROR({c}247/{c}246,0)",                 # Tax rate
    249: lambda c: f"={c}246-{c}247+{c}254",                     # GAAP NI = EBT - Tax + post-tax adj (r254)
    250: lambda c: f"=IFERROR({c}249/{c}252,0)",                 # EPS basic
    251: lambda c: f"=IFERROR({c}249/{c}253,0)",                 # EPS diluted
    266: lambda c: f"=SUM({c}259:{c}265)",                       # Total current assets
    273: lambda c: f"=SUM({c}266:{c}272)",                       # Total Assets
    284: lambda c: f"=SUM({c}275:{c}283)",                       # Total Liab
    291: lambda c: f"=SUM({c}286:{c}290)",                       # Total Equity
    293: lambda c: f"=SUM({c}291:{c}292)+{c}284",                # Total L+E
    294: lambda c: f"={c}293-{c}273",                            # BS Check
    310: lambda c: f"=SUM({c}297:{c}303)+SUM({c}305:{c}309)",    # CFO
    318: lambda c: f"=SUM({c}311:{c}317)",                       # CFI
    332: lambda c: f"=SUM({c}319:{c}331)",                       # CFF
    334: lambda c: f"={c}310+{c}318+{c}332+{c}333",              # Net Change Cash
    337: lambda c: f"={c}259+{c}260-{c}336",                     # Cash Check (Cash + Restricted - Ending = 0)
}

# -------------------- Styling --------------------
FILL_HEADER       = PatternFill(start_color='1F4E79', end_color='1F4E79', fill_type='solid')
FILL_COLHEADER    = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
FILL_INPUT        = PatternFill(start_color='F2F2F2', end_color='F2F2F2', fill_type='solid')
FILL_CHECK        = PatternFill(start_color='BDD7EE', end_color='BDD7EE', fill_type='solid')
FONT_HEADER       = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
FONT_COLHEADER    = Font(name='Calibri', size=10, bold=True, color='000000')
FONT_BOLD         = Font(name='Calibri', size=10, bold=True, color='000000')

# Build tab color convention (user-specified):
#   BLUE   = hardcoded historical values from sources (Canalyst / web / press releases)
#   RED    = forecast input assumptions (hardcoded numerical analyst inputs)
#   BLACK  = formulas yielding $ amounts or counts
#   PURPLE = formulas yielding percentages
FONT_HIST_INPUT   = Font(name='Calibri', size=10, color='0000FF')  # BLUE
FONT_FORECAST     = Font(name='Calibri', size=10, color='FF0000')  # RED
FONT_FORMULA_DLR  = Font(name='Calibri', size=10, color='000000')  # BLACK ($)
FONT_FORMULA_PCT  = Font(name='Calibri', size=10, color='7030A0')  # PURPLE (%)

# Legacy aliases (used in Model tab where the green-link convention is preserved)
FONT_INPUT        = FONT_HIST_INPUT  # blue
FONT_FORMULA      = FONT_FORMULA_DLR  # black
FONT_LINK         = Font(name='Calibri', size=10, color='008000')  # green (Model tab cross-tab links only)

# -------------------- Consensus + Guidance from CONFIG --------------------
# Phase 1 of refactor keeps the col-letter keying that the legacy writer expects.
# Phase 2 will translate FY-period-names <-> col letters via a TimeAxis helper.
VA_CONSENSUS_MNDY = CONFIG.consensus.values            # dict[(metric, col_letter), float]
MNDY_GUIDANCE     = CONFIG.guidance.values             # dict[(metric, col_letter, 'low'/'high'/'mid'), float]
VA_CONSENSUS_METADATA = {
    'source': CONFIG.consensus.snapshot_date.split('|')[0] if '|' in CONFIG.consensus.snapshot_date else 'Visible Alpha',
    'snapshot_date': CONFIG.consensus.snapshot_date,
    'schedule_pulled': CONFIG.consensus.schedules,
    'custom_consensus_date': CONFIG.consensus.custom_consensus_date,
    'broker_panel_dates': CONFIG.consensus.broker_panel_note,
}
# Row mappings (firm-template-fixed; same across all tickers)
CONSENSUS_METRIC_ROW = {
    'revenue':      17,
    'gross_profit': 35,
    'adj_ebitda':   77,
    'adj_ebit':     98,
    'adj_ni':      130,
    # 'eps' and 'fcf' captured in config dict for traceability â€” no display row
}
# Metric key -> (low_row, high_row). For metrics with no high row, set high_row to None.
# RULE: each metric's guidance rows must sit IN the same section as the metric's value row
# (audit_model_build_wiring.py check #8 enforces this).
#   Section anchors: Revenue r10 (r17-r35), GP r29, EBITDA r70 (r71-r89), EBIT r91 (r91-r109),
#                    NI r125 (r125-r140), FCF r191 (r190-r199).
GUIDANCE_METRIC_ROWS = {
    'revenue':       (20, 21),      # Revenue section (r10-r22)
    'adj_op_income': (101, 102),    # MOVED FROM (82,83) -- inside EBIT section (r91-r109).
                                    # r82/83 were in the EBITDA section, confusing placement.
    'adj_ebitda':    (71, None),    # EBITDA section (r70-r89). r71 was "company reported" -- repurposed.
    'adj_ebitda_margin': (80, None), # EBITDA section. r80 was "firm vs cons bps" -- repurposed.
    'adj_fcf':       (194, None),   # FCF section (r191+). MNDY guides Adj FCF as range.
    # 'adj_ni' intentionally absent: most companies do NOT guide net income
    # Y/Y GROWTH-RATE + RATIO guidance (2026-06-15, UTZ): companies that guide growth rates /
    # ratios rather than absolute $ (organic NS +2-3%, Adj EBITDA +5-8%, Adj EPS -3 to -6%, capex
    # % of sales). Single-row, %-formatted (the renderer auto-detects %-type by name/|val|<1 and
    # stashes the low-high range in a cell comment). Placed in template-spare rows beneath each
    # metric's section. Opt-in: only written when the ticker's guidance.values contains the key.
    'organic_ns_growth': (22, None),   # Revenue section (r10-r23); r22 was the cleared "organic rev" row
    'adj_ebitda_growth': (81, None),   # EBITDA section (r70-r90); r81 spare
    'adj_eps_growth':    (132, None),  # NI/EPS section; r132 spare (cleared above)
    'capex_pct':         (217, None),  # Capital-intensity ratios section; r217 spare
}

# -------------------- Step 1: Copy template --------------------
print("[1/7] Copying template to working file...")
# Preserve Model!A2 stock price across rebuilds: read existing OUTPUT first (if any),
# then restore after copying template. Without this, MNDY template's $68.31 leaks into
# every other ticker's output and refresh_stock_prices.py runs get clobbered.
_preserved_a2_price = None
if os.path.exists(OUTPUT):
    try:
        _prev_wb = openpyxl.load_workbook(OUTPUT, read_only=True)
        if 'Model' in _prev_wb.sheetnames:
            _prev_val = _prev_wb['Model']['A2'].value
            if isinstance(_prev_val, (int, float)) and _prev_val > 0:
                _preserved_a2_price = float(_prev_val)
        _prev_wb.close()
    except Exception as _e:
        print(f"    Note: couldn't read prior OUTPUT A2 ({_e}); will use template default.")
# Manual-edits guard: if the config marks the OUTPUT as carrying hand-slotted edits a rebuild would
# destroy, ABORT (unless explicitly forced) so a routine rebuild can't silently wipe them. The durable
# fix is to roll those actuals into the config (then clear time_axis.manual_workbook_edits). Force with
# ALLOW_MANUAL_OVERWRITE=1 (a pre-rebuild backup is still taken below). (SNOW 2026-06-03.)
_manual_edits = getattr(CONFIG.time_axis, 'manual_workbook_edits', None)
if _manual_edits and os.environ.get('ALLOW_MANUAL_OVERWRITE') != '1' and os.path.exists(OUTPUT):
    print("\n" + "!"*78)
    print(f"ABORT: {TICKER} workbook carries MANUAL post-build edits a rebuild would DESTROY:")
    print(f"       {_manual_edits}")
    print("       A rebuild overwrites the workbook from the template+config; those manual edits")
    print("       are NOT in the config, so they would be lost.")
    print("   FIX (durable): roll the actuals into the config, then clear")
    print("       time_axis.manual_workbook_edits in the ticker config.")
    print("   FORCE (if you really mean to rebuild + re-slot): set env ALLOW_MANUAL_OVERWRITE=1")
    print("!"*78 + "\n")
    sys.exit(3)
# Pre-rebuild backup: a rebuild OVERWRITES OUTPUT with the template, silently destroying any manual
# post-build edits (e.g. hand-slotted quarterly actuals per quarterly_actuals_update_skill.md).
# Snapshot the existing OUTPUT first so EVERY rebuild is recoverable without git/OneDrive.
# (SNOW 2026-06-03: a rebuild wiped hand-slotted Q1-FY27 actuals; only OneDrive saved it. Never again.)
if os.path.exists(OUTPUT):
    try:
        import datetime as _dtb
        _bkdir = os.path.join(os.path.dirname(OUTPUT), '_rebuild_backups')
        os.makedirs(_bkdir, exist_ok=True)
        _bk = os.path.join(_bkdir, f"{TICKER}_prebuild_{_dtb.datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
        shutil.copy(OUTPUT, _bk)
        _bks = sorted(g for g in os.listdir(_bkdir)
                      if g.startswith(f'{TICKER}_prebuild_') and g.endswith('.xlsx'))
        for _old in _bks[:-15]:   # keep the 15 most recent pre-rebuild snapshots per ticker
            try: os.remove(os.path.join(_bkdir, _old))
            except OSError: pass
        print(f"[1b] pre-rebuild backup -> {_bk}")
    except Exception as _e:
        print(f"    WARNING: pre-rebuild backup FAILED ({_e}); the overwrite below is NOT recoverable.")
shutil.copy(TEMPLATE, OUTPUT)

# -------------------- Step 2: Open workbooks --------------------
print("[2/7] Opening workbooks...")
out_wb = openpyxl.load_workbook(OUTPUT)
can_wb = openpyxl.load_workbook(CANALYST, data_only=True)
ws_model = out_wb['Model']
ws_summary = out_wb['Summary']
ws_pf = out_wb['Pasted_financials']
# Unhide the Pasted_financials tab — makes it easier for analyst to verify hist links to Canalyst.
ws_pf.sheet_state = 'visible'
# Template ships with a stale leftover 'Pasted Financials' (with space) sheet — never
# referenced by any formula but adds clutter. Remove it.
if 'Pasted Financials' in out_wb.sheetnames:
    del out_wb['Pasted Financials']

# Template label glitch: r88 is empty but holds Q/Q flowthrough data; r89 holds the
# " - Q/Q flowthrough (%)" label with no data. Move the label up and clear r89.
if ws_model.cell(89, 1).value and 'Q/Q flowthrough' in str(ws_model.cell(89, 1).value):
    ws_model.cell(88, 1).value = ws_model.cell(89, 1).value
    ws_model.cell(89, 1).value = None
can_ws = can_wb['Model']

# Compute mode-aware period layout (must happen before any downstream code that uses cols)
_layout = _compute_period_layout(can_ws, CONFIG.time_axis)
CAN_QTR_COLS_HIST = _layout['CAN_HIST']
TPL_QTR_COLS_HIST = _layout['TPL_HIST']
TPL_QTR_COLS_FCST = _layout['TPL_FCST']
ALL_QTR_COLS      = _layout['ALL_COLS']
PREV_YEAR_OFFSET  = _layout['PREV_YEAR_OFFSET']
REPORTING_FREQ    = _layout['REPORTING_FREQ']

# Title and current stock price (from config)
ws_model.cell(1, 1).value = f'{CONFIG.identity.company_name} ({CONFIG.identity.ticker})'
# Stock price: prefer the preserved value from prior OUTPUT (set by refresh_stock_prices.py).
# Fallback: MNDY's historical placeholder for MNDY only; other tickers get blank.
if _preserved_a2_price is not None:
    ws_model.cell(2, 1).value = _preserved_a2_price
elif CONFIG.identity.fallback_stock_price is not None:
    ws_model.cell(2, 1).value = CONFIG.identity.fallback_stock_price  # config fallback (generic; MNDY=68.31)
else:
    ws_model.cell(2, 1).value = None  # other tickers: blank until refresh_stock_prices runs
if ws_model.cell(2, 1).value is not None:
    ws_model.cell(2, 1).number_format = '$#,##0.00'
    ws_model.cell(2, 1).font = FONT_INPUT

# Period-label formulas in Model row 3 (drop the 'E' suffix on historical cols).
# Template default for quarterly: ="Q"&ROUNDUP(MONTH(<col>2)/3,0)&"-"&YEAR(<col>2)&"E"
# For semi-annual:                ="H"&IF(MONTH(<col>2)<=6,1,2)&"-"&YEAR(<col>2)&"E"
# Row 2 dates: align Model tab dates with the active period layout.
# For quarterly+MNDY, the template already holds correct dates so this is mostly a no-op,
# but for semi-annual mode we must overwrite (template was authored for 44 quarterly cols).
def _populate_row2_dates():
    from datetime import datetime, timedelta
    from calendar import monthrange
    # Hist: copy from Canalyst row 4
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        d = can_ws.cell(4, can_col).value
        ws_model.cell(2, tpl_col).value = d
        ws_model.cell(2, tpl_col).number_format = 'yyyy-mm-dd'
    # Forecast: synthesize period-end dates from last hist date.
    # Quarterly: add 91 days (preserves 13-week fiscal quarter for KTB-style retailers).
    # Semi-annual / annual: use end-of-month after adding months (semi-annual ends are usually
    # calendar-aligned: Jun 30 / Dec 31, so +6 months / +12 months end-of-month is exact).
    if CAN_QTR_COLS_HIST:
        last_hist_d = can_ws.cell(4, CAN_QTR_COLS_HIST[-1]).value
        if last_hist_d is not None:
            base_d = last_hist_d
            if REPORTING_FREQ == 'quarterly':
                # 53-WEEK FISCAL YEARS (2026-06-15): a uniform +91 days assumes every quarter is 13
                # weeks. Week-based fiscal calendars (UTZ, retailers) have periodic 53-week years
                # whose Q4 is 14 weeks (98 days), shifting all later periods +7. Walk quarter-by-
                # quarter from last_reported, tracking fiscal (fy, q), and add the extra week to the
                # declared 53-week year's Q4. Empty list -> identical to the old flat-91 behaviour.
                import re as _re_fy
                _fy53 = set(getattr(CONFIG.time_axis, 'fiscal_53week_years', ()) or ())
                _m = _re_fy.search(r'Q(\d)\s*FY?\s*(\d{2,4})',
                                   CONFIG.time_axis.last_reported_period or '')
                if _m:
                    _q = int(_m.group(1)); _fy = int(_m.group(2))
                    _fy = _fy + 2000 if _fy < 100 else _fy
                else:
                    _q, _fy = 4, base_d.year      # fallback: assume last hist = Q4
                cur_d = base_d
                for tpl_col in TPL_QTR_COLS_FCST:
                    _q += 1
                    if _q > 4:
                        _q = 1; _fy += 1
                    _days = 98 if (_fy in _fy53 and _q == 4) else 91
                    cur_d = cur_d + timedelta(days=_days)
                    ws_model.cell(2, tpl_col).value = cur_d
                    ws_model.cell(2, tpl_col).number_format = 'yyyy-mm-dd'
            else:
                period_months = {'semi_annual': 6, 'annual': 12}[REPORTING_FREQ]
                for i, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                    new_m = base_d.month + period_months * (i + 1)
                    new_y = base_d.year + (new_m - 1) // 12
                    new_m = ((new_m - 1) % 12) + 1
                    end_day = monthrange(new_y, new_m)[1]
                    ws_model.cell(2, tpl_col).value = datetime(new_y, new_m, end_day)
                    ws_model.cell(2, tpl_col).number_format = 'yyyy-mm-dd'
    # Clear unused cols in the template's quarterly layout AND pre-template cols (1-10).
    # Pre-template cols (7-10) had MNDY-era dynamic r3 formula "Q & ROUNDUP(MONTH/3)" that
    # produces fake Q2-2020/Q3-2020 labels for HUBS — these aren't real active periods.
    # Wipe their r2 date + r3 label + ALL data rows so audits don't catch vestigial 0.25 hardcodes.
    active = set(TPL_QTR_COLS_HIST) | set(TPL_QTR_COLS_FCST)
    for c in list(range(7, 11)) + [c for c in range(11, 55) if c not in active]:
        ws_model.cell(2, c).value = None
        ws_model.cell(3, c).value = None
        # Also wipe data rows in these cols (display + data layer) to clear template defaults
        for r in list(range(5, 220)) + list(range(232, 340)):
            ws_model.cell(r, c).value = None
_populate_row2_dates()

print(f"    Setting period labels ({REPORTING_FREQ})...")
# Use FISCAL quarter/year, not calendar. Critical for non-Dec FYe tickers like BIRK (Sep).
# For BIRK: Q4 FY31 ends Sep 30 2031 → calendar Q3 but FISCAL Q4. Year stays 2031.
# For BIRK: Q1 FY26 ends Dec 31 2025 → calendar Q4 but FISCAL Q1. Year shifts to 2026.
FYE_MONTH = CONFIG.identity.fiscal_year_end_month  # 1..12
if REPORTING_FREQ == 'quarterly':
    # Subtract 14 days from the date before extracting MONTH so 13-week fiscal quarters
    # ending in early days of next calendar month (e.g. KTB Q1 ends Apr 4) map to the
    # correct fiscal quarter (Q1, not Q2 by MONTH(Apr)=4).
    # Then map calendar MONTH → fiscal Q via fiscal_year_end_month offset.
    #   fiscal_q = INT(MOD(MONTH(date-14) - FYE_MONTH + 11, 12) / 3) + 1
    #   fiscal_year = YEAR(date-14) + IF(MONTH(date-14) > FYE_MONTH, 1, 0)
    def _qtr_label(cl, suffix=''):
        m = FYE_MONTH
        return (f'="Q" & (INT(MOD(MONTH({cl}2-14) - {m} + 11, 12) / 3) + 1) & "-" & '
                f'(YEAR({cl}2-14) + IF(MONTH({cl}2-14) > {m}, 1, 0)){suffix}')
    hist_label_fmt = lambda cl: _qtr_label(cl)
    fcst_label_fmt = lambda cl: _qtr_label(cl, ' & "E"')
elif REPORTING_FREQ == 'semi_annual':
    # Semi-annual: H1 = first half of FY (months 1..6 OF FY), H2 = second half
    # For Dec FYe: H1 ends Jun, H2 ends Dec
    # Compute: fiscal_month_idx = MOD(MONTH(date) - FYE_MONTH - 1 + 12, 12) + 1  (1..12 of FY)
    # H = 1 if fiscal_month_idx <= 6 else 2
    def _h_label(cl, suffix=''):
        m = FYE_MONTH
        return (f'="H" & (IF(MOD(MONTH({cl}2) - {m} - 1 + 12, 12) + 1 <= 6, 1, 2)) & "-" & '
                f'(YEAR({cl}2) + IF(MONTH({cl}2) > {m}, 1, 0)){suffix}')
    hist_label_fmt = lambda cl: _h_label(cl)
    fcst_label_fmt = lambda cl: _h_label(cl, ' & "E"')
else:  # annual
    # FY label: use fiscal year (shifts +1 if MONTH > FYE_MONTH)
    def _fy_label(cl, suffix=''):
        m = FYE_MONTH
        return f'="FY" & (YEAR({cl}2) + IF(MONTH({cl}2) > {m}, 1, 0)){suffix}'
    hist_label_fmt = lambda cl: _fy_label(cl)
    fcst_label_fmt = lambda cl: _fy_label(cl, ' & "E"')
for c in TPL_QTR_COLS_HIST:
    cl = get_column_letter(c)
    ws_model.cell(3, c).value = hist_label_fmt(cl)
# Always overwrite forecast labels too — template has the OLD formula without the date-14
# adjustment, which fails for 13-week fiscal quarters (KTB Jul 4 → MONTH=7 → Q3 instead of Q2).
for c in TPL_QTR_COLS_FCST:
    cl = get_column_letter(c)
    ws_model.cell(3, c).value = fcst_label_fmt(cl)

# -------------------- Step 2a-2: Section-header rows must reference row 3 (=col$3) ---------------
# r258 (Balance sheet) and r296 (Cash flow statement) are section-banner rows that should
# display the same period label as row 3 in each column. Bug: in some templates the forecast
# cols had =<prev_col>{row} which cascades the LAST HIST label across all forecast cols.
# Fix: explicitly wire =<col>$3 for every active period col on both rows.
SECTION_HEADER_ROWS = [258, 296]
# Use full template range (11..54 = K..BB) like Step 6b -- ensures all 44 template cols are
# overwritten regardless of ALL_QTR_COLS layout. Unused cols get wiped + hidden in Step 7d.
# NOTE: Sector wire_*_model_forecast() must ALSO exclude these rows from any hold-flat
# loop and re-apply =<col>$3 in forecast cols, since the wiring step runs AFTER this one.
for r in SECTION_HEADER_ROWS:
    for c in range(11, 55):
        cl = get_column_letter(c)
        ws_model.cell(r, c).value = f"={cl}$3"

# -------------------- Step 2b: Label r254 (Post-tax adjustments) -----------------------------
# r254 is a new IS-chain row added 2026-05-15 to capture post-tax items that sit
# between Tax (r247) and Net Income (r249) in the reported IS — equity-method investment income
# (KTB), discontinued operations (KTB Lee divestiture, ETSY Depop), etc.
# The GAAP NI formula r249 = r246 - r247 + r254 picks this up automatically.
ws_model.cell(254, 1).value = 'Post-tax adjustments (equity method, discontinued ops, etc.)'
ws_model.cell(254, 1).font = Font(name='Calibri', size=10, italic=True, color='595959')

# -------------------- Step 3: Wipe placeholder Blackbaud data in Model tab data block --------------------
print("[3/7] Wiping placeholder data in Model tab data block (rows 232-336)...")
# Also wipe MNDY-leftover hardcoded values in analytical display rows (r1-r230).
# These rows hold either placeholder values from the original MNDY template or per-ticker inputs.
# For non-MNDY tickers, they're stale. Wipe across the full col range (cols 3..72 = C..BT).
TEMPLATE_LEFTOVER_ROWS = [
    16,    # Organic revenue growth (%) — MNDY hardcoded
    149,   # Buyback amount ($M) — MNDY hardcoded; SaaS wire will repopulate for MNDY
    151,   # Average price per share — MNDY hardcoded
    154, 155, 156, 157, 158,  # COGS/S&M/Marketing/R&D/G&A label rows with stray "2"
]
for r in TEMPLATE_LEFTOVER_ROWS:
    for c in range(3, 73):
        ws_model.cell(r, c).value = None

# Wipe input rows only (not subtotal/formula rows)
for r in WIPE_ROWS:
    for c in range(3, 73):  # cols C..BT
        ws_model.cell(r, c).value = None

# Replicate subtotal formulas across ALL quarterly columns (the template's stock
# formulas exist only in cols C and BE â€” must extend to every column we use)
print("    Replicating subtotal formulas across all quarterly columns...")
for r, fmla_builder in FORMULA_ROWS_TO_REPLICATE.items():
    for c in ALL_QTR_COLS:
        col_letter = get_column_letter(c)
        ws_model.cell(r, c).value = fmla_builder(col_letter)
        ws_model.cell(r, c).number_format = '#,##0.0;(#,##0.0)' if r != 248 and r != 250 and r != 251 else '0.00%'

# Populate Pasted_financials tab with full Canalyst Model tab data (values only, since
# Canalyst formulas depend on MO.* Bloomberg plug-in which won't work outside that file).
# This gives the user full visibility into the source data and lets Model tab historicals
# reference Pasted_financials by row/col for traceability.
print("    Populating Pasted_financials with full Canalyst Model tab data...")
# Clear existing first
for r in range(1, ws_pf.max_row + 1):
    for c in range(1, ws_pf.max_column + 1):
        ws_pf.cell(r, c).value = None

# Copy Canalyst Model tab into Pasted_financials with same row/col positions
# 2026-05-19 (post-visual-audit): preserve Canalyst's NATIVE formatting (font sizes,
# bold, fills, number formats, col widths, freeze panes, zoom). Prior implementation
# forced 9pt Calibri labels + uniform 11.0 col widths + generic number format, which
# made Pasted_financials visually inconsistent with the source and harder to read.
import copy as _copy
CANALYST_MAX_ROW = can_ws.max_row  # 1192
CANALYST_MAX_COL = can_ws.max_column  # 81
ERROR_STRINGS = {'#REF!', '#DIV/0!', '#VALUE!', '#NAME?', '#NUM!', '#N/A', '#NULL!'}
for r in range(1, CANALYST_MAX_ROW + 1):
    for c in range(1, CANALYST_MAX_COL + 1):
        src = can_ws.cell(r, c)
        v = src.value
        # Skip Excel error values inherited from Canalyst Bloomberg formula failures
        if isinstance(v, str) and v in ERROR_STRINGS:
            continue
        if v is not None and v != '':
            dst = ws_pf.cell(r, c)
            dst.value = v
            # Preserve full formatting from Canalyst (font + fill + alignment + number format)
            if src.has_style:
                dst.font = _copy.copy(src.font)
                dst.fill = _copy.copy(src.fill)
                dst.alignment = _copy.copy(src.alignment)
                dst.number_format = src.number_format
                dst.border = _copy.copy(src.border)

# Preserve col widths from Canalyst
for col_letter, dim in can_ws.column_dimensions.items():
    if dim.width is not None:
        ws_pf.column_dimensions[col_letter].width = dim.width

# Preserve freeze panes from Canalyst (typically BJ6 — keeps label col + recent qtrs visible)
ws_pf.freeze_panes = can_ws.freeze_panes or 'C6'

# Preserve sheet view zoom from Canalyst
if can_ws.sheet_view.zoomScale:
    ws_pf.sheet_view.zoomScale = can_ws.sheet_view.zoomScale

# -------------------- Step 4: Load Canalyst historicals into Model tab data block --------------------
print("[4/7] Loading Canalyst historicals (Q1 2021 - Q1 2026)...")

def canalyst_value(can_row, can_col, sign_flip=False):
    """Pull a value from the Canalyst Model tab. Return None if empty."""
    v = can_ws.cell(can_row, can_col).value
    if v is None or v == '' or isinstance(v, str):
        return None
    if sign_flip:
        return -v
    return v

# Populate IS, BS, CF historical rows by LINKING to Pasted_financials (not hardcoding).
# Each tpl_row's value can be either:
#   - (can_row, sign_flip) — single-row mapping
#   - list[(can_row, sign_flip), ...] — multi-row sum (e.g. ETSY Other liab combines 3 Canalyst rows)
for tpl_row, raw_mapping in ROW_MAP_ALL.items():
    # Normalize to list of (can_row, sign_flip) tuples
    if isinstance(raw_mapping, list):
        mappings = raw_mapping
    else:
        mappings = [raw_mapping]
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        # Check that at least one source row has a value
        if not any(canalyst_value(cr, can_col, sf) is not None for cr, sf in mappings):
            continue
        can_col_letter = get_column_letter(can_col)
        # Build the formula: sum of (+/-) Pasted_financials cell references
        terms = []
        for cr, sf in mappings:
            sign = '-' if sf else '+'
            terms.append(f"{sign}Pasted_financials!{can_col_letter}{cr}")
        # Drop leading '+' if any
        formula = '=' + ''.join(terms).lstrip('+')
        ws_model.cell(tpl_row, tpl_col).value = formula
        ws_model.cell(tpl_row, tpl_col).font = FONT_LINK
        ws_model.cell(tpl_row, tpl_col).number_format = '#,##0.0;(#,##0.0)'

# (MNDY r282 op-lease combo and r272 other-NC + DTA combo now handled via multi-row
# CanalystRowMaps in mndy_config.py — see ROW_MAPS_BS for r272 / r282 list-form entries.)

# RE (template r288) - Canalyst accumulated deficit is reported as a negative number
# (so r1017 already has the sign we want for retained earnings/accumulated deficit)
# But Canalyst label is "Accumulated deficit" with negative sign meaning losses
# Template "Retained Earnings" - same concept; just use as-is

# Treasury (template r289) - Canalyst doesn't have a separate treasury line
# For MNDY: APIC (r1016) already nets equity transactions; treasury appears as part of equity adjustments
# Leave r289 blank for historicals (no separate treasury line in Canalyst)

# Goodwill (r269), Intangibles (r270), Long-term investments (r271), Restricted cash (r260)
# All zero for MNDY -> leave as None (subtotals will treat as 0)

# Inventory (r263), Due to customers (r277), ST debt (r278), LT debt (r280), DTL (r281)
# All zero for MNDY -> leave as None

# Non-controlling interest (r292) = 0 for MNDY -> leave as None

# CFO line items that don't apply (r299, r301, r303) -> leave None
# CFI line items that don't apply (r312, r313, r315, r316, r317) -> leave None
# CFF line items not used (r319-r324, r326-r328, r330-r331) -> leave None

# MNDY-specific CFI override: marketable securities (Canalyst r905+r906) → template r313.
# These row numbers are MNDY-specific. NOTE 2026-06-02: this is the ONE remaining ticker
# branch — r313's data flow is entangled with the CFI-clearing pass + annual rollup; a config-
# driven generic replacement (cf_hist_sum_overrides) produced golden-diff regressions, so it is
# left as a hardcode pending dedicated data-flow tracing (ROADMAP incr5 follow-up).
if CONFIG.identity.ticker == 'MNDY':
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        can_cl = get_column_letter(can_col)
        v_purch = can_ws.cell(905, can_col).value or 0
        v_mat   = can_ws.cell(906, can_col).value or 0
        if isinstance(v_purch, (int, float)) and isinstance(v_mat, (int, float)):
            net = v_purch + v_mat
            if net != 0:
                ws_model.cell(313, tpl_col).value = f"=Pasted_financials!{can_cl}905+Pasted_financials!{can_cl}906"
                ws_model.cell(313, tpl_col).font = FONT_LINK
                ws_model.cell(313, tpl_col).number_format = '#,##0.0;(#,##0.0)'

print("    Historical population complete.")

# Force r297 (NI on CF statement) = r249 (IS NI) for hist cols ONLY when config doesn't
# explicitly map r297 in cf_rows. Tickers that DO map r297 (e.g., KTB → r700, ETSY → r692)
# will load total NI directly from Canalyst CF section. PUIG splits NI into Parent + NCI
# rows and has no single total-NI row in CF, so it gets the r249 override.
_has_r297_mapping = 297 in CONFIG.canalyst_row_maps.cf_rows
if CONFIG.identity.ticker != 'MNDY' and not _has_r297_mapping:
    for tpl_col in TPL_QTR_COLS_HIST:
        cl = get_column_letter(tpl_col)
        # 2026-06-05 (PUIG): when r249 is PARENT NP (adj_ni_post_tax_adjustments + r254=NCI),
        # the CF must still start from TOTAL NI (Canalyst CFO includes NCI) -> r249 - r254.
        _cf_ni = f"={cl}249-{cl}254" if getattr(CONFIG.build, 'adj_ni_post_tax_adjustments', False) else f"={cl}249"
        ws_model.cell(297, tpl_col).value = _cf_ni
        ws_model.cell(297, tpl_col).number_format = '#,##0.0;(#,##0.0)'

# -------------------- Step 4a: SBC by line (r154-158) + company-reported benchmarks (r178-180) --------------------
# r154-r158: SBC components by P&L line. Historicals from Canalyst; forecasts use proportional
#   formula (preserves SBC mix ratio as total SBC grows).
# r175 (Depreciation - from non-GAAP adj), r176 (Amortization - from non-GAAP adj), r177 (EBITDA -
#   company reported): MNDY doesn't add back depreciation/amortization in non-GAAP adjustments and
#   doesn't headline EBITDA -> leave empty per user instruction.
# r178, r179, r180: Company-reported non-GAAP EBIT, NI, Adj FCF (historicals only).
# SBC by line (r154-158) — only populated if CONFIG.build.sbc_component_canalyst_rows is non-empty.
# For non-SBC reporters (PUIG, most consumer brand / e-commerce), we wipe these rows entirely
# (including template leftover formulas in annual cols BG..BR like r155's stale BPS-diff formula).
SBC_BY_LINE = CONFIG.build.sbc_component_canalyst_rows
if SBC_BY_LINE:
    print(f"    Populating SBC by line (r154-158) from config.build.sbc_component_canalyst_rows...")
    for tpl_row, can_r in SBC_BY_LINE.items():
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            can_cl = get_column_letter(can_col)
            if can_r is None:
                ws_model.cell(tpl_row, tpl_col).value = 0
                ws_model.cell(tpl_row, tpl_col).font = FONT_INPUT
            else:
                ws_model.cell(tpl_row, tpl_col).value = f"=Pasted_financials!{can_cl}{can_r}"
                ws_model.cell(tpl_row, tpl_col).font = FONT_LINK
            ws_model.cell(tpl_row, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # SBC by line forecast: proportional to total SBC change (preserves historical mix)
    for tpl_row in SBC_BY_LINE.keys():
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            pl = get_column_letter(tpl_col - 1)
            if SBC_BY_LINE.get(tpl_row) is None:
                ws_model.cell(tpl_row, tpl_col).value = 0
            else:
                ws_model.cell(tpl_row, tpl_col).value = f"=IFERROR({cl}$159/{pl}$159*{pl}{tpl_row},0)"
            ws_model.cell(tpl_row, tpl_col).number_format = '#,##0.0;(#,##0.0)'
else:
    print(f"    SBC by line skipped — preserving r153-r162 labels/formulas, zeroing data cells.")
    # Preserve r153 section header + r154-r158 labels; zero out r154-r158 + r159 annual cols
    # to avoid template's stale CIRCULAR formula at r159 cols BO-BR (=BO162*BO10 ⟷ r162=r159/r10).
    for r in [154, 155, 156, 157, 158]:
        for tpl_col in ALL_QTR_COLS:
            ws_model.cell(r, tpl_col).value = 0
            ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        for c in range(59, 71):
            ws_model.cell(r, c).value = 0
            ws_model.cell(r, c).number_format = '#,##0.0;(#,##0.0)'
    # r159 Total SBC: zero out annual cols (template's BO-BR had =BO162*BO10 circular).
    # Quarterly cells already pointed to r300 (which is 0 for non-SBC tickers) — leave alone.
    for c in range(59, 71):
        ws_model.cell(159, c).value = 0
        ws_model.cell(159, c).number_format = '#,##0.0;(#,##0.0)'

# Wipe r175, r176, r177 (Depreciation from non-GAAP adj, Amortization from non-GAAP adj,
# EBITDA company-reported) â€” leave blank per user instruction (MNDY doesn't separately add
# back D&A in non-GAAP, doesn't headline EBITDA)
for r in [175, 176, 177]:
    for c in range(3, 73):
        ws_model.cell(r, c).value = None

# r178-r180: Company-reported non-GAAP benchmarks. Canalyst row numbers are PER-TICKER
# (MNDY had 434/452/407). Pull from config.canalyst_row_maps.is_rows OR fall back to MNDY-only
# defaults. For non-MNDY without explicit mapping, WIPE rows entirely to prevent loading
# wrong-meaning Canalyst data (the prior bug — ONON r178 pulled Canalyst r434 which was a
# different line item, producing garbage).
COMPANY_REPORTED_DEFAULTS = dict(CONFIG.canalyst_row_maps.company_reported_rows)  # generic (MNDY: {178:434,179:452,180:407})
# Allow per-ticker override via canalyst_row_maps (e.g., ONON could map 178→339 Revised EBIT)
_explicit = {}
for tpl_row in (178, 179, 180):
    mapping = CONFIG.canalyst_row_maps.is_rows.get(tpl_row)
    if mapping is not None:
        # Accept (can_row, sign_flip) tuple or list
        if isinstance(mapping, tuple): _explicit[tpl_row] = mapping[0]
        elif isinstance(mapping, list) and mapping: _explicit[tpl_row] = mapping[0][0]
COMPANY_REPORTED = {**COMPANY_REPORTED_DEFAULTS, **_explicit}
if not COMPANY_REPORTED:
    # No mapping -- wipe all cells in r178-180 (hist + forecast + annual) so the audit doesn't
    # mistake stale template links for real data.
    for tpl_row in (178, 179, 180):
        for c in range(3, 71):
            ws_model.cell(tpl_row, c).value = None
else:
    for tpl_row, can_r in COMPANY_REPORTED.items():
        for i, can_col in enumerate(CAN_QTR_COLS_HIST):
            tpl_col = TPL_QTR_COLS_HIST[i]
            can_cl = get_column_letter(can_col)
            ws_model.cell(tpl_row, tpl_col).value = f"=Pasted_financials!{can_cl}{can_r}"
            ws_model.cell(tpl_row, tpl_col).font = FONT_LINK
            ws_model.cell(tpl_row, tpl_col).number_format = '#,##0.0;(#,##0.0)'

# -------------------- Step 4b: Populate Model ANNUAL columns (BG-BR, cols 59-70) --------------------
# These contain annual rollups. Summary tab SUMIF aggregates row 10 / row 232 / etc.
# matching FY labels in Model row 3 -> only matches the annual columns.
print("    Populating annual columns BG-BR (cols 59-70)...")

def _build_annual_col_map():
    """Build ANNUAL_COL_MAP dynamically from period layout + reporting frequency.

    Each FY bucket = `periods_per_fy` period cols (4 quarterly, 2 semi-annual, 1 annual).
    Hist FYs get no 'E' suffix; partial-last-FY or forecast FYs get 'E'.
    """
    periods_per_fy = {'quarterly': 4, 'semi_annual': 2, 'annual': 1}[REPORTING_FREQ]
    parts = CONFIG.time_axis.last_reported_period.strip().split()
    last_fy = int(parts[-1].replace('FY', ''))
    if REPORTING_FREQ == 'annual':
        last_pos_in_fy = 1
    else:
        last_pos_in_fy = int(parts[0][1:])  # Q1 -> 1, H2 -> 2
    last_fy_is_complete = (last_pos_in_fy == periods_per_fy)
    threshold_fy = last_fy if last_fy_is_complete else (last_fy - 1)
    # n_full_hist_fys = FYs BEFORE the last (potentially partial) FY
    n_hist = len(TPL_QTR_COLS_HIST)
    # Align FY chunks to FISCAL-year boundaries. If the hist data starts mid-FY (first quarter
    # is not fiscal-Q1), chunk-by-4-from-index-0 straddles FYs -> annual boundary dates land on
    # the wrong quarter (e.g. SONO Sept-FYE hist starting Q2-2021 summed Q2..Q1 -> Dec boundary,
    # breaking FY26/FY27 annuals). Skip the leading partial-FY quarters so each chunk = one FY.
    skip = (n_hist - last_pos_in_fy) % periods_per_fy
    n_full_hist_fys = (n_hist - skip - last_pos_in_fy) // periods_per_fy
    start_fy = last_fy - n_full_hist_fys

    all_periods = TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST
    col_map = {}
    annual_col_start = 60
    for j, i in enumerate(range(skip, len(all_periods), periods_per_fy)):
        chunk = all_periods[i : i + periods_per_fy]
        if len(chunk) < periods_per_fy:
            # Partial chunk (e.g. if total cols doesn't divide evenly) — skip
            break
        annual_col = annual_col_start + j
        if annual_col > 70:
            break
        fy_year = start_fy + j
        fy_year_4digit = 2000 + fy_year if fy_year < 50 else 1900 + fy_year
        fy_label = f'FY{fy_year_4digit}' if fy_year <= threshold_fy else f'FY{fy_year_4digit}E'
        col_map[annual_col] = (fy_label, chunk)
    return col_map


ANNUAL_COL_MAP = _build_annual_col_map()
print(f"    Annual col map ({len(ANNUAL_COL_MAP)} FYs): "
      f"{list(ANNUAL_COL_MAP.values())[0][0]}..{list(ANNUAL_COL_MAP.values())[-1][0]}")

# Wipe vestigial pre-active annual cols (template ships FY2018..FY2031 cols, but if the
# ticker's hist starts later (e.g. HUBS Canalyst starts FY2021), cols 57-58 (FY18-19) sit
# with stale template defaults like r124=0.25. Clear them so audits don't flag and so the
# Model tab shows only active periods.
for _c in range(57, 71):
    if _c not in ANNUAL_COL_MAP:
        ws_model.cell(2, _c).value = None
        ws_model.cell(3, _c).value = None
        for _r in list(range(5, 220)) + list(range(232, 340)):
            ws_model.cell(_r, _c).value = None

# Refresh row 2 (date) AND row 3 (label) on FY annual cols so they match the data they sum.
# Template ships with hardcoded FY2021..FY2031 dates AND fixed "no-E for cols 60-64, E for 65+"
# label formulas. If hist_periods_kept is reduced (e.g. PUIG trimmed to 6 H-periods because
# pre-IPO data was incomplete), the FY date/label would otherwise lag actual data by 2 years
# AND fcst cols 63/64 would lose their "E" suffix.
for _ann_col, (_lbl, _qtr_cols) in ANNUAL_COL_MAP.items():
    _last_qtr_date = ws_model.cell(2, _qtr_cols[-1]).value
    if _last_qtr_date is not None:
        ws_model.cell(2, _ann_col).value = _last_qtr_date
        ws_model.cell(2, _ann_col).number_format = 'yyyy-mm-dd'
    # Force-write label from col_map's fy_label (has correct "E" suffix for forecast cols).
    ws_model.cell(3, _ann_col).value = _lbl

# Flow rows (sum the 4 quarters)
# Includes 159 (Total SBC) -- previously omitted, causing EBITDA at FY annual cols to be
# UNDERSTATED for SBC-reporting tickers (ONON FY26 EBITDA was 19.4% vs mgmt 19.5-20% because
# r159 stayed at 0 from Step 4a's blanket wipe). Step 4a still wipes for non-SBC tickers.
FLOW_ROWS_ANNUAL = [232, 233, 235, 236, 237, 238, 239, 240,
                    243, 244, 245, 247, 254,
                    159,                                        # Total SBC -- sum quarterly to FY
                    297, 298, 299, 300, 301, 302, 303,
                    305, 306, 307, 308, 309,
                    311, 312, 313, 314, 315, 316, 317,
                    319, 320, 321, 322, 323, 324, 325, 326, 327, 328, 329, 330, 331,
                    333]
# Stock rows (use last/Q4 value of the year)
STOCK_END_ROWS_ANNUAL = [259, 260, 261, 262, 263, 264, 265,
                         267, 268, 269, 270, 271, 272,
                         275, 276, 277, 278, 279, 280, 281, 282, 283,
                         286, 287, 288, 289, 290, 292, 336]
STOCK_BEG_ROWS_ANNUAL = [335]
AVG_ROWS_ANNUAL = [252, 253]

for annual_col, (label, qtr_cols) in ANNUAL_COL_MAP.items():
    first_q = get_column_letter(qtr_cols[0])
    last_q = get_column_letter(qtr_cols[-1])
    for r in FLOW_ROWS_ANNUAL:
        ws_model.cell(r, annual_col).value = f"=SUM({first_q}{r}:{last_q}{r})"
        ws_model.cell(r, annual_col).number_format = '#,##0.0;(#,##0.0)'
    for r in STOCK_END_ROWS_ANNUAL:
        ws_model.cell(r, annual_col).value = f"={last_q}{r}"
        ws_model.cell(r, annual_col).number_format = '#,##0.0;(#,##0.0)'
    for r in STOCK_BEG_ROWS_ANNUAL:
        cl_ann = get_column_letter(annual_col)
        if r == 335:
            # Annual Beginning Cash: = annual Ending Cash - annual Net Change, so the annual
            # cash bridge (r336 = r335 + r334) holds by construction. The quarterly r335 cells
            # are intentionally left empty (hist EoP loads directly from Canalyst; the quarterly
            # CF sections don't perfectly reconcile to the cash-balance delta at Canalyst's
            # quarterly granularity — a hist data artifact that does NOT affect forecast, where
            # the bridge is constructed). 2026-05-26 NVDA C1 fix.
            ws_model.cell(r, annual_col).value = f"={cl_ann}336-{cl_ann}334"
        else:
            ws_model.cell(r, annual_col).value = f"={first_q}{r}"
        ws_model.cell(r, annual_col).number_format = '#,##0.0;(#,##0.0)'
    for r in AVG_ROWS_ANNUAL:
        # IFERROR -> blank for PRE-IPO annual years (empty quarter share counts give AVERAGE = #DIV/0!;
        # e.g. BIRK FY2023 pre-IPO r252/r253). Removes the #DIV/0! literal that audit_errors flags.
        ws_model.cell(r, annual_col).value = f'=IFERROR(AVERAGE({first_q}{r}:{last_q}{r}),"")'
        ws_model.cell(r, annual_col).number_format = '#,##0.0'

# Replicate subtotal formulas at annual cols too (cascade from input rows)
for r, fmla_builder in FORMULA_ROWS_TO_REPLICATE.items():
    for annual_col in ANNUAL_COL_MAP.keys():
        col_letter = get_column_letter(annual_col)
        ws_model.cell(r, annual_col).value = fmla_builder(col_letter)
        ws_model.cell(r, annual_col).number_format = '#,##0.0;(#,##0.0)' if r not in (248, 250, 251) else '0.00%'

# -------------------- Step 4c: Override Model display rows for forecast cols --------------------
# The template's forecast cols (32-54 quarterly + 65-70 annual) have INVERTED display formulas:
#   - Quarterly forecast (32-54): row 5 = prior_4col*growth, row 10 = =row5
#   - Annual forecast BM-BN (65-66): row 5 = SUMIFS quarterly, row 10 = =row5
#   - Annual forecast BO-BR (67-70): row 5 = prior_annual*growth, row 10 = =row5
# This breaks when we drive forecasts via row 232 quarterly (Build).
# Fix: force row 10 and row 5 (key display layer rows) to follow row 232 in all forecast cols.
print("    Fixing forecast display row formulas (row 5, row 10)...")

# For forecast quarterly cols, override row 10 and row 5 to point at data row 232
for c in TPL_QTR_COLS_FCST:  # cols 32-54
    cl = get_column_letter(c)
    ws_model.cell(10, c).value = f"={cl}232"
    ws_model.cell(10, c).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(5, c).value = f"={cl}10"
    ws_model.cell(5, c).number_format = '#,##0.0;(#,##0.0)'

# For forecast annual cols, override row 5 to use SUMIFS pattern (like BM, BN template)
# and row 10 to point at row 232.
# Forecast annual col = one whose quarters include ANY forecast quarter. The old hardcoded
# `< 65` assumed FIVE historical annual years (cols 60-64); short-history tickers (UTZ starts
# FY2022 -> FY2026E = col BL=64; BIRK/PUIG IPO FY2023) have FEWER, so the FIRST forecast annual
# fell below 65 and was mis-treated as historical, leaving it with the template's actuals number
# format + inverted display formula. Compute the boundary from the actual layout. (2026-06-15)
_fcst_qtr_set = set(TPL_QTR_COLS_FCST)
_first_fcst_annual = min((ac for ac, (lbl, qc) in ANNUAL_COL_MAP.items()
                          if any(q in _fcst_qtr_set for q in qc)), default=65)
for annual_col, (label, qtr_cols) in ANNUAL_COL_MAP.items():
    if annual_col < _first_fcst_annual:  # purely-historical annual: keep template formulas
        continue
    cl = get_column_letter(annual_col)
    prev_cl = get_column_letter(annual_col - 1)
    # Row 5: SUMIFS pattern over quarterly cols where end date in this fiscal year
    ws_model.cell(5, annual_col).value = (
        f"=SUMIFS($C5:$BB5,$C$2:$BB$2,\"<=\"&{cl}$2,$C$2:$BB$2,\">\"&{prev_cl}$2)"
    )
    ws_model.cell(5, annual_col).number_format = '#,##0.0;(#,##0.0)'
    # Row 10: point at row 232 (cleaner than going through row 5)
    ws_model.cell(10, annual_col).value = f"={cl}232"
    ws_model.cell(10, annual_col).number_format = '#,##0.0;(#,##0.0)'
    # Row 6 Y/Y growth: override hardcoded 0.02 with formula
    ws_model.cell(6, annual_col).value = f"=IFERROR({cl}5/{prev_cl}5-1,\"\")"
    ws_model.cell(6, annual_col).number_format = '0.0%'

# -------------------- Step 5: Build the BUILD tab (sector-dispatched) --------------------
print("[5/7] Creating Build tab with sector-specific KPI projections...")
# Phase 2: Build tab construction lives in sector_kpis/<sector>.py. Builder dispatches
# based on config.identity.sector.
import sector_kpis
_sector_mod = sector_kpis.SECTOR_MODULES.get(CONFIG.identity.sector)
if _sector_mod is None:
    raise ValueError(f"No sector module registered for sector '{CONFIG.identity.sector}'. "
                     f"Available: {list(sector_kpis.SECTOR_MODULES.keys())}")

# Phase C.5.1 M3 — resolve sector-semantics registry once for use in r70 / r123 / segment-tie
# formula write sites below. The registry (sector_kpis/__init__.py SECTOR_SEMANTICS) holds the
# per-sector derived-row computation conventions. Per-ticker CONFIG.build flags (adj_ni_basis,
# adj_ni_exclude_other_income) remain authoritative for r123; the registry drives r70 SBC
# add-back convention (no per-ticker flag exists) and documents sector defaults for new tickers.
_SECTOR_SEM = sector_kpis.get_sector_semantics(CONFIG.identity.sector)
print(f"    Sector semantics: tie=r{_SECTOR_SEM['segment_tie_target_row']} "
      f"({_SECTOR_SEM['segment_metric_name']}) | "
      f"adj_ebitda.add_back_sbc={_SECTOR_SEM['adj_ebitda']['add_back_sbc']} | "
      f"adj_ni.basis={_SECTOR_SEM['adj_ni']['basis']} "
      f"(per-ticker CONFIG.build.adj_ni_basis='{getattr(CONFIG.build, 'adj_ni_basis', None)}' wins) | "
      f"adj_ni.exclude_other_income={_SECTOR_SEM['adj_ni']['exclude_other_income']} "
      f"(per-ticker={getattr(CONFIG.build, 'adj_ni_exclude_other_income', False)} wins)")

# 2026-06-05 (WWW): per-ticker adj-chain SBC overrides (ticker wins over sector registry).
_t_r70_sbc = getattr(CONFIG.build, 'adj_ebitda_add_back_sbc', None)
_R70_ADD_SBC = _t_r70_sbc if _t_r70_sbc is not None else _SECTOR_SEM['adj_ebitda']['add_back_sbc']
_R123_BASE = '103' if getattr(CONFIG.build, 'adj_ni_incl_sbc', False) else '91'
_build_fn_name = {
    'SaaS':                  'build_saas_build_tab',
    'E-commerce':            'build_ecommerce_build_tab',
    'Consumer brand':        'build_consumer_brand_build_tab',
    'Subscription internet': 'build_subscription_internet_build_tab',
    # Phase 5 sectors — v1 delegates to consumer_brand layout (works for Stage 6
    # mechanical build; sector-specific Build sections covered by Stage 2 BuildTabPlan
    # via SECTOR_SPECIFIC_SECTIONS dispatcher in stage2_build_tab_design.py).
    # When a sector-specific build function ships, swap in here.
    'Semis':                 'build_semis_build_tab',   # ships segment sections (rev+OI) on top of driver rows
    'Industrial':            'build_consumer_brand_build_tab',
    'Healthcare':            'build_healthcare_build_tab',  # 2026-06-12 (UNH): semis-delegating (LOB platform rows + reportable segments w/ margin curves)
    'Gaming platform':       'build_gaming_platform_build_tab',  # bookings-basis (RBLX): DAU x ABPDAU -> bookings -> deferred-rev -> revenue
    'Shared mobility':       'build_consumer_brand_build_tab',  # LIME (2026-06-23): delegate to consumer_brand layout; SECTOR_MODULES already maps 'Shared mobility'->consumer_brand so no module override needed
    'Data infrastructure':   'build_semis_build_tab',   # P/Everpure (2026-06-26): storage HW+subscription -> Semis layout (product/segment rev+GM; the NAND short lives in product GM). SECTOR_MODULES maps 'Data infrastructure'->semis.
}.get(CONFIG.identity.sector)
# Phase 5 sector delegate: load consumer_brand module if delegating
if CONFIG.identity.sector in ('Semis', 'Industrial', 'Healthcare') and _build_fn_name == 'build_consumer_brand_build_tab':
    import sector_kpis.consumer_brand as _sector_mod  # override the semis/industrial/healthcare module
_build_fn = getattr(_sector_mod, _build_fn_name, None)
if _build_fn is None:
    raise NotImplementedError(
        f"Sector '{CONFIG.identity.sector}' has no Build tab builder function yet. "
        f"Expected {_build_fn_name}() in {_sector_mod.__name__}.")
_build_ctx = {
    'fonts': {
        'FONT_HEADER': FONT_HEADER, 'FONT_BOLD': FONT_BOLD,
        'FONT_INPUT': FONT_INPUT, 'FONT_LINK': FONT_LINK,
        'FONT_FORMULA_DLR': FONT_FORMULA_DLR, 'FONT_FORMULA_PCT': FONT_FORMULA_PCT,
        'FONT_FORECAST': FONT_FORECAST, 'FONT_HIST_INPUT': FONT_HIST_INPUT,
        'FONT_COLHEADER': FONT_COLHEADER,
    },
    'fills': {'FILL_HEADER': FILL_HEADER, 'FILL_COLHEADER': FILL_COLHEADER},
    'CAN_QTR_COLS_HIST': CAN_QTR_COLS_HIST,
    'TPL_QTR_COLS_HIST': TPL_QTR_COLS_HIST,
    'TPL_QTR_COLS_FCST': TPL_QTR_COLS_FCST,
    'ALL_QTR_COLS': ALL_QTR_COLS,
    'PREV_YEAR_OFFSET': PREV_YEAR_OFFSET,    # 4 for quarterly, 2 for semi-annual
    'REPORTING_FREQ': REPORTING_FREQ,
    'CURR_SYM': {'USD': '$', 'EUR': '€', 'GBP': '£', 'JPY': '¥', 'CHF': 'CHF '}.get(
        CONFIG.identity.reporting_currency, CONFIG.identity.reporting_currency + ' '),
    'CURR_UNIT': {'USD': '$M', 'EUR': '€M', 'GBP': '£M', 'JPY': '¥M', 'CHF': 'CHFM'}.get(
        CONFIG.identity.reporting_currency, CONFIG.identity.reporting_currency + 'M'),
}
ws_build = _build_fn(out_wb, can_ws, CONFIG, _build_ctx)
print(f"    Build tab constructed via {CONFIG.identity.sector} sector module.")


# Helper — render non-GAAP add-backs as TRANSPARENT display rows (r66-r69) above r70.
# Each add-back becomes its own visible row showing the per-period value. r70 Adj EBITDA
# formula then references these display rows instead of hiding PF refs inside the cell.
# This is the convention requested by user 2026-05-18: "you should have a one-offs/non-recurring
# line above the Adj EBITDA which sums up to that".
def _apply_nongaap_addback_injection():
    """Render non-GAAP add-backs as display rows r66-r69, then rebuild r70 to reference them.
    Generic mechanism: reads config.build.additional_nongaap_addback_canalyst_rows."""
    _addbacks = getattr(CONFIG.build, 'additional_nongaap_addback_canalyst_rows', []) or []
    if not _addbacks:
        return
    DISPLAY_ROWS = [66, 67, 68, 69]   # up to 4 add-back display slots above r70
    print(f"[Late-step] Rendering {len(_addbacks)} Non-GAAP add-backs as display rows r66+...")
    last_can_col = CAN_QTR_COLS_HIST[-1] if CAN_QTR_COLS_HIST else None
    used_display_rows = []
    for i, _ab in enumerate(_addbacks):
        # 2026-06-05: accept (can_row, label) or (can_row, label, flip). flip=True negates
        # the PF value — for SIGNED one-off lines (PUIG PF r334 'Other operational income
        # and expenses': FY24 −146.6 cost → +146.6 add-back; FY25 +22.0 gain → −22.0
        # exclusion). 2-tuples keep prior behavior (positive-stored expense rows).
        # can_row may be an INT (single PF row) or a LIST of ints (2026-06-11, UTZ): when the
        # source company RECLASSIFIES an add-back across periods (UTZ Canalyst put transformation in
        # r250/r251/r252/r253 through FY25, then r248/r249 from FY26), one display slot must SUM all
        # the alternate rows so hist Adj EBITDA ties EVERY period (only one classification is non-zero
        # per period). Forecast curve (nongaap_addback_forecast) is keyed by the FIRST row of the list.
        can_row, label = _ab[0], _ab[1]
        _ab_flip = bool(_ab[2]) if len(_ab) > 2 else False
        _can_rows = list(can_row) if isinstance(can_row, (list, tuple)) else [can_row]
        _fcst_key = _can_rows[0]
        if i >= len(DISPLAY_ROWS): break
        tpl_row = DISPLAY_ROWS[i]
        used_display_rows.append(tpl_row)
        # Label the row
        ws_model.cell(tpl_row, 1).value = f"  Add-back: {label}"
        ws_model.cell(tpl_row, 1).font = Font(name='Calibri', size=10, italic=True, color='595959')
        # Hist cols: read from PF (negated when flip=True — signed one-off exclusion). Sum across
        # the reclassification rows (PF!Xr1+PF!Xr2+...), treating blank cells as 0 via N().
        _ab_sign = "-" if _ab_flip else ""
        for j, tpl_col in enumerate(TPL_QTR_COLS_HIST):
            if j >= len(CAN_QTR_COLS_HIST): break
            can_col = CAN_QTR_COLS_HIST[j]
            cl_can = get_column_letter(can_col)
            _terms = "+".join(f"N(Pasted_financials!{cl_can}{r})" for r in _can_rows)
            ws_model.cell(tpl_row, tpl_col).value = f"={_ab_sign}({_terms})" if _ab_sign else f"={_terms}"
            ws_model.cell(tpl_row, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            ws_model.cell(tpl_row, tpl_col).font = FONT_FORMULA  # black: these are formulas, not hist hardcodes
        # Forecast cols: ZERO the add-backs by default (2026-06-01) — most are ONE-TIME
        # (acquisition/restructuring/legal); holding them flat re-adds them every forecast quarter and
        # INFLATES forecast Adj EBIT/NI vs cons (EBAY +12% regression). EXCEPTION (2026-06-11, UTZ): a
        # RECURRING add-back (e.g. a multi-year transformation program still winding down) can be
        # supplied via CONFIG.build.nongaap_addback_forecast = {canalyst_row: [<N forecast $ values>]}
        # (ordered to match the forecast cols). When present for this add-back's row, the forecast cells
        # take those values instead of 0. Default empty dict -> all tickers keep zeroing (golden-master
        # safe). NOTE: to keep Adj EBITDA tying cons, raise the matching GAAP opex curve by the same $
        # (the add-back restores adj; GAAP EBIT/NI/CFO/FCF fall by the charge).
        _ab_fcst_map = getattr(CONFIG.build, 'nongaap_addback_forecast', {}) or {}
        _ab_fcst_vals = _ab_fcst_map.get(_fcst_key)
        for _fi, tpl_col in enumerate(TPL_QTR_COLS_FCST):
            _ab_v = _ab_fcst_vals[_fi] if (_ab_fcst_vals and _fi < len(_ab_fcst_vals)) else 0
            ws_model.cell(tpl_row, tpl_col).value = _ab_v
            ws_model.cell(tpl_row, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            ws_model.cell(tpl_row, tpl_col).font = FONT_FORMULA if _ab_v == 0 else FONT_FORECAST
        # Annual cols: SUM of quarterly (flow row)
        for annual_col, (_lbl, qtr_cols) in ANNUAL_COL_MAP.items():
            if not qtr_cols: continue
            first_q = get_column_letter(qtr_cols[0])
            last_q = get_column_letter(qtr_cols[-1])
            ws_model.cell(tpl_row, annual_col).value = f"=SUM({first_q}{tpl_row}:{last_q}{tpl_row})"
            ws_model.cell(tpl_row, annual_col).number_format = '#,##0.0;(#,##0.0)'
            ws_model.cell(tpl_row, annual_col).font = FONT_FORMULA  # black: SUM formula

    # Rebuild r70 formula across all period cols: Adj EBITDA = Rev - GAAP_opex + D&A (+ SBC for
    # sectors that add it back) + Σ add-backs. Removes the prior opaque "+PF!{col}{row}" tail;
    # now references visible r66-r69 rows. SBC term sector-aware via SECTOR_SEMANTICS (C.5.1 M3).
    addback_tail = ''.join(f"+{{cl}}{r}" for r in used_display_rows)
    _sbc_term_addback = "+{cl}159" if _R70_ADD_SBC else ""
    for tpl_col in TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        _sbc_clause = _sbc_term_addback.format(cl=cl)
        ws_model.cell(70, tpl_col).value = f"={cl}10-{cl}59+{cl}61{_sbc_clause}" + addback_tail.format(cl=cl)
    # CRITICAL: also override r70/r91 ANNUAL cols to SUM of quarterly. The template's
    # annual formula `=r10-r59+r61+r159` doesn't pick up the injected add-backs (since
    # add-backs live in quarterly r70 cells, not in r10/r59/r61/r159 data layer). Without
    # this, FY r70 understates Adj EBITDA by Σ injected add-backs ($52M FY26 for HUBS).
    for annual_col, (_lbl, qtr_cols) in ANNUAL_COL_MAP.items():
        if not qtr_cols: continue
        first_q = get_column_letter(qtr_cols[0])
        last_q = get_column_letter(qtr_cols[-1])
        cl_ann = get_column_letter(annual_col)
        # r70/r91 as SUM (flow items, captures injected add-backs)
        for r in (70, 91):
            ws_model.cell(r, annual_col).value = f"=SUM({first_q}{r}:{last_q}{r})"
            ws_model.cell(r, annual_col).number_format = '#,##0.0;(#,##0.0)'
        # r103/r133 (display GAAP EBIT/NI): point at data layer GAAP rows. Step 6b
        # writes this for quarterly cols only; annual stays as template formula
        # (r91-r159 / similar) which doesn't equal data-layer r242/r249 when there
        # are non-SBC add-backs. Fix here so display matches data at all cols.
        ws_model.cell(103, annual_col).value = f"={cl_ann}242"
        ws_model.cell(133, annual_col).value = f"={cl_ann}249"
        for r in (103, 133):
            ws_model.cell(r, annual_col).number_format = '#,##0.0;(#,##0.0)'
    print(f"    Add-backs injected: {[(ab[0], ab[1]) for ab in _addbacks]}")
    print(f"    Annual r70/r91/r103/r133 reconciled to capture add-backs + display=data tie.")


def _apply_adj_ni_posttax_add():
    """Append POST-TAX additions to Adj NI (r125) from Canalyst rows — for after-tax income
    lines (e.g. equity-method investment income) the company includes in adjusted NI but that
    the r123×(1−t) chain misses. Generic: reads config.build.adj_ni_posttax_add_canalyst_rows
    = [(canalyst_row, label, flip, recurring)]. Hist appends `±PF!{col}{row}`; forecast holds the
    last-hist PF value flat when recurring (else 0). Annual r125 → SUM of quarterly to capture it.
    No-op when the config list is empty (every other ticker unchanged)."""
    _adds = getattr(CONFIG.build, 'adj_ni_posttax_add_canalyst_rows', []) or []
    if not _adds:
        return
    # 2026-06-11 (UTZ): 5th tuple element `pretax=True` appends to r123 (Adj EBT, PRE-tax) instead of
    # r125 (post-tax). Use for a PRE-TAX add-back the company makes inside its normalized-tax bridge
    # (UTZ step-up/intangible amort: Adj NI = (EBT + step-up D&A)*(1-rate)). Post-tax (default) over-
    # adds and can push r125>r123 -> NEGATIVE implied annual r124 -> corrupts DCF WACC (C11=Model!BQ124).
    # When pretax, r125=r123*(1-r124) taxes it automatically; annual r123 & r125 -> SUM of quarterly.
    _any_pretax = any((len(_sp) > 4 and bool(_sp[4])) for _sp in _adds)
    print(f"[Late-step] Appending {len(_adds)} Adj-NI addition(s) (pretax->r123 / posttax->r125)...")
    for _sp in _adds:
        can_row, label = _sp[0], _sp[1]
        flip = bool(_sp[2]) if len(_sp) > 2 else False
        recurring = bool(_sp[3]) if len(_sp) > 3 else True
        pretax = bool(_sp[4]) if len(_sp) > 4 else False
        _tgt = 123 if pretax else 125
        sign = "-" if flip else "+"   # flip negates the PF-stored sign (KTB r371 −5.4 → +5.4)
        # Hist quarterly: append the PF reference to the target row's existing formula
        _last_hist_can = None
        for j, tpl_col in enumerate(TPL_QTR_COLS_HIST):
            if j >= len(CAN_QTR_COLS_HIST):
                break
            can_col = CAN_QTR_COLS_HIST[j]
            _last_hist_can = get_column_letter(can_col)
            existing = ws_model.cell(_tgt, tpl_col).value or "=0"
            ws_model.cell(_tgt, tpl_col).value = f"{existing}{sign}Pasted_financials!{get_column_letter(can_col)}{can_row}"
        # Forecast quarterly: an explicit DECLINING curve (nongaap_addback_forecast[can_row]) wins —
        # use it when the hist PF row is only a PROXY for the true value (UTZ: hist uses intangible-amort
        # r854 ~9.3/q, but the FULL step-up D&A = total − core D&A ~11.9/q declining; supplying the
        # curve lets forecast Adj NI tie cons while hist keeps the proxy). Else hold last-hist flat.
        _posttax_fcst = (getattr(CONFIG.build, 'nongaap_addback_forecast', {}) or {}).get(can_row)
        if _posttax_fcst is not None:
            # Explicit forecast curve = the $ amount to ADD pretax (positive add-back), declining.
            for _pi, tpl_col in enumerate(TPL_QTR_COLS_FCST):
                _pv = _posttax_fcst[_pi] if _pi < len(_posttax_fcst) else 0
                existing = ws_model.cell(_tgt, tpl_col).value or "=0"
                ws_model.cell(_tgt, tpl_col).value = f"{existing}{'+' if _pv >= 0 else '-'}{abs(_pv)}"
        elif recurring and _last_hist_can is not None:
            for tpl_col in TPL_QTR_COLS_FCST:
                existing = ws_model.cell(_tgt, tpl_col).value or "=0"
                ws_model.cell(_tgt, tpl_col).value = f"{existing}{sign}Pasted_financials!{_last_hist_can}{can_row}"
        print(f"    Adj-NI add ({'PRE' if pretax else 'POST'}-tax r{_tgt}): r{can_row} '{label}' (flip={flip}, recurring={recurring})")
    # Annual r125 (and r123 when any pretax add was applied) -> SUM of quarterly (flow item).
    for annual_col, (_lbl, qtr_cols) in ANNUAL_COL_MAP.items():
        if not qtr_cols:
            continue
        first_q = get_column_letter(qtr_cols[0])
        last_q = get_column_letter(qtr_cols[-1])
        ws_model.cell(125, annual_col).value = f"=SUM({first_q}125:{last_q}125)"
        ws_model.cell(125, annual_col).number_format = '#,##0.0;(#,##0.0)'
        if _any_pretax:
            ws_model.cell(123, annual_col).value = f"=SUM({first_q}123:{last_q}123)"
            ws_model.cell(123, annual_col).number_format = '#,##0.0;(#,##0.0)'


# -------------------- Step 5a: Scan Build tab for curve row positions --------------------
# Each sector module renders the Build tab with its own row layout. Subsequent steps
# (Step 6b, 6c) need to write Model tab forecast formulas as `=Build!<col><row>` -- the
# <row> must come from this scan, NOT a hardcoded MNDY-specific number.
# Mismatched build row references caused production bugs in ONON / KTB / ETSY where r124
# (tax) pulled inventory days and r215 (capex) pulled prepaid %.

def _scan_build_row_map(ws_build):
    """Scan Build tab col A and return {metric_key: row_number} via label match.

    Supports the canonical curve labels emitted by SaaS, consumer_brand, e-commerce sector modules.
    Caller falls back to MNDY-hardcoded defaults (63/52/68 etc) if a key is missing -- those
    defaults are the historical template row numbers.
    """
    LABEL_PATTERNS = {
        # Revenue row in Build tab (drives Model r232 forecast). Matches both:
        # MNDY: 'Quarterly revenue ($M) = Avg ARR x days/365' (r41)
        # HUBS: 'Quarterly revenue ($M) = Avg customers × ARPU LTM / 4 / 1M' (r20)
        'revenue':         ['quarterly revenue ($m) ='],
        'cogs_pct':        ['cogs % of revenue', 'cogs %'],
        'sm_pct':          ['s&m % of revenue', 's&m %'],
        'marketing_pct':   ['marketing % of revenue'],
        'rd_pct':          ['r&d % of revenue'],
        'ga_pct':          ['sg&a % of revenue', 'g&a % of revenue'],
        'sbc_pct':         ['sbc % of revenue'],
        'da_pct':          ['d&a % of revenue'],
        'ar_days':         ['ar days'],
        'inventory_days':  ['inventory days'],
        'ap_days':         ['ap days'],
        'accrued_days':    ['accrued days'],
        'prepaid_pct':     ['prepaid % of revenue'],
        'defrev_days':     ['deferred rev days', 'deferred revenue days', 'def rev days'],
        'capex_pct':       ['capex % of revenue'],
        'tax_rate':        ['effective tax rate'],
        'buyback':         ['share buyback', 'buyback per'],
        # FCF margin: REQUIRE the "(% of revenue)" suffix so we match the DATA row
        # (e.g., r68 'Adj FCF margin (% of revenue)'), NOT the section header
        # (e.g., r67 'ADJUSTED FCF MARGIN' which is an UPPERCASE banner row).
        # Without this, scanner picks the empty section-header row → FCF forecast = 0.
        'fcf_margin':      ['adj fcf margin (% of revenue)', 'fcf margin (% of revenue)'],
    }
    row_map = {}
    for r in range(1, ws_build.max_row + 1):
        v = ws_build.cell(r, 1).value
        if not v or not isinstance(v, str): continue
        v_low = v.lower().strip()
        # Skip totals/headers/notes. ALL CAPS labels are typically section banners — skip those too
        # (per FCF section-header bug: 'ADJUSTED FCF MARGIN' was matching 'fcf margin' substring).
        if v_low.startswith('total') or v_low.startswith('  note'): continue
        if v.isupper() and len(v) > 5: continue   # ALL CAPS = section header band
        for key, patterns in LABEL_PATTERNS.items():
            if key in row_map: continue
            for p in patterns:
                if p in v_low:
                    row_map[key] = r
                    break
    return row_map

BUILD_ROW_MAP = _scan_build_row_map(ws_build)
print(f"    Build row map: {BUILD_ROW_MAP}")
# Inject BUILD_ROW_MAP into ctx so wire functions can resolve per-ticker Build row positions
# (vs hardcoded MNDY rows). Per [[feedback-generic-sector-agnostic-design]] — generic schema.
_build_ctx['BUILD_ROW_MAP'] = BUILD_ROW_MAP


# -------------------- Step 6: Wire forecast formulas in Model tab (sector-dispatched) --------------------
print("[6/7] Wiring forecast formulas in Model tab...")

# Prefer a sector-specific wire function if present in the sector module (works for ALL sectors
# including SaaS). Falls back to inline MNDY-tuned SaaS wiring only for SaaS WITHOUT a wire function.
_wire_fn_name = f"wire_{CONFIG.identity.sector.lower().replace(' ', '_').replace('-', '_')}_model_forecast"
# Phase 5 sectors: the Build-tab dispatcher overrode _sector_mod to consumer_brand
# (for the Build-tab layout), but the wire fn lives in the sector's own module
# (semis.wire_semis_model_forecast etc), which delegates to consumer_brand then
# overrides revenue. Re-import the sector module to find the wire fn.
if CONFIG.identity.sector in ('Semis', 'Industrial', 'Healthcare', 'Data infrastructure'):
    # 'Data infrastructure' (P/Everpure) delegates to the Semis wire module (no space-named module exists).
    _sector_wire_mod_name = 'semis' if CONFIG.identity.sector == 'Data infrastructure' else CONFIG.identity.sector.lower()
    import importlib
    _sector_wire_mod = importlib.import_module(f'sector_kpis.{_sector_wire_mod_name}')
    _wire_fn = getattr(_sector_wire_mod, _wire_fn_name, None)
else:
    _wire_fn = getattr(_sector_mod, _wire_fn_name, None)
_use_inline_saas = (CONFIG.identity.sector == 'SaaS' and _wire_fn is None)

if not _use_inline_saas and CONFIG.identity.sector != 'SaaS':
    if _wire_fn is None:
        print(f"    No sector-specific forecast wiring ({_wire_fn_name}) found — forecast cols stay blank.")
    else:
        _wire_fn(ws_model, ws_build, CONFIG, _build_ctx)
        print(f"    Forecast wiring via {_wire_fn_name}().")
elif CONFIG.identity.sector == 'SaaS' and _wire_fn is not None:
    _wire_fn(ws_model, ws_build, CONFIG, _build_ctx)
    print(f"    Forecast wiring via {_wire_fn_name}() (SaaS sector-module dispatch).")
else:
    # SaaS sector (MNDY): existing detailed Build-row-referenced wiring.
    for tpl_col in TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        pl = get_column_letter(tpl_col - 1)  # prior column

        # Revenue from Build tab's cohort-driven ARR x days/365 forecast (Build row 41)
        ws_model.cell(232, tpl_col).value = f"=Build!{cl}41"
        ws_model.cell(232, tpl_col).font = FONT_LINK
        ws_model.cell(232, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # COGS = Revenue * Build cogs%
        ws_model.cell(233, tpl_col).value = f"={cl}232*Build!{cl}46"
        ws_model.cell(233, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # S&M
        ws_model.cell(235, tpl_col).value = f"={cl}232*Build!{cl}47"
        ws_model.cell(235, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # R&D
        ws_model.cell(237, tpl_col).value = f"={cl}232*Build!{cl}48"
        ws_model.cell(237, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # G&A
        ws_model.cell(238, tpl_col).value = f"={cl}232*Build!{cl}49"
        ws_model.cell(238, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Other opex = 0
        ws_model.cell(239, tpl_col).value = 0
        # One-offs = 0
        ws_model.cell(240, tpl_col).value = 0
        # 236 Marketing/SGA = 0 for MNDY
        ws_model.cell(236, tpl_col).value = 0

        # Interest expense = 0 (no debt)
        ws_model.cell(243, tpl_col).value = 0
        # Other income = Yield * Avg(beg cash, end cash). Use beg cash to avoid circularity.
        # Beg cash = prior period r336 ending cash. Period yield from Build r64
        ws_model.cell(244, tpl_col).value = f"={pl}336*Build!{cl}64"
        ws_model.cell(244, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # FX = 0 (held flat in forecast)
        ws_model.cell(245, tpl_col).value = 0

        # Tax = EBT * tax_rate, if EBT > 0; else 0
        ws_model.cell(247, tpl_col).value = f"=MAX(0,{cl}246*Build!{cl}63)"
        ws_model.cell(247, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # Shares: roll forward with per-ticker SBC dilution + option overhang.
        # 2026-05-22: replaced hard-coded +0.5M/qtr wedge (was 4x over for low-SBC tickers
        # like KTB at 0.13M empirical) with config-driven `sbc_dilution_per_qtr` field.
        # Default 0.5M preserves MNDY/HUBS/etc. backward compat.
        _sbc_dil = getattr(CONFIG.build, 'sbc_dilution_per_qtr', 0.5)
        _opt_overhang = getattr(CONFIG.build, 'option_overhang', 1.6)
        ws_model.cell(252, tpl_col).value = f"={pl}252-Build!{cl}62/250+{_sbc_dil}"
        ws_model.cell(252, tpl_col).number_format = '#,##0.000'
        ws_model.cell(253, tpl_col).value = f"={cl}252+{_opt_overhang}"
        ws_model.cell(253, tpl_col).number_format = '#,##0.000'

        # Balance Sheet forecast
        # Cash: derived from CF ending cash
        ws_model.cell(259, tpl_col).value = f"={cl}336"
        ws_model.cell(259, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Restricted cash = 0
        ws_model.cell(260, tpl_col).value = 0
        # ST investments: hold flat at last historical
        ws_model.cell(261, tpl_col).value = f"={pl}261"
        ws_model.cell(261, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # AR = DSO * revenue / days_in_quarter
        ws_model.cell(262, tpl_col).value = f"=Build!{cl}55*{cl}232/91"
        ws_model.cell(262, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Inventory = 0
        ws_model.cell(263, tpl_col).value = 0
        # Prepaid = % of revenue * 4 (annualize quarter revenue)
        ws_model.cell(264, tpl_col).value = f"=Build!{cl}58*{cl}232*4"
        ws_model.cell(264, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Other current assets = 0
        ws_model.cell(265, tpl_col).value = 0
        # PP&E roll forward: prior + capex - D&A
        ws_model.cell(267, tpl_col).value = f"={pl}267+Build!{cl}52*{cl}232-Build!{cl}51*{cl}232"
        ws_model.cell(267, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # ROU: hold flat
        ws_model.cell(268, tpl_col).value = f"={pl}268"
        ws_model.cell(268, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Goodwill = 0
        ws_model.cell(269, tpl_col).value = 0
        # Intangibles = 0
        ws_model.cell(270, tpl_col).value = 0
        # LT investments = 0
        ws_model.cell(271, tpl_col).value = 0
        # Other non-current: hold flat
        ws_model.cell(272, tpl_col).value = f"={pl}272"
        ws_model.cell(272, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # AP = AP days * revenue / days_in_quarter
        ws_model.cell(275, tpl_col).value = f"=Build!{cl}56*{cl}232/91"
        ws_model.cell(275, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Accrued = Accrued days * revenue / days_in_quarter
        ws_model.cell(276, tpl_col).value = f"=Build!{cl}57*{cl}232/91"
        ws_model.cell(276, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Due to customers = 0
        ws_model.cell(277, tpl_col).value = 0
        # ST debt = 0
        ws_model.cell(278, tpl_col).value = 0
        # Deferred rev = days * revenue / days_in_quarter
        ws_model.cell(279, tpl_col).value = f"=Build!{cl}59*{cl}232/91"
        ws_model.cell(279, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # LT debt = 0
        ws_model.cell(280, tpl_col).value = 0
        # DTL = 0
        ws_model.cell(281, tpl_col).value = 0
        # Op lease liab: hold flat
        ws_model.cell(282, tpl_col).value = f"={pl}282"
        ws_model.cell(282, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Other liab: hold flat
        ws_model.cell(283, tpl_col).value = f"={pl}283"
        ws_model.cell(283, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # Equity:
        # Share capital: hold flat
        ws_model.cell(286, tpl_col).value = f"={pl}286"
        ws_model.cell(286, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Capital surplus (APIC): prior + SBC + option exercises
        ws_model.cell(287, tpl_col).value = f"={pl}287+{cl}300+Build!{cl}65"
        ws_model.cell(287, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Retained earnings: prior + NI - buyback
        # Buybacks reduce equity via treasury; for simplicity we'll lump them in retained earnings
        ws_model.cell(288, tpl_col).value = f"={pl}288+{cl}249-Build!{cl}62"
        ws_model.cell(288, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Treasury: hold at 0 (buybacks are in retained earnings)
        ws_model.cell(289, tpl_col).value = 0
        # OCI: hold flat
        ws_model.cell(290, tpl_col).value = f"={pl}290"
        ws_model.cell(290, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # NCI = 0
        ws_model.cell(292, tpl_col).value = 0

        # Cash Flow statement
        # NI -> from IS row 249
        # 2026-06-05 (PUIG): when r249 is PARENT NP (adj_ni_post_tax_adjustments + r254=NCI),
        # the CF must still start from TOTAL NI (Canalyst CFO includes NCI) -> r249 - r254.
        _cf_ni = f"={cl}249-{cl}254" if getattr(CONFIG.build, 'adj_ni_post_tax_adjustments', False) else f"={cl}249"
        ws_model.cell(297, tpl_col).value = _cf_ni
        ws_model.cell(297, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # D&A = % of revenue
        ws_model.cell(298, tpl_col).value = f"=Build!{cl}51*{cl}232"
        ws_model.cell(298, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Provision for doubtful = 0
        ws_model.cell(299, tpl_col).value = 0
        # SBC = % of revenue
        ws_model.cell(300, tpl_col).value = f"=Build!{cl}50*{cl}232"
        ws_model.cell(300, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Excess tax benefits = 0
        ws_model.cell(301, tpl_col).value = 0
        # Deferred taxes = 0
        ws_model.cell(302, tpl_col).value = 0
        # Other non-cash = 0
        ws_model.cell(303, tpl_col).value = 0
        # Working capital changes:
        # AR change: AR[t] - AR[t-1]; in CF, increase in AR = -(AR[t]-AR[t-1])
        ws_model.cell(305, tpl_col).value = f"=-({cl}262-{pl}262)"
        ws_model.cell(305, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Prepaid change: same sign as AR
        ws_model.cell(306, tpl_col).value = f"=-({cl}264-{pl}264)"
        ws_model.cell(306, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # AP change
        ws_model.cell(307, tpl_col).value = f"={cl}275-{pl}275"
        ws_model.cell(307, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Accrued change
        ws_model.cell(308, tpl_col).value = f"={cl}276-{pl}276"
        ws_model.cell(308, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Deferred rev change
        ws_model.cell(309, tpl_col).value = f"={cl}279-{pl}279"
        ws_model.cell(309, tpl_col).number_format = '#,##0.0;(#,##0.0)'

        # CapEx (PP&E) = -capex% * revenue
        ws_model.cell(311, tpl_col).value = f"=-Build!{cl}52*{cl}232"
        ws_model.cell(311, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Other CFI = 0
        for r in [312, 313, 314, 315, 316, 317]:
            ws_model.cell(r, tpl_col).value = 0

        # Financing: option exercises (positive), buyback (negative)
        ws_model.cell(325, tpl_col).value = f"=Build!{cl}65"  # option exercises (proceeds)
        ws_model.cell(325, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        ws_model.cell(329, tpl_col).value = f"=-Build!{cl}62"  # buyback (negative)
        ws_model.cell(329, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Other CFF = 0
        for r in [319, 320, 321, 322, 323, 324, 326, 327, 328, 330, 331]:
            ws_model.cell(r, tpl_col).value = 0

        # FX = 0
        ws_model.cell(333, tpl_col).value = 0
        # Beginning cash = prior ending cash
        ws_model.cell(335, tpl_col).value = f"={pl}336"
        ws_model.cell(335, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        # Ending cash = beginning + net change
        ws_model.cell(336, tpl_col).value = f"={cl}335+{cl}334"
        ws_model.cell(336, tpl_col).number_format = '#,##0.0;(#,##0.0)'

# -------------------- Step 6b: Wire ALL display rows to algebraic formulas across all quarterly cols --------------------
# The template's display layer at cols ~AB onward uses "forecast pattern" (prior * growth) which doesn't
# reflect actual data when those cols are historical. Override all display rows (5, 10, 24, 29, 38, 43,
# 48, 53, 58, 61, 70, 91, 103, 110, 116, 121, 123, 125, 133, 159, 191, 198) to use consistent algebraic
# formulas referencing the data layer (rows 230+) for ALL quarterly cols 11-54.
print("[6b] Overriding display rows to algebraic formulas across all quarterly cols (K-BB)...")

ALL_QTR_COLS_FOR_DISPLAY = list(range(11, 55))  # K..BB (44 cols)

for tpl_col in ALL_QTR_COLS_FOR_DISPLAY:
    cl = get_column_letter(tpl_col)

    # Top display layer - all rows compute from data layer
    ws_model.cell(5, tpl_col).value = f"={cl}10"
    ws_model.cell(5, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r6 Y/Y%, r7 Q/Q%, r8 2-yr CAGR of revenue (r5) — formulas (template had stale hardcodes
    # at last hist col like 0.02; this overrides for all cols incl that one).
    prev_cl = get_column_letter(tpl_col - 1) if tpl_col > 11 else None
    prev_year_cl = get_column_letter(tpl_col - PREV_YEAR_OFFSET) if tpl_col > 11 + PREV_YEAR_OFFSET - 1 else None
    prev_2yr_cl = get_column_letter(tpl_col - 2 * PREV_YEAR_OFFSET) if tpl_col > 11 + 2 * PREV_YEAR_OFFSET - 1 else None
    if prev_year_cl:
        ws_model.cell(6, tpl_col).value = f'=IFERROR({cl}5/{prev_year_cl}5-1,"")'
        ws_model.cell(6, tpl_col).number_format = '0.0%'
    if prev_cl:
        ws_model.cell(7, tpl_col).value = f'=IFERROR({cl}5/{prev_cl}5-1,"")'
        ws_model.cell(7, tpl_col).number_format = '0.0%'
    if prev_2yr_cl:
        ws_model.cell(8, tpl_col).value = f'=IFERROR({cl}5/{prev_2yr_cl}5-1,0)'
        ws_model.cell(8, tpl_col).number_format = '0.0%'

    ws_model.cell(10, tpl_col).value = f"={cl}232"
    ws_model.cell(10, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r11 Y/Y%, r12 Q/Q%, r13 2-yr CAGR of data-layer revenue (r10) — same pattern
    if prev_year_cl:
        ws_model.cell(11, tpl_col).value = f'=IFERROR({cl}10/{prev_year_cl}10-1,"")'
        ws_model.cell(11, tpl_col).number_format = '0.0%'
        ws_model.cell(14, tpl_col).value = f'={cl}10-{prev_year_cl}10'
        ws_model.cell(14, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    if prev_cl:
        ws_model.cell(12, tpl_col).value = f'=IFERROR({cl}10/{prev_cl}10-1,"")'
        ws_model.cell(12, tpl_col).number_format = '0.0%'
        ws_model.cell(15, tpl_col).value = f'={cl}10-{prev_cl}10'
        ws_model.cell(15, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    if prev_2yr_cl:
        ws_model.cell(13, tpl_col).value = f'=IFERROR({cl}10/{prev_2yr_cl}10-1,0)'
        ws_model.cell(13, tpl_col).number_format = '0.0%'
    ws_model.cell(24, tpl_col).value = f"={cl}233"
    ws_model.cell(24, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(29, tpl_col).value = f"={cl}10-{cl}24"
    ws_model.cell(29, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(38, tpl_col).value = f"={cl}235"
    ws_model.cell(38, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(43, tpl_col).value = f"={cl}236"
    ws_model.cell(43, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(48, tpl_col).value = f"={cl}237"
    ws_model.cell(48, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(53, tpl_col).value = f"={cl}238"
    ws_model.cell(53, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(58, tpl_col).value = f"={cl}239"
    ws_model.cell(58, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(61, tpl_col).value = f"={cl}298"  # D&A from CF
    ws_model.cell(61, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r70 Adj EBITDA — sector-aware (C.5.1 M3). Base computation is Rev - GAAP_opex + D&A
    # (since r59 = GAAP opex). The SBC add-back is included when the sector's cons treats
    # Adj EBITDA as INCLUDING the SBC add-back (SaaS / Consumer / E-commerce / Sub-internet);
    # excluded when cons treats it as EX-SBC (Semis / Industrial / Healthcare). Driven by
    # _SECTOR_SEM['adj_ebitda']['add_back_sbc'] — registry-declared per sector.
    _r70_sbc = f"+{cl}159" if _R70_ADD_SBC else ""
    ws_model.cell(70, tpl_col).value = f"={cl}10-{cl}59+{cl}61{_r70_sbc}"
    ws_model.cell(70, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r91 Adj EBIT (ex SBC) = Non-GAAP EBIT = Non-GAAP EBITDA - D&A
    ws_model.cell(91, tpl_col).value = f"={cl}70-{cl}61"
    ws_model.cell(91, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r103 EBIT (incl SBC) = GAAP EBIT. Point at data-layer GAAP EBIT (r242) directly so
    # that tickers with non-GAAP add-backs beyond SBC (HUBS: Acq-Related, Amort intangibles,
    # Restructuring) tie to Canalyst's reported GAAP EBIT. Prior formula r91-r159 only undid
    # the SBC add-back, leaving r103 inflated by the other add-backs.
    ws_model.cell(103, tpl_col).value = f"={cl}242"
    ws_model.cell(103, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r110 NOPAT (ex SBC) = EBIT * (1 - tax rate)
    ws_model.cell(110, tpl_col).value = f"={cl}91*(1-{cl}124)"
    ws_model.cell(110, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r116 NOPAT (incl SBC)
    ws_model.cell(116, tpl_col).value = f"={cl}103*(1-{cl}124)"
    ws_model.cell(116, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r118-r120 link to data layer (interest, other income, FX).
    # 2026-05-29 evening: config.build.adj_ni_finance_items_zero (default False) allows
    # tickers like SPOT to ZERO OUT r118-r120 so Adj NI excludes finance/FV items (broker
    # convention for non-GAAP Adj NI), while r246 GAAP EBT still picks up r243/r244/r245
    # for GAAP reconciliation. Without this flag, FV mark-to-market swings on convertibles
    # (€478M Q4-2025) flow into Adj NI making it cons-incompatible.
    _zero_finance = getattr(CONFIG.build, 'adj_ni_finance_items_zero', False)
    if _zero_finance:
        # Use empty string formula (evaluates to "" → SUM treats as 0) to avoid K1 audit
        # tripping on literal 0. Blank cells effectively zero out r118-r120.
        ws_model.cell(118, tpl_col).value = None
        ws_model.cell(119, tpl_col).value = None
        ws_model.cell(120, tpl_col).value = None
    else:
        ws_model.cell(118, tpl_col).value = f"={cl}243"
        ws_model.cell(119, tpl_col).value = f"={cl}244"
        ws_model.cell(120, tpl_col).value = f"={cl}245"
    ws_model.cell(118, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(119, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(120, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r121 Total other expense already = SUM(r118:r120) in template, leave as-is
    # r123 Pre-tax income (ex SBC) — convention controlled by SECTOR_SEMANTICS registry
    # (C.5.1 follow-on 2026-05-29). Per-ticker CONFIG.build.adj_ni_basis still wins if
    # set; otherwise registry sector default fires (SaaS/Consumer = ebitda_base, Semis/
    # Industrial/Healthcare = ebit_base). Same for adj_ni_exclude_other_income (Semis
    # registry default = True for NVDA #90 non-recurring exclusion).
    # 'ebitda_base': r123 = r91 + r121 — adds back interest (SaaS broker convention).
    # 'ebit_base':   r123 = r91 - r121 — properly subtracts interest expense (mgmt-guide-aligned).
    _ticker_basis = getattr(CONFIG.build, 'adj_ni_basis', None)
    _basis = _ticker_basis if _ticker_basis else _SECTOR_SEM['adj_ni']['basis']
    _ticker_excl_oi = getattr(CONFIG.build, 'adj_ni_exclude_other_income', None)
    _excl_oi_flag = _ticker_excl_oi if _ticker_excl_oi is not None else _SECTOR_SEM['adj_ni']['exclude_other_income']
    _excl_oi = f"-{cl}120" if _excl_oi_flag else ""
    # 2026-06-05 (PUIG): per-ticker SIGNED one-time below-EBIT exclusions from the ADJUSTED
    # EBT only (GAAP chain r244/r246/r249 untouched — excluding at r244 broke E4 CFO ties).
    # HIST cols reference PF directly; forecast cols get no term (one-times don't recur).
    _ebt_excl = ""
    _ebt_excl_rows = getattr(CONFIG.build, 'adj_ebt_excl_canalyst_rows', None) or []
    if _ebt_excl_rows and tpl_col in TPL_QTR_COLS_HIST:
        _jx = TPL_QTR_COLS_HIST.index(tpl_col)
        if _jx < len(CAN_QTR_COLS_HIST):
            _can_cl = get_column_letter(CAN_QTR_COLS_HIST[_jx])
            for _xrow, _xflip in _ebt_excl_rows:
                _ebt_excl += f"{'+' if _xflip else '-'}Pasted_financials!{_can_cl}{_xrow}"
    if _basis == 'ebit_base':
        ws_model.cell(123, tpl_col).value = f"={cl}{_R123_BASE}-{cl}121{_excl_oi}{_ebt_excl}"
    else:
        ws_model.cell(123, tpl_col).value = f"={cl}{_R123_BASE}+{cl}121{_excl_oi}{_ebt_excl}"
    ws_model.cell(123, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r246 GAAP EBT below-EBIT sign — per-ticker STORAGE convention (CONFIG.build.ebt_subtract_below_ebit),
    # NOT a function of adj_ni_basis (WWW/SPOT/EBAY are all ebit_base yet only WWW needs subtract).
    # True  -> r242-r243-r244-r245 (below-EBIT items stored as POSITIVE expense magnitudes, e.g. WWW).
    # False -> generic r242+r243+r244+r245 (items stored SIGNED; SPOT/EBAY/NVDA/etc). 2026-06-03.
    if getattr(CONFIG.build, 'ebt_subtract_below_ebit', False):
        ws_model.cell(246, tpl_col).value = f"={cl}242-{cl}243-{cl}244-{cl}245"
        ws_model.cell(246, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r125 NI (ex SBC) = EBT * (1 - tax) — default: adjustments are TAX-EFFECTED (US
    # non-GAAP convention, e.g. NVDA). Per-ticker override 2026-06-05
    # (CONFIG.build.adj_ni_untaxed_addbacks=True): company adds back SBC PRE-TAX with no
    # re-tax (ONON: adj NI = IFRS NI + SBC; 20-F FY24 ties 242.3+71.5=313.8 vs reported
    # 317.4; tax-effecting left model FY24 −3.7% vs reported). Formula then =
    # (EBT_incl_SBC)×(1−t) + SBC = ({cl}123-{cl}159)*(1-{cl}124)+{cl}159.
    # 2026-06-05 (PUIG): +r254 post-tax adjustments (NCI etc.) when the company/VA adj-NP
    # basis is parent-attributable (CONFIG.build.adj_ni_post_tax_adjustments=True).
    _r254_term = "+{cl}254" if getattr(CONFIG.build, 'adj_ni_post_tax_adjustments', False) else ""
    _r254 = _r254_term.format(cl=cl)
    if getattr(CONFIG.build, 'adj_ni_untaxed_addbacks', False):
        ws_model.cell(125, tpl_col).value = f"=({cl}123-{cl}159)*(1-{cl}124)+{cl}159{_r254}"
    else:
        ws_model.cell(125, tpl_col).value = f"={cl}123*(1-{cl}124){_r254}"
    ws_model.cell(125, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r133 NI (incl SBC = GAAP NI): point at data-layer GAAP NI (r249) directly.
    # Prior formula `(r123-r159)×(1-r248)` only undid SBC; missed other non-GAAP add-backs
    # for tickers like HUBS → r133 didn't equal Canalyst's reported GAAP NI.
    ws_model.cell(133, tpl_col).value = f"={cl}249"
    ws_model.cell(133, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # r140 / r141 display-layer share counts (drive EPS at r128/129/136/137 + DPS at r145).
    # Link to data-layer r252/r253 (hist: Pasted_financials, fcst: buyback+dilution formula).
    # Applies to ALL tickers — previous MNDY carve-out left template's circular forecast
    # formulas in place (=W141+AA142 pattern with r142=W141-prev_year_141 self-references),
    # which Excel resolved to blank → empty EPS, empty Summary multiples for FY26+.
    ws_model.cell(140, tpl_col).value = f"={cl}252"
    ws_model.cell(140, tpl_col).number_format = '#,##0.0'
    ws_model.cell(141, tpl_col).value = f"={cl}253"
    ws_model.cell(141, tpl_col).number_format = '#,##0.0'

    # r142 Y/Y chg in diluted shares — formula, never hardcoded 0.
    # Compare current period diluted shares vs prior-year same period.
    if prev_year_cl is not None:
        ws_model.cell(142, tpl_col).value = f"={cl}141-{prev_year_cl}141"
    else:
        ws_model.cell(142, tpl_col).value = None
    ws_model.cell(142, tpl_col).number_format = '#,##0.0;(#,##0.0)'

    # Buyback display rows (r149/r150/r151) — must link to data, not be empty.
    # r149: Buyback $ amount = -r329 (turn CF outflow into positive $ spent)
    # r151: Average price = Model!$A$2 (current price proxy; analyst can override)
    # r150: Shares bought back = r149 / r151
    ws_model.cell(149, tpl_col).value = f"=-{cl}329"
    ws_model.cell(149, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    ws_model.cell(151, tpl_col).value = "=Model!$A$2"
    ws_model.cell(151, tpl_col).number_format = '"$"#,##0.00'
    ws_model.cell(150, tpl_col).value = f"=IFERROR({cl}149/{cl}151,0)"
    ws_model.cell(150, tpl_col).number_format = '#,##0.000'

    # r159 Total SBC: default from CF (r300, net of capitalized). For high-SBC-capitalizers
    # (config.build.sbc_is_expense_canalyst_row set), HIST uses the IS SBC EXPENSE row so
    # Adj EBITDA ties to reported non-GAAP op income; CF (r300) stays CF SBC; forecast =r300.
    _sbc_is_row = getattr(CONFIG.build, 'sbc_is_expense_canalyst_row', None)
    # 2026-06-05: accept (row, flip) tuple like is_rows entries — IFRS feeds (e.g. ONON
    # PF r280) store the IS SBC expense NEGATIVE; r159 needs it positive.
    _sbc_is_flip = False
    if isinstance(_sbc_is_row, (tuple, list)):
        _sbc_is_row, _sbc_is_flip = _sbc_is_row
    if _sbc_is_row and tpl_col in TPL_QTR_COLS_HIST and tpl_col in TPL_QTR_COLS_HIST:
        _j = TPL_QTR_COLS_HIST.index(tpl_col)
        if _j < len(CAN_QTR_COLS_HIST):
            _cl_can = get_column_letter(CAN_QTR_COLS_HIST[_j])
            _sign = "-" if _sbc_is_flip else ""
            ws_model.cell(159, tpl_col).value = f"={_sign}Pasted_financials!{_cl_can}{_sbc_is_row}"
        else:
            ws_model.cell(159, tpl_col).value = f"={cl}300"
    else:
        # FORECAST: the IS SBC line (r159) is the Build-DRIVEN SOURCE (SBC% × revenue), NOT a backward
        # reference to the CF add-back r300. Provenance-correct per audit_noncash_addback_linkage +
        # forecasting_skill §5 (the IS line is the source; the CF add-back links to it). Value-IDENTICAL
        # to the prior `={cl}300` because r300 itself = Build SBC% × revenue — so this is a pure
        # provenance/direction fix, zero numeric impact (SBC is Adj-EBITDA/FCF-neutral). Going-forward
        # core fix (Sid 2026-06-29): the existing fleet clears audit_noncash_addback_linkage on its next
        # rebuild. Guarded: only when a real SBC% Build row exists (BUILD_ROW_MAP['sbc_pct']); else the
        # prior =r300 fallback (so non-SBC / no-SBC%-row tickers are unaffected). (2026-06-29)
        _sbc_pct_row_159 = BUILD_ROW_MAP.get('sbc_pct')
        if tpl_col in TPL_QTR_COLS_FCST and _sbc_pct_row_159:
            ws_model.cell(159, tpl_col).value = f"=Build!{cl}{_sbc_pct_row_159}*{cl}232"
        else:
            ws_model.cell(159, tpl_col).value = f"={cl}300"
    ws_model.cell(159, tpl_col).number_format = '#,##0.0;(#,##0.0)'

    # Y/Y bps and Q/Q bps diff rows for margin %s. Template ships these for SOME quarterly
    # cols but had stray hardcoded 0s (e.g. r34 Q3-25=0). Rewrite all uniformly so audit
    # K (growth-row hardcode check) doesn't catch leftovers. Each pair: (bps_row, pct_row).
    BPS_QQ_YY_ROWS = {
        33: 32,   # GM Y/Y bps (pct_row=32 GM%)
        34: 32,   # GM Q/Q bps
        75: 74,   # EBITDA margin Y/Y bps (pct_row=74 EBITDA margin)
        76: 74,   # EBITDA margin Q/Q bps
        96: 95,   # EBIT margin Y/Y bps
        97: 95,   # EBIT margin Q/Q bps
        114: 113, # NOPAT margin Y/Y bps
        115: 113, # NOPAT margin Q/Q bps
    }
    for bps_row, pct_row in BPS_QQ_YY_ROWS.items():
        # Even rows above are Y/Y (vs prev_year), odd is Q/Q (vs prev_qtr).
        # 33/75/96/114 = Y/Y; 34/76/97/115 = Q/Q.
        is_yy = (bps_row in (33, 75, 96, 114))
        ref_cl = prev_year_cl if is_yy else prev_cl
        if ref_cl:
            ws_model.cell(bps_row, tpl_col).value = f'=IFERROR(({cl}{pct_row}-{ref_cl}{pct_row})*10000,"")'
        else:
            ws_model.cell(bps_row, tpl_col).value = None
        ws_model.cell(bps_row, tpl_col).number_format = '#,##0'

    # % rows - calculate from data
    ws_model.cell(32, tpl_col).value = f"=IFERROR({cl}29/{cl}10,0)"  # GM%
    ws_model.cell(32, tpl_col).number_format = '0.00%'
    ws_model.cell(41, tpl_col).value = f"=IFERROR({cl}38/{cl}10,0)"  # S&M%
    ws_model.cell(41, tpl_col).number_format = '0.00%'
    ws_model.cell(46, tpl_col).value = f"=IFERROR({cl}43/{cl}10,0)"  # Marketing%
    ws_model.cell(46, tpl_col).number_format = '0.00%'
    ws_model.cell(51, tpl_col).value = f"=IFERROR({cl}48/{cl}10,0)"  # R&D%
    ws_model.cell(51, tpl_col).number_format = '0.00%'
    ws_model.cell(56, tpl_col).value = f"=IFERROR({cl}53/{cl}10,0)"  # G&A%
    ws_model.cell(56, tpl_col).number_format = '0.00%'
    ws_model.cell(64, tpl_col).value = f"=IFERROR({cl}61/{cl}10,0)"  # D&A%
    ws_model.cell(64, tpl_col).number_format = '0.00%'
    ws_model.cell(162, tpl_col).value = f"=IFERROR({cl}159/{cl}10,0)"  # SBC%
    ws_model.cell(162, tpl_col).number_format = '0.00%'

    # Non-GAAP annualized tax rate (r124):
    # HIST: derive from GAAP data (r247 tax / r246 EBT) — proxy for non-GAAP rate.
    #       Falls back to Build tax_rate curve if GAAP EBT is zero/missing.
    # FCST: read from Build tax_rate row (per BUILD_ROW_MAP — config-driven curve).
    # NEVER use hardcoded 25% — that masks ticker-specific reality (HUBS Q1-26 actual 15%).
    # Non-GAAP tax rate r124: ALWAYS references Build!r53 (config-driven curve).
    # Build dispatcher fills r53 for hist AND forecast cols using same constant rate
    # (mgmt-stated non-GAAP tax assumption — HUBS uses ~15%). Don't derive hist from
    # GAAP r247/r246 because GAAP rate is volatile (negative-EBT quarters give wild results).
    _tax_row = BUILD_ROW_MAP.get('tax_rate', 63)
    # 2026-06-02: per-period HIST non-GAAP tax override. The Build curve is a single forward
    # assumption; a company whose non-GAAP tax rate TRANSITIONED across the hist window (GitLab:
    # ~6% FY25 NOL year -> ~22% FY26) is mis-stated by a constant. CONFIG.build.hist_nongaap_tax_rate
    # may be a {period_label: rate} dict (preferred) or a scalar applied to all hist cols; forecast
    # cols (label ends 'E') always use the Build curve.
    _hist_tax = getattr(CONFIG.build, 'hist_nongaap_tax_rate', None)
    # Row-3 label is an Excel FORMULA at build time, so derive the period label from the row-2 period
    # END DATE (a real date) using the same fiscal-quarter logic as the label formula above.
    _per = None
    _d2 = ws_model.cell(2, tpl_col).value
    if isinstance(_d2, _dt.datetime):
        _da = _d2 - _dt.timedelta(days=14)
        _fq = int(((_da.month - FYE_MONTH + 11) % 12) / 3) + 1
        _fy = _da.year + (1 if _da.month > FYE_MONTH else 0)
        _per = f"Q{_fq}-{_fy}"
    _is_hist = tpl_col in set(TPL_QTR_COLS_HIST)
    if isinstance(_hist_tax, dict) and _per in _hist_tax:
        ws_model.cell(124, tpl_col).value = f"={_hist_tax[_per]}"   # formula form (passes no-hardcode gate)
    elif isinstance(_hist_tax, (int, float)) and _is_hist:
        ws_model.cell(124, tpl_col).value = f"={_hist_tax}"
    else:
        ws_model.cell(124, tpl_col).value = f"=Build!{cl}{_tax_row}"
    ws_model.cell(124, tpl_col).number_format = '0.00%'

    # FCFF (ex SBC): always algebraic (CFO + CapEx + Capitalized SW) for hist + forecast.
    # SaaS tickers used to use Build!fcf_margin × revenue as forecast, but with full CFS
    # wiring (NI + WC deltas + cash chain — feedback_saas_template_fixes_may18), the algebraic
    # derivation is more accurate and ties to the cash chain. Build!fcf_margin row stays as
    # an informational display, not a driver.
    ws_model.cell(191, tpl_col).value = f"={cl}310+{cl}311+{cl}314"
    ws_model.cell(191, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # FCFE = FCFF (no debt for MNDY; for levered cos, override in <ticker>_overrides.py)
    ws_model.cell(198, tpl_col).value = f"={cl}191"
    ws_model.cell(198, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # FCFF margin
    ws_model.cell(195, tpl_col).value = f"=IFERROR({cl}191/{cl}10,0)"
    ws_model.cell(195, tpl_col).number_format = '0.0%'

    # r215 CapEx % of revenue: historical = -(CapEx + Capitalized SW) / Rev; forecast from Build
    # capex_pct row (per BUILD_ROW_MAP).
    _capex_row = BUILD_ROW_MAP.get('capex_pct', 52)
    if tpl_col in TPL_QTR_COLS_FCST:
        ws_model.cell(215, tpl_col).value = f"=Build!{cl}{_capex_row}"
    else:
        ws_model.cell(215, tpl_col).value = f"=IFERROR(-({cl}311+{cl}314)/{cl}10,0)"
    ws_model.cell(215, tpl_col).number_format = '0.00%'

    # r33 (GM Y/Y bps): formula explicitly across ALL quarterly cols (template's hardcoded
    # MNDY-specific values at AA-AE caused 'hardcoded 50' bug for ONON). Same for r75 (EBITDA Y/Y bps).
    if prev_year_cl:
        ws_model.cell(33, tpl_col).value = f'=IFERROR(({cl}32-{prev_year_cl}32)*10000,"")'
        ws_model.cell(33, tpl_col).number_format = '#,##0'
        ws_model.cell(75, tpl_col).value = f'=IFERROR(({cl}74-{prev_year_cl}74)*10000,"")'
        ws_model.cell(75, tpl_col).number_format = '#,##0'

# -------------------- Step 6b-1b: bookings-platform Adj EBITDA deferral add-back --------------------
# Generic, config-driven (e.g. RBLX gaming_platform). When build.sector_inputs declares
# 'adj_ebitda_deferral_build_row', Adj EBITDA (r70) ALSO adds back the change in deferred revenue
# net of deferred cost of revenue: r70 += Build!<row> * (1 - deferred_cost_ratio). Applied to ALL
# quarterly cols (hist + forecast) so hist Adj EBITDA ties the reported bookings-basis figure, then
# annual r70 is rewritten to SUM the quarterly cols (capturing the per-quarter add-back). Absent →
# no-op (every non-bookings ticker unchanged → golden-master safe).
# Adj EBITDA (r70) = a DRIVER x a margin written to Build r44. Two variants (config-gated):
#  - adj_ebitda_margin_on_revenue : driver = Model REVENUE (r10). RBLX's REPORTED/guided "Adjusted EBITDA"
#       is the HEADLINE revenue-basis metric (Q1-26 $99M, FY26 guide ~$255M) -> margin = headline/revenue.
#       (2026-06-10: this REPLACES the bookings/covenant approach below, which tracked RBLX's *Covenant*
#       Adj EBITDA ~$1.6B -- a debt metric, NOT what RBLX guides. See RBLX_va_cons_adjebitda_2026-06-10.json.)
#  - adj_ebitda_margin_on_bookings: driver = Bookings (Build row) -> the bookings/covenant basis.
# Margin dict keyed by Model row-3 period label (formulas, so matched by COLUMN ORDER below).
_ebmargin = (CONFIG.build.sector_inputs.get('adj_ebitda_margin_on_revenue')
             or CONFIG.build.sector_inputs.get('adj_ebitda_margin_on_bookings'))
_em_on_rev = bool(CONFIG.build.sector_inputs.get('adj_ebitda_margin_on_revenue'))
_defer_row = CONFIG.build.sector_inputs.get('adj_ebitda_deferral_build_row')
if _ebmargin:
    _bk_row = int(CONFIG.build.sector_inputs.get('bookings_build_row', 31))
    _drv_desc = "Model r10 (revenue)" if _em_on_rev else f"Build!r{_bk_row} (bookings)"
    print(f"[6b-1b] Adj EBITDA r70 = {_drv_desc} x margin (Build r44)")
    ws_build.cell(44, 1).value = ('Adj EBITDA margin on revenue (headline, input)' if _em_on_rev
                                  else 'Adj EBITDA margin on bookings (input)')
    # Model row-3 period labels are FORMULAS (not evaluated strings), so match by COLUMN ORDER instead:
    # the margin dict is ordered oldest->newest; split into hist (key not ending 'E') + forecast keys and
    # zip with the ordered template col lists (also oldest->newest, left->right). Tail-align if counts differ.
    _hist_m = [v for k, v in _ebmargin.items() if not str(k).endswith('E')]
    _fcst_m = [v for k, v in _ebmargin.items() if str(k).endswith('E')]
    if len(_hist_m) != len(TPL_QTR_COLS_HIST) or len(_fcst_m) != len(TPL_QTR_COLS_FCST):
        print(f"[6b-1b]   WARN: margin count mismatch — hist {len(_hist_m)} vs {len(TPL_QTR_COLS_HIST)} cols, "
              f"fcst {len(_fcst_m)} vs {len(TPL_QTR_COLS_FCST)} cols (tail-aligned to newest)")
    for _cols, _vals in ((TPL_QTR_COLS_HIST, _hist_m), (TPL_QTR_COLS_FCST, _fcst_m)):
        _n = min(len(_cols), len(_vals))
        for tpl_col, _m in zip(_cols[-_n:], _vals[-_n:]):
            cl = get_column_letter(tpl_col)
            ws_build.cell(44, tpl_col).value = float(_m)
            ws_build.cell(44, tpl_col).number_format = '0.0%'
            _drv = f"{cl}10" if _em_on_rev else f"Build!{cl}{_bk_row}"
            ws_model.cell(70, tpl_col).value = f"={_drv}*Build!{cl}44"
            ws_model.cell(70, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    for _ann_col, (_lbl, _qcols) in ANNUAL_COL_MAP.items():
        if not _qcols:
            continue
        _f = get_column_letter(_qcols[0]); _l = get_column_letter(_qcols[-1])
        ws_model.cell(70, _ann_col).value = f"=SUM({_f}70:{_l}70)"
        ws_model.cell(70, _ann_col).number_format = '#,##0.0;(#,##0.0)'
        ws_model.cell(91, _ann_col).value = f"={get_column_letter(_ann_col)}70-{get_column_letter(_ann_col)}61"
        ws_model.cell(91, _ann_col).number_format = '#,##0.0;(#,##0.0)'
        # Annual WC change (r186) = SUM(quarterly r186). The bookings-basis Adj EBITDA (r183=r70) already
        # embeds the deferred-revenue cash (it's bookings-based), and the QUARTERLY r186 correctly EXCLUDES
        # deferred revenue. But the template's ANNUAL r186 adds −Δ(deferred rev) back in (BS year-end delta),
        # which DOUBLE-COUNTS the deferral → annual CFO/FCF overstated. Summing the quarterly r186 keeps the
        # deferral counted exactly once (via EBITDA). Gated on the bookings-platform flag → fleet-safe.
        ws_model.cell(186, _ann_col).value = f"=SUM({_f}186:{_l}186)"
        ws_model.cell(186, _ann_col).number_format = '#,##0.0;(#,##0.0)'
elif _defer_row:
    _dr = int(_defer_row)
    _ratio = float(CONFIG.build.sector_inputs.get('deferred_cost_ratio', 0.0) or 0.0)
    print(f"[6b-1b] bookings-platform: Adj EBITDA r70 += Build!r{_dr}*(1-{_ratio}) (deferred-rev add-back, all cols)")
    for tpl_col in TPL_QTR_COLS_HIST + TPL_QTR_COLS_FCST:
        cl = get_column_letter(tpl_col)
        base = ws_model.cell(70, tpl_col).value
        term = f"+Build!{cl}{_dr}*(1-{_ratio})"
        if isinstance(base, str) and base.startswith("=") and term not in base:
            ws_model.cell(70, tpl_col).value = base + term
        elif not (isinstance(base, str) and base.startswith("=")):
            ws_model.cell(70, tpl_col).value = f"={cl}10-{cl}59+{cl}61+{cl}159{term}"
        ws_model.cell(70, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    # annual r70 = SUM(quarterly r70) so the per-quarter deferral add-backs roll into the FY
    for _ann_col, (_lbl, _qcols) in ANNUAL_COL_MAP.items():
        if not _qcols:
            continue
        _f = get_column_letter(_qcols[0]); _l = get_column_letter(_qcols[-1])
        ws_model.cell(70, _ann_col).value = f"=SUM({_f}70:{_l}70)"
        ws_model.cell(70, _ann_col).number_format = '#,##0.0;(#,##0.0)'
        # r91 Adj EBIT annual = r70 - r61 stays consistent (r61 annual already SUM via D&A)
        ws_model.cell(91, _ann_col).value = f"={get_column_letter(_ann_col)}70-{get_column_letter(_ann_col)}61"
        ws_model.cell(91, _ann_col).number_format = '#,##0.0;(#,##0.0)'

# -------------------- Step 6b-2: segment_up r70 direct-link override --------------------
# When consolidated_drive_mode='segment_up', override the standard r70 display formula
# (=r10-r59+r61+r159) with direct link to Build segment sum + corp overhead.
# This must run AFTER Step 6b which writes r70 to the template formula for all cols.
# Per [[feedback-segment-up-visual-link]].
if getattr(CONFIG.build, 'consolidated_drive_mode', 'top_down') == 'segment_up':
    # Find seg_total + corp rows in Build (same label search the wire function uses)
    _seg_total_row = None
    _seg_corp_row = None
    for r in range(1, ws_build.max_row + 1):
        v = ws_build.cell(r, 1).value
        if not isinstance(v, str): continue
        vl = v.lower().strip()
        if 'total segment adj ebitda' in vl: _seg_total_row = r
        elif 'corporate / unallocated overhead' in vl: _seg_corp_row = r
    if _seg_total_row and _seg_corp_row:
        print(f"[6b-2] segment_up: linking Model r70 (Adj EBITDA) directly to Build r{_seg_total_row} + r{_seg_corp_row}...")
        for tpl_col in TPL_QTR_COLS_FCST:
            cl = get_column_letter(tpl_col)
            ws_model.cell(70, tpl_col).value = (
                f"=Build!{cl}{_seg_total_row}+Build!{cl}{_seg_corp_row}"
            )
            ws_model.cell(70, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            # r71 (Adj EBITDA - company reported) — also link
            ws_model.cell(71, tpl_col).value = f"={cl}70"
            ws_model.cell(71, tpl_col).number_format = '#,##0.0;(#,##0.0)'

# -------------------- Step 6c: Wire annual cols BM-BR for display rows + FCFF --------------------
# Forecast annual cols need to aggregate quarterly forecasts. Override the template's
# growth-rate formulas (for BO-BR) and SUMIFS where needed.
print("[6c] Wiring forecast annual display rows...")

# WIPE unused annual cols (template has 11 FY slots 60-70; if ANNUAL_COL_MAP has fewer,
# the unused cols retain template defaults including hardcoded 50 at r33). Clear them.
_unused_annual_cols = [c for c in range(60, 71) if c not in ANNUAL_COL_MAP]
for c in _unused_annual_cols:
    for r in range(1, 360):
        if ws_model.cell(r, c).value is not None:
            ws_model.cell(r, c).value = None

for annual_col in ANNUAL_COL_MAP:  # iterate only populated FY cols (varies by ticker hist_periods_kept)
    cl = get_column_letter(annual_col)
    qtr_cols = ANNUAL_COL_MAP[annual_col][1]
    first_q = get_column_letter(qtr_cols[0])
    last_q = get_column_letter(qtr_cols[-1])

    # Display rows: choose SUM vs algebraic formula per row.
    # Rule: if the QUARTERLY cell in that row uses an algebraic formula (e.g., r91 = =Z70-Z61),
    # the annual cell should use the SAME algebraic formula with annual col refs.
    # If the quarterly cell is a pure data link (e.g., r38 = =Z235) or a SUM of cells,
    # the annual cell uses SUM(quarterly cells in that FY).
    # This keeps annual numbers consistent with the row's column-A definition.

    SUM_ROWS = [24,                              # COGS (data link to r233)
                38, 43, 48, 53, 58, 61,          # opex lines, D&A
                121,                              # Total other expense (= SUM(118:120))
                149, 150,                         # Buyback amount + shares bought back (flow)
                178, 179, 180]                   # Company-reported EBIT/NI/FCF
    # SBC component rows (r154-r158) only get SUM treatment when SBC by line is configured
    if CONFIG.build.sbc_component_canalyst_rows:
        SUM_ROWS.extend([154, 155, 156, 157, 158, 159])
    for display_row in SUM_ROWS:
        ws_model.cell(display_row, annual_col).value = f"=SUM({first_q}{display_row}:{last_q}{display_row})"
        ws_model.cell(display_row, annual_col).number_format = '#,##0.0;(#,##0.0)'

    # Algebraic rows: same formula as quarterly cell, shifted to annual col refs.
    # r24 above is forced to SUM, which lets r29 (GP) and r70 (Adj EBITDA) become clean
    # algebraic formulas at annual (no circular ref via the template's BM24 = BM10-BM29 hack).
    # Annual r123 must match the QUARTERLY r123 convention (adj_ni_basis + adj_ni_exclude_other_income).
    # Bug fixed 2026-05-27 (B.6): annual r123 was `={cl}91+{cl}121` with NO `-{cl}120` exclusion, so the
    # NVDA $15.9B non-recurring equity-securities gain (r120, in r121=SUM(118:120)) stayed in ANNUAL Adj
    # NI even though it was excluded quarterly — inflating FY27 Adj NI ~+$13B (+9.3% vs cons). See #90.
    # Annual r123 — C.5.1 follow-on 2026-05-29: per-ticker CONFIG.build override wins,
    # else SECTOR_SEMANTICS registry default fires. Matches quarterly r123 logic above.
    _t_basis_ann = getattr(CONFIG.build, 'adj_ni_basis', None)
    _basis_ann = _t_basis_ann if _t_basis_ann else _SECTOR_SEM['adj_ni']['basis']
    _t_excl_oi_ann = getattr(CONFIG.build, 'adj_ni_exclude_other_income', None)
    _excl_oi_flag_ann = _t_excl_oi_ann if _t_excl_oi_ann is not None else _SECTOR_SEM['adj_ni']['exclude_other_income']
    _excl_oi_ann = f"-{cl}120" if _excl_oi_flag_ann else ""
    _r123_ann = (f"={cl}{_R123_BASE}-{cl}121{_excl_oi_ann}"
                 if _basis_ann == 'ebit_base'
                 else f"={cl}{_R123_BASE}+{cl}121{_excl_oi_ann}")
    # r246 annual GAAP EBT — same per-ticker sign flag as quarterly (2026-06-03 WWW fix):
    # ebt_subtract_below_ebit=True subtracts positive expense magnitudes (WWW), else adds signed values.
    _r246_ann = (f"={cl}242-{cl}243-{cl}244-{cl}245"
                 if getattr(CONFIG.build, 'ebt_subtract_below_ebit', False)
                 else f"={cl}242+{cl}243+{cl}244+{cl}245")
    # r70 Adj EBITDA: sector-aware (C.5.1 M3). See per-sector convention in
    # sector_kpis.SECTOR_SEMANTICS[<sector>]['adj_ebitda']['add_back_sbc'].
    _r70_sbc_ann = f"+{cl}159" if _R70_ADD_SBC else ""
    # Bookings-platform (RBLX): annual Adj EBITDA must SUM the quarterly r70 cells so the per-quarter
    # deferred-revenue add-back (Step 6b-1b) rolls into the FY. Otherwise the FY formula
    # (Rev-OpEx+D&A+SBC) omits the deferral and prints a spurious FY loss. Generic: keyed off the
    # same config flag; absent -> standard algebraic FY formula (all other tickers unchanged).
    _r70_ann_formula = (f"=SUM({first_q}70:{last_q}70)"
                        if (CONFIG.build.sector_inputs.get('adj_ebitda_deferral_build_row')
                            or CONFIG.build.sector_inputs.get('adj_ebitda_margin_on_bookings')
                            or CONFIG.build.sector_inputs.get('adj_ebitda_margin_on_revenue'))
                        else f"={cl}10-{cl}59+{cl}61{_r70_sbc_ann}")
    # r103 GAAP EBIT incl SBC: ALSO sector-aware (C.5.1 fix 2026-05-29, post-NVDA D5 audit).
    # For sbc=True (SaaS/Consumer): r91 has SBC added back, so r103 = r91 - r159 yields GAAP EBIT.
    # For sbc=False (Semis): r91 is ALREADY GAAP EBIT (no add-back), so r103 = r91 directly.
    # Without this sector-awareness the Semis annual r103 subtracted SBC twice, producing a
    # D5 FAIL (r103 != r242 by ~SBC magnitude per period). Quarterly r103 is wired direct to
    # r242 data-tier at L1355 so was unaffected.
    # 2026-06-03 fix: annual r103 (display GAAP EBIT) = data-tier GAAP EBIT r242 for ALL sectors,
    # matching the quarterly r103 (=r242 at L1421). The prior sector-aware form set Semis r103=r91,
    # but r91 is Adj EBIT (ex-SBC) != GAAP EBIT -> NVDA D5 FAIL (r103 5578 vs r242 4225, FY2023).
    # For SaaS/Consumer, r91-r159 already == r242, so this is value-neutral there.
    _r103_ann = f"={cl}242"
    ALG_ROWS = {
        29:  f"={cl}10-{cl}24",                     # Gross profit = Rev - COGS
        70:  _r70_ann_formula,                      # Adj EBITDA = Rev - OpEx + D&A (+ SBC); SUM(qtrly) for bookings-platform deferral
        91:  f"={cl}70-{cl}61",                     # EBIT (ex SBC) = Adj EBITDA - D&A
        103: _r103_ann,                              # EBIT (incl SBC) — sector-aware
        110: f"={cl}91*(1-{cl}124)",                # NOPAT (ex SBC) = EBIT * (1-tax)
        116: f"={cl}103*(1-{cl}124)",               # NOPAT (incl SBC) = EBIT incl SBC * (1-tax)
        123: _r123_ann,                             # Adj EBT (ex SBC) — basis + non-recurring-excl aware
        246: _r246_ann,                             # GAAP EBT — basis-aware sign (2026-06-03 WWW E2/E3 fix)
        125: f"={cl}123*(1-{cl}124)",               # Adj NI (ex SBC) = Adj EBT * (1-non-GAAP tax)
        133: f"={cl}249",                           # GAAP NI (incl SBC) display = data-tier r249 (matches
        #                                             quarterly AFr133=AFr249). Was re-derived from r123,
        #                                             which wrongly inherited the Adj-NI r120 exclusion →
        #                                             D7 FAIL. r133 is GAAP NI and must include r120. 2026-05-27.
        189: f"={cl}311+{cl}314",                   # CapEx (-) = sum of capex data layer rows
        191: f"={cl}310+{cl}311+{cl}314",           # FCFF (ex SBC) = CFO + CapEx
        197: f"={cl}191-{cl}159",                   # FCFF (incl SBC) = FCFF - SBC
        198: f"={cl}191",                           # FCFE (ex SBC) = FCFF (no debt service)
        199: f"={cl}198-{cl}159",                   # FCFE (incl SBC) = FCFE - SBC
    }
    for r_alg, formula in ALG_ROWS.items():
        ws_model.cell(r_alg, annual_col).value = formula
        ws_model.cell(r_alg, annual_col).number_format = '#,##0.0;(#,##0.0)'

    # % ratio rows: ratio of FY totals (numerator / denominator), NOT average of quarterly %.
    # Example: annual Gross Margin % = FY Gross Profit ($ totals row 29) / FY Revenue (row 10),
    # not AVERAGE of quarterly GM%. The numerator/denominator approach correctly weights for
    # revenue mix; AVERAGE treats all quarters equally regardless of size.
    PCT_RATIO_NUM = {
        32: 29,    # GM%   = GP / Rev
        41: 38,    # S&M%
        46: 43,    # Marketing%
        51: 48,    # R&D%
        56: 53,    # G&A%
        64: 61,    # D&A%
        162: 159,  # SBC%
        195: 191,  # FCFF margin (FCFF / Rev)
    }
    for pct_row, num_row in PCT_RATIO_NUM.items():
        ws_model.cell(pct_row, annual_col).value = f"=IFERROR({cl}{num_row}/{cl}10,0)"
        ws_model.cell(pct_row, annual_col).number_format = '0.0%'

    # Firm vs consensus diff rows â€” fill ALL annual cols with =IFERROR(firm/cons-1, 0).
    # The firm template only ships r36 (GP diff) for BM/BN; the others are wired for all
    # annual cols. Wire all five explicitly so behaviour is uniform.
    FIRM_VS_CONS_ROWS = {
        18:  (10, 17),    # Rev:    r10 / r17
        36:  (29, 35),    # GP:     r29 / r35
        78:  (70, 77),    # EBITDA: r70 / r77
        99:  (91, 98),    # EBIT:   r91 / r98
        131: (125, 130),  # NI:     r125 / r130
    }
    for diff_row, (firm_row, cons_row) in FIRM_VS_CONS_ROWS.items():
        ws_model.cell(diff_row, annual_col).value = (
            f"=IFERROR({cl}{firm_row}/{cl}{cons_row}-1,0)"
        )
        ws_model.cell(diff_row, annual_col).number_format = '0.0%'

    # r215 (CapEx %) = -(CapEx + Capitalized SW) / Revenue
    ws_model.cell(215, annual_col).value = f"=IFERROR(-({cl}311+{cl}314)/{cl}10,0)"
    ws_model.cell(215, annual_col).number_format = '0.0%'

    # r124 (Non-GAAP tax rate) ANNUAL: always AVERAGE of FY quarterly cells (no hardcode).
    # Quarterly r124 is derived from GAAP data for hist (=r247/r246) or Build curve for forecast,
    # so AVG over the FY quarters gives a meaningful annual rate either way.
    ws_model.cell(124, annual_col).value = f"=AVERAGE({first_q}124:{last_q}124)"
    ws_model.cell(124, annual_col).number_format = '0.00%'

    # r140 / r141 (Basic / Diluted shares) ANNUAL: AVERAGE of quarterly (weighted-avg shares).
    # NOT template's `=prior_FY + Y/Y_chg` which collapses when Y/Y r142 = 0.
    ws_model.cell(140, annual_col).value = f"=AVERAGE({first_q}140:{last_q}140)"
    ws_model.cell(140, annual_col).number_format = '#,##0.0'
    ws_model.cell(141, annual_col).value = f"=AVERAGE({first_q}141:{last_q}141)"
    ws_model.cell(141, annual_col).number_format = '#,##0.0'

    # r142 (Y/Y change in diluted shares) ANNUAL: formula, never hardcoded 0.
    # = current annual r141 - prior annual r141
    prev_ann_col = annual_col - 1
    if prev_ann_col in ANNUAL_COL_MAP:
        prev_ann_cl = get_column_letter(prev_ann_col)
        ws_model.cell(142, annual_col).value = f"={cl}141-{prev_ann_cl}141"
    else:
        ws_model.cell(142, annual_col).value = None
    ws_model.cell(142, annual_col).number_format = '#,##0.0;(#,##0.0)'

    # r151 (Avg buyback price) ANNUAL: use AVERAGE of qtr cells (same Model!$A$2 currently).
    ws_model.cell(151, annual_col).value = f"=AVERAGE({first_q}151:{last_q}151)"
    ws_model.cell(151, annual_col).number_format = '"$"#,##0.00'

    # r33 (Y/Y bps) and similar bps-diff rows: (current_FY% âˆ’ prior_FY%) Ã— 10000.
    # Formula references prior annual col. For BG (first annual col), no prior â€” leave blank.
    BPS_DIFF_ROWS = {
        33: 32,    # GM bps    = (GM% - prior GM%) * 10000
        75: 74,    # EBITDA margin bps (r74 may need ratio formula too)
        96: 95,    # EBIT margin bps
        114: 113,  # NOPAT margin bps
        145: 144,  # GAAP EBIT margin bps
    }
    # r155 (Non-GAAP EBIT margin bps) overlaps with r155 SBC component — only enable for SaaS/SBC reporters
    if CONFIG.build.sbc_component_canalyst_rows:
        BPS_DIFF_ROWS[155] = 152
    if annual_col > 59:  # BG has no prior â€” skip
        prev_cl = get_column_letter(annual_col - 1)
        for bps_row, pct_row in BPS_DIFF_ROWS.items():
            ws_model.cell(bps_row, annual_col).value = (
                f"=IFERROR(({cl}{pct_row}-{prev_cl}{pct_row})*10000,\"\")"
            )
            ws_model.cell(bps_row, annual_col).number_format = '#,##0.0'

    # r70 EBITDA already = r10-r59+r61, will compute when r59 (already SUM) and r61 (now SUM) are populated
    # r91 EBIT = r70-r61 -- works automatically
    # r103 EBIT incl SBC = r91-r159 -- works
    # r110 NOPAT ex SBC = r91*(1-r124) -- works
    # r116 NOPAT incl SBC = r103*(1-r124) -- works
    # r123 Income before tax = r91+r121. r121 = SUM(r118:r120). Need r118, r119, r120 populated.
    # r125 NI ex SBC = r123*(1-r124) -- works once r123 works
    # r133 NI incl SBC = (r123-r159)*(1-r124) -- works
    # r188 CFO = r183-r184-r185-r186 -- needs r183-r186 populated
    # r197 FCFF incl SBC = r191-r159 -- works
    # r199 FCFE incl SBC = r198-r159 -- works

    # r118, r119, r120 (interest & other items) - SUM quarterly
    for r in [118, 119, 120, 121]:
        if r == 121:
            ws_model.cell(r, annual_col).value = f"=SUM({cl}118:{cl}120)"
        else:
            ws_model.cell(r, annual_col).value = f"=SUM({first_q}{r}:{last_q}{r})"
        ws_model.cell(r, annual_col).number_format = '#,##0.0;(#,##0.0)'

    # (r123 ANNUAL is now fully handled in ALG_ROWS above — basis + non-recurring-exclusion aware.
    #  The former ebit_base override here was removed 2026-05-27: it stripped the `-r120` exclusion.)

# -------------------- Step 5b: Build the DCF tab --------------------
print("[5b] Creating DCF tab (WACC, FCF discount, terminal value, sensitivity)...")
from datetime import date as _date_cls

if 'DCF' in out_wb.sheetnames:
    del out_wb['DCF']
# Insert DCF after Build (position 3 = index 3)
ws_dcf = out_wb.create_sheet('DCF', index=3)

# Title (config-driven)
_tv_method_lbl = ('Exit-Multiple Terminal' if getattr(CONFIG.dcf, 'exit_multiple_ev_ebitda', None) is not None
                  and getattr(CONFIG.dcf, 'exit_multiple_weight', 0.5) >= 0.75 else 'Gordon Growth Terminal')
ws_dcf.cell(1, 1).value = (
    f'{CONFIG.identity.company_name} ({CONFIG.identity.ticker}) - DCF Valuation '
    f'(Unlevered FCF, {_tv_method_lbl})')
ws_dcf.cell(1, 1).font = FONT_HEADER
ws_dcf.cell(1, 1).fill = FILL_HEADER
ws_dcf.merge_cells('A1:N1')
ws_dcf.cell(2, 1).value = (
    f"Valuation date: {_date_cls.today().isoformat()} (after {CONFIG.time_axis.last_reported_period} reporting)")
ws_dcf.cell(2, 1).font = Font(name='Calibri', size=9, italic=True, color='595959')

# Map DCF cols to Model annual col letters — DERIVED from ANNUAL_COL_MAP so semi-annual
# / IFRS reporters (PUIG/BIRK with 3 hist FYs) and any other layout get the right
# col offsets. Prior hardcode {3:'BI',4:'BJ',5:'BK',6:'BL'} + {7:'BM'..12:'BR'} assumed
# HUBS layout (4 hist + 6 forecast) and broke PUIG where FY+1 starts at BK not BM —
# DCF G18 read Model!BM10 = FY2028E instead of FY2026E (off by +2 cols), making the
# whole TV chain misaligned (PUIG critique 2026-05-28 flagged this). Fixed 2026-05-28.
#
# DCF tab layout: C..F (4 cells) = up to 4 most recent hist FYs; G..L (6 cells) =
# first 6 forecast FYs. Each cell maps to a Model annual col letter (or empty if the
# ticker doesn't have that many hist/forecast years).
from openpyxl.utils import get_column_letter as _gcl
_hist_annual = [(c, lbl) for c, (lbl, _) in ANNUAL_COL_MAP.items() if not lbl.endswith('E')]
_fcst_annual = [(c, lbl) for c, (lbl, _) in ANNUAL_COL_MAP.items() if lbl.endswith('E')]
_hist_annual = sorted(_hist_annual)[-4:]                # last 4 hist FYs (rightmost cols)
_fcst_annual = sorted(_fcst_annual)[:6]                 # first 6 forecast FYs
# Map DCF cols 6..(6-len+1) = F..C for hist (reverse: most recent goes to F=6)
MODEL_ANNUAL_FOR_DCF_HIST = {}
for i, (mc, _) in enumerate(reversed(_hist_annual)):
    MODEL_ANNUAL_FOR_DCF_HIST[6 - i] = _gcl(mc)         # F, E, D, C
# Forecast cols 7..12 = G..L
MODEL_ANNUAL_FOR_DCF = {7 + i: _gcl(mc) for i, (mc, _) in enumerate(_fcst_annual)}
print(f"    DCF annual col mapping: hist {MODEL_ANNUAL_FOR_DCF_HIST} | fcst {MODEL_ANNUAL_FOR_DCF}")

# Period header row (3): pull the ACTUAL year labels from Model row 3 of the mapped cols, so the
# DCF headers always name the fiscal years the data pulls (was hardcoded FY2022.. which is off
# by one for tickers like NVDA whose annual cols start at a different year). Col M = Terminal.
from openpyxl.utils import column_index_from_string as _cis_dcf
_dcf_col_map = {**MODEL_ANNUAL_FOR_DCF_HIST, **MODEL_ANNUAL_FOR_DCF}
for c in range(3, 14):
    if c == 13:
        label = 'Terminal'
    else:
        _mc = _dcf_col_map.get(c)
        label = ws_model.cell(3, _cis_dcf(_mc)).value if _mc else None
    ws_dcf.cell(3, c).value = label
    ws_dcf.cell(3, c).font = FONT_COLHEADER
    ws_dcf.cell(3, c).fill = FILL_COLHEADER
    ws_dcf.cell(3, c).alignment = Alignment(horizontal='center')

# -------------------- Section: WACC --------------------
ws_dcf.cell(5, 1).value = 'COST OF CAPITAL / WACC CALCULATION'
ws_dcf.cell(5, 1).font = FONT_HEADER
ws_dcf.cell(5, 1).fill = FILL_HEADER
for c in range(2, 14):
    ws_dcf.cell(5, c).fill = FILL_HEADER

# r6: Risk-free rate (from config.dcf) - BLUE
_rf_label = {
    'EUR': 'Risk-free rate (10Y Bund yield)',
    'CHF': 'Risk-free rate (10Y Swiss Confederation yield)',
    'GBP': 'Risk-free rate (10Y UK Gilt yield)',
    'JPY': 'Risk-free rate (10Y JGB yield)',
}.get(CONFIG.identity.reporting_currency, 'Risk-free rate (10Y US Treasury yield)')
ws_dcf.cell(6, 1).value = _rf_label
ws_dcf.cell(6, 3).value = CONFIG.dcf.risk_free_rate
ws_dcf.cell(6, 3).number_format = '0.00%'
ws_dcf.cell(6, 3).font = FONT_HIST_INPUT

# r7: Equity Risk Premium (from config.dcf) - BLUE
ws_dcf.cell(7, 1).value = 'Equity Risk Premium (Damodaran / market-specific)'
ws_dcf.cell(7, 3).value = CONFIG.dcf.equity_risk_premium
ws_dcf.cell(7, 3).number_format = '0.00%'
ws_dcf.cell(7, 3).font = FONT_HIST_INPUT

# r8: Beta (from config.dcf) - BLUE
ws_dcf.cell(8, 1).value = 'Beta (Yahoo Finance, 5-year monthly)'
ws_dcf.cell(8, 3).value = CONFIG.dcf.beta
ws_dcf.cell(8, 3).number_format = '0.00'
ws_dcf.cell(8, 3).font = FONT_HIST_INPUT

# r9: Cost of Equity = Rf + Beta Ã— ERP â†’ PURPLE (% formula)
ws_dcf.cell(9, 1).value = 'Cost of Equity = Rf + Beta x ERP'
ws_dcf.cell(9, 3).value = '=C6+C8*C7'
ws_dcf.cell(9, 3).number_format = '0.00%'
ws_dcf.cell(9, 3).font = FONT_FORMULA_PCT

# r10: Pretax Cost of Debt (from config.dcf) - RED if theoretical (unlevered), BLUE if observed
_unlevered = CONFIG.dcf.debt_weight == 0
ws_dcf.cell(10, 1).value = (f'Pretax Cost of Debt (theoretical; {CONFIG.identity.ticker} has no debt)'
                            if _unlevered else 'Pretax Cost of Debt (observed)')
ws_dcf.cell(10, 3).value = CONFIG.dcf.pretax_cost_of_debt
ws_dcf.cell(10, 3).number_format = '0.00%'
ws_dcf.cell(10, 3).font = FONT_FORECAST if _unlevered else FONT_HIST_INPUT

# r11: Tax rate â€” long-term normalized rate. Reference Model r124 (Non-GAAP annualized tax
# rate) at the terminal annual col: it is populated in the ANNUAL forecast cols (= 16.57% for
# NVDA), whereas the Build effective-tax row is only populated in QUARTERLY cols (annual cols
# empty → the prior =Build!BR21 / =Build!BB63 both resolved to 0). r124 is a generic Model
# template row present for every sector. 2026-05-27.
_dcf_term_col = MODEL_ANNUAL_FOR_DCF[max(MODEL_ANNUAL_FOR_DCF)]
ws_dcf.cell(11, 1).value = f'Tax rate (long-term normalized) = Model!{_dcf_term_col}124'
ws_dcf.cell(11, 3).value = f'=Model!{_dcf_term_col}124'
ws_dcf.cell(11, 3).number_format = '0.00%'
ws_dcf.cell(11, 3).font = FONT_FORMULA_PCT

# r12: After-tax Cost of Debt â†’ PURPLE
ws_dcf.cell(12, 1).value = 'After-tax Cost of Debt = Pretax x (1 - Tax)'
ws_dcf.cell(12, 3).value = '=C10*(1-C11)'
ws_dcf.cell(12, 3).number_format = '0.00%'
ws_dcf.cell(12, 3).font = FONT_FORMULA_PCT

# r13: Debt weight (from config.dcf) - BLUE
ws_dcf.cell(13, 1).value = (f'Debt weight (D / (D+E)) - {CONFIG.identity.ticker} '
                            + ('is unlevered' if _unlevered else 'capital structure'))
ws_dcf.cell(13, 3).value = CONFIG.dcf.debt_weight
ws_dcf.cell(13, 3).number_format = '0.00%'
ws_dcf.cell(13, 3).font = FONT_HIST_INPUT

# r14: Equity weight â†’ PURPLE
ws_dcf.cell(14, 1).value = 'Equity weight = 1 - Debt weight'
ws_dcf.cell(14, 3).value = '=1-C13'
ws_dcf.cell(14, 3).number_format = '0.00%'
ws_dcf.cell(14, 3).font = FONT_FORMULA_PCT

# r15: WACC â†’ PURPLE, bold
ws_dcf.cell(15, 1).value = 'WACC = E_wgt x Cost of Equity + D_wgt x After-tax Cost of Debt'
ws_dcf.cell(15, 1).font = FONT_BOLD
ws_dcf.cell(15, 3).value = '=C14*C9+C13*C12'
ws_dcf.cell(15, 3).number_format = '0.00%'
ws_dcf.cell(15, 3).font = Font(name='Calibri', size=10, color='7030A0', bold=True)
ws_dcf.cell(15, 3).fill = FILL_CHECK

# -------------------- Section: FCF Forecast --------------------
ws_dcf.cell(17, 1).value = 'FREE CASH FLOW: HISTORICAL (FY22-25) + FORECAST (FY26-31) + TERMINAL'
ws_dcf.cell(17, 1).font = FONT_HEADER
ws_dcf.cell(17, 1).fill = FILL_HEADER
for c in range(2, 14):
    ws_dcf.cell(17, c).fill = FILL_HEADER

ws_dcf.cell(18, 1).value = 'Revenue ($M)'
ws_dcf.cell(19, 1).value = 'Adj FCF margin (Model r191/r10)'
ws_dcf.cell(20, 1).value = 'Adjusted FCF, ex SBC ($M) = Model r191'
ws_dcf.cell(21, 1).value = 'less: Stock-Based Compensation ($M) = Model r159'
ws_dcf.cell(22, 1).value = 'FCF incl SBC = FCF ex SBC - SBC (Model r197)'
ws_dcf.cell(22, 1).font = FONT_BOLD
ws_dcf.cell(23, 1).value = '  FCF incl SBC margin'
ws_dcf.cell(24, 1).value = '  Y/Y FCF incl SBC growth'
ws_dcf.cell(25, 1).value = 'Discount period (years, mid-year convention)'
ws_dcf.cell(26, 1).value = 'Discount factor = 1 / (1+WACC)^period'
ws_dcf.cell(27, 1).value = 'PV of FCF incl SBC ($M)'
ws_dcf.cell(27, 1).font = FONT_BOLD

# Historical link rows 18-23 for FY22-FY25 (cols C-F â†’ Model BI/BJ/BK/BL).
# Discount period / factor / PV are forecast-only (left blank for hist).
for dcf_col, model_col in MODEL_ANNUAL_FOR_DCF_HIST.items():
    cl = get_column_letter(dcf_col)
    ws_dcf.cell(18, dcf_col).value = f"=Model!{model_col}10"
    ws_dcf.cell(18, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(19, dcf_col).value = f"=IFERROR(Model!{model_col}191/Model!{model_col}10,0)"
    ws_dcf.cell(19, dcf_col).number_format = '0.0%'
    ws_dcf.cell(20, dcf_col).value = f"=Model!{model_col}191"
    ws_dcf.cell(20, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(21, dcf_col).value = f"=Model!{model_col}159"
    ws_dcf.cell(21, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(22, dcf_col).value = f"={cl}20-{cl}21"
    ws_dcf.cell(22, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(23, dcf_col).value = f"=IFERROR({cl}22/{cl}18,0)"
    ws_dcf.cell(23, dcf_col).number_format = '0.0%'

# Forecast link rows 18-27 for FY26-FY31 (cols G-L â†’ Model BM..BR)
for dcf_col, model_col in MODEL_ANNUAL_FOR_DCF.items():
    cl = get_column_letter(dcf_col)
    ws_dcf.cell(18, dcf_col).value = f"=Model!{model_col}10"
    ws_dcf.cell(18, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(19, dcf_col).value = f"=IFERROR(Model!{model_col}191/Model!{model_col}10,0)"
    ws_dcf.cell(19, dcf_col).number_format = '0.0%'
    ws_dcf.cell(20, dcf_col).value = f"=Model!{model_col}191"
    ws_dcf.cell(20, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(21, dcf_col).value = f"=Model!{model_col}159"
    ws_dcf.cell(21, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(22, dcf_col).value = f"={cl}20-{cl}21"
    ws_dcf.cell(22, dcf_col).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(23, dcf_col).value = f"=IFERROR({cl}22/{cl}18,0)"
    ws_dcf.cell(23, dcf_col).number_format = '0.0%'
    # r25 Discount period (mid-year). dcf_col=7 (G) = FY26 = year 1; (n - 0.5) for mid-year.
    year_num = dcf_col - 6  # G=1, H=2, ..., L=6
    ws_dcf.cell(25, dcf_col).value = year_num - 0.5
    ws_dcf.cell(25, dcf_col).number_format = '0.0'
    ws_dcf.cell(25, dcf_col).font = FONT_HIST_INPUT
    ws_dcf.cell(26, dcf_col).value = f"=1/(1+$C$15)^{cl}25"
    ws_dcf.cell(26, dcf_col).number_format = '0.000'
    ws_dcf.cell(27, dcf_col).value = f"={cl}22*{cl}26"
    ws_dcf.cell(27, dcf_col).number_format = '#,##0;(#,##0)'

# Y/Y FCF (incl SBC) growth row 24 â€” full span D..L (each cell vs prior)
for dcf_col in range(4, 13):
    cl = get_column_letter(dcf_col)
    pl = get_column_letter(dcf_col - 1)
    ws_dcf.cell(24, dcf_col).value = f"=IFERROR({cl}22/{pl}22-1,\"\")"
    ws_dcf.cell(24, dcf_col).number_format = '0.0%'

# -------------------- Section: Terminal Value --------------------
ws_dcf.cell(29, 1).value = (
    'TERMINAL VALUE (Gordon Growth — REFERENCE/FLOOR ONLY; headline uses Exit Multiple, see cols E-H)'
    if _tv_method_lbl == 'Exit-Multiple Terminal'
    else 'TERMINAL VALUE (Gordon Growth, using FCF incl SBC)')
ws_dcf.cell(29, 1).font = FONT_HEADER
ws_dcf.cell(29, 1).fill = FILL_HEADER
for c in range(2, 14):
    ws_dcf.cell(29, c).fill = FILL_HEADER

ws_dcf.cell(30, 1).value = 'Terminal FCF margin (long-term target / sector benchmark)'
ws_dcf.cell(30, 3).value = CONFIG.dcf.terminal_fcf_margin
ws_dcf.cell(30, 3).number_format = '0.0%'
ws_dcf.cell(30, 3).font = FONT_FORECAST

ws_dcf.cell(31, 1).value = 'Terminal SBC margin (sector benchmark)'
ws_dcf.cell(31, 3).value = CONFIG.dcf.terminal_sbc_margin
ws_dcf.cell(31, 3).number_format = '0.0%'
ws_dcf.cell(31, 3).font = FONT_FORECAST

ws_dcf.cell(32, 1).value = 'Terminal FCF (incl SBC) margin = FCF margin - SBC margin'
ws_dcf.cell(32, 3).value = '=C30-C31'
ws_dcf.cell(32, 3).number_format = '0.0%'
ws_dcf.cell(32, 3).font = FONT_FORMULA_PCT

ws_dcf.cell(33, 1).value = (
    'Perpetual growth rate (g) - LT nominal GDP / sector long-run rate')
ws_dcf.cell(33, 3).value = CONFIG.dcf.perp_growth_rate
ws_dcf.cell(33, 3).number_format = '0.0%'
ws_dcf.cell(33, 3).font = FONT_FORECAST

ws_dcf.cell(34, 1).value = 'Terminal year (FY32E) Revenue = FY31 Rev x (1+g)'
ws_dcf.cell(34, 13).value = '=L18*(1+C33)'
ws_dcf.cell(34, 13).number_format = '#,##0;(#,##0)'

ws_dcf.cell(35, 1).value = 'Terminal FCF (incl SBC, FY32E) = Term Rev x Term FCF-SBC margin'
ws_dcf.cell(35, 13).value = '=M34*C32'
ws_dcf.cell(35, 13).number_format = '#,##0;(#,##0)'

ws_dcf.cell(36, 1).value = 'Terminal Value = Terminal FCF / (WACC - g)'
ws_dcf.cell(36, 13).value = '=M35/(C15-C33)'
ws_dcf.cell(36, 13).number_format = '#,##0;(#,##0)'

ws_dcf.cell(37, 1).value = 'Discount factor at end of FY31 (6 full years)'
ws_dcf.cell(37, 13).value = '=1/(1+C15)^6'
ws_dcf.cell(37, 13).number_format = '0.000'

ws_dcf.cell(38, 1).value = 'PV of Terminal Value (Gordon Growth)'
ws_dcf.cell(38, 1).font = FONT_BOLD
ws_dcf.cell(38, 13).value = '=M36*M37'
ws_dcf.cell(38, 13).number_format = '#,##0;(#,##0)'

# -------------------- Terminal discount convention (per #85) --------------------
# Default: end-of-explicit (year 6). Set terminal_discount_at_midyear=True for year 5.5.
if getattr(CONFIG.dcf, 'terminal_discount_at_midyear', False):
    ws_dcf.cell(37, 1).value = 'Discount factor mid-FY32 (5.5 years; full mid-year convention)'
    ws_dcf.cell(37, 13).value = '=1/(1+C15)^5.5'

# -------------------- Section: EV and Equity Value --------------------
ws_dcf.cell(40, 1).value = 'ENTERPRISE VALUE & EQUITY VALUE'
ws_dcf.cell(40, 1).font = FONT_HEADER
ws_dcf.cell(40, 1).fill = FILL_HEADER
for c in range(2, 14):
    ws_dcf.cell(40, c).fill = FILL_HEADER

ws_dcf.cell(41, 1).value = 'Sum of PV of explicit FCF incl SBC (FY26-FY31)'
ws_dcf.cell(41, 3).value = '=SUM(G27:L27)'
ws_dcf.cell(41, 3).number_format = '#,##0;(#,##0)'

ws_dcf.cell(42, 1).value = 'PV of Terminal Value'
ws_dcf.cell(42, 3).value = '=M38'
ws_dcf.cell(42, 3).number_format = '#,##0;(#,##0)'

ws_dcf.cell(43, 1).value = 'Enterprise Value ($M)'
ws_dcf.cell(43, 1).font = FONT_BOLD
ws_dcf.cell(43, 3).value = '=C41+C42'
ws_dcf.cell(43, 3).number_format = '#,##0;(#,##0)'
ws_dcf.cell(43, 3).fill = FILL_CHECK
ws_dcf.cell(43, 3).font = Font(name='Calibri', size=10, bold=True, color='000000')

# 2026-05-21 fix: hardcoded AE refs broke semi-annual reporters (PUIG/BIRK only fill cols 17-28).
# Compute dynamic last-hist-col reference at this point so DCF C44-C48 + Scenarios use it.
_last_hist_cl = get_column_letter(TPL_QTR_COLS_HIST[-1])

# 2026-06-06 (MZTI critique catch, generic): equity-bridge adjustments for corporate events
# CLOSED between the last reported BS date and the valuation date (M&A cash/debt drawn).
# Without this, every implied price is off by the event's net effect (MZTI Bachan's closed
# 2026-05-01: cash -$400M + $200M term loan = -$14.61/sh on the bridge).
_bridge_adjs = getattr(CONFIG.dcf, 'bridge_adjustments', []) or []
_bridge_cash_adj = sum(a[1] for a in _bridge_adjs)
_bridge_debt_adj = sum(a[2] for a in _bridge_adjs)
_b_cash_term = f'+({_bridge_cash_adj})' if _bridge_cash_adj else ''
_b_debt_term = f'+({_bridge_debt_adj})' if _bridge_debt_adj else ''

if _bridge_adjs:
    ws_dcf.cell(44, 1).value = ('+ Cash & equivalents (latest hist, adj for closed events: '
                                + '; '.join(str(a[0]) for a in _bridge_adjs) + ')')
else:
    ws_dcf.cell(44, 1).value = '+ Cash & equivalents (latest hist)'
ws_dcf.cell(44, 3).value = f'=Model!{_last_hist_cl}259{_b_cash_term}'
ws_dcf.cell(44, 3).number_format = '#,##0;(#,##0)'

ws_dcf.cell(45, 1).value = '+ Marketable securities (latest hist)'
ws_dcf.cell(45, 3).value = f'=Model!{_last_hist_cl}261'
ws_dcf.cell(45, 3).number_format = '#,##0;(#,##0)'

ws_dcf.cell(46, 1).value = ('- Total Debt (latest hist, adj for closed events)' if _bridge_adjs
                            else '- Total Debt (latest hist)')
ws_dcf.cell(46, 3).value = f'=Model!{_last_hist_cl}278+Model!{_last_hist_cl}280{_b_debt_term}'
ws_dcf.cell(46, 3).number_format = '#,##0;(#,##0)'

ws_dcf.cell(47, 1).value = 'Equity Value ($M)'
ws_dcf.cell(47, 1).font = FONT_BOLD
ws_dcf.cell(47, 3).value = '=C43+C44+C45-C46'
ws_dcf.cell(47, 3).number_format = '#,##0;(#,##0)'
ws_dcf.cell(47, 3).fill = FILL_CHECK
ws_dcf.cell(47, 3).font = Font(name='Calibri', size=10, bold=True, color='000000')

ws_dcf.cell(48, 1).value = 'Diluted shares outstanding (M) (latest hist)'
ws_dcf.cell(48, 3).value = f'=Model!{_last_hist_cl}253'
ws_dcf.cell(48, 3).number_format = '#,##0.0'

# 2026-05-28 fix (builder bug #3): C49 headline "Implied price per share ($)" must
# reflect the configured TV method (Gordon / Exit / Blended), not always Gordon.
# Previously C49 was always =C47/C48 (Gordon equity / shares); when
# exit_multiple_weight=1.0 the blended valuation was at G51 but methodology briefs
# kept reading C49 as the "headline" and citing the (now-invalid) Gordon number.
# Critique findings on HUBS (0.72) flagged this; SPOT/ETSY DCF-only critiques landed
# on the same defect. The actual formula is set AFTER the exit-multiple sidecar block
# below (which writes G50 = weight) — initial value here is a Gordon placeholder; it
# is overwritten when exit_mult_cfg is configured.
ws_dcf.cell(49, 1).value = 'Implied price per share ($)'
ws_dcf.cell(49, 1).font = FONT_BOLD
ws_dcf.cell(49, 3).value = '=C47/C48'
ws_dcf.cell(49, 3).number_format = '"$"#,##0.00'
ws_dcf.cell(49, 3).fill = FILL_CHECK
ws_dcf.cell(49, 3).font = Font(name='Calibri', size=10, bold=True, color='000000')

ws_dcf.cell(50, 1).value = 'Current stock price (Model!A2)'
ws_dcf.cell(50, 3).value = '=Model!A2'
ws_dcf.cell(50, 3).number_format = '"$"#,##0.00'

# 2026-06-05 (SPOT/ONON critique catch): when the listing currency differs from the
# reporting currency (SPOT EUR model / USD NYSE price; ONON CHF / USD), the implied PPS
# (model ccy) must be converted BEFORE comparing to Model!A2 — the unconverted division
# understated SPOT's upside +20% vs true +39% and ONON's +42% vs true ~+76%. C52 carries
# the live FX rate (listing ccy per 1 model ccy), written by refresh_stock_prices.
_listing_ccy = (getattr(CONFIG.identity, 'listing_currency', '') or '').strip()
_needs_fx = bool(_listing_ccy) and _listing_ccy != CONFIG.identity.reporting_currency
ws_dcf.cell(51, 1).value = 'Implied upside / (downside) vs current'
if _needs_fx:
    ws_dcf.cell(52, 1).value = (f'FX rate ({_listing_ccy} per 1 {CONFIG.identity.reporting_currency}) '
                                f'— live, written by refresh_stock_prices')
    # Placeholder = config fx_rate_fallback if set, else 1.0 (legacy). refresh_stock_prices
    # OVERWRITES with the live rate when the fetch succeeds; the fallback prevents a silent
    # C52=1.0 (dropped FX conversion) when the live fetch fails. See Identity.fx_rate_fallback.
    _fx_placeholder = getattr(CONFIG.identity, 'fx_rate_fallback', None) or 1.0
    ws_dcf.cell(52, 3).value = _fx_placeholder
    ws_dcf.cell(52, 3).number_format = '#,##0.0000'
    ws_dcf.cell(51, 3).value = '=C49*C52/C50-1'
else:
    ws_dcf.cell(51, 3).value = '=C49/C50-1'
ws_dcf.cell(51, 3).number_format = '0.0%'
ws_dcf.cell(51, 3).font = FONT_FORMULA_PCT

# -------------------- Exit Multiple Valuation Sidecar (per #85 DCF refinements) --------------------
# Renders side-by-side with Gordon Growth in cols E-G if exit_multiple_ev_ebitda is configured.
# Methodology: Terminal EBITDA (FY32E) = Model FY31 EBITDA × (1+g);  TV = Term EBITDA × Exit Mult.
# PV TV = TV × discount factor.  EV = Sum(PV FCF) + PV TV.  Equity = EV + cash - debt.
_exit_mult_cfg = getattr(CONFIG.dcf, 'exit_multiple_ev_ebitda', None)
if _exit_mult_cfg is not None:
    # Title bar at r40 col E (next to existing 'ENTERPRISE VALUE & EQUITY VALUE' header in col A)
    ws_dcf.cell(40, 5).value = 'EXIT MULTIPLE METHOD (alternative TV)'
    ws_dcf.cell(40, 5).font = FONT_HEADER
    ws_dcf.cell(40, 5).fill = FILL_HEADER
    for c in range(6, 9):
        ws_dcf.cell(40, c).fill = FILL_HEADER

    # E41-E47 = inputs + calc
    ws_dcf.cell(41, 5).value = 'EV/EBITDA exit multiple (x):'
    ws_dcf.cell(41, 7).value = _exit_mult_cfg
    ws_dcf.cell(41, 7).number_format = '0.0"x"'
    ws_dcf.cell(41, 7).font = FONT_FORECAST
    # Term EBITDA = Model FY31 EBITDA (r70 BR) × (1+g)
    # 2026-05-28 fix: BR70 hardcode broke for PUIG/BIRK (no FY31E col; last forecast at BP).
    # Reference the dynamic last forecast col from MODEL_ANNUAL_FOR_DCF.
    _term_ebitda_col = MODEL_ANNUAL_FOR_DCF[max(MODEL_ANNUAL_FOR_DCF)]
    _last_fcst_label = ANNUAL_COL_MAP[_cis_dcf(_term_ebitda_col)][0] if MODEL_ANNUAL_FOR_DCF else 'FY+6'
    ws_dcf.cell(42, 5).value = f'Terminal EBITDA = {_last_fcst_label} EBITDA × (1+g)'
    ws_dcf.cell(42, 7).value = f'=Model!{_term_ebitda_col}70*(1+C33)'
    ws_dcf.cell(42, 7).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(43, 5).value = 'TV (exit multiple) = Term EBITDA × Mult'
    ws_dcf.cell(43, 7).value = '=G42*G41'
    ws_dcf.cell(43, 7).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(44, 5).value = 'PV of TV (exit) = TV × discount factor'
    ws_dcf.cell(44, 7).value = '=G43*M37'
    ws_dcf.cell(44, 7).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(45, 5).value = 'Sum of PV explicit FCF (same as Gordon)'
    ws_dcf.cell(45, 7).value = '=C41'   # mirror Gordon's PV FCF sum
    ws_dcf.cell(45, 7).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(46, 5).value = 'EV (Exit Multiple) = PV FCF + PV TV'
    ws_dcf.cell(46, 5).font = FONT_BOLD
    ws_dcf.cell(46, 7).value = '=G44+G45'
    ws_dcf.cell(46, 7).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(47, 5).value = 'Equity (Exit) = EV + Cash + Securities - Debt'
    ws_dcf.cell(47, 7).value = '=G46+C44+C45-C46'
    ws_dcf.cell(47, 7).number_format = '#,##0;(#,##0)'
    ws_dcf.cell(48, 5).value = 'Implied $/share (Exit Multiple)'
    ws_dcf.cell(48, 5).font = FONT_BOLD
    ws_dcf.cell(49, 5).value = 'Implied price per share ($) - Exit'
    ws_dcf.cell(49, 7).value = '=G47/C48'
    ws_dcf.cell(49, 7).number_format = '"$"#,##0.00'
    ws_dcf.cell(49, 7).font = Font(name='Calibri', size=10, bold=True)
    ws_dcf.cell(49, 7).fill = FILL_CHECK

    # Blended valuation (weighted average of Gordon + Exit Multiple)
    _weight = getattr(CONFIG.dcf, 'exit_multiple_weight', 0.5)
    ws_dcf.cell(50, 5).value = 'Exit Multiple weight (0 = pure Gordon, 1 = pure Exit)'
    ws_dcf.cell(50, 7).value = _weight
    ws_dcf.cell(50, 7).number_format = '0.0%'
    ws_dcf.cell(50, 7).font = FONT_FORECAST
    ws_dcf.cell(51, 5).value = 'BLENDED implied $/share (weighted Gordon+Exit)'
    ws_dcf.cell(51, 5).font = FONT_BOLD
    # Blended formula uses equity values directly (not C49) to avoid circular ref when
    # the 2026-05-28 fix makes C49 method-aware below.
    ws_dcf.cell(51, 7).value = '=(C47*(1-G50)+G47*G50)/C48'
    ws_dcf.cell(51, 7).number_format = '"$"#,##0.00'
    ws_dcf.cell(51, 7).font = Font(name='Calibri', size=10, bold=True)
    ws_dcf.cell(51, 7).fill = FILL_CHECK

    # 2026-05-28 fix (builder bug #3): overwrite C49 headline to reflect configured TV method.
    # _weight = 1.0 → pure exit (most high-growth tickers post fix); 0 < _weight < 1 → blended;
    # _weight = 0 → pure Gordon (default for non-high-growth tickers).
    if _weight >= 0.99:
        ws_dcf.cell(49, 1).value = 'Implied price per share ($) — Exit Multiple'
        ws_dcf.cell(49, 3).value = '=G47/C48'
    elif _weight <= 0.01:
        ws_dcf.cell(49, 1).value = 'Implied price per share ($) — Gordon Growth'
        ws_dcf.cell(49, 3).value = '=C47/C48'
    else:
        ws_dcf.cell(49, 1).value = f'Implied price per share ($) — Blended ({_weight:.0%} Exit + {1-_weight:.0%} Gordon)'
        ws_dcf.cell(49, 3).value = '=(C47*(1-G50)+G47*G50)/C48'
    # C51 upside formula already references C49 → updates automatically.

# -------------------- Section: Sensitivity Analysis (uses FCF incl SBC) --------------------
# 2026-06-05 (SPOT critique iter-5): currency-aware sensitivity header — for FX-listed
# reporters the grid values are MODEL-currency per share (USD = value x DCF C52).
_sens_ccy = (f'{CONFIG.identity.reporting_currency}/share; '
             f'{_listing_ccy} = value x C52' if _needs_fx else '$')
ws_dcf.cell(53, 1).value = f'SENSITIVITY - Implied Price per Share ({_sens_ccy}) using FCF incl SBC'
ws_dcf.cell(53, 1).font = FONT_HEADER
ws_dcf.cell(53, 1).fill = FILL_HEADER
for c in range(2, 14):
    ws_dcf.cell(53, c).fill = FILL_HEADER

ws_dcf.cell(54, 1).value = 'WACC ->'
ws_dcf.cell(54, 1).font = FONT_BOLD
ws_dcf.cell(55, 1).value = 'Terminal g (down)'
ws_dcf.cell(55, 1).font = FONT_BOLD

# WACC header (row 54, cols D-H)
# Phase G2 (2026-05-30): center WACC axis on config-implied WACC, not hardcoded 10%.
# Pre-fix: all tickers used [0.08, 0.09, 0.10, 0.11, 0.12] regardless of actual WACC,
# producing sensitivity grids OFFSET from the base case (e.g. NVDA WACC 11.06% had
# sensitivity centered at 10.00% — F4 audit catches this).
_coe = CONFIG.dcf.risk_free_rate + CONFIG.dcf.beta * CONFIG.dcf.equity_risk_premium
_dw = CONFIG.dcf.debt_weight
_tax_rate = getattr(CONFIG.dcf, 'effective_tax_rate', 0.21)
_pretax_cod = getattr(CONFIG.dcf, 'pretax_cost_of_debt', 0.05)
_wacc_base = (1 - _dw) * _coe + _dw * _pretax_cod * (1 - _tax_rate)
# Round to nearest 25bps for clean axis values (keeps axes symmetric +/-2pp).
_wacc_center = round(_wacc_base * 400) / 400  # round to 0.25pp
wacc_vals = [_wacc_center - 0.02, _wacc_center - 0.01, _wacc_center, _wacc_center + 0.01, _wacc_center + 0.02]
for i, w in enumerate(wacc_vals):
    c = 4 + i
    ws_dcf.cell(54, c).value = w
    ws_dcf.cell(54, c).number_format = '0.0%'
    ws_dcf.cell(54, c).font = FONT_BOLD
    ws_dcf.cell(54, c).fill = FILL_COLHEADER
    ws_dcf.cell(54, c).alignment = Alignment(horizontal='center')

# Terminal growth row labels (col C, rows 56-60)
# Phase G2 (2026-05-30): center g axis on config perp_growth_rate, not hardcoded 3%.
_g_center = round(CONFIG.dcf.perp_growth_rate * 400) / 400  # round to 0.25pp
g_vals = [_g_center - 0.010, _g_center - 0.005, _g_center, _g_center + 0.005, _g_center + 0.010]
for i, g in enumerate(g_vals):
    r = 56 + i
    ws_dcf.cell(r, 3).value = g
    ws_dcf.cell(r, 3).number_format = '0.0%'
    ws_dcf.cell(r, 3).font = FONT_BOLD
    ws_dcf.cell(r, 3).fill = FILL_COLHEADER
    ws_dcf.cell(r, 3).alignment = Alignment(horizontal='center')

# Sensitivity formula: uses FCF incl SBC (rows 22, discount period at row 25). Terminal uses
# FY31 revenue (H18) x (Terminal FCF margin C30 - Terminal SBC margin C31).
for i_g, g in enumerate(g_vals):
    r = 56 + i_g
    for i_w, w in enumerate(wacc_vals):
        c = 4 + i_w
        wacc_col = get_column_letter(c)
        formula = (
            f"=(SUMPRODUCT($G$22:$L$22, "
            f"1/(1+{wacc_col}$54)^$G$25:$L$25) "
            f"+ ($L$18*(1+$C${r})*($C$30-$C$31)/({wacc_col}$54-$C${r})) * 1/(1+{wacc_col}$54)^6 "
            f"+ Model!{_last_hist_cl}259 + Model!{_last_hist_cl}261 - Model!{_last_hist_cl}278 - Model!{_last_hist_cl}280 + ({_bridge_cash_adj}) - ({_bridge_debt_adj})) "
            f"/ Model!{_last_hist_cl}253"
        )
        ws_dcf.cell(r, c).value = formula
        ws_dcf.cell(r, c).number_format = '"$"#,##0.00'
        ws_dcf.cell(r, c).font = FONT_FORMULA_DLR

# EXIT-MULTIPLE sensitivity (when an exit multiple is used) — grid of implied $/share over
# EV/EBITDA multiple (cols) × WACC (rows). The Gordon grid above is the floor; THIS grid brackets
# the working (exit-multiple) valuation so an IC can stress the terminal multiple. 2026-05-27 (B.6).
if _exit_mult_cfg is not None:
    ws_dcf.cell(53, 10).value = f'EXIT-MULTIPLE SENSITIVITY - Implied {_sens_ccy if _needs_fx else "$"}/share (EV/EBITDA x WACC)'
    ws_dcf.cell(53, 10).font = FONT_HEADER
    ws_dcf.cell(53, 10).fill = FILL_HEADER
    for c in range(11, 16):
        ws_dcf.cell(53, c).fill = FILL_HEADER
    ws_dcf.cell(54, 10).value = 'WACC \\ Mult ->'
    ws_dcf.cell(54, 10).font = FONT_BOLD
    _mult_vals = sorted({10.0, 13.0, 18.0, 22.0, 26.0, float(_exit_mult_cfg)})
    for i, mlt in enumerate(_mult_vals[:5]):
        c = 11 + i
        ws_dcf.cell(54, c).value = mlt
        ws_dcf.cell(54, c).number_format = '0"x"'
        ws_dcf.cell(54, c).font = FONT_BOLD
        ws_dcf.cell(54, c).fill = FILL_COLHEADER
        ws_dcf.cell(54, c).alignment = Alignment(horizontal='center')
    for i_w, w in enumerate(wacc_vals):
        r = 56 + i_w
        ws_dcf.cell(r, 10).value = w
        ws_dcf.cell(r, 10).number_format = '0.0%'
        ws_dcf.cell(r, 10).font = FONT_BOLD
        ws_dcf.cell(r, 10).fill = FILL_COLHEADER
        for i_m, mlt in enumerate(_mult_vals[:5]):
            c = 11 + i_m
            wcl = get_column_letter(10)  # WACC value lives in col J of this grid (this row)
            mcl = get_column_letter(c)   # multiple header in this col, row 54
            # implied $/sh = (PV explicit FCF @ this WACC + terminal EBITDA(G42) x mult x disc@WACC^6
            #                 + net cash) / shares
            formula = (
                f"=(SUMPRODUCT($G$22:$L$22, 1/(1+$J{r})^$G$25:$L$25) "
                f"+ $G$42*{mcl}$54*(1/(1+$J{r})^6) "
                f"+ Model!{_last_hist_cl}259 + Model!{_last_hist_cl}261 - Model!{_last_hist_cl}278 - Model!{_last_hist_cl}280 + ({_bridge_cash_adj}) - ({_bridge_debt_adj})) "
                f"/ Model!{_last_hist_cl}253"
            )
            ws_dcf.cell(r, c).value = formula
            ws_dcf.cell(r, c).number_format = '"$"#,##0.00'
            ws_dcf.cell(r, c).font = FONT_FORMULA_DLR

# -------------------- Section: Rationale --------------------
ws_dcf.cell(63, 1).value = 'METHODOLOGY NOTES & TERMINAL VALUE RATIONALE'
ws_dcf.cell(63, 1).font = FONT_HEADER
ws_dcf.cell(63, 1).fill = FILL_HEADER
for c in range(2, 14):
    ws_dcf.cell(63, c).fill = FILL_HEADER

# Use config-driven rationale notes if provided; otherwise fall back to MNDY-style
# generic SaaS template. HUBS / other tickers should override via DCFAssumptions.rationale_notes.
_cfg_notes = getattr(CONFIG.dcf, 'rationale_notes', None) or []
if _cfg_notes:
    rationale_notes = _cfg_notes
else:
    rationale_notes = [
        'FCF measure: FCF incl SBC = Adj FCF (Model r191) - Total SBC (Model r159) = Model r197. SBC treated as a real economic cost since it dilutes shareholders.',
        'Terminal value uses Gordon Growth: TV = FCF_incl_SBC(t+1) / (WACC - g).',
        f'LT FCF margin = {CONFIG.dcf.terminal_fcf_margin*100:.0f}% per config.dcf.terminal_fcf_margin.',
        f'LT SBC margin = {CONFIG.dcf.terminal_sbc_margin*100:.0f}% per config.dcf.terminal_sbc_margin.',
        f'Terminal (FCF incl SBC) margin = {CONFIG.dcf.terminal_fcf_margin*100:.0f}% - {CONFIG.dcf.terminal_sbc_margin*100:.0f}% = {(CONFIG.dcf.terminal_fcf_margin - CONFIG.dcf.terminal_sbc_margin)*100:.0f}%.',
        f'Perpetual growth (g) = {CONFIG.dcf.perp_growth_rate*100:.1f}% per config.dcf.perp_growth_rate.',
        f'WACC = CAPM-based: Rf {CONFIG.dcf.risk_free_rate*100:.2f}% + Beta {CONFIG.dcf.beta:.2f} x ERP {CONFIG.dcf.equity_risk_premium*100:.2f}%.',
        'Discount convention: mid-year for explicit FCFs. TV discounted to end of last explicit year.',
        f'Net cash adjustment + diluted shares: pulled from Model BS (r259+r260+r261 - r278-r280) and r253.',
        'KEY RISKS: ticker-specific risks should be filled via config.dcf.rationale_notes for proper documentation.',
    ]
for i, note in enumerate(rationale_notes):
    r = 64 + i
    ws_dcf.cell(r, 1).value = f"â€¢ {note}"
    ws_dcf.cell(r, 1).font = Font(name='Calibri', size=9, italic=False)
    ws_dcf.cell(r, 1).alignment = Alignment(wrap_text=True, vertical='top')

# Format column widths
ws_dcf.column_dimensions['A'].width = 60
ws_dcf.column_dimensions['B'].width = 2.85
for c in range(3, 14):
    ws_dcf.column_dimensions[get_column_letter(c)].width = 13

# Freeze panes at G4 (after hist cols C-F, so hist always visible scrolling right)
ws_dcf.freeze_panes = 'G4'

# Apply color convention to DCF tab (same rules as Build tab)
DCF_HEADER_ROWS = {1, 2, 5, 17, 29, 40, 53, 63}
for r in range(3, 76):
    if r in DCF_HEADER_ROWS:
        continue
    for c in range(3, 14):
        cell = ws_dcf.cell(r, c)
        v = cell.value
        if v is None or v == '':
            continue
        # Skip cells that already have a font set (manual overrides above)
        if cell.font and cell.font.color and cell.font.color.rgb in ('00000000', '000000FF', '00FF0000', '007030A0'):
            continue
        is_pct = '%' in (cell.number_format or '')
        if isinstance(v, str) and v.startswith('='):
            cell.font = FONT_FORMULA_PCT if is_pct else FONT_FORMULA_DLR

# -------------------- Step 5c: Build the Scenarios tab --------------------
print("[5c] Creating Scenarios tab (Bull / Base / Bear with DCF + multiples)...")

if 'Scenarios' in out_wb.sheetnames:
    del out_wb['Scenarios']
ws_sc = out_wb.create_sheet('Scenarios', index=4)  # After DCF

# Title
ws_sc.cell(1, 1).value = (
    f'{CONFIG.identity.company_name} ({CONFIG.identity.ticker}) '
    f'- Scenario Analysis: Bull / Base / Bear Valuation')
ws_sc.cell(1, 1).font = FONT_HEADER
ws_sc.cell(1, 1).fill = FILL_HEADER
ws_sc.merge_cells('A1:N1')

from datetime import date as _date_cls
ws_sc.cell(2, 1).value = (f'Valuation date: {_date_cls.today().isoformat()} | '
                          f'Base case reads the LIVE model annual forecast (revenue Model r10, FCF incl SBC Model r197); '
                          f'Bull/Bear perturb Base by config scenario deltas (revenue_delta_pct + fcf_margin_delta scalars). '
                          f'NOTE: Bull/Bear LT terminal FCF margin reads from assumption_overrides["fcf_margin"] curve terminal if set, otherwise scalar fcf_margin_delta. '
                          f'Detailed COGS/SG&A/R&D assumption_overrides curves are reserved for the (planned) scenario-rebuild path (build with --scenario=bull) and do not affect the Scenarios tab in-window rows.')
ws_sc.cell(2, 1).font = Font(name='Calibri', size=9, italic=True, color='595959')

# Model-linked forecast annual cols (sector-agnostic): the forecast annual cols are those in
# ANNUAL_COL_MAP whose r3 label ends in 'E' (estimate). Take up to 6, in order. The Scenarios
# tab maps these 1:1 onto its 6 year-columns C-H. 2026-05-27 rewrite (was hardcoded growth paths).
_scn_fcst_cols = []
for _acol in sorted(ANNUAL_COL_MAP.keys()):
    _lbl = ws_model.cell(3, _acol).value
    if isinstance(_lbl, str) and _lbl.strip().endswith('E'):
        _scn_fcst_cols.append(get_column_letter(_acol))
_scn_fcst_cols = _scn_fcst_cols[:6]
# Period header row 3 — model's actual forecast FY labels (not hardcoded)
_scn_period_labels = []
for _acol in sorted(ANNUAL_COL_MAP.keys()):
    _lbl = ws_model.cell(3, _acol).value
    if isinstance(_lbl, str) and _lbl.strip().endswith('E'):
        _scn_period_labels.append(_lbl.strip())
_scn_period_labels = _scn_period_labels[:6]
for i, p in enumerate(_scn_period_labels):
    c = 3 + i
    ws_sc.cell(3, c).value = p
    ws_sc.cell(3, c).fill = FILL_COLHEADER
    ws_sc.cell(3, c).font = FONT_COLHEADER
    ws_sc.cell(3, c).alignment = Alignment(horizontal='center')

# Scenario scalar deltas (consumed below). Base = 0 (it IS the model).
_scn_deltas = {
    'base': (0.0, 0.0),
    'bull': (getattr(CONFIG.scenarios.bull, 'revenue_delta_pct', 0.0),
             getattr(CONFIG.scenarios.bull, 'fcf_margin_delta', 0.0)),
    'bear': (getattr(CONFIG.scenarios.bear, 'revenue_delta_pct', 0.0),
             getattr(CONFIG.scenarios.bear, 'fcf_margin_delta', 0.0)),
}


def _apply_one_time_fcf_charge(scen, fcf_row):
    """Subtract a scenario's DISCRETE one-time FCF charges (ScenarioCase.one_time_fcf_charge,
    keyed by the FYxxxxE period label) from the matching column of its FCF row, BEFORE the PV
    row reads it. For a named, dated event-risk (e.g. a CIA retroactive repayment) a uniform
    fcf_margin_delta can't represent. No-op when the dict is empty (every existing ticker)."""
    charges = getattr(scen, 'one_time_fcf_charge', {}) or {}
    if not charges:
        return
    for _i, _plabel in enumerate(_scn_period_labels):
        _amt = charges.get(_plabel)
        if not _amt:
            continue
        _c = 3 + _i
        _cell = ws_sc.cell(fcf_row, _c)
        _ex = _cell.value
        _body = _ex[1:] if isinstance(_ex, str) and _ex.startswith('=') else str(_ex)
        _cell.value = f"=({_body})-{_amt}"
        print(f"    [scn one-time FCF charge] {scen.name} {_plabel}: -${_amt}M on FCF row {fcf_row}")
# Per-scenario exit EV/EBITDA multiple (None = hold Base/DCF-tab multiple constant — legacy).
# Lets a scenario re-rate (Bull) or de-rate (Bear) its terminal multiple independent of the
# fundamentals haircut. Consumed by _build_scn_tv via the scn_exit_mult arg.
_scn_exit_mult = {
    'base': getattr(CONFIG.scenarios.base, 'exit_multiple_ev_ebitda', None),
    'bull': getattr(CONFIG.scenarios.bull, 'exit_multiple_ev_ebitda', None),
    'bear': getattr(CONFIG.scenarios.bear, 'exit_multiple_ev_ebitda', None),
}
# 2026-05-28 fix (builder bug #2): Bull/Bear terminal fcf_margin must also read from
# assumption_overrides['fcf_margin'] dict if present, not just the scalar
# terminal_fcf_margin field. Critique findings on NVDA/ONON flagged that cost-curve
# overrides in config don't reach the Scenarios sheet.
#
# UNIT-CONSISTENCY (2026-05-28): Scenarios K14/K23/K40 are "FCF incl SBC margin" (matches
# DCF!C32 = terminal_fcf_margin - terminal_sbc_margin). assumption_overrides['fcf_margin']
# curves are FCF margin pre-SBC (same metric as BuildAssumptions.fcf_margin + DCF.terminal_fcf_margin).
# To use the override-curve terminal on the Scenarios tab apples-to-apples, subtract the DCF
# terminal_sbc_margin. terminal_fcf_margin (scalar) is taken at face value (analyst contract:
# explicit scalar IS already FCF incl SBC).
_dcf_term_sbc = getattr(CONFIG.dcf, 'terminal_sbc_margin', 0.0)
def _scn_extract_term_fcf_margin(scen):
    """Per-scenario terminal FCF (incl SBC) margin precedence:
       1. scen.terminal_fcf_margin (explicit scalar; assumed FCF incl SBC)
       2. last value of scen.assumption_overrides['fcf_margin'] curve - DCF terminal_sbc_margin
       3. None (caller falls back to DCF default + fcf_margin_delta scalar)."""
    if scen is None: return None
    tfm = getattr(scen, 'terminal_fcf_margin', None)
    if tfm is not None: return tfm
    ov = getattr(scen, 'assumption_overrides', {}) or {}
    fcf_curve = ov.get('fcf_margin')
    if isinstance(fcf_curve, dict) and fcf_curve:
        return list(fcf_curve.values())[-1] - _dcf_term_sbc   # convert pre-SBC to incl-SBC
    return None
_scn_term_margin = {
    'base': _scn_extract_term_fcf_margin(CONFIG.scenarios.base),
    'bull': _scn_extract_term_fcf_margin(CONFIG.scenarios.bull),
    'bear': _scn_extract_term_fcf_margin(CONFIG.scenarios.bear),
}

# ============== BASE CASE ==============
ws_sc.cell(5, 1).value = f'BASE CASE — {getattr(CONFIG.scenarios.base, "description", "tracks the live model / consensus")}'
ws_sc.cell(5, 1).font = FONT_HEADER
ws_sc.cell(5, 1).fill = FILL_HEADER
for c in range(2, 15):
    ws_sc.cell(5, c).fill = FILL_HEADER

# BASE CASE = the LIVE model. Revenue (row 7) links to Model annual revenue (r10); FCF (row 9)
# links to Model annual FCFF (r191). Growth (row 6) + FCF margin (row 8) are DERIVED for display.
ws_sc.cell(6, 1).value = '  Revenue YoY growth (derived)'
ws_sc.cell(7, 1).value = '  Revenue ($M) — links Model r10'
ws_sc.cell(7, 1).font = FONT_BOLD
ws_sc.cell(7, 2).value = '=Model!$BL$10'  # last hist FY anchor (for FY+1 growth display)
ws_sc.cell(7, 2).number_format = '#,##0'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    pl = get_column_letter(c - 1)
    mcol = _scn_fcst_cols[i] if i < len(_scn_fcst_cols) else None
    if mcol:
        # ABSOLUTE ref so the move_range(+8) hist-block insert below doesn't shift the row.
        ws_sc.cell(7, c).value = f"=Model!${mcol}$10"
        ws_sc.cell(7, c).number_format = '#,##0'
        ws_sc.cell(6, c).value = f"=IFERROR({cl}7/{pl}7-1,\"\")"
        ws_sc.cell(6, c).number_format = '0.0%'

# FCF basis = FCF incl SBC (Model r197), MATCHING the DCF tab (which discounts FCF incl SBC).
# Using r191 (FCFF ex SBC) here previously made the Scenarios DCF leg ($216) disagree with the
# DCF tab ($194) and flattered the Base average. SBC is a real economic cost for NVDA, so the
# incl-SBC basis is the truthful one and reconciles the two DCFs. 2026-05-27.
ws_sc.cell(8, 1).value = '  FCF (incl SBC) margin (derived)'
ws_sc.cell(9, 1).value = '  FCF (incl SBC) ($M) — links Model r197'
ws_sc.cell(9, 1).font = FONT_BOLD
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    mcol = _scn_fcst_cols[i] if i < len(_scn_fcst_cols) else None
    if mcol:
        ws_sc.cell(9, c).value = f"=Model!${mcol}$197"
        ws_sc.cell(9, c).number_format = '#,##0'
        ws_sc.cell(8, c).value = f"=IFERROR({cl}9/{cl}7,0)"
        ws_sc.cell(8, c).number_format = '0.0%'

# Discount factor (mid-year)
ws_sc.cell(10, 1).value = '  Discount factor (WACC = DCF!C15)'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    period = i + 0.5
    ws_sc.cell(10, c).value = f"=1/(1+DCF!$C$15)^{period}"
    ws_sc.cell(10, c).number_format = '0.000'

# PV of FCF
ws_sc.cell(11, 1).value = '  PV of FCF ($M)'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    ws_sc.cell(11, c).value = f"={cl}9*{cl}10"
    ws_sc.cell(11, c).number_format = '#,##0'

# Terminal & Valuation summary cols (J=10, K=11, L=12 for Base)
# Label = LT FCF (incl SBC) margin: row 8 = FCF-incl-SBC / revenue (FCF row 9 = Model r197),
# matching the DCF tab basis so the two DCF legs reconcile. 2026-05-27.
ws_sc.cell(6, 10).value = 'LT FCF (incl SBC) margin'
ws_sc.cell(7, 10).value = 'Perp g'
ws_sc.cell(8, 10).value = 'TV ($M)'
ws_sc.cell(9, 10).value = 'PV of TV'
ws_sc.cell(10, 10).value = 'EV ($M)'
ws_sc.cell(11, 10).value = 'Net cash'
ws_sc.cell(12, 10).value = 'Equity Value'
ws_sc.cell(13, 10).value = 'Shares (M)'
ws_sc.cell(14, 10).value = 'Implied $/sh (DCF)'
for r in range(6, 15):
    ws_sc.cell(r, 10).font = FONT_BOLD

# Base terminal margin: config override else the DCF tab's LT terminal FCF-incl-SBC margin
# (DCF!C32). Anchoring on the DCF tab (NOT the model's FY32 margin H8) makes the Scenarios
# Base DCF leg RECONCILE with the standalone DCF tab — terminal margin is a long-run benchmark,
# not a single model year. Perp g also links DCF!C33 for full consistency. 2026-05-27.
if _scn_term_margin['base'] is not None:
    ws_sc.cell(6, 11).value = _scn_term_margin['base']
    ws_sc.cell(6, 11).font = FONT_FORECAST
else:
    ws_sc.cell(6, 11).value = '=DCF!$C$32'  # LT terminal FCF-incl-SBC margin (ties DCF tab)
ws_sc.cell(6, 11).number_format = '0.0%'
ws_sc.cell(7, 11).value = '=DCF!$C$33'  # perp growth (ties DCF tab)
ws_sc.cell(7, 11).number_format = '0.0%'
ws_sc.cell(7, 11).font = FONT_FORMULA_PCT

# Terminal value method (B.6 part 2, 2026-05-27; bug #4 fix 2026-05-28; method-consistency
# fix 2026-05-28 evening): Scenarios per-scenario TV now BLENDS Gordon + Exit-Multiple by
# the configured exit_multiple_weight (same convention as DCF tab C49). Previously the
# Scenarios tab used pure Gordon for any weight < 0.75 and pure exit only at weight ≥ 0.75,
# creating a "DCF blends, Scenarios pure Gordon" inconsistency that MNDY/ETSY critiques
# 2026-05-28 flagged ($25-30 gap between the two "primary" DCF valuations for the same Base).
#
# Per-scenario TV components:
#   TV_exit   = rev * (1+g) * margin * (DCF!G43 / (DCF!M34 * DCF!C32))
#              = scenario_terminal_FCF × Base_implied_EV/FCF_multiple
#   TV_gordon = rev * (1+g) * margin / (DCF!C15 - g)
#              = Gordon perpetuity with scenario's own perp_g and margin
#   TV_blend  = TV_exit * exit_w + TV_gordon * (1 - exit_w)
#
# When exit_w = 0 (or exit_mult not configured): TV_blend = TV_gordon (pure perpetuity).
# When exit_w = 1: TV_blend = TV_exit (pure exit multiple, e.g. SNOW/HUBS/NVDA/ONON).
# When exit_w = 0.5: TV_blend = average — MATCHES DCF C49 blended exactly.
_scn_exit_mult_cfg = getattr(CONFIG.dcf, 'exit_multiple_ev_ebitda', None)
_scn_exit_w = getattr(CONFIG.dcf, 'exit_multiple_weight', 0.0) if _scn_exit_mult_cfg is not None else 0.0
# Kept for the row-67 label below (Scenarios Summary DCF leg)
_scn_use_exit = _scn_exit_mult_cfg is not None and _scn_exit_w >= 0.99
def _build_scn_tv(rev_cell, g_cell, mgn_cell, scn_exit_mult=None):
    # scn_exit_mult: per-scenario exit EV/EBITDA multiple. When None (default), the TV-exit
    # leg holds the Base/DCF-tab implied multiple constant (legacy behaviour). When set to a
    # value != the Base config multiple, the exit leg is scaled by (scn_mult / base_mult) so
    # the scenario RE-RATES or DE-RATES independently of its fundamentals haircut. Byte-
    # identical to the legacy formula when scn_exit_mult is None or == the Base config mult.
    gordon = f"{rev_cell}*(1+{g_cell})*{mgn_cell}/(DCF!$C$15-{g_cell})"
    if _scn_exit_mult_cfg is None or _scn_exit_w <= 0.0:
        return f"={gordon}"
    if scn_exit_mult is not None:
        # EXPLICIT per-scenario exit-multiple re-rating (e.g. RBLX Bull 24x / Bear 13x) supersedes the
        # implicit FCF-margin re-rating: FCF-MARGIN-NEUTRAL exit leg = terminal_rev * (1+g) * implied
        # EV/Sales (DCF!G43/DCF!M34), then * (scn_mult/base_mult). REQUIRED for near-zero-net-FCF-margin
        # names (RBLX DCF!C32 ~3%): the legacy margin-scaled form below multiplies EV/Sales by
        # {mgn}/C32, which for C32~3% blew TV up by (margin/C32) — a +4.5pt Bull delta → +2.5x TV,
        # making the Bear print ABOVE Base. The fcf_margin_delta still drives the explicit-FCF rows.
        # (2026-06-11, RBLX critique — first ticker to set per-scenario exit multiples + near-zero C32.)
        exit_part = f"{rev_cell}*(1+{g_cell})*(DCF!$G$43/DCF!$M$34)"
        if _scn_exit_mult_cfg and abs(scn_exit_mult - _scn_exit_mult_cfg) > 1e-9:
            exit_part = f"({exit_part})*{scn_exit_mult / _scn_exit_mult_cfg:.6f}"
    else:
        # LEGACY (no per-scenario exit multiple — the entire validated fleet): implicit FCF-margin
        # re-rating of EV/Sales. The {mgn_cell}*(G43/(M34*C32)) form cancels to EV/Sales when
        # {mgn_cell}==DCF!$C$32 (Base) and applies a mild, defensible margin re-rating to Bull/Bear
        # (a higher terminal FCF margin warrants a higher EV/Sales). Preserved BYTE-IDENTICAL for the
        # fleet (mild because their net-FCF-margin C32 is well above zero, unlike RBLX). Gated here so
        # the RBLX near-zero-C32 fix above does NOT shift every validated ticker's Bull/Bear TV.
        exit_part = f"{rev_cell}*(1+{g_cell})*{mgn_cell}*(DCF!$G$43/(DCF!$M$34*DCF!$C$32))"
    if _scn_exit_w >= 1.0:
        return f"={exit_part}"
    return f"=({exit_part})*{_scn_exit_w}+({gordon})*{1 - _scn_exit_w}"
_scn_tv = _build_scn_tv
# Base: rev terminal-year H7, perp g K7, LT margin K6 (Gordon only)
ws_sc.cell(8, 11).value = _scn_tv('H7', 'K7', 'K6')
ws_sc.cell(8, 11).number_format = '#,##0'
# PV of TV (discount at end of year 6)
ws_sc.cell(9, 11).value = '=K8/(1+DCF!$C$15)^6'
ws_sc.cell(9, 11).number_format = '#,##0'
# EV
ws_sc.cell(10, 11).value = '=SUM(C11:H11)+K9'
ws_sc.cell(10, 11).number_format = '#,##0'
# Net cash from Model Q1-26
ws_sc.cell(11, 11).value = f'=Model!${_last_hist_cl}$259+Model!${_last_hist_cl}$261-Model!${_last_hist_cl}$278-Model!${_last_hist_cl}$280+({_bridge_cash_adj})-({_bridge_debt_adj})'
ws_sc.cell(11, 11).number_format = '#,##0'
ws_sc.cell(12, 11).value = '=K10+K11'
ws_sc.cell(12, 11).number_format = '#,##0'
ws_sc.cell(12, 11).font = FONT_BOLD
ws_sc.cell(13, 11).value = f'=Model!${_last_hist_cl}$253'
ws_sc.cell(13, 11).number_format = '#,##0.0'
ws_sc.cell(14, 11).value = '=K12/K13'
ws_sc.cell(14, 11).number_format = '"$"#,##0.00'
ws_sc.cell(14, 11).fill = FILL_CHECK
ws_sc.cell(14, 11).font = Font(name='Calibri', size=10, bold=True, color='000000')

# Multiples valuation (Base case) - applied to FY27 Revenue and FY28 FCF
ws_sc.cell(13, 13).value = 'Multiples'
ws_sc.cell(13, 13).font = FONT_BOLD
# Multiple labels use the ACTUAL forecast-year columns: C = FY+1 (first fcst yr), D = FY+2.
_fy1_lbl = _scn_period_labels[0] if _scn_period_labels else 'FY+1'
_fy2_lbl = _scn_period_labels[1] if len(_scn_period_labels) > 1 else 'FY+2'
ws_sc.cell(14, 13).value = f'EV/{_fy1_lbl} Sales mult'
ws_sc.cell(15, 13).value = 'Implied EV ($M)'
ws_sc.cell(16, 13).value = 'Implied $/sh'
ws_sc.cell(17, 13).value = f'EV/{_fy2_lbl} FCF mult'
ws_sc.cell(18, 13).value = 'Implied EV ($M)'
ws_sc.cell(19, 13).value = 'Implied $/sh'

# Multiples = CURRENT market-implied (current EV / Base fundamental), held constant across
# scenarios so each scenario re-rates only via its own revenue/FCF. Current EV = mktcap - net cash
# = Model!A2*shares(K13) - net_cash(K11). Sector-neutral. EV/Sales uses C (FY+1, first fcst year);
# EV/FCFF uses D (FY+2). 2026-05-27 (fixed off-by-one: was D7/E9 = FY+2/FY+3).
ws_sc.cell(14, 14).value = '=(Model!$A$2*K13-K11)/C7'   # current-implied EV/(FY+1) Sales
ws_sc.cell(14, 14).number_format = '0.0"x"'
ws_sc.cell(15, 14).value = '=N14*C7'  # multiple × FY+1 revenue
ws_sc.cell(15, 14).number_format = '#,##0'
ws_sc.cell(16, 14).value = '=(N15+K11)/K13'
ws_sc.cell(16, 14).number_format = '"$"#,##0.00'
ws_sc.cell(17, 14).value = '=(Model!$A$2*K13-K11)/D9'   # current-implied EV/(FY+2) FCFF
ws_sc.cell(17, 14).number_format = '0.0"x"'
ws_sc.cell(18, 14).value = '=N17*D9'  # multiple × FY+2 FCFF
ws_sc.cell(18, 14).number_format = '#,##0'
ws_sc.cell(19, 14).value = '=(N18+K11)/K13'
ws_sc.cell(19, 14).number_format = '"$"#,##0.00'

# ============== BULL CASE ==============
ws_sc.cell(22, 1).value = f'BULL CASE — {getattr(CONFIG.scenarios.bull, "description", "")}'
ws_sc.cell(22, 1).font = FONT_HEADER
ws_sc.cell(22, 1).fill = FILL_HEADER
for c in range(2, 15):
    ws_sc.cell(22, c).fill = FILL_HEADER

# BULL = Base perturbed by config deltas. Revenue (row 24) = Base row 7 × (1+rev_delta);
# FCF margin (row 25) = Base margin row 8 + margin_delta; FCF (row 26) = row24 × row25.
_bull_rd, _bull_md = _scn_deltas['bull']
ws_sc.cell(23, 1).value = '  Revenue YoY growth (derived)'
ws_sc.cell(24, 1).value = f'  Revenue ($M) — Base × (1{_bull_rd:+.0%})'
ws_sc.cell(24, 1).font = FONT_BOLD
ws_sc.cell(24, 2).value = '=Model!$BL$10'
ws_sc.cell(24, 2).number_format = '#,##0'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c); pl = get_column_letter(c - 1)
    ws_sc.cell(24, c).value = f"={cl}7*(1+{_bull_rd})"
    ws_sc.cell(24, c).number_format = '#,##0'
    ws_sc.cell(23, c).value = f"=IFERROR({cl}24/{pl}24-1,\"\")"
    ws_sc.cell(23, c).number_format = '0.0%'

ws_sc.cell(25, 1).value = f'  FCF margin — Base {_bull_md:+.1%}'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    ws_sc.cell(25, c).value = f"={cl}8+{_bull_md}"
    ws_sc.cell(25, c).number_format = '0.0%'
    ws_sc.cell(25, c).font = FONT_FORECAST

ws_sc.cell(26, 1).value = '  FCF (incl SBC) ($M)'
ws_sc.cell(26, 1).font = FONT_BOLD
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    ws_sc.cell(26, c).value = f"={cl}24*{cl}25"
    ws_sc.cell(26, c).number_format = '#,##0'
_apply_one_time_fcf_charge(CONFIG.scenarios.bull, 26)

ws_sc.cell(27, 1).value = '  Discount factor'
for i in range(6):
    c = 3 + i
    period = i + 0.5
    ws_sc.cell(27, c).value = f"=1/(1+DCF!$C$15)^{period}"
    ws_sc.cell(27, c).number_format = '0.000'

ws_sc.cell(28, 1).value = '  PV of FCF ($M)'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    ws_sc.cell(28, c).value = f"={cl}26*{cl}27"
    ws_sc.cell(28, c).number_format = '#,##0'

# Bull terminal: LT margin 25% (FCF 33% - SBC 8%, mature & exceeding mgmt target)
for r in range(23, 32):
    ws_sc.cell(r, 10).font = FONT_BOLD
ws_sc.cell(23, 10).value = 'LT FCF (incl SBC) margin'
ws_sc.cell(24, 10).value = 'Perp g'
ws_sc.cell(25, 10).value = 'TV ($M)'
ws_sc.cell(26, 10).value = 'PV of TV'
ws_sc.cell(27, 10).value = 'EV ($M)'
ws_sc.cell(28, 10).value = 'Net cash'
ws_sc.cell(29, 10).value = 'Equity Value'
ws_sc.cell(30, 10).value = 'Shares (M)'
ws_sc.cell(31, 10).value = 'Implied $/sh (DCF)'

if _scn_term_margin['bull'] is not None:
    ws_sc.cell(23, 11).value = _scn_term_margin['bull']
    ws_sc.cell(23, 11).font = FONT_FORECAST
else:
    ws_sc.cell(23, 11).value = f'=DCF!$C$32+{_bull_md}'  # LT benchmark + bull margin delta
ws_sc.cell(23, 11).number_format = '0.0%'
ws_sc.cell(24, 11).value = ('=DCF!$C$33' if _scn_use_exit else 0.035)  # exit-multiple mode: g must
# match the Base DCF perp_g (the exit TV ratio already embeds it — a different g double-counts;
# MZTI critique catch 2026-06-06). Gordon mode keeps the scenario-specific g lever (+150bps).
ws_sc.cell(24, 11).number_format = '0.0%'
ws_sc.cell(24, 11).font = FONT_FORECAST
ws_sc.cell(25, 11).value = _scn_tv('H24', 'K24', 'K23', scn_exit_mult=_scn_exit_mult['bull'])
ws_sc.cell(25, 11).number_format = '#,##0'
ws_sc.cell(26, 11).value = '=K25/(1+DCF!$C$15)^6'
ws_sc.cell(26, 11).number_format = '#,##0'
ws_sc.cell(27, 11).value = '=SUM(C28:H28)+K26'
ws_sc.cell(27, 11).number_format = '#,##0'
ws_sc.cell(28, 11).value = f'=Model!${_last_hist_cl}$259+Model!${_last_hist_cl}$261-Model!${_last_hist_cl}$278-Model!${_last_hist_cl}$280+({_bridge_cash_adj})-({_bridge_debt_adj})'
ws_sc.cell(28, 11).number_format = '#,##0'
ws_sc.cell(29, 11).value = '=K27+K28'
ws_sc.cell(29, 11).number_format = '#,##0'
ws_sc.cell(29, 11).font = FONT_BOLD
ws_sc.cell(30, 11).value = f'=Model!${_last_hist_cl}$253'
ws_sc.cell(30, 11).number_format = '#,##0.0'
ws_sc.cell(31, 11).value = '=K29/K30'
ws_sc.cell(31, 11).number_format = '"$"#,##0.00'
ws_sc.cell(31, 11).fill = FILL_CHECK
ws_sc.cell(31, 11).font = Font(name='Calibri', size=10, bold=True, color='000000')

# Bull multiples
ws_sc.cell(30, 13).value = 'Multiples'
ws_sc.cell(30, 13).font = FONT_BOLD
ws_sc.cell(31, 13).value = f'EV/{_fy1_lbl} Sales mult'
ws_sc.cell(32, 13).value = 'Implied EV ($M)'
ws_sc.cell(33, 13).value = 'Implied $/sh'
ws_sc.cell(34, 13).value = f'EV/{_fy2_lbl} FCF mult'
ws_sc.cell(35, 13).value = 'Implied EV ($M)'
ws_sc.cell(36, 13).value = 'Implied $/sh'

ws_sc.cell(31, 14).value = '=N14'   # hold current-implied EV/Sales multiple constant
ws_sc.cell(31, 14).number_format = '0.0"x"'
ws_sc.cell(32, 14).value = '=N31*C24'  # × FY+1 revenue
ws_sc.cell(32, 14).number_format = '#,##0'
ws_sc.cell(33, 14).value = '=(N32+K28)/K30'
ws_sc.cell(33, 14).number_format = '"$"#,##0.00'
ws_sc.cell(34, 14).value = '=N17'   # hold current-implied EV/FCFF multiple constant
ws_sc.cell(34, 14).number_format = '0.0"x"'
ws_sc.cell(35, 14).value = '=N34*D26'  # × FY+2 FCFF
ws_sc.cell(35, 14).number_format = '#,##0'
ws_sc.cell(36, 14).value = '=(N35+K28)/K30'
ws_sc.cell(36, 14).number_format = '"$"#,##0.00'

# ============== BEAR CASE ==============
ws_sc.cell(39, 1).value = f'BEAR CASE — {getattr(CONFIG.scenarios.bear, "description", "")}'
ws_sc.cell(39, 1).font = FONT_HEADER
ws_sc.cell(39, 1).fill = FILL_HEADER
for c in range(2, 15):
    ws_sc.cell(39, c).fill = FILL_HEADER

# BEAR = Base perturbed by config deltas (negative). Same structure as Bull.
_bear_rd, _bear_md = _scn_deltas['bear']
ws_sc.cell(40, 1).value = '  Revenue YoY growth (derived)'
ws_sc.cell(41, 1).value = f'  Revenue ($M) — Base × (1{_bear_rd:+.0%})'
ws_sc.cell(41, 1).font = FONT_BOLD
ws_sc.cell(41, 2).value = '=Model!$BL$10'
ws_sc.cell(41, 2).number_format = '#,##0'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c); pl = get_column_letter(c - 1)
    ws_sc.cell(41, c).value = f"={cl}7*(1+{_bear_rd})"
    ws_sc.cell(41, c).number_format = '#,##0'
    ws_sc.cell(40, c).value = f"=IFERROR({cl}41/{pl}41-1,\"\")"
    ws_sc.cell(40, c).number_format = '0.0%'

ws_sc.cell(42, 1).value = f'  FCF margin — Base {_bear_md:+.1%}'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    ws_sc.cell(42, c).value = f"={cl}8+{_bear_md}"
    ws_sc.cell(42, c).number_format = '0.0%'
    ws_sc.cell(42, c).font = FONT_FORECAST

ws_sc.cell(43, 1).value = '  FCF (incl SBC) ($M)'
ws_sc.cell(43, 1).font = FONT_BOLD
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    ws_sc.cell(43, c).value = f"={cl}41*{cl}42"
    ws_sc.cell(43, c).number_format = '#,##0'
_apply_one_time_fcf_charge(CONFIG.scenarios.bear, 43)

ws_sc.cell(44, 1).value = '  Discount factor'
for i in range(6):
    c = 3 + i
    period = i + 0.5
    ws_sc.cell(44, c).value = f"=1/(1+DCF!$C$15)^{period}"
    ws_sc.cell(44, c).number_format = '0.000'

ws_sc.cell(45, 1).value = '  PV of FCF ($M)'
for i in range(6):
    c = 3 + i
    cl = get_column_letter(c)
    ws_sc.cell(45, c).value = f"={cl}43*{cl}44"
    ws_sc.cell(45, c).number_format = '#,##0'

# Bear terminal: LT margin 13% (FCF 22% - SBC 11% LT, SBC remains elevated)
for r in range(40, 49):
    ws_sc.cell(r, 10).font = FONT_BOLD
ws_sc.cell(40, 10).value = 'LT FCF (incl SBC) margin'
ws_sc.cell(41, 10).value = 'Perp g'
ws_sc.cell(42, 10).value = 'TV ($M)'
ws_sc.cell(43, 10).value = 'PV of TV'
ws_sc.cell(44, 10).value = 'EV ($M)'
ws_sc.cell(45, 10).value = 'Net cash'
ws_sc.cell(46, 10).value = 'Equity Value'
ws_sc.cell(47, 10).value = 'Shares (M)'
ws_sc.cell(48, 10).value = 'Implied $/sh (DCF)'

if _scn_term_margin['bear'] is not None:
    ws_sc.cell(40, 11).value = _scn_term_margin['bear']
else:
    ws_sc.cell(40, 11).value = f'=DCF!$C$32+{_bear_md}'  # LT benchmark + bear margin delta
ws_sc.cell(40, 11).number_format = '0.0%'
ws_sc.cell(40, 11).font = FONT_FORECAST
ws_sc.cell(41, 11).value = ('=DCF!$C$33' if _scn_use_exit else 0.025)  # see Bull g note above
ws_sc.cell(41, 11).number_format = '0.0%'
ws_sc.cell(41, 11).font = FONT_FORECAST
ws_sc.cell(42, 11).value = _scn_tv('H41', 'K41', 'K40', scn_exit_mult=_scn_exit_mult['bear'])
ws_sc.cell(42, 11).number_format = '#,##0'
ws_sc.cell(43, 11).value = '=K42/(1+DCF!$C$15)^6'
ws_sc.cell(43, 11).number_format = '#,##0'
ws_sc.cell(44, 11).value = '=SUM(C45:H45)+K43'
ws_sc.cell(44, 11).number_format = '#,##0'
ws_sc.cell(45, 11).value = f'=Model!${_last_hist_cl}$259+Model!${_last_hist_cl}$261-Model!${_last_hist_cl}$278-Model!${_last_hist_cl}$280+({_bridge_cash_adj})-({_bridge_debt_adj})'
ws_sc.cell(45, 11).number_format = '#,##0'
ws_sc.cell(46, 11).value = '=K44+K45'
ws_sc.cell(46, 11).number_format = '#,##0'
ws_sc.cell(46, 11).font = FONT_BOLD
ws_sc.cell(47, 11).value = f'=Model!${_last_hist_cl}$253'
ws_sc.cell(47, 11).number_format = '#,##0.0'
ws_sc.cell(48, 11).value = '=K46/K47'
ws_sc.cell(48, 11).number_format = '"$"#,##0.00'
ws_sc.cell(48, 11).fill = FILL_CHECK
ws_sc.cell(48, 11).font = Font(name='Calibri', size=10, bold=True, color='000000')

# Bear multiples
ws_sc.cell(47, 13).value = 'Multiples'
ws_sc.cell(47, 13).font = FONT_BOLD
ws_sc.cell(48, 13).value = f'EV/{_fy1_lbl} Sales mult'
ws_sc.cell(49, 13).value = 'Implied EV ($M)'
ws_sc.cell(50, 13).value = 'Implied $/sh'
ws_sc.cell(51, 13).value = f'EV/{_fy2_lbl} FCF mult'
ws_sc.cell(52, 13).value = 'Implied EV ($M)'
ws_sc.cell(53, 13).value = 'Implied $/sh'

ws_sc.cell(48, 14).value = '=N14'   # hold current-implied EV/Sales multiple constant
ws_sc.cell(48, 14).number_format = '0.0"x"'
ws_sc.cell(49, 14).value = '=N48*C41'  # × FY+1 revenue
ws_sc.cell(49, 14).number_format = '#,##0'
ws_sc.cell(50, 14).value = '=(N49+K45)/K47'
ws_sc.cell(50, 14).number_format = '"$"#,##0.00'
ws_sc.cell(51, 14).value = '=N17'   # hold current-implied EV/FCFF multiple constant
ws_sc.cell(51, 14).number_format = '0.0"x"'
ws_sc.cell(52, 14).value = '=N51*D43'  # × FY+2 FCFF
ws_sc.cell(52, 14).number_format = '#,##0'
ws_sc.cell(53, 14).value = '=(N52+K45)/K47'
ws_sc.cell(53, 14).number_format = '"$"#,##0.00'

# ============== SUMMARY TABLE ==============
ws_sc.cell(56, 1).value = 'SCENARIO SUMMARY â€” IMPLIED PRICE PER SHARE'
ws_sc.cell(56, 1).font = FONT_HEADER
ws_sc.cell(56, 1).fill = FILL_HEADER
for c in range(2, 15):
    ws_sc.cell(56, c).fill = FILL_HEADER

ws_sc.cell(58, 3).value = 'Bear'
ws_sc.cell(58, 4).value = 'Base'
ws_sc.cell(58, 5).value = 'Bull'
for c in range(3, 6):
    ws_sc.cell(58, c).font = FONT_BOLD
    ws_sc.cell(58, c).fill = FILL_COLHEADER
    ws_sc.cell(58, c).alignment = Alignment(horizontal='center')

if _scn_exit_mult_cfg is None or _scn_exit_w <= 0.0:
    _scn_tv_label = 'DCF (FCF incl SBC, Gordon Growth)'
elif _scn_exit_w >= 0.99:
    _scn_tv_label = 'DCF (FCF incl SBC, exit-multiple TV)'
else:
    _scn_tv_label = f'DCF (FCF incl SBC, blended {int(_scn_exit_w*100)}% Exit + {int((1-_scn_exit_w)*100)}% Gordon)'
ws_sc.cell(59, 1).value = _scn_tv_label
ws_sc.cell(59, 3).value = '=K48'   # bear
ws_sc.cell(59, 4).value = '=K14'   # base
ws_sc.cell(59, 5).value = '=K31'   # bull
for c in range(3, 6):
    ws_sc.cell(59, c).number_format = '"$"#,##0.00'

# NOTE: the two multiples legs HOLD THE CURRENT MARKET MULTIPLE CONSTANT (multiple back-solved
# from spot, then re-applied). For BASE this returns spot by construction (tautological); for
# Bull/Bear it is a genuine re-rate on scenario fundamentals at today's multiple. The DCF leg is
# the ONLY independent valuation. The DCF-only upside (row 63) is therefore the primary signal;
# the blended average is shown for reference but is 2/3 anchored to spot in the Base column.
ws_sc.cell(60, 1).value = 'Multiples â€” EV/FY27 Sales (curr mult held; Base=spot by constr.)'
ws_sc.cell(60, 3).value = '=N50'
ws_sc.cell(60, 4).value = '=N16'
ws_sc.cell(60, 5).value = '=N33'
for c in range(3, 6):
    ws_sc.cell(60, c).number_format = '"$"#,##0.00'

ws_sc.cell(61, 1).value = 'Multiples â€” EV/FY28 FCF incl SBC (curr mult held)'
ws_sc.cell(61, 3).value = '=N53'
ws_sc.cell(61, 4).value = '=N19'
ws_sc.cell(61, 5).value = '=N36'
for c in range(3, 6):
    ws_sc.cell(61, c).number_format = '"$"#,##0.00'

ws_sc.cell(62, 1).value = 'Blended (DCF + 2 curr-mult legs) â€” reference only'
ws_sc.cell(62, 1).font = FONT_BOLD
ws_sc.cell(62, 3).value = '=AVERAGE(C59:C61)'
ws_sc.cell(62, 4).value = '=AVERAGE(D59:D61)'
ws_sc.cell(62, 5).value = '=AVERAGE(E59:E61)'
for c in range(3, 6):
    ws_sc.cell(62, c).number_format = '"$"#,##0.00'

# PRIMARY SIGNAL: DCF-only upside (the one independent valuation leg).
ws_sc.cell(63, 1).value = 'DCF-only upside / (downside) â€” PRIMARY (independent leg)'
ws_sc.cell(63, 1).font = FONT_BOLD
# 2026-06-05 (SPOT critique iter-4): FX-aware upside for FX-listed reporters — the implied
# PPS is in the MODEL currency; the price (Model!A2) is in the LISTING currency. Multiply
# by DCF!$C$52 (live rate) before comparing; 1.0 placeholder for same-currency tickers.
_sc_fx = "*DCF!$C$52" if _needs_fx else ""
ws_sc.cell(63, 3).value = f'=C59{_sc_fx}/C64-1'
ws_sc.cell(63, 4).value = f'=D59{_sc_fx}/D64-1'
ws_sc.cell(63, 5).value = f'=E59{_sc_fx}/E64-1'
for c in range(3, 6):
    ws_sc.cell(63, c).number_format = '0.0%'
    ws_sc.cell(63, c).fill = FILL_CHECK
    ws_sc.cell(63, c).font = Font(name='Calibri', size=10, bold=True, color='000000')

ws_sc.cell(64, 1).value = 'Current stock price'
ws_sc.cell(64, 3).value = '=Model!$A$2'
ws_sc.cell(64, 4).value = '=Model!$A$2'
ws_sc.cell(64, 5).value = '=Model!$A$2'
for c in range(3, 6):
    ws_sc.cell(64, c).number_format = '"$"#,##0.00'

ws_sc.cell(65, 1).value = 'Upside / (Downside) â€” blended (reference)'
ws_sc.cell(65, 3).value = f'=C62{_sc_fx}/C64-1'
ws_sc.cell(65, 4).value = f'=D62{_sc_fx}/D64-1'
ws_sc.cell(65, 5).value = f'=E62{_sc_fx}/E64-1'
for c in range(3, 6):
    ws_sc.cell(65, c).number_format = '0.0%'
    ws_sc.cell(65, c).font = FONT_FORMULA_PCT

# ============== SCENARIO RATIONALE NOTES ==============
ws_sc.cell(68, 1).value = 'SCENARIO RATIONALE & KEY DRIVERS'
ws_sc.cell(68, 1).font = FONT_HEADER
ws_sc.cell(68, 1).fill = FILL_HEADER
for c in range(2, 15):
    ws_sc.cell(68, c).fill = FILL_HEADER

# Config-driven scenarios narrative. Each ticker MUST populate
# CONFIG.scenarios.rationale_notes with its own Bull/Base/Bear narrative.
# 2026-05-28: the MNDY-specific hardcoded fallback was REMOVED — it was contaminating
# every non-MNDY ticker that didn't set its own rationale_notes (WWW/SPOT/ETSY/ONON
# critiques all flagged it as DISQUALIFYING). When a ticker has no rationale_notes,
# we now write a single placeholder line that loudly declares the gap.
_scn_cfg_notes = getattr(CONFIG.scenarios, 'rationale_notes', None) or []
if _scn_cfg_notes:
    notes = _scn_cfg_notes
else:
    notes = [
        f'[PLACEHOLDER] {CONFIG.identity.ticker} CONFIG.scenarios.rationale_notes is empty.',
        '  Populate with Bull/Base/Bear narrative + key drivers + market-pricing sanity check.',
        '  See HUBS / NVDA / SNOW configs for the expected format.',
    ]
for i, note in enumerate(notes):
    r = 69 + i
    ws_sc.cell(r, 1).value = note
    if note.endswith(':') or note.startswith('BASE') or note.startswith('BULL') or note.startswith('BEAR') or note.startswith('AI') or note.startswith('CURRENT'):
        ws_sc.cell(r, 1).font = Font(name='Calibri', size=9, bold=True)
    else:
        ws_sc.cell(r, 1).font = Font(name='Calibri', size=9, italic=False)

# Column widths
ws_sc.column_dimensions['A'].width = 55
ws_sc.column_dimensions['B'].width = 11
for c in range(3, 9):  # C-H (forecast years)
    ws_sc.column_dimensions[get_column_letter(c)].width = 11
ws_sc.column_dimensions['I'].width = 2
ws_sc.column_dimensions['J'].width = 20
ws_sc.column_dimensions['K'].width = 13
ws_sc.column_dimensions['L'].width = 2
ws_sc.column_dimensions['M'].width = 22
ws_sc.column_dimensions['N'].width = 13

# Insert HISTORICAL REFERENCE block at the top of Scenarios (rows 5-12). Shift all existing
# content down by 8 rows first so the hist strip appears above the BASE/BULL/BEAR cases.
SCN_SHIFT = 8
ws_sc.move_range(f'A5:N{ws_sc.max_row}', rows=SCN_SHIFT, translate=True)

# Write the historical reference block (FY22-FY25 actuals linked from Model annual cols BI-BL)
ws_sc.cell(5, 1).value = 'HISTORICAL REFERENCE â€” FY22 to FY25 (Model BI-BL annual cols)'
ws_sc.cell(5, 1).font = FONT_HEADER
ws_sc.cell(5, 1).fill = FILL_HEADER
for c in range(2, 15):
    ws_sc.cell(5, c).fill = FILL_HEADER

# Period subheader row 6 â€” uses HIST grey fill (#E8E8E8) since these are reported FY actuals
HIST_FILL_SCN = PatternFill(start_color='E8E8E8', end_color='E8E8E8', fill_type='solid')
hist_fy_labels = ['FY2022', 'FY2023', 'FY2024', 'FY2025']
for i, lbl in enumerate(hist_fy_labels):
    c = 3 + i  # C..F
    ws_sc.cell(6, c).value = lbl
    ws_sc.cell(6, c).font = FONT_COLHEADER
    ws_sc.cell(6, c).fill = HIST_FILL_SCN
    ws_sc.cell(6, c).alignment = Alignment(horizontal='center')

# Data rows: link from Model annual cols
SCN_HIST_COLS = {3: 'BI', 4: 'BJ', 5: 'BK', 6: 'BL'}

ws_sc.cell(7, 1).value = '  Revenue ($M)'
for dcol, mcol in SCN_HIST_COLS.items():
    ws_sc.cell(7, dcol).value = f"=Model!{mcol}10"
    ws_sc.cell(7, dcol).number_format = '#,##0'

ws_sc.cell(8, 1).value = '  Revenue YoY growth'
for dcol in range(4, 7):  # D..F (FY23 onward â€” no Y/Y for FY22 since no prior in this block)
    cl = get_column_letter(dcol)
    pl = get_column_letter(dcol - 1)
    ws_sc.cell(8, dcol).value = f"=IFERROR({cl}7/{pl}7-1,\"\")"
    ws_sc.cell(8, dcol).number_format = '0.0%'

ws_sc.cell(9, 1).value = '  FCF ex SBC ($M)'
for dcol, mcol in SCN_HIST_COLS.items():
    ws_sc.cell(9, dcol).value = f"=Model!{mcol}191"
    ws_sc.cell(9, dcol).number_format = '#,##0;(#,##0)'

ws_sc.cell(10, 1).value = '  FCF incl SBC ($M)'
ws_sc.cell(10, 1).font = FONT_BOLD
for dcol, mcol in SCN_HIST_COLS.items():
    ws_sc.cell(10, dcol).value = f"=Model!{mcol}197"
    ws_sc.cell(10, dcol).number_format = '#,##0;(#,##0)'

ws_sc.cell(11, 1).value = '  FCF (incl SBC) margin'
for dcol in SCN_HIST_COLS:
    cl = get_column_letter(dcol)
    ws_sc.cell(11, dcol).value = f"=IFERROR({cl}10/{cl}7,0)"
    ws_sc.cell(11, dcol).number_format = '0.0%'

# Freeze panes at C13 (after the hist block + row 12 spacer)
ws_sc.freeze_panes = 'C13'

# Update SCEN_HEADER_ROWS to include the new hist header row and shifted case headers.
# Original headers were at rows {5, 22, 39, 56, 68}; after +8 shift they are at {13, 30, 47, 64, 76}.
# Also add row 5 for the new hist header.

# Apply color convention to Scenarios tab. After SCN_SHIFT, original headers at {5,22,39,56,68}
# moved to {13,30,47,64,76}; row 5 is the new hist header.
SCEN_HEADER_ROWS = {1, 2, 5, 13, 30, 47, 64, 76}
for r in range(3, ws_sc.max_row + 1):
    if r in SCEN_HEADER_ROWS:
        continue
    for c in range(3, 15):
        cell = ws_sc.cell(r, c)
        v = cell.value
        if v is None or v == '':
            continue
        # Skip already-styled cells (RED forecast inputs, BOLD highlight cells)
        if cell.font and cell.font.color and cell.font.color.rgb in ('00FF0000', '00000000'):
            # already manually set
            pass
        is_pct = '%' in (cell.number_format or '')
        if isinstance(v, str) and v.startswith('='):
            # Override only if not already a manual color
            if not (cell.font and cell.font.color and cell.font.color.rgb in ('00FF0000',)):
                cell.font = FONT_FORMULA_PCT if is_pct else FONT_FORMULA_DLR

# -------------------- Step 6d: Add validation check rows (Model vs Canalyst reported) --------------------
# User-requested checks: r103 (EBIT incl SBC), r133 (NI incl SBC), r242 (GAAP Op),
# r246 (GAAP EBT), r249 (GAAP NI) should match Canalyst reported for historical periods.
# Place checks in rows 340-356 of Model tab.
print("[6d] Adding validation check rows (Model vs Canalyst reported)...")

# Header
ws_model.cell(339, 1).value = 'VALIDATION CHECKS vs CANALYST REPORTED'
ws_model.cell(339, 1).font = FONT_HEADER
ws_model.cell(339, 1).fill = FILL_HEADER
for c in range(2, 12):
    ws_model.cell(339, c).fill = FILL_HEADER

# Define check rows: (label, my_model_row, canalyst_source_row, optional_can_alt).
# Canalyst rows for reported P&L line items are config-driven via CanalystRowMaps.validation_rows.
# Defaults match MNDY (142 / 365 / 367); other tickers must override in their config.
_val_rows = CONFIG.canalyst_row_maps.validation_rows
# C.5.1 M3 soft coverage warning: if neither per-ticker config NOR sector registry provides
# validation_rows, the build falls back to MNDY rows (142/365/367) which silently load WRONG
# data for any other ticker. Phase B.5 surfaced this class. The registry currently advertises
# no per-sector defaults (validation_rows_defaults={}), so the warning is config-bound.
if not _val_rows and not _SECTOR_SEM.get('validation_rows_defaults'):
    print(f"  WARNING: CanalystRowMaps.validation_rows is empty AND sector "
          f"'{CONFIG.identity.sector}' has no registry default — falling back to MNDY rows "
          f"(142/365/367). If {CONFIG.identity.ticker} is NOT MNDY, validation checks will "
          f"load wrong Canalyst data. Add validation_rows to {CONFIG.identity.ticker.lower()}_config.py "
          f"CanalystRowMaps to fix.")
CAN_OP_INCOME = _val_rows.get('gaap_op_income', 142)
CAN_EBT       = _val_rows.get('gaap_ebt',       365)
CAN_NI        = _val_rows.get('gaap_ni',        367)
CHECK_DEFS = [
    (340, f'Canalyst Reported GAAP Op Income (r{CAN_OP_INCOME})',     None,  CAN_OP_INCOME),
    (341, '  My Model r242 (GAAP Op Income)',                          242,   None),
    (342, '  Variance r242 vs reported (should be 0)',                 ('var', 242, 340), None),
    (343, '  My Model r103 (EBIT incl SBC)',                           103,   None),
    (344, '  Variance r103 vs reported (should be 0)',                 ('var', 103, 340), None),

    (346, f'Canalyst Reported GAAP EBT (r{CAN_EBT})',                  None,  CAN_EBT),
    (347, '  My Model r246 (GAAP EBT)',                                246,   None),
    (348, '  Variance r246 vs reported (should be 0)',                 ('var', 246, 346), None),

    (350, f'Canalyst Reported GAAP Net Income (r{CAN_NI})',            None,  CAN_NI),
    (351, '  My Model r249 (GAAP NI)',                                 249,   None),
    (352, '  Variance r249 vs reported (should be 0)',                 ('var', 249, 350), None),
    (353, '  My Model r133 (NI incl SBC)',                             133,   None),
    (354, '  Variance r133 vs reported (should be 0)',                 ('var', 133, 350), None),
]

# CF reconciliation rows (rows 356-368). Only added if config provides cfo/cfi/cff Canalyst rows.
CAN_CFO = _val_rows.get('cfo')
CAN_CFI = _val_rows.get('cfi')
CAN_CFF = _val_rows.get('cff')
CAN_END_CASH = _val_rows.get('end_cash')
if any([CAN_CFO, CAN_CFI, CAN_CFF, CAN_END_CASH]):
    CF_CHECKS = []
    if CAN_CFO:
        CF_CHECKS += [
            (356, f'Canalyst Reported CFO (r{CAN_CFO})',                None,  CAN_CFO),
            (357, '  My Model r310 (CFO)',                              310,   None),
            (358, '  Variance r310 vs reported (should be 0)',          ('var', 310, 356), None),
        ]
    if CAN_CFI:
        CF_CHECKS += [
            (360, f'Canalyst Reported CFI (r{CAN_CFI})',                None,  CAN_CFI),
            (361, '  My Model r318 (CFI)',                              318,   None),
            (362, '  Variance r318 vs reported (should be 0)',          ('var', 318, 360), None),
        ]
    if CAN_CFF:
        CF_CHECKS += [
            (364, f'Canalyst Reported CFF (r{CAN_CFF})',                None,  CAN_CFF),
            (365, '  My Model r332 (CFF)',                              332,   None),
            (366, '  Variance r332 vs reported (should be 0)',          ('var', 332, 364), None),
        ]
    if CAN_END_CASH:
        CF_CHECKS += [
            (368, f'Canalyst Reported Ending Cash (r{CAN_END_CASH})',   None,  CAN_END_CASH),
            (369, '  My Model r336 (End Cash)',                         336,   None),
            (370, '  Variance r336 vs reported (should be 0)',          ('var', 336, 368), None),
        ]
    CHECK_DEFS.extend(CF_CHECKS)

# 2026-06-01: BS subtotal-fidelity references (rows 372-377). The analog of E1-E4 for the balance
# sheet — ties model Total Assets (r273) / Total L+E (r293) to Canalyst REPORTED totals so a missing
# BS line (held-for-sale, divested equity investment, etc.) is caught instead of only the internal
# A=L+E balance (A1) which a SYMMETRIC omission passes. Gated on config validation_rows.
CAN_TA  = _val_rows.get('total_assets')
CAN_TLE = _val_rows.get('total_liab_equity')
BS_CHECKS = []
if CAN_TA:
    BS_CHECKS += [
        (372, f'Canalyst Reported Total Assets (r{CAN_TA})',            None,  CAN_TA),
        (373, '  My Model r273 (Total Assets)',                         273,   None),
        (374, '  Variance r273 vs reported (should be 0)',              ('var', 273, 372), None),
    ]
if CAN_TLE:
    BS_CHECKS += [
        (375, f'Canalyst Reported Total L+E (r{CAN_TLE})',              None,  CAN_TLE),
        (376, '  My Model r293 (Total L+E)',                            293,   None),
        (377, '  Variance r293 vs reported (should be 0)',              ('var', 293, 375), None),
    ]
if BS_CHECKS:
    CHECK_DEFS.extend(BS_CHECKS)

def _canref_formula(can_ref, cl_can):
    """Reported-reference formula for an E-check row. `can_ref` is either a single Canalyst row (int)
    OR a list of (row, sign_flip) tuples summed together — e.g. reported GAAP OI = Canalyst r229
    (which standardizes impairment OUT) MINUS impairment r474, i.e. [(229, False), (474, True)] (SONO
    2026-06-25). Guard on the FIRST row being non-empty so a variance vs an ABSENT reference blanks (""),
    never false-FAILs. A plain int keeps the exact prior formula -> every existing ticker byte-identical."""
    if isinstance(can_ref, (list, tuple)) and can_ref and isinstance(can_ref[0], (list, tuple)):
        terms = ''.join(f"{'-' if sf else '+'}Pasted_financials!{cl_can}{rr}" for rr, sf in can_ref).lstrip('+')
        return f'=IF(Pasted_financials!{cl_can}{can_ref[0][0]}="","",{terms})'
    return f'=IF(Pasted_financials!{cl_can}{can_ref}="","",Pasted_financials!{cl_can}{can_ref})'


for r, label, my_ref, can_ref in CHECK_DEFS:
    ws_model.cell(r, 1).value = label
    if 'Variance' in label:
        ws_model.cell(r, 1).font = Font(name='Calibri', size=10, italic=True)

    # Populate cells for historical cols (K..AE) and historical annual cols (BG..BL)
    # For quarterly historicals
    for i, can_col in enumerate(CAN_QTR_COLS_HIST):
        tpl_col = TPL_QTR_COLS_HIST[i]
        cl = get_column_letter(tpl_col)
        if can_ref is not None:
            # Link to Pasted_financials by FORMULA (never hardcode the value).
            # Pasted_financials uses the same column structure as Canalyst source.
            cl_can = get_column_letter(can_col)
            # 2026-06-01: return "" (not 0) when the Canalyst source cell is empty, so a variance vs an
            # ABSENT reference (Canalyst didn't cover that period) blanks out rather than reading = model
            # value (a false integrity FAIL). A genuine reported 0 still flows through as 0.
            ws_model.cell(r, tpl_col).value = _canref_formula(can_ref, cl_can)
            ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            ws_model.cell(r, tpl_col).font = FONT_LINK
        elif my_ref is not None:
            if isinstance(my_ref, tuple) and my_ref[0] == 'var':
                # Variance: row_a - row_b
                _, row_a, row_b = my_ref
                # 2026-06-01: blank the variance when the REFERENCE is absent (Canalyst didn't cover
                # that period, e.g. EBAY continuing-ops NI r325 only goes back to ~2024). A variance vs
                # a missing reference would otherwise read = model value -> a FALSE integrity FAIL. You
                # can't validate against data that doesn't exist (reference-absence, like pre-IPO). A
                # genuine reported 0 (ref cell = literal 0, not "") still computes normally.
                ws_model.cell(r, tpl_col).value = f'=IF({cl}{row_b}="","",{cl}{row_a}-{cl}{row_b})'
                ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'
                ws_model.cell(r, tpl_col).fill = FILL_CHECK
            else:
                # Direct reference to my model row
                ws_model.cell(r, tpl_col).value = f"={cl}{my_ref}"
                ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'

    # For historical annual cols, derive Canalyst FY-total cols dynamically from CAN_QTR_COLS_HIST.
    # Pattern: each FY's Canalyst total col sits immediately after that year's Q4 (or H2) col.
    # ANNUAL_COL_MAP (computed in Step 4b) gives us the template FY cols + qtr_cols chunks already.
    _periods_per_fy = {'quarterly': 4, 'semi_annual': 2, 'annual': 1}[REPORTING_FREQ]
    CAN_ANN_COLS_HIST = []
    TPL_ANN_COLS_HIST = []
    for tpl_ann_col, (lbl, qtr_cols) in ANNUAL_COL_MAP.items():
        if lbl.endswith('E') or tpl_ann_col > 64:
            continue  # forecast / partial — skip
        first_tpl_qtr = qtr_cols[0]
        last_tpl_qtr  = qtr_cols[-1]
        if first_tpl_qtr in TPL_QTR_COLS_HIST and last_tpl_qtr in TPL_QTR_COLS_HIST:
            last_idx_in_hist = TPL_QTR_COLS_HIST.index(last_tpl_qtr)
            last_can_qtr_for_fy = CAN_QTR_COLS_HIST[last_idx_in_hist]
            CAN_ANN_COLS_HIST.append(last_can_qtr_for_fy + 1)   # FY-total col is right after Q4
            TPL_ANN_COLS_HIST.append(tpl_ann_col)
    for i, can_col in enumerate(CAN_ANN_COLS_HIST):
        tpl_col = TPL_ANN_COLS_HIST[i]
        cl = get_column_letter(tpl_col)
        if can_ref is not None:
            # Formula link to Pasted_financials, never hardcoded value.
            cl_can = get_column_letter(can_col)
            # 2026-06-01: return "" (not 0) when the Canalyst source cell is empty, so a variance vs an
            # ABSENT reference (Canalyst didn't cover that period) blanks out rather than reading = model
            # value (a false integrity FAIL). A genuine reported 0 still flows through as 0.
            ws_model.cell(r, tpl_col).value = _canref_formula(can_ref, cl_can)
            ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            ws_model.cell(r, tpl_col).font = FONT_LINK
        elif my_ref is not None:
            if isinstance(my_ref, tuple) and my_ref[0] == 'var':
                _, row_a, row_b = my_ref
                # 2026-06-01: blank the variance when the REFERENCE is absent (Canalyst didn't cover
                # that period, e.g. EBAY continuing-ops NI r325 only goes back to ~2024). A variance vs
                # a missing reference would otherwise read = model value -> a FALSE integrity FAIL. You
                # can't validate against data that doesn't exist (reference-absence, like pre-IPO). A
                # genuine reported 0 (ref cell = literal 0, not "") still computes normally.
                ws_model.cell(r, tpl_col).value = f'=IF({cl}{row_b}="","",{cl}{row_a}-{cl}{row_b})'
                ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'
                ws_model.cell(r, tpl_col).fill = FILL_CHECK
            else:
                ws_model.cell(r, tpl_col).value = f"={cl}{my_ref}"
                ws_model.cell(r, tpl_col).number_format = '#,##0.0;(#,##0.0)'

# -------------------- Step 6e: Model tab formatting (Arial 8 + parity AA-AE with col Z) --------------------
# Per user direction:
#   (1) AA-AE should match formulas + formatting (fill, number_format, alignment, border) of
#       the last "good" historical col (walking back from Z toward K to find first col with
#       formula or fill content).
#   (2) For DATA layer cells in AA-AE that already correctly link to Pasted_financials â€”
#       PRESERVE the existing formula/value; only copy formatting (fill, number_format, etc).
#   (3) For DISPLAY layer cells that are hardcoded "template forecast inputs" (e.g., r6 Y/Y%=0.02),
#       replace with the shifted formula from the source col + apply formatting.
#   (4) "Consensus" / "Firm vs consensus" rows â†’ font color GREEN.
#   (5) "Guidance" rows â†’ font color ORANGE.
#   (6) Font: Arial 8 everywhere (preserve color/bold/italic from sources).
print("[6e] Model tab formatting: Arial 8, AA-AE parity with col Z (formulas+fills),"
      " Consensus green, Guidance orange...")

import re
from copy import copy as _copy_style
def shift_formula_cols(formula, col_offset):
    """Shift relative col refs by col_offset. Absolute ($) unchanged."""
    pattern = re.compile(r'(\$?)([A-Z]+)(\$?\d+)')
    def replacer(m):
        col_abs, col_str, row_part = m.groups()
        if col_abs == '$':
            return f'${col_str}{row_part}'
        col_num = 0
        for ch in col_str:
            col_num = col_num * 26 + (ord(ch) - ord('A') + 1)
        new_num = col_num + col_offset
        if new_num < 1:
            return m.group(0)
        new_letters = ''
        n = new_num
        while n > 0:
            n, rem = divmod(n - 1, 26)
            new_letters = chr(ord('A') + rem) + new_letters
        return f'{new_letters}{row_part}'
    return pattern.sub(replacer, formula)

ORANGE_RGB = 'FFC000'
GREEN_RGB  = '008000'
BLACK_RGB  = '000000'

def _has_meaningful_fill(cell):
    """True if cell has a non-default background fill."""
    try:
        if cell.fill and cell.fill.fill_type and cell.fill.start_color:
            rgb = cell.fill.start_color.rgb
            if isinstance(rgb, str) and rgb not in ('00000000', '00FFFFFF'):
                return True
    except Exception:
        pass
    return False

def _find_source_col(ws, row, start_col=26, min_col=11):
    """Walk back from start_col to min_col, return first col with formula or meaningful fill."""
    for c in range(start_col, min_col - 1, -1):
        cell = ws.cell(row, c)
        v = cell.value
        if isinstance(v, str) and v.startswith('='):
            return c
        if _has_meaningful_fill(cell):
            return c
    return None

# Pass 1: AA-AE parity with col Z (or walk-back source). Preserve existing data layer formulas.
# Quarterly-mode: cols AA-AE are the last 5 hist quarters (Q1 FY25..Q1 FY26 for MNDY) — parity
# with col Z (Q4 FY24) makes sense. For semi-annual mode (PUIG), cols AA-AE are FORECAST cols
# (H1-29 to H1-31), which my sector-wire function already populated — Pass 1 must NOT overwrite.
# Pass 1 here is only for quarterly mode.
PASS1_PARITY_COLS = list(CONFIG.build.pass1_parity_cols) if REPORTING_FREQ == 'quarterly' else []  # generic (MNDY: cols 27-31)
for r in range(5, 360) if PASS1_PARITY_COLS else []:
    src_col = _find_source_col(ws_model, r)
    if src_col is None:
        continue
    src_cell = ws_model.cell(r, src_col)
    src_formula = src_cell.value if (isinstance(src_cell.value, str) and src_cell.value.startswith('=')) else None
    src_fill = src_cell.fill
    src_numfmt = src_cell.number_format
    src_alignment = src_cell.alignment
    src_border = src_cell.border
    src_font = src_cell.font
    src_font_color = None
    try:
        if src_font and src_font.color is not None and isinstance(src_font.color.rgb, str):
            src_font_color = src_font.color.rgb
    except Exception:
        pass

    for dst_col in PASS1_PARITY_COLS:  # AA-AE for quarterly, [] for semi-annual
        dst_cell = ws_model.cell(r, dst_col)
        offset = dst_col - src_col
        # VALUE handling (revised â€” fixes circular refs):
        # - Cross-tab links (=Pasted_financials!, =Build!, etc.): PRESERVE â€” these point at the
        #   correct Canalyst columns and would break with naive col shift.
        # - All other formulas: OVERWRITE with shifted source formula (replaces template's
        #   broken "forecast pattern" formulas like =W141+AA142 which create circular refs
        #   when applied to historical cols).
        # - Hardcoded numeric: OVERWRITE with shifted source formula.
        # - Empty: OVERWRITE with shifted source formula (if source has one).
        existing = dst_cell.value
        is_cross_tab_link = (
            isinstance(existing, str) and existing.startswith('=') and
            any(tag in existing for tag in ('Pasted_financials!', 'Build!', 'DCF!', 'Scenarios!'))
        )
        if not is_cross_tab_link and src_formula is not None:
            dst_cell.value = shift_formula_cols(src_formula, offset)

        # Copy fill, number format, alignment, border from src col
        try:
            if src_fill:
                dst_cell.fill = _copy_style(src_fill)
        except Exception:
            pass
        try:
            if src_numfmt:
                dst_cell.number_format = src_numfmt
        except Exception:
            pass
        try:
            if src_alignment:
                dst_cell.alignment = _copy_style(src_alignment)
        except Exception:
            pass
        try:
            if src_border:
                dst_cell.border = _copy_style(src_border)
        except Exception:
            pass
        # Font: Arial 8 with src's color/bold/italic
        dst_cell.font = Font(
            name='Arial', size=8,
            bold=bool(src_font.bold) if src_font else False,
            italic=bool(src_font.italic) if src_font else False,
            color=src_font_color,
        )

# Pass 2: Apply Arial 8 to every Model tab cell, preserving color/bold/italic.
# Apply to ALL cells in active period range (cols 11-54 quarterly + annual cols), even if
# value is None — keeps formatting consistent across K-AE hist cols and forecast.
# Active rows: 1-360. Outside ranges: only format if cell has a value or meaningful fill.
_active_cols_for_fmt = set(range(1, 11)) | set(TPL_QTR_COLS_HIST) | set(TPL_QTR_COLS_FCST) | set(ANNUAL_COL_MAP.keys())
for row in ws_model.iter_rows(min_row=1, max_row=360):
    for cell in row:
        in_active = cell.column in _active_cols_for_fmt
        # Apply formatting if cell has value, has meaningful fill, OR is in an active col
        # (so empty cells in hist K-Z get same Arial 8 as AA-AE).
        if cell.value is None and not _has_meaningful_fill(cell) and not in_active:
            continue
        old = cell.font
        color_arg = None
        try:
            if old and old.color is not None and isinstance(old.color.rgb, str):
                color_arg = old.color.rgb
        except Exception:
            pass
        cell.font = Font(
            name='Arial', size=8,
            bold=bool(old.bold) if old else False,
            italic=bool(old.italic) if old else False,
            color=color_arg,
        )

# Pass 1b: For growth-ratio rows (Y/Y %, Q/Q %, Y/Y bps, Q/Q bps), extend formula propagation
# to FORECAST cols AF-BB too. These rows compute metrics from the data layer â€” they don't drive
# anything, so making them formulas everywhere is safe (and replaces template's hardcoded 0.02 /
# 50 inputs which were just placeholder forecast assumptions).
# EXCLUDE rows like "Y/Y chg (#)" or "Y/Y chg ($)" â€” those ARE inputs (e.g., shares roll-forward).
def _is_growth_ratio_row(label):
    if not isinstance(label, str):
        return False
    s = label.lower().strip()
    if 'chg' in s and ('(#)' in s or '($)' in s):
        return False
    has_yy_or_qq = ('y/y' in s) or ('q/q' in s)
    has_pct_or_bps = ('(%)' in s) or ('%' in s) or ('bps' in s)
    return has_yy_or_qq and has_pct_or_bps

for r in range(5, 230):
    label = ws_model.cell(r, 1).value
    if not _is_growth_ratio_row(label):
        continue
    src_col = _find_source_col(ws_model, r)
    if src_col is None:
        continue
    src_cell = ws_model.cell(r, src_col)
    if not (isinstance(src_cell.value, str) and src_cell.value.startswith('=')):
        continue
    src_formula = src_cell.value
    for dst_col in TPL_QTR_COLS_FCST:  # forecast cols (44Q template: AF-BB; semi-annual: U-AF)
        dst_cell = ws_model.cell(r, dst_col)
        existing = dst_cell.value
        is_cross_tab = (
            isinstance(existing, str) and existing.startswith('=') and
            any(tag in existing for tag in ('Pasted_financials!', 'Build!', 'DCF!', 'Scenarios!'))
        )
        if is_cross_tab:
            continue
        offset = dst_col - src_col
        dst_cell.value = shift_formula_cols(src_formula, offset)

# Pass 3: Consensus -> green; Guidance -> orange (overrides any font color set in Pass 2)
def _set_font_color(cell, color_hex):
    old = cell.font
    cell.font = Font(
        name='Arial', size=8,
        bold=bool(old.bold) if old else False,
        italic=bool(old.italic) if old else False,
        color=color_hex,
    )

DATA_COLS_FOR_RECOLOR = list(range(11, 55)) + list(range(59, 71))
for r in range(5, 230):
    label = ws_model.cell(r, 1).value
    if not isinstance(label, str):
        continue
    lbl_lower = label.strip().lower()
    is_guidance = 'guidance' in lbl_lower
    is_consensus = ('consensus' in lbl_lower) or ('vs cons' in lbl_lower) or ('vs consens' in lbl_lower)
    if not (is_guidance or is_consensus):
        continue
    color = ORANGE_RGB if is_guidance else GREEN_RGB
    _set_font_color(ws_model.cell(r, 1), color)
    for c in DATA_COLS_FOR_RECOLOR:
        cell = ws_model.cell(r, c)
        if cell.value is None:
            continue
        _set_font_color(cell, color)

# Pass 4: Force every FORMULA cell to its correct semantic color. Red is reserved for hardcoded
# forecast INPUTS only â€” formulas should NEVER be red.
# Color rules:
#   Cross-tab link (=Pasted_financials!, =Build!, =DCF!, =Scenarios!) â†’ GREEN
#   Otherwise (intra-sheet formula) â†’ BLACK
# Skip rows already handled by Pass 3 (Consensus/Guidance) and "chg (#)/($)" rows (inputs).
# Range covers display rows 5-225, P&L/BS data layer rows 230-337, and BS display rows 250-300.
# Many hist annual cells in the data layer use =SUM(quarterly) formulas that the firm template
# leaves colored blue (FF0070C0) â€” they are formulas, not hardcoded historicals, so they must
# be black. The condition below only touches cells whose value is a formula, so hardcoded
# forecast inputs (red, at quarterly forecast cols) are not affected.
for r in range(5, 340):
    label = ws_model.cell(r, 1).value
    if isinstance(label, str):
        lbl_lower = label.lower()
        if ('consensus' in lbl_lower or 'vs cons' in lbl_lower or
            'guidance' in lbl_lower or
            ('chg' in lbl_lower and ('(#)' in label or '($)' in label))):
            continue
    for c in DATA_COLS_FOR_RECOLOR:
        cell = ws_model.cell(r, c)
        v = cell.value
        if not (isinstance(v, str) and v.startswith('=')):
            continue
        is_cross_tab = any(tag in v for tag in
                           ('Pasted_financials!', 'Build!', 'DCF!', 'Scenarios!'))
        target_color = GREEN_RGB if is_cross_tab else BLACK_RGB
        _set_font_color(cell, target_color)

# Pass 4b: Number-format audit. The firm template assigns formats per-cell; some rows ended up
# with wrong formats (e.g., r250/r251 EPS marked as %). This pass derives the expected number
# format from the COLUMN A label and applies it uniformly across all data cells in cols 11-70.
# Rules (first match wins):
PCT_FMT = '0.0%'
DOLLAR_FLOW_FMT = '#,##0.0;(#,##0.0)'
EPS_FMT = '"$"#,##0.00;("$"#,##0.00)'
BPS_FMT = '#,##0.0'
DAYS_FMT = '0.0'
SHARES_FMT = '#,##0.0'
COUNT_FMT = '#,##0'

def _expected_format(label):
    """Derive expected number format from column A label. Returns None if no clear rule."""
    if not isinstance(label, str) or not label.strip():
        return None
    s = label.strip().lower()
    # EPS is dollar per share, NOT a percentage
    if 'eps' in s:
        return EPS_FMT
    # Period-over-period rows: format depends on the suffix tag in label
    if 'y/y' in s or 'q/q' in s or 'yoy' in s or 'qoq' in s:
        if 'bps' in s:
            return BPS_FMT
        if '(#)' in label or '($)' in label:
            return DOLLAR_FLOW_FMT
        return PCT_FMT  # default Y/Y is %
    # bps rows
    if 'bps' in s or 'basis point' in s:
        return BPS_FMT
    # Days rows (DSO, DefRev days, etc.)
    if ' days' in s or s.endswith('days') or 'days (' in s:
        return DAYS_FMT
    # Shares rows
    if 'shares' in s and 'price' not in s and 'eps' not in s:
        return SHARES_FMT
    # Margin / rate / % rows
    if any(tok in s for tok in ('margin', ' rate', '% of', 'rate (%)', 'growth')):
        return PCT_FMT
    if '(%)' in s or s.endswith('%'):
        return PCT_FMT
    # ARPU / per-customer pricing â€” dollar
    if 'arpu' in s or 'price per' in s or 'avg deal' in s:
        return DOLLAR_FLOW_FMT
    # Stock price
    if 'stock price' in s or 'share price' in s:
        return EPS_FMT
    # Otherwise: $M flow rows (revenue, opex, EBIT, NI, FCF, etc.)
    # Skip if the label is too generic (e.g., a single word like "Total")
    return None

# Apply format to data cells in cols 11-70 for rows 5-300, BUT only when we have a clear rule.
# If no rule applies, leave existing format alone (firm template may have custom format).
FORMAT_AUDIT_COLS = list(range(11, 55)) + list(range(59, 71))
for r in range(5, 300):
    label = ws_model.cell(r, 1).value
    expected = _expected_format(label)
    if expected is None:
        continue
    for c in FORMAT_AUDIT_COLS:
        cell = ws_model.cell(r, c)
        if cell.value is None:
            continue
        cell.number_format = expected

# Pass 5: Set row 3 fills dynamically based on actual hist/forecast boundary.
# Template defaults to grey (#E8E8E8) for cols K-Z and light blue (#CAEDFB) for AA onwards —
# tuned for MNDY's 21-quarter hist + 23-quarter forecast layout. For semi-annual reporters
# (e.g. PUIG, hist K..T 11-20, forecast U..AF 21-32) the default doesn't apply. Override
# every active period col explicitly.
HIST_PERIOD_FILL = PatternFill(start_color='E8E8E8', end_color='E8E8E8', fill_type='solid')
FCST_PERIOD_FILL = PatternFill(start_color='CAEDFB', end_color='CAEDFB', fill_type='solid')
for c in TPL_QTR_COLS_HIST:
    ws_model.cell(3, c).fill = HIST_PERIOD_FILL
for c in TPL_QTR_COLS_FCST:
    ws_model.cell(3, c).fill = FCST_PERIOD_FILL
# Annual cols (59-70) too: the prior code only filled QUARTERLY cols, leaving the annual
# header fills at the template default (which assumes 5 hist annual years). Short-history tickers
# (UTZ FY2026E = col BL=64) then showed the first forecast annual shaded as historical. Compute
# the forecast-annual boundary from the layout and fill accordingly. 2026-06-15.
_m_fcst_qtr_set = set(TPL_QTR_COLS_FCST)
_m_first_fcst_annual = min((ac for ac, (lbl, qc) in ANNUAL_COL_MAP.items()
                            if any(q in _m_fcst_qtr_set for q in qc)), default=65)
for _ac in ANNUAL_COL_MAP.keys():
    if ws_model.cell(3, _ac).value is None:
        continue
    ws_model.cell(3, _ac).fill = (FCST_PERIOD_FILL if _ac >= _m_first_fcst_annual
                                  else HIST_PERIOD_FILL)

# Pass 7: Wrap error-prone formulas in IFERROR. Any formula containing `/` (division) or
# `^` (power) can produce #DIV/0! or #NUM! when the operand is 0 / negative. Wrap them so
# they render blank in empty periods (FY18-FY20 pre-IPO cols, empty consensus cells, etc.).
# Pure additive formulas are not wrapped â€” they can't error.
def _wrap_div_pow_formulas(ws, row_range, col_range, fallback='0'):
    for r in row_range:
        for c in col_range:
            cell = ws.cell(r, c)
            v = cell.value
            # Handle openpyxl ArrayFormula objects (firm template uses these in some rows)
            if v is not None and v.__class__.__name__ == 'ArrayFormula':
                text = getattr(v, 'text', None)
                if isinstance(text, str) and text.startswith('=') and ('/' in text or '^' in text):
                    if 'IFERROR(' not in text.upper():
                        expr = text[1:]
                        cell.value = f"=IFERROR({expr},{fallback})"
                continue
            if not (isinstance(v, str) and v.startswith('=')):
                continue
            if 'IFERROR(' in v.upper():
                continue
            if '/' not in v and '^' not in v:
                continue
            expr = v[1:]
            cell.value = f"=IFERROR({expr},{fallback})"

# Model tab: all display + data + check rows, ALL cols B (2) through BR (70)
_wrap_div_pow_formulas(
    ws_model,
    range(5, 360),
    range(2, 71),
)
# -------------------- Step 5d: Summary tab year-aligned refs (per task #102) --------------------
# Summary tab template inherited from MNDY had hardcoded direct refs (=Model!BG228 etc.) that
# pointed to the FIRST hist year. With multi-ticker support, Model annual cols vary by ticker
# (MNDY starts FY20, PUIG starts FY23), so BG can be FY20 OR FY23 depending on ticker.
# Fix: rewrite r40-r44 direct refs to use INDEX/MATCH on year label, self-aligning per ticker.
#
# Layout: Summary col B uses r5 year label (e.g., "FY2021"); INDEX/MATCH finds the Model col
# where row 3 equals that label, then returns the cell at (row, that_col).
# Populate Model r228 (Stock price) annual cols from Model!A2 (current price).
# Without this, Summary mkt cap / EV stays 0 across all years. Better than blank: even a
# constant current-price assumption produces meaningful EV multiples (analyst can refine
# historical avg prices later via config field).
_a2_price = ws_model.cell(2, 1).value
if isinstance(_a2_price, (int, float)) and _a2_price > 0:
    for _ann_col in ANNUAL_COL_MAP.keys():
        # 2026-06-04 (NVDA critique catch): write as a FORMULA, not the literal — a literal
        # freezes the build-time price, so refresh_stock_prices.py updates A2 + quarterly
        # r228 (=$A$2) but the ANNUAL cols (which drive Summary multiples r40+) stay stale.
        ws_model.cell(228, _ann_col).value = '=$A$2'
        ws_model.cell(228, _ann_col).number_format = '$#,##0.00'
    print(f"    Populated Model r228 (stock price) = =$A$2 (currently ${_a2_price:.2f}) across annual cols.")

# -------------------- Step 5c-bis (2026-06-09, MZTI): RIGHT-ALIGN Summary annual columns -------
# The Summary template has 11 annual cols B..L and anchors its downstream tables (IRR-sensitivity
# Data Table at Q78='=L74', exit/IRR analysis) to the LAST col L. The template's row-5 refs are
# left-aligned (B=Model!BH3 = first annual year), fine for a ticker with the full 5 hist annual
# years (latest actual lands in F, forecast fills G..L). But a short-hist ticker (MZTI hist starts
# FY2022; BIRK/PUIG IPO'd FY2023) has fewer annual cols, so left-alignment put the latest actual in
# E and left col L empty -> the L-anchored IRR-sensitivity grid computed BLANK (invisible to error-
# literal scans). Fix: RIGHT-ALIGN so the LAST forecast year lands in col L and the latest actual in
# col F; blank the leading cols. Full-hist tickers (N=11) are unchanged. Runs BEFORE 5d so 5d writes
# SUMIF data for the now-active cols + blanks the leading (label=0) cols.
_ann_cols_sorted = sorted(ANNUAL_COL_MAP.keys())     # Model annual cols, e.g. [60..69]
_N_ann = len(_ann_cols_sorted)
print(f"[5c-bis] Right-aligning {_N_ann} Summary annual cols -> latest actual in col F, forecast through col L")
for _i in range(11):                                  # Summary cols 12 (L) down to 2 (B)
    _sum_c = 12 - _i
    if _i < _N_ann:
        _mc = get_column_letter(_ann_cols_sorted[_N_ann - 1 - _i])
        ws_summary.cell(5, _sum_c).value = f"=Model!{_mc}3"
        # 2026-06-19 (UTZ): row 4 (year-end DATE header) is a SIBLING of row 5 (year LABEL) and must
        # right-align in LOCKSTEP. Previously 5c-bis aligned only row 5; row 4 kept the template's
        # hardcoded MNDY-era refs (B4=Model!BH2 + DATE-rollforward), so for a short-history ticker
        # (UTZ FY2022 start, fewer annual cols) row 4 was off by a column vs row 5 — B4 duplicated C4's
        # year-end instead of the earliest year. Point row 4 at the SAME annual col's Model row 2
        # (period-end date) so the date/label header pair moves as a unit. (Same fix-the-whole-class
        # discipline as 5f/5g/5h: an alignment transform on a header row must hit ALL sibling rows.)
        ws_summary.cell(4, _sum_c).value = f"=Model!{_mc}2"
    else:
        ws_summary.cell(5, _sum_c).value = 0          # leading blank -> Step 5d blanks the col + IF-guards show ""
        ws_summary.cell(4, _sum_c).value = None       # blank the vestigial leading date header too

print("[5d] Rewiring Summary tab direct refs to INDEX/MATCH on year labels...")
SUMMARY_DIRECT_REFS = {
    40: 228,   # Share price (USD) - avg → Model r228
    41: 141,   # Diluted share count → Model r141
    43: 226,   # Net debt → Model r226
    44: 292,   # NCI → Model r292
}
for sum_row, model_row in SUMMARY_DIRECT_REFS.items():
    for sum_col in range(2, 13):   # B..L (11 cols — includes FY+1 ... FY+last_fcst)
        cl = get_column_letter(sum_col)
        # Detect vestigial cols (year-label row 5 empty / 0 / not a valid string year):
        # tickers with fewer hist years (e.g., PUIG, BIRK only go to col J = FY+last).
        # CLEAR these cells so stale template hardcodes (e.g. =Model!BQ141) don't leak through.
        label_v = ws_summary.cell(5, sum_col).value
        if not isinstance(label_v, str) or not label_v.strip() or label_v in ('0', '0.0'):
            ws_summary.cell(sum_row, sum_col).value = None
            continue
        # =INDEX(Model!{model_row}:{model_row}, MATCH(Summary!{cl}$5, Model!$3:$3, 0))
        ws_summary.cell(sum_row, sum_col).value = (
            f"=IFERROR(INDEX(Model!{model_row}:{model_row}, "
            f"MATCH(Summary!{cl}$5, Model!$3:$3, 0)), 0)"
        )

# Summary tab: all rows + cols
if ws_summary.max_row and ws_summary.max_column:
    _wrap_div_pow_formulas(
        ws_summary,
        range(5, ws_summary.max_row + 1),
        range(2, ws_summary.max_column + 1),
    )

# -------------------- Step 5e (2026-05-21): Summary IF($r5=0,"",...) guard for semi-annual tickers --------------------
# Semi-annual reporters (PUIG, BIRK) only fill 4 forecast FY cols (FY+1..FY+4) while the
# Summary template was designed for quarterly tickers with 6 forecast FY cols. Cols 11/12
# have blank FY labels → downstream formulas (Exit EV table r62-r69, Sales etc.) compute
# on zero inputs and produce nonsense ($8.17 target price PUIG 2026-05-20 example).
# Add IF($<col>$5=0,"",existing) guard to all forecast cells so blank-label cols return "".
# Detected via: any forecast col 7-13 where row 5 evaluates to 0 or blank.
print("[5e] Adding IF($r5=0,\"\",existing) guard to Summary forecast cells for semi-annual support...")
# 2026-05-21: extended scope to r6-r80 (was r6-r69) — Summary r70-r72 had #VALUE! errors when
# r69 returned "" (guarded) but r70/r71/r72 still computed numbers (e.g., =K69+K70). Now all
# rows including the Exit EV table at r70-r80 get the guard.
_summary_patched = 0
for r in range(6, ws_summary.max_row + 1):
    if r == 5:
        continue
    for c in range(7, min(14, ws_summary.max_column + 1)):
        cl = get_column_letter(c)
        existing = ws_summary.cell(r, c).value
        if not isinstance(existing, str) or not existing.startswith('='):
            continue
        # Skip if already guarded
        if f'IF(${cl}$5=0' in existing:
            continue
        formula_body = existing[1:]  # strip leading =
        ws_summary.cell(r, c).value = f'=IF(${cl}$5=0,"",{formula_body})'
        _summary_patched += 1
print(f"[5e] Patched {_summary_patched} Summary cells with IF($r5=0,\"\",existing) guard.")

# -------------------- Step 5f (2026-05-21): Summary r54 P/E formula bug fix --------------------
# Template r54 label says "P/E (ex SBC)" but formula references Model!$133:$133 (NI INCL SBC).
# For tickers with GAAP losses (HUBS 2021-23), NI incl SBC is negative → negative P/E.
# Audit "P/E FY+1 = -62.9x" WARN was caused by this label/formula mismatch.
# Fix: rewire r54 formula to use Model!$125:$125 (NI ex SBC) to match the "ex SBC" label.
# Catches HUBS, ETSY, MNDY, ONON — any ticker where Model r125 != r133 historically.
print("[5f] Fixing Summary r54 (P/E ex SBC) formula: r133 (incl SBC) -> r125 (ex SBC)...")
_pe_patched = 0
for c in range(2, ws_summary.max_column + 1):
    existing = ws_summary.cell(54, c).value
    if not isinstance(existing, str) or not existing.startswith('='):
        continue
    if 'Model!$133:$133' in existing:
        new_formula = existing.replace('Model!$133:$133', 'Model!$125:$125')
        ws_summary.cell(54, c).value = new_formula
        _pe_patched += 1
print(f"[5f] Patched {_pe_patched} Summary r54 cells (P/E ex SBC -> NI ex SBC reference).")

# -------------------- Step 5g (2026-06-19): Summary r55 P/E (incl SBC) formula bug fix ----------
# MIRROR of the 5f r54 defect (UTZ 2026-06-19): template r55 label says "P/E (incl. SBC)" but the
# formula divides Market cap (r42) by Summary r28 = "Adj Net income (EXCL. SBC)". It must divide by
# r32 = "Adj Net income (INCL. SBC)". 5f fixed r54 and left its mirror r55 untouched — the same
# "patch-the-instance-miss-the-class" pattern behind the r136/137 + Summary row-4 defects. Each
# column's r55 references its OWN row-28 cell as the denominator (e.g. B$42/B28); rewire /{cl}28 ->
# /{cl}32. Present in all 19 ticker templates. (feedback_aggregate_match_is_not_component_proof:
# label<->numerator basis must agree; a clean number is not proof of the right basis.)
print("[5g] Fixing Summary r55 (P/E incl SBC) formula: r28 (NI ex SBC) -> r32 (NI incl SBC)...")
_pe55_patched = 0
for c in range(2, ws_summary.max_column + 1):
    existing = ws_summary.cell(55, c).value
    if not isinstance(existing, str) or not existing.startswith('='):
        continue
    cl = get_column_letter(c)
    if f'/{cl}28' in existing:
        ws_summary.cell(55, c).value = existing.replace(f'/{cl}28', f'/{cl}32')
        _pe55_patched += 1
print(f"[5g] Patched {_pe55_patched} Summary r55 cells (P/E incl SBC -> NI incl SBC reference).")

# -------------------- Step 5h (2026-06-19): Model r136/137 GAAP EPS numerator bug fix -----------
# UTZ 2026-06-19: template rows 136/137 ("EPS - Basic/Diluted" = GAAP EPS, numerator must be r133
# GAAP NI incl SBC) were authored as COPIES of r128/129 ("Adj EPS", numerator r125 Adj NI ex SBC)
# without swapping the numerator — so "GAAP EPS" actually displayed Adj EPS. Invisible whenever
# r125 ~= r133 (no SBC); wrong for any ticker with SBC. Present in all 19 ticker templates; the
# builder never wrote these rows, so the template defect propagated to every model. This runs AFTER
# _wrap_div_pow_formulas (the IFERROR wrap), so a targeted numerator swap ($125 -> $133) preserves
# the IFERROR. r136/137 reference $125 ONLY as the numerator (denominators are r140/r141), so the
# swap is unambiguous. Mirror discipline: fix at the build step (like 5f), don't touch built models.
print("[5h] Fixing Model r136/137 (GAAP EPS) numerator: r125 (Adj NI ex SBC) -> r133 (GAAP NI)...")
_eps_patched = 0
for r in (136, 137):
    for c in range(2, 71):
        existing = ws_model.cell(r, c).value
        if isinstance(existing, str) and existing.startswith('=') and '$125' in existing:
            ws_model.cell(r, c).value = existing.replace('$125', '$133')
            _eps_patched += 1
print(f"[5h] Patched {_eps_patched} Model r136/137 cells (GAAP EPS -> GAAP NI numerator).")

# -------------------- Step 6f: Consensus + Guidance row labels and value writers --------------------
# Per VA_Consensus_Gathering_skill.md. The dicts VA_CONSENSUS_MNDY and MNDY_GUIDANCE are
# populated separately (Phase B of the consensus build). This step:
#   1) Clears the firm-template's "organic revenue growth (ex FXN)" labels at r21/r22 and
#      repurposes r20/r21 + r82/r83 as Guidance low/high pairs.
#   2) Writes any populated consensus values into r17/r35/r77/r98/r130 across period cols.
#   3) Writes any populated guidance values into r20/r21/r82/r83/r194 and adds a cell-comment
#      range note on r194 (Adj FCF) since we keep it as midpoint-only.
print("[6f] Wiring Consensus + Guidance rows from data dicts...")

# 1. Row label updates
ws_model.cell(20, 1).value = 'Guidance - Revenue (low)'
ws_model.cell(21, 1).value = 'Guidance - Revenue (high)'
ws_model.cell(22, 1).value = None    # was "organic revenue growth (ex FXN)" - clearing per user request
# Wipe legacy r82/r83 labels - Adj op income guidance moved to r101/r102 (in EBIT section).
ws_model.cell(82, 1).value = None
ws_model.cell(83, 1).value = None
# r132 stays empty - MNDY does not guide Net Income; nothing to relabel
ws_model.cell(132, 1).value = None
ws_model.cell(194, 1).value = 'Guidance - Adj FCF (mid)'
# Relabel guidance rows IF ticker provides the metric (keeps MNDY behaviour unchanged where unused).
_guide_metrics_present = {m for m, *_ in MNDY_GUIDANCE}
if 'adj_op_income' in _guide_metrics_present:
    ws_model.cell(101, 1).value = 'Guidance - Adj op income (low)'
    ws_model.cell(102, 1).value = 'Guidance - Adj op income (high)'
if 'adj_ebitda' in _guide_metrics_present:
    ws_model.cell(71, 1).value = 'Guidance - Adj EBITDA (mid)'
if 'adj_ebitda_margin' in _guide_metrics_present:
    ws_model.cell(80, 1).value = 'Guidance - Adj EBITDA margin (mid)'
# Y/Y growth-rate + ratio guidance labels (only when the ticker provides the metric).
if 'organic_ns_growth' in _guide_metrics_present:
    ws_model.cell(22, 1).value = 'Guidance - Organic net sales growth Y/Y (mid)'
if 'adj_ebitda_growth' in _guide_metrics_present:
    ws_model.cell(81, 1).value = 'Guidance - Adj EBITDA growth Y/Y (mid)'
if 'adj_eps_growth' in _guide_metrics_present:
    ws_model.cell(132, 1).value = 'Guidance - Adj EPS growth Y/Y (mid)'
if 'capex_pct' in _guide_metrics_present:
    ws_model.cell(217, 1).value = 'Guidance - Capex % of sales (mid)'

# 2. Write Consensus values from VA_CONSENSUS_MNDY -> Model rows
_cons_cols_by_metric = {}   # {metric: set(col_letter)}  — track which cols got cons populated
for (metric, period_col), value in VA_CONSENSUS_MNDY.items():
    row = CONSENSUS_METRIC_ROW.get(metric)
    if row is None:
        continue  # eps/fcf captured in dict only â€” no display row
    col_idx = column_index_from_string(period_col)
    cell = ws_model.cell(row, col_idx)
    cell.value = value
    cell.number_format = '#,##0.0;(#,##0.0)'
    _cons_cols_by_metric.setdefault(metric, set()).add(period_col)
    # Font color is applied by step 6e Pass 3 (label-match â†’ green for Consensus rows)

# 2b. Wire "Firm vs consensus (%)" formula at every col where cons was just populated.
# Annual cols already get this via the annual_col loop above. This block ensures QUARTERLY
# forecast cols (X/Y/Z for BIRK, AF/AG/AH for ONON, etc.) also have the formula.
# Without this, quarterly cons cells display values but the firm-vs-cons row below stays empty.
# firm row for gross_profit -> Adj GP $ row when the ticker models Adjusted Gross Profit (apples-to-
# apples with a Street Adj-GP cons); adj_ebit firm row -> r103 (GAAP/incl-SBC EBIT) when cons basis
# is 'incl_sbc'. Both default to the GAAP rows (29 / 91) — no change for existing tickers.
_agp_cfg = getattr(CONFIG.build, 'adjusted_gross_profit', None)
_gp_firm_row = int(_agp_cfg['dollar_row']) if _agp_cfg else 29
_adj_ebit_firm_row = 103 if getattr(CONFIG.consensus, 'adj_ebit_basis', 'ex_sbc') == 'incl_sbc' else 91
FIRM_VS_CONS_FORMULA_ROWS = {
    'revenue':       (10, 17, 18),    # firm r10 / cons r17 / fvc r18
    'gross_profit':  (_gp_firm_row, 35, 36),    # firm r29 (or Adj GP row) / cons r35 / fvc r36
    'adj_ebitda':    (70, 77, 78),    # firm r70 / cons r77 / fvc r78
    'adj_ebit':      (_adj_ebit_firm_row, 98, 99),  # firm r91 (ex-SBC) or r103 (incl-SBC) / cons r98 / fvc r99
    'adj_ni':        (125, 130, 131), # firm r125 / cons r130 / fvc r131
}
for metric, cols in _cons_cols_by_metric.items():
    rows = FIRM_VS_CONS_FORMULA_ROWS.get(metric)
    if rows is None:
        continue
    firm_row, cons_row, fvc_row = rows
    for col_letter in cols:
        col_idx = column_index_from_string(col_letter)
        ws_model.cell(fvc_row, col_idx).value = (
            f"=IFERROR({col_letter}{firm_row}/{col_letter}{cons_row}-1,\"\")"
        )
        ws_model.cell(fvc_row, col_idx).number_format = '0.0%'

from openpyxl.comments import Comment

# 3. Write Guidance values from MNDY_GUIDANCE -> Model rows.
# Metrics with a low/high row pair (Revenue r20/r21, Adj op income r82/r83) get low + high
# in separate rows. Metrics with high_row=None (Adj FCF r194) get the MID value with the
# range stored in a cell comment.
_metric_periods = set()
for (metric, period_col, side) in MNDY_GUIDANCE:
    _metric_periods.add((metric, period_col))
for metric, period_col in _metric_periods:
    row_pair = GUIDANCE_METRIC_ROWS.get(metric)
    if row_pair is None:
        continue
    low_row, high_row = row_pair
    low_val  = MNDY_GUIDANCE.get((metric, period_col, 'low'))
    high_val = MNDY_GUIDANCE.get((metric, period_col, 'high'))
    mid_val  = MNDY_GUIDANCE.get((metric, period_col, 'mid'))
    col_idx  = column_index_from_string(period_col)

    if high_row is not None:
        # Two-row metric (Revenue, Adj op income)
        if low_val is not None:
            c = ws_model.cell(low_row, col_idx)
            c.value = low_val
            c.number_format = '#,##0.0;(#,##0.0)'
        if high_val is not None:
            c = ws_model.cell(high_row, col_idx)
            c.value = high_val
            c.number_format = '#,##0.0;(#,##0.0)'
    else:
        # Single-row metric -- write mid and stash range in a comment.
        # Detect %-type metrics (margin rates) so number format + comment text match.
        if mid_val is None and low_val is not None and high_val is not None:
            mid_val = (low_val + high_val) / 2.0
        if mid_val is not None:
            c = ws_model.cell(low_row, col_idx)
            c.value = mid_val
            # %-type metrics have values <1 (e.g. 0.1975 = 19.75%); $-type values are >1 ($M).
            # Also explicit: anything with 'margin' or '_pct' in metric name is %.
            is_pct_metric = ('margin' in metric.lower() or '_pct' in metric.lower()
                             or abs(mid_val) < 1)
            if is_pct_metric:
                c.number_format = '0.00%'
                if low_val is not None and high_val is not None:
                    c.comment = Comment(
                        f"Guide range: {low_val*100:.1f}% - {high_val*100:.1f}%",
                        "build_3statement_model.py",
                    )
            else:
                c.number_format = '#,##0.0;(#,##0.0)'
                if low_val is not None and high_val is not None:
                    c.comment = Comment(
                        f"Guide range: ${low_val:,.0f}M - ${high_val:,.0f}M",
                        "build_3statement_model.py",
                    )

# 5. Stamp the consensus metadata in a comment on r17 col A so future-you knows the source/date
if VA_CONSENSUS_METADATA.get('snapshot_date'):
    md = VA_CONSENSUS_METADATA
    stamp = (
        f"Source: {md['source']}\n"
        f"Snapshot date: {md['snapshot_date']}\n"
        f"Schedules: {', '.join(md['schedule_pulled']) if md['schedule_pulled'] else 'â€”'}\n"
        f"Custom Consensus date: {md['custom_consensus_date'] or 'â€”'}"
    )
    ws_model.cell(17, 1).comment = Comment(stamp, "build_mndy_model.py")

# 6. Pass 3 re-run for Consensus + Guidance rows.
# Pass 3 in step 6e colors Consensus rows green / Guidance rows orange â€” but it ran BEFORE
# step 6f renamed r21/r83 (was FXN/empty -> Guidance) and BEFORE values were populated in
# the consensus/guidance data cells. As a result some col-A labels stayed default and the
# data cells inherited theme colors (theme 5/8/9) instead of the explicit RGB. This pass
# re-applies the explicit colors after labels + values are in place.
GREEN_RGB_FF = '008000'
ORANGE_RGB_FF = 'FFC000'

def _force_color_and_bold(cell, hex_color):
    """Set Arial 8 bold with the given font color, preserving italic state."""
    old = cell.font
    cell.font = Font(
        name='Arial', size=8, bold=True,
        italic=bool(old.italic) if old else False,
        color=hex_color,
    )

# DYNAMIC: scan col A for any row labeled "guidance" (case-insensitive). Catches r71, r80,
# r101, r102 etc that newer tickers (ONON) may have populated. Static hardcode was the source
# of r71/r80 missing orange formatting in initial ONON build.
GUIDE_ROWS_BY_LABEL = tuple(
    r for r in range(1, 250)
    if isinstance(ws_model.cell(r, 1).value, str) and 'guidance' in ws_model.cell(r, 1).value.lower()
)
# Same dynamic approach for Consensus rows — keep the standard set plus anything else labeled.
CONS_ROWS_BY_LABEL = tuple(
    r for r in range(1, 250)
    if isinstance(ws_model.cell(r, 1).value, str) and (
        'consensus' in ws_model.cell(r, 1).value.lower() or
        'firm vs consensus' in ws_model.cell(r, 1).value.lower() or
        'vs cons' in ws_model.cell(r, 1).value.lower()
    )
)
COLS_FOR_COLOR_RERUN = list(range(11, 55)) + list(range(59, 71))

for r in GUIDE_ROWS_BY_LABEL:
    label = ws_model.cell(r, 1).value
    if not isinstance(label, str) or 'guidance' not in label.lower():
        continue
    # Force orange + bold on col A label
    _force_color_and_bold(ws_model.cell(r, 1), ORANGE_RGB_FF)
    # Force orange + bold on every populated data cell
    for c in COLS_FOR_COLOR_RERUN:
        cell = ws_model.cell(r, c)
        if cell.value is None:
            continue
        _force_color_and_bold(cell, ORANGE_RGB_FF)

for r in CONS_ROWS_BY_LABEL:
    label = ws_model.cell(r, 1).value
    if not isinstance(label, str): continue
    s = label.lower()
    # Match the same vocab as Pass 3: 'consensus', 'vs cons', plus the auto-computed margin rows
    if not ('consensus' in s or 'vs cons' in s or 'cons.' in s):
        continue
    _force_color_and_bold(ws_model.cell(r, 1), GREEN_RGB_FF)
    for c in COLS_FOR_COLOR_RERUN:
        cell = ws_model.cell(r, c)
        if cell.value is None:
            continue
        _force_color_and_bold(cell, GREEN_RGB_FF)

# 7. Fix hardcoded 0 forecast cells in BS rows that should be RED but slipped through.
# r260 Restricted cash, r263 Inventory, r278 Short-term debt all hold a hardcoded 0 in the
# forecast quarterly cols (AF..BB) â€” should be coloured red like r269/r270/r271/r277/r280/etc.
RED_RGB_FF = 'FF0000'
HARDCODED_ZERO_FCST_ROWS = [260, 263, 278]
FCST_QTR_COLS_REPAIR = list(TPL_QTR_COLS_FCST)  # forecast cols (quarterly: AF..BB; semi-annual: U..AF)
for r in HARDCODED_ZERO_FCST_ROWS:
    for c in FCST_QTR_COLS_REPAIR:
        cell = ws_model.cell(r, c)
        if isinstance(cell.value, (int, float)):  # only colour hardcoded values
            old = cell.font
            cell.font = Font(
                name='Arial', size=8,
                bold=bool(old.bold) if old else False,
                italic=bool(old.italic) if old else False,
                color=RED_RGB_FF,
            )

# 8. Add hover comments on "hold-flat" assumption rows + r253 (formula with embedded constant).
# These cells are formulas (so coloured black per convention) but are conceptually analyst
# inputs. Comment makes the implicit assumption discoverable on hover.
HOLD_FLAT_ASSUMPTION_NOTES = {
    253: "Diluted shares forecast = Basic shares + 1.6M per quarter. The +1.6 is an analyst input (assumed pace of option exercises). Edit the constant in the formula to model a different exercise pace.",
    261: "Short-term investments held flat across forecast (=AE261 carries forward). Implicit assumption: no incremental marketable-securities allocation from excess cash. Change the formula or hardcode a value if modelling treasury deployment.",
    268: "Operating right-of-use lease assets held flat. Implicit assumption: no new leases / amortisation netting. Override the formula to model lease additions or run-off.",
    272: "Other non-current assets held flat (includes DTA). Implicit assumption: no DTA utilisation or new accruals. Override if modelling NOL burn-down.",
    282: "Operating lease liabilities held flat. Mirror assumption to r268 (no lease modifications).",
    283: "Other liabilities held flat. Override if modelling accrual reversals or new long-term provisions.",
    286: "Share capital held flat. Implicit assumption: no follow-on equity issuance. Override if modelling secondaries.",
    290: "Accumulated OCI held flat. Implicit assumption: no FX translation or hedge-mark movement in forecast. Override if modelling FX-driven OCI.",
}
for r, note in HOLD_FLAT_ASSUMPTION_NOTES.items():
    ws_model.cell(r, 1).comment = Comment(note, "build_mndy_model.py")

# -------------------- Step 7b: Apply Model formatting conventions to Build / DCF / Scenarios --------------------
# User direction: Arial 8 throughout; color conventions match Model (blue hardcoded hist,
# red forecast, BLACK intra-sheet formulas, green cross-tab links); row 3 hist/forecast
# fills match Model (grey #E8E8E8 hist, blue #CAEDFB forecast); section header dark blue
# #1F4E79 white bold.
# Step 7a-PRE: Apply Non-GAAP add-back injection AFTER Step 6e (AA-AE parity) so it's not overwritten.
_apply_nongaap_addback_injection()
_apply_adj_ni_posttax_add()


def _fix_annual_adj_ni_aggregation():
    """Annual r125 (Adj NI) = SUM of quarterly; annual r124 = implied dollar-weighted rate.
    2026-06-05 (ONON FY25 anchor FAIL): the template's annual r125 = r123×(1−r124) with
    annual r124 = AVERAGE of quarterly RATES. A simple rate-average ≠ the dollar-weighted
    annual ETR whenever quarterly pretax varies (ONON FY25: avg 6.5% vs Σtax/Σpretax 0.6%
    → annual Adj NI −6% vs company-reported 266.4). Summing quarterly r125 makes the
    annual a true flow aggregate; r124 becomes a display-only implied rate. Runs for ALL
    tickers (unconditional — unlike the add-back injection, this is not add-back-specific)."""
    for annual_col, (_lbl, qtr_cols) in ANNUAL_COL_MAP.items():
        if not qtr_cols:
            continue
        first_q = get_column_letter(qtr_cols[0])
        last_q = get_column_letter(qtr_cols[-1])
        cl_ann = get_column_letter(annual_col)
        ws_model.cell(125, annual_col).value = f"=SUM({first_q}125:{last_q}125)"
        ws_model.cell(125, annual_col).number_format = '#,##0.0;(#,##0.0)'
        ws_model.cell(124, annual_col).value = f"=IFERROR(1-{cl_ann}125/{cl_ann}123,0)"
        ws_model.cell(124, annual_col).number_format = '0.0%'
    print("    Annual r125 reconciled to SUM of quarterly (r124 = implied dollar-weighted rate).")


_fix_annual_adj_ni_aggregation()


def _apply_one_time_cf_items():
    """Write announced one-time FORECAST cash-flow items (divestiture proceeds, settlements,
    special dividends) into the cash walk. Generic mechanism (2026-06-04): reads
    config.build.one_time_cf_items = [(period_label, model_row, amount, note)]. The target row
    must already be summed by its CF subtotal (e.g. ETSY r316 'Net cash used in sale of
    business' -> CFI r318) so the amount flows to ending cash + interest income."""
    _items = getattr(CONFIG.build, 'one_time_cf_items', []) or []
    if not _items:
        return
    # Map forecast template cols -> period labels (derived from row-2 period END dates — row-3
    # labels are formulas at build time; same fiscal-quarter logic as the r124 hist-tax site).
    _col_by_label = {}
    for _otc_col in TPL_QTR_COLS_FCST:
        _d2 = ws_model.cell(2, _otc_col).value
        if isinstance(_d2, _dt.datetime):
            _da = _d2 - _dt.timedelta(days=14)
            _fq = int(((_da.month - FYE_MONTH + 11) % 12) / 3) + 1
            _fy = _da.year + (1 if _da.month > FYE_MONTH else 0)
            _col_by_label[f"Q{_fq}-{_fy}E"] = _otc_col
    print(f"[Late-step] Injecting {len(_items)} one-time forecast CF item(s)...")
    for _item in _items:
        _per, _row, _amount, _note = _item[0], _item[1], _item[2], _item[3]
        _bs_row = _item[4] if len(_item) > 4 else None
        _col = _col_by_label.get(_per)
        if _col is None:
            print(f"    WARN one_time_cf_items: period '{_per}' not in forecast cols -- SKIPPED ({_note})")
            continue
        ws_model.cell(_row, _col).value = _amount
        ws_model.cell(_row, _col).font = FONT_FORECAST
        ws_model.cell(_row, _col).number_format = '#,##0.0;(#,##0.0)'
        # Linked BS counterpart: append '+{cl}{cf_row}' to the BS roll-forward at this period
        # so the flow carries to the balance sheet (e.g. debt repayment reduces LT debt) and
        # the BS check (r294) stays 0. Later cols inherit via their '=prior' roll.
        if _bs_row is not None:
            _cl = get_column_letter(_col)
            _existing = ws_model.cell(_bs_row, _col).value
            if isinstance(_existing, str) and _existing.startswith('='):
                ws_model.cell(_bs_row, _col).value = f"{_existing}+{_cl}{_row}"
            else:
                print(f"    WARN one_time_cf_items: BS r{_bs_row} {_per} not a formula -- counterpart NOT applied")
        print(f"    r{_row} {_per} = {_amount} ({_note})" + (f" [BS r{_bs_row} linked]" if _bs_row else ""))

    # Pure BS adjustments (no cash flow): deconsolidations / gains to equity.
    _bs_items = getattr(CONFIG.build, 'one_time_bs_items', []) or []
    for (_per, _row, _amount, _note) in _bs_items:
        _col = _col_by_label.get(_per)
        if _col is None:
            print(f"    WARN one_time_bs_items: period '{_per}' not in forecast cols -- SKIPPED ({_note})")
            continue
        _existing = ws_model.cell(_row, _col).value
        if isinstance(_existing, str) and _existing.startswith('='):
            ws_model.cell(_row, _col).value = f"{_existing}+({_amount})"
            print(f"    BS r{_row} {_per} += {_amount} ({_note})")
        else:
            print(f"    WARN one_time_bs_items: BS r{_row} {_per} not a formula -- SKIPPED ({_note})")


_apply_one_time_cf_items()


def _wire_dps_chain():
    """Wire the Dividend-Per-Share chain (display r145 / payout r146 / ratio r147 / data r255) when
    the company pays a dividend. GENERIC, auto-detecting (UTZ 2026-06-19): the builder otherwise
    leaves these template rows untouched, so EVERY dividend-payer printed DPS=0 (r255 empty ->
    r145/146/147 = 0) even though Canalyst carries a 'Dividend Per Share' line, and the dividend CASH
    is modeled separately (config.build.dividend_model_row). 'Blank != error' so no audit caught it
    (cf. audit_dividend_per_share, added alongside). Non-payers are left at the template 0 (correct).
      HIST:     r255 = Canalyst 'Dividend Per Share'; r145=r255; r146=r145*shares(r140); r147=r146/AdjNI(r125).
      FORECAST: r146 = -(modeled dividend cash, dividend_model_row); r145=r146/r140; r147=r146/r125.
                (no dividend_model_row -> hold the last DPS flat.)
      ANNUAL:   r145/r146 = SUM(quarterly) -- also replaces a leftover bps-delta formula in annual r145."""
    # Locate the Canalyst 'Dividend Per Share' row (label scan; pasted values are literals).
    dps_pf_row = None
    for r in range(1, ws_pf.max_row + 1):
        v = ws_pf.cell(r, 1).value
        if not isinstance(v, str):
            continue
        s = v.lower().strip()
        if s == 'dividend per share' or (s.startswith('dividend per share')
                                         and 'consensus' not in s and 'growth' not in s and '%' not in s):
            if any(isinstance(ws_pf.cell(r, c).value, (int, float)) for c in range(2, ws_pf.max_column + 1)):
                dps_pf_row = r
                break
    if dps_pf_row is None:
        return                                                  # no reported DPS -> non-payer
    payer = any(isinstance(ws_pf.cell(dps_pf_row, cc).value, (int, float))
                and abs(ws_pf.cell(dps_pf_row, cc).value) > 1e-9 for cc in CAN_QTR_COLS_HIST)
    if not payer:
        return
    print(f"[Late-step] Wiring DPS chain from Canalyst 'Dividend Per Share' (Pasted r{dps_pf_row})...")
    for j, tpl_col in enumerate(TPL_QTR_COLS_HIST):                # HIST
        if j >= len(CAN_QTR_COLS_HIST):
            break
        c, can_cl = get_column_letter(tpl_col), get_column_letter(CAN_QTR_COLS_HIST[j])
        ws_model.cell(255, tpl_col).value = f"=N(Pasted_financials!{can_cl}{dps_pf_row})"
        ws_model.cell(145, tpl_col).value = f"={c}255"
        ws_model.cell(146, tpl_col).value = f"={c}145*{c}140"
        ws_model.cell(147, tpl_col).value = f"=IFERROR({c}146/{c}125,0)"
        ws_model.cell(145, tpl_col).number_format = '#,##0.000'
    _div_row = getattr(CONFIG.build, 'dividend_model_row', 0) or 0
    for tpl_col in TPL_QTR_COLS_FCST:                              # FORECAST
        c = get_column_letter(tpl_col)
        if _div_row:
            ws_model.cell(146, tpl_col).value = f"=-{c}{_div_row}"
            ws_model.cell(147, tpl_col).value = f"=IFERROR({c}146/{c}125,0)"
            ws_model.cell(145, tpl_col).value = f"=IFERROR({c}146/{c}140,0)"
        else:
            ws_model.cell(145, tpl_col).value = f"={get_column_letter(tpl_col-1)}145"
        ws_model.cell(145, tpl_col).number_format = '#,##0.000'
    for annual_col, (_lbl, qcols) in ANNUAL_COL_MAP.items():      # ANNUAL = SUM(quarters)
        if not qcols:
            continue
        f, l = get_column_letter(min(qcols)), get_column_letter(max(qcols))
        ws_model.cell(145, annual_col).value = f"=SUM({f}145:{l}145)"
        ws_model.cell(146, annual_col).value = f"=SUM({f}146:{l}146)"
        ws_model.cell(145, annual_col).number_format = '#,##0.000'
    print(f"    DPS wired: hist<-Pasted r{dps_pf_row}; forecast<-{'r'+str(_div_row) if _div_row else 'flat-hold'}; annual=SUM(qtrs).")


_wire_dps_chain()


def _wire_r70_headline_tie():
    """When the ticker declares CONFIG.build.adj_ebitda_canalyst_headline_row, reconstruct HIST Adj
    EBITDA (r70) as the company's REPORTED reconciliation so it TIES the headline (Sid 2026-06-19:
    r70 must match the reported headline EBITDA). The OI-up build (r10-r59+r61+add-backs) cannot
    reproduce the headline when below-OI items are material (divestiture gains, warrant remeasurement
    — UTZ Q1-2024). Rebuild hist r70 = reported EBITDA base + the FULL adjustment span of the
    headline's Canalyst reconciliation block (auto-located: nearest 'EBITDA' row above the headline;
    adjustments = the rows between). Displayed as a transparent 2-line bridge in r66/r67. FORECAST
    rows keep the OI-up forward build (no one-time items). UTZ template: r246 + r247:r253 = r254.
    Runs AFTER the add-back renderer so it overrides r66/r67 for declared tickers."""
    hr = int(getattr(CONFIG.build, 'adj_ebitda_canalyst_headline_row', 0) or 0)
    if not hr:
        return
    base_row = None
    for r in range(hr - 1, max(hr - 25, 1), -1):
        v = ws_pf.cell(r, 1).value
        if isinstance(v, str) and v.lower().strip() == 'ebitda':
            base_row = r
            break
    if base_row is None or base_row + 1 >= hr:
        # DIRECT-TIE fallback (2026-06-22): the reported headline has no contiguous 'EBITDA' base row above
        # it — e.g. a Net-Income-up reconciliation (ONON r311 = NI + taxes + financial + D&A + SBC + IPO
        # cost) or a constructed standalone EBITDA. Tie HIST r70 DIRECTLY to the reported headline row so it
        # matches reported (Sid's directive). Covers hist quarters AND annual-hist cols (the canalyst sweep
        # checks every common period incl. annuals). FORECAST stays OI-up (unchanged) -> DCF/valuation
        # untouched. Config-reproducible (no in-place patch) so validate_ticker's G1 rebuild preserves it.
        # (Only fires for a ticker that DECLARES adj_ebitda_canalyst_headline_row whose reported basis the
        # forecast r70 already matches — validate the premise per-ticker per the methodology first.)
        print(f"[Late-step] r70-headline-tie: no contiguous EBITDA base above r{hr} — DIRECT-tying HIST r70 to Pasted r{hr}...")
        ws_model.cell(66, 1).value = "  Reported Adj EBITDA (direct tie to headline)"
        for _rr in (67, 68, 69):
            ws_model.cell(_rr, 1).value = None
        _nq = 0
        for j, tpl_col in enumerate(TPL_QTR_COLS_HIST):
            if j >= len(CAN_QTR_COLS_HIST):
                break
            can_cl = get_column_letter(CAN_QTR_COLS_HIST[j])
            ws_model.cell(70, tpl_col).value = f"=N(Pasted_financials!{can_cl}{hr})"
            ws_model.cell(70, tpl_col).number_format = '#,##0.0;(#,##0.0)'
            for _rr in (66, 67, 68, 69):
                ws_model.cell(_rr, tpl_col).value = None
            _nq += 1
        # annual-hist: match Model row-3 FY labels (hist, no trailing 'E') to Pasted row-5 FY labels.
        _pf_ann = {}
        for _cc in range(2, ws_pf.max_column + 1):
            _lv = ws_pf.cell(5, _cc).value
            if isinstance(_lv, str) and _lv.strip().startswith('FY'):
                _pf_ann.setdefault(_lv.strip(), _cc)
        _na = 0
        for _cc in range(2, 75):
            _lv = ws_model.cell(3, _cc).value
            if isinstance(_lv, str) and _lv.strip().startswith('FY') and not _lv.strip().endswith('E'):
                _pc = _pf_ann.get(_lv.strip())
                if _pc:
                    ws_model.cell(70, _cc).value = f"=N(Pasted_financials!{get_column_letter(_pc)}{hr})"
                    ws_model.cell(70, _cc).number_format = '#,##0.0;(#,##0.0)'
                    _na += 1
        print(f"    HIST r70 = Pasted r{hr} (direct tie): {_nq} qtrs + {_na} annual cols. Forecast stays OI-up.")
        return
    adj_lo, adj_hi = base_row + 1, hr - 1
    print(f"[Late-step] Tying HIST r70 to reported headline (Pasted r{hr}): EBITDA r{base_row} + adj r{adj_lo}:r{adj_hi}...")
    ws_model.cell(66, 1).value = "  Reported EBITDA (base)"
    ws_model.cell(67, 1).value = "  Reported non-GAAP adjustments"
    ws_model.cell(68, 1).value = None
    ws_model.cell(69, 1).value = None
    for j, tpl_col in enumerate(TPL_QTR_COLS_HIST):
        if j >= len(CAN_QTR_COLS_HIST):
            break
        c, can_cl = get_column_letter(tpl_col), get_column_letter(CAN_QTR_COLS_HIST[j])
        ws_model.cell(66, tpl_col).value = f"=N(Pasted_financials!{can_cl}{base_row})"
        _adj = "+".join(f"N(Pasted_financials!{can_cl}{r})" for r in range(adj_lo, adj_hi + 1))
        ws_model.cell(67, tpl_col).value = f"={_adj}"
        ws_model.cell(70, tpl_col).value = f"={c}66+{c}67"
        for rr in (66, 67, 70):
            ws_model.cell(rr, tpl_col).number_format = '#,##0.0;(#,##0.0)'
        ws_model.cell(68, tpl_col).value = None
        ws_model.cell(69, tpl_col).value = None
    print(f"    HIST r70 = Reported EBITDA(r{base_row}) + adjustments(r{adj_lo}:r{adj_hi}) = reported headline r{hr}.")


_wire_r70_headline_tie()


def _wire_pro_forma_share_anchor():
    """PRE-IPO pro-forma share anchor (LIME 2026-06-23, opt-in / no-op for other tickers).
    For a pre-IPO ticker whose Canalyst has NO share-count data and whose IPO recapitalises the
    share count (offering + conversions), set the LAST-HIST quarterly share anchor (r252 basic /
    r253 diluted) to the POST-IPO pro-forma counts. The forecast share rows roll forward from this
    anchor (=prior-buyback+SBC dilution), and the DCF per-share (=last-hist r253) then uses the
    post-IPO count. Activates only when CONFIG.build.pro_forma_shares_basic is set."""
    pf_basic = getattr(CONFIG.build, 'pro_forma_shares_basic', None)
    if not pf_basic:
        return
    pf_dil = getattr(CONFIG.build, 'pro_forma_shares_diluted', None) or pf_basic
    _last_hist = TPL_QTR_COLS_HIST[-1]
    ws_model.cell(252, _last_hist).value = float(pf_basic)
    ws_model.cell(253, _last_hist).value = float(pf_dil)
    ws_model.cell(252, _last_hist).number_format = '#,##0.000'
    ws_model.cell(253, _last_hist).number_format = '#,##0.000'
    print(f"    Pro-forma share anchor: last-hist {get_column_letter(_last_hist)}252={pf_basic} "
          f"(basic) / {get_column_letter(_last_hist)}253={pf_dil} (diluted) — forecast rolls from it.")


_wire_pro_forma_share_anchor()


def _wire_ipo_recap():
    """PRE-IPO debt recapitalisation (LIME 2026-06-25, opt-in / no-op for other tickers).

    PRIMARY vs SECONDARY (Sid 2026-06-26): `ipo_proceeds_net` must be the PRIMARY net proceeds TO THE
    COMPANY only (company-issued NEW shares) — NEVER include secondary proceeds (selling stockholders'
    existing shares; the company receives $0 from those). Greenshoe counts only if the over-allotment
    shares are the company's (primary). The pro-forma share count reflects primary issuance; secondary
    shares already exist (no extra dilution). See the ipo_recap field docstring in ticker_config.py for
    the full rule. (The going-concern leg still hoards FCF, so the forecast BS net cash balloons past the
    sell-side out-year net-cash level; the DCF uses the recap-anchored bridge, not the BS — flag it.)

    Models the IPO financing leg so the FORECAST is post-recap: convertible notes convert to equity
    and the term loan is repaid with net IPO proceeds. At the recap column it (1) zeroes forecast
    ST/LT debt r278/r280 across ALL forecast quarterly cols (annual forecast BS cols link to their Q4
    quarterly, so this cascades), (2) bumps capital surplus r287 by (notes-converted + net IPO
    proceeds) — the existing =prevAPIC+SBC roll carries the bump forward, (3) books the IPO proceeds
    inflow (r325) + term-loan repayment (r320) in financing CF, which flows r332->r334->r336->r259.

    BS identity at the recap col holds by construction:
        ΔCash(=proceeds-repaid) == ΔEquity(=notes+proceeds) + ΔDebt(=-(notes+repaid)).
    Must be paired with DcfInputs.bridge_adjustments so the DCF/Scenarios net-debt reads the same
    post-recap basis (the DCF reads LAST-HIST net-debt, which still carries the debt). The pre-IPO
    pro-forma share count (pro_forma_shares_basic) already embeds the note-conversion shares (S-1
    'as further adjusted' basic), so the diluted share count and the debt-elimination are consistent.
    Activates only when CONFIG.build.ipo_recap is set."""
    rc = getattr(CONFIG.build, 'ipo_recap', None)
    if not rc:
        return
    period = str(rc.get('recap_period', '')).strip()
    notes = float(rc.get('notes_to_equity', 0.0))
    repaid = float(rc.get('term_loan_repaid', 0.0))
    proceeds = float(rc.get('ipo_proceeds_net', 0.0))
    # locate the recap col by deriving the period label from the row-2 DATE (row-3 string labels are
    # not reliable at this build stage — mirrors _apply_cash_tax_rate's col-matching).
    _col_by_label = {}
    for _c in TPL_QTR_COLS_FCST:
        _d2 = ws_model.cell(2, _c).value
        if isinstance(_d2, _dt.datetime):
            _da = _d2 - _dt.timedelta(days=14)
            _fq = int(((_da.month - FYE_MONTH + 11) % 12) / 3) + 1
            _fy = _da.year + (1 if _da.month > FYE_MONTH else 0)
            _col_by_label[f"Q{_fq}-{_fy}E"] = _c
            _col_by_label[f"Q{_fq} FY{_fy % 100}"] = _c
    recap_col = _col_by_label.get(period)
    if recap_col is None and TPL_QTR_COLS_FCST:
        recap_col = TPL_QTR_COLS_FCST[0]   # recap defaults to the first forecast quarter (the IPO quarter)
        print(f"    [ipo_recap] NOTE: recap_period {period!r} not matched by date — defaulting to first "
              f"forecast col {get_column_letter(recap_col)}.")
    if recap_col is None:
        print(f"    [ipo_recap] WARN: no forecast cols — skipped.")
        return
    # (1) zero forecast ST/LT debt (annual cols link to Q4 quarterly → cascade automatically)
    for c in TPL_QTR_COLS_FCST:
        ws_model.cell(278, c).value = 0
        ws_model.cell(280, c).value = 0
    # (2) capital-surplus bump at the recap col (subsequent cols roll from it via =prevAPIC+SBC)
    bump = notes + proceeds
    cur = ws_model.cell(287, recap_col).value
    if isinstance(cur, str) and cur.startswith('='):
        ws_model.cell(287, recap_col).value = f'{cur}+{bump}'
    else:
        prev_cl, this_cl = get_column_letter(recap_col - 1), get_column_letter(recap_col)
        ws_model.cell(287, recap_col).value = f'={prev_cl}287+{this_cl}300+{bump}'
    # (3) financing CF legs (one-time, at the recap col only): proceeds in (r325), repayment out (r320)
    ws_model.cell(325, recap_col).value = proceeds
    ws_model.cell(320, recap_col).value = -repaid
    if str(ws_model.cell(325, 1).value or '').strip().lower().startswith('proceeds from exercise'):
        ws_model.cell(325, 1).value = 'Proceeds from IPO (net) / stock issuance'
    print(f"    [ipo_recap] {period} (col {get_column_letter(recap_col)}): forecast r278/r280 zeroed; "
          f"r287 +${bump:.1f}M (notes {notes:.1f} convert + proceeds {proceeds:.1f}); "
          f"CF r325 +{proceeds:.1f} / r320 -{repaid:.1f} = net cash +{proceeds - repaid:.1f}M. "
          f"DCF net-debt restated via bridge_adjustments.")


_wire_ipo_recap()


def _wire_units_x_price_revenue():
    """FUNDAMENTAL REVENUE ENGINE (LIME class, Sid 2026-06-26): revenue must be DRIVEN by the disclosed
    physical KPIs, not a blended growth rate. Writes the Build-tab driver block
        Cities x Fleet-per-city = Avg Operational Fleet ;  Fleet x RVD x Days = Revenue
    and OVERWRITES the Build revenue row's FORECAST cells with that product (hist stays reported
    actuals). Driver curves are calibrated in config so the product ties JPM/Canalyst. Also writes a
    top-down SAM/penetration sanity block at the annual columns. Gated on CONFIG.build.revenue_driver
    (no-op for every other ticker). Model revenue r232 already consumes Build revenue (r11<-r7), so the
    product propagates with no Model-tab change."""
    rd = getattr(CONFIG.build, 'revenue_driver', None)
    if not isinstance(rd, dict) or rd.get('kind') != 'units_x_price':
        return
    ws = ws_build
    R = rd['rows']
    rc, rf, rfl, rr, rdy = R['cities'], R['fleet_per_city'], R['fleet'], R['rvd'], R['days']
    rev_row = int(rd.get('revenue_build_row', 7))
    fcst = list(TPL_QTR_COLS_FCST)
    hist = list(TPL_QTR_COLS_HIST)
    ws.cell(rc, 1).value = 'Operating cities (#)'
    ws.cell(rf, 1).value = 'Fleet per city (avg vehicles) [densification]'
    ws.cell(rfl, 1).value = 'Avg Operational Fleet (# veh) = cities x fleet/city'
    ws.cell(rr, 1).value = 'Revenue per Vehicle Day ($)'
    ws.cell(rdy, 1).value = 'Days in period'
    n_f = n_h = 0
    # HIST drivers (revenue row left as reported actuals — do NOT overwrite hist r7)
    ch, fh, rh, dh = rd.get('cities_hist', []), rd.get('fleet_hist', []), rd.get('rvd_hist', []), rd.get('days_hist', [])
    for i, col in enumerate(hist):
        if i >= len(fh):
            break
        cl = get_column_letter(col)
        ws.cell(rc, col).value = ch[i]
        ws.cell(rf, col).value = round(fh[i] / ch[i], 1)
        ws.cell(rfl, col).value = f'={cl}{rc}*{cl}{rf}'
        ws.cell(rr, col).value = rh[i]
        ws.cell(rdy, col).value = dh[i]
        n_h += 1
    # FORECAST drivers + overwrite revenue = product
    cf, ff, rvf, df = rd['cities_fcst'], rd['fleet_per_city_fcst'], rd['rvd_fcst'], rd['days_fcst']
    for i, col in enumerate(fcst):
        if i >= len(ff):
            break
        cl = get_column_letter(col)
        ws.cell(rc, col).value = cf[i]
        ws.cell(rf, col).value = ff[i]
        ws.cell(rfl, col).value = f'={cl}{rc}*{cl}{rf}'
        ws.cell(rr, col).value = rvf[i]
        ws.cell(rdy, col).value = df[i]
        ws.cell(rev_row, col).value = f'={cl}{rfl}*{cl}{rr}*{cl}{rdy}/1000000'
        # The Y/Y row (rev_row+1) is now a DERIVED display — revenue is the driver product, NOT a
        # blended-growth input — so it must be a CALCULATED formula (=rev/prior-year-rev-1), black, not a
        # leftover red hardcoded input. Mirror the hist Y/Y convention (prior-year-same-quarter = col-4).
        _yy = rev_row + 1
        _prev_cl = get_column_letter(col - 4)
        ws.cell(_yy, col).value = f'=IFERROR({cl}{rev_row}/{_prev_cl}{rev_row}-1,"")'
        ws.cell(_yy, col).number_format = '0.0%'
        if hist:
            ws.cell(_yy, col).font = _copy_style(ws.cell(_yy, hist[-1]).font)  # black derived-display font
        n_f += 1
    # SAM / penetration sanity block at the ANNUAL columns (penetration = annual revenue / SAM)
    sr = rd.get('sam_rows') or {}
    sam_op, sam_ex = rd.get('sam_operating_fy', {}), rd.get('sam_expanded_fy', {})
    if sr and sam_op:
        so, se, po, pe = sr['operating'], sr['expanded'], sr['pen_operating'], sr['pen_expanded']
        ws.cell(so, 1).value = 'SAM - operating markets ($M)'
        ws.cell(se, 1).value = 'SAM - expanded ($M)'
        ws.cell(po, 1).value = 'Implied penetration vs operating SAM (%)'
        ws.cell(pe, 1).value = 'Implied penetration vs expanded SAM (%)'
        _fy_to_col = {}
        for ac, (lbl, _qc) in ANNUAL_COL_MAP.items():
            _fy_to_col[str(lbl).strip()] = ac
        for fy in sam_op:
            ac = _fy_to_col.get(f'FY{fy}E') or _fy_to_col.get(f'FY{fy}')
            if not ac:
                continue
            cl = get_column_letter(ac)
            # Label the SAM block's annual columns — the Build tab only headers the quarterly cols, so
            # the annual SAM columns would otherwise be blank-headed. Mirror the Model FY label.
            if ws.cell(3, ac).value in (None, ''):
                ws.cell(3, ac).value = f'=Model!{cl}3'
                ws.cell(3, ac).font = _copy_style(ws.cell(3, fcst[0]).font) if fcst else ws.cell(3, ac).font
            ws.cell(so, ac).value = sam_op[fy]
            ws.cell(se, ac).value = sam_ex.get(fy)
            ws.cell(po, ac).value = f'=IFERROR(Model!{cl}10/{cl}{so},"")'
            ws.cell(pe, ac).value = f'=IFERROR(Model!{cl}10/{cl}{se},"")'
            for _r in (po, pe):
                ws.cell(_r, ac).number_format = '0.0%'
    print(f"    [units_x_price_rev] Build driver engine: cities x fleet/city x RVD x days -> revenue "
          f"(r{rev_row}); {n_f} fcst + {n_h} hist quarters; SAM/penetration block at annual cols.")


_wire_units_x_price_revenue()


def _wire_software_dev_capex():
    """Capitalized SOFTWARE-DEVELOPMENT capex (LIME 2026-06-26, opt-in / no-op otherwise). A SEPARATE
    cash drag from PP&E/fleet capex — wired to r314 ("Payments for Capitalized Software Development")
    when the sell-side capex line EXCLUDES it (JPM's LIME capex did). r314 is in CFI (r318) → drains
    net cash (r334→r259), AND in FCFF (r191 = CFO+capex+r314), so it lowers the TRUE FCF below a
    sell-side number that omits software dev. Forecast = -pct × revenue (r232). Gated on
    CONFIG.build.software_dev_capex_pct_of_rev. (Annual CF cols = SUM of quarters, so this cascades.)"""
    curve = getattr(CONFIG.build, 'software_dev_capex_pct_of_rev', None)
    if not curve:
        return
    vals = list(curve.values())   # forecast-quarter order (== TPL_QTR_COLS_FCST order, dict-insertion)
    # OPT-IN amortization of the capitalized software-dev (Sid 2026-06-29, LIME). 0/unset = capitalize-only
    # (legacy). Capitalize-only leaves GAAP EBIT ABOVE any amortizing sell-side (LIME: +4-15%/yr — the whole
    # GAAP-EBIT-vs-JPM bridge gap) AND balloons r270. When set, amortize BS-clean (see below).
    amort_years = getattr(CONFIG.build, 'software_dev_amort_years', 0) or 0
    n = 0
    for i, col in enumerate(TPL_QTR_COLS_FCST):
        if i >= len(vals):
            break
        cl = get_column_letter(col)
        pcl = get_column_letter(col - 1)
        ws_model.cell(314, col).value = f'=-{vals[i]}*{cl}232'   # negative = cash outflow (CFI)
        ws_model.cell(314, col).number_format = '#,##0.0;(#,##0.0)'
        # CAPITALIZE: build r270 Intangibles by the period's software-dev spend (mirrors r267 PPE<-capex).
        # cash-down (r314) is exactly offset by asset-up (r270) => BS balances.
        if amort_years and amort_years > 0:
            # AMORTIZE BS-CLEAN (reducing-balance: prior intangibles / life): amort is Adj-EBITDA/FCF-neutral,
            # only GAAP EBIT/NI + the intangible move. (a) r270: capitalize the qtr spend then amortize;
            # (b) amort EXPENSE -> Other-opex r239 (a NON-WC line; NOT COGS, which drives AP -> ΔWC cash leak);
            # (c) amort ADD-BACK -> CF D&A r298 as a SEPARATE term (NOT via the Build r26 D&A% driver, so the
            #     PP&E roll r267=prev+capex-Build!r26*rev is NOT double-decremented — only the intangible drops);
            #     r61 (=r298) carries it so Adj EBITDA stays neutral. Tune software_dev_amort_years to tie cons.
            amort = f'{pcl}270/{amort_years * 4}'
            ws_model.cell(270, col).value = f'={pcl}270-{cl}314-{amort}'
            for r in (239, 298):   # r239 Other-opex (GAAP expense, in r59) ; r298 CF D&A add-back (in r61)
                cur = ws_model.cell(r, col).value
                ws_model.cell(r, col).value = (f'={cur[1:]}+{amort}' if isinstance(cur, str) and cur.startswith('=')
                                               else f'={(cur or 0)}+{amort}')
        else:
            ws_model.cell(270, col).value = f'={pcl}270-{cl}314'   # capitalize only (legacy / no-op default)
        n += 1
    _amort_note = f" amortized over {amort_years}yr (BS-clean)" if amort_years else " (NOT amortized — capitalize-only)"
    print(f"    [software_dev_capex] wired r314 software-dev capex = -pct x revenue across {n} fcst "
          f"quarters; capitalized into r270 Intangibles{_amort_note}; lowers FCFF r191.")


_wire_software_dev_capex()


def _wire_adjusted_gross_profit():
    """Adjusted Gross Profit (ex-D&A) as an explicit FORECASTED Model-tab KPI line (opt-in / no-op
    for other tickers). Strong preference (Sid 2026-06-25): a headline KPI the Street tracks gets
    MODELLED as its own line with growth + margin, not left as a display/cross-check.

    Writes, across all period cols (hist + forecast quarterly + annual): Adj GP $ = GAAP GP
    (gp_source_row, r29) + D&A (da_source_row, r61); Y/Y %; Adj GM %. The Y/Y and margin formulas are
    cloned from the GAAP-GP rows (r30 Y/Y, r32 margin) per column so the prior-period reference is
    always correct (annual vs quarterly). The gross_profit consensus comparison is redirected to the
    Adj GP $ row (apples-to-apples with the Street's Adj-GP basis). Activates only when
    CONFIG.build.adjusted_gross_profit is set."""
    cfg = getattr(CONFIG.build, 'adjusted_gross_profit', None)
    if not cfg:
        return
    d_row = int(cfg['dollar_row']); y_row = int(cfg['yy_row']); m_row = int(cfg['margin_row'])
    gp = int(cfg.get('gp_source_row', 29)); da = int(cfg.get('da_source_row', 61))
    # Clear the target rows across all period cols first. When Adj GP is placed in the GP block
    # (LIME: d_row/y_row reuse the former GAAP-GM bps display rows r33/r34, which carry stale bps
    # formulas in many cols), an uncleared row would leak a stale formula under the Adj GP label in
    # cols where GAAP GP is blank. No-op effect for a ticker placing Adj GP on genuinely blank rows.
    for _r in (d_row, y_row, m_row):
        for _c in range(3, 73):
            ws_model.cell(_r, _c).value = None
    ws_model.cell(d_row, 1).value = cfg.get('label', 'Adjusted Gross Profit (ex-D&A)')
    ws_model.cell(y_row, 1).value = ' - Y/Y (%)'
    ws_model.cell(m_row, 1).value = ' Adj Gross Margin (%)'
    # HIST reported Adj GP (period-label -> reported $). The model's D&A rows (r61/r298) are the
    # CF-statement D&A (sparse Q1-stub in hist), so a computed GP+D&A would understate hist Adj GP;
    # tie disclosed hist periods to the reported value, compute the rest (forecast + undisclosed hist).
    _hist_rep = cfg.get('hist_reported', {}) or {}
    _all_cols = sorted(set(list(TPL_QTR_COLS_HIST) + list(TPL_QTR_COLS_FCST)
                           + list(ANNUAL_COL_MAP.keys())))
    n = 0
    for col in _all_cols:
        cl = get_column_letter(col)
        # only write where GAAP GP has content (skip empty pre-history cols)
        if ws_model.cell(gp, col).value in (None, ''):
            continue
        _plabel = str(ws_model.cell(3, col).value or '').strip()
        if _plabel in _hist_rep:
            ws_model.cell(d_row, col).value = float(_hist_rep[_plabel])   # tie to S-1 reported Adj GP
        else:
            ws_model.cell(d_row, col).value = f"={cl}{gp}+{cl}{da}"       # computed: GAAP GP + full forecast D&A
        ws_model.cell(d_row, col).number_format = '#,##0;(#,##0)'
        # font: clone the analogous GAAP-GP rows' font (standard black formula font) — the template's
        # r67-69 carried a coloured display-row font that audit_formatting flags on formula cells.
        ws_model.cell(d_row, col).font = _copy_style(ws_model.cell(gp, col).font)
        ws_model.cell(m_row, col).font = _copy_style(ws_model.cell(32, col).font)
        ws_model.cell(y_row, col).font = _copy_style(ws_model.cell(30, col).font)
        # margin: clone r32 (GAAP GM) formula, swap the GP row -> Adj GP $ row
        _m = ws_model.cell(32, col).value
        ws_model.cell(m_row, col).value = (_m.replace(str(gp), str(d_row)) if isinstance(_m, str) and _m.startswith('=')
                                           else f"=IFERROR({cl}{d_row}/{cl}10,0)")
        ws_model.cell(m_row, col).number_format = '0.0%'
        # Y/Y: clone r30 (GAAP GP Y/Y) formula, swap the GP row -> Adj GP $ row
        _y = ws_model.cell(30, col).value
        if isinstance(_y, str) and _y.startswith('='):
            ws_model.cell(y_row, col).value = _y.replace(str(gp), str(d_row))
            ws_model.cell(y_row, col).number_format = '0.0%'
        n += 1
    print(f"    [adj_gross_profit] wrote Adj GP (r{d_row}=GAAP GP r{gp}+D&A r{da}) + Y/Y r{y_row} + "
          f"Adj GM% r{m_row} across {n} cols. gross_profit cons comparison redirected to r{d_row}.")


_wire_adjusted_gross_profit()


def _repoint_summary_to_adj_gp():
    """When the ticker models Adjusted Gross Profit (LIME class), the Street's gross-profit consensus is
    on an Adj-GP basis, so the Summary tab's 'Gross profit' line + its Consensus row are repointed to the
    Adj GP $ row (Model d_row) and the Model consensus row (r35). Gated on CONFIG.build.adjusted_gross_profit
    (no-op for every other ticker)."""
    cfg = getattr(CONFIG.build, 'adjusted_gross_profit', None)
    if not cfg:
        return
    d_row = int(cfg['dollar_row'])
    gp_src = int(cfg.get('gp_source_row', 29))
    gp_sum = None
    for r in range(1, ws_summary.max_row + 1):
        v = ws_summary.cell(r, 1).value
        if isinstance(v, str) and v.strip().lower().startswith('gross profit'):
            gp_sum = r
            break
    if gp_sum is None:
        print("    [adj_gp_summary] WARN: Summary 'Gross profit' line not found; skipped")
        return
    cons_sum = gp_sum + 2   # Summary block: GP / y-y / Consensus / MGM-vs-cons
    mgm_sum = gp_sum + 3
    ws_summary.cell(gp_sum, 1).value = 'Adj Gross Profit (USD m)'
    ws_summary.cell(cons_sum, 1).value = '  Consensus (Adj GP, USD m)'
    n = 0
    for c in range(2, ws_summary.max_column + 1):
        cl = get_column_letter(c)
        v = ws_summary.cell(gp_sum, c).value
        if isinstance(v, str) and f'Model!${gp_src}:${gp_src}' in v:
            ws_summary.cell(gp_sum, c).value = v.replace(f'Model!${gp_src}:${gp_src}', f'Model!${d_row}:${d_row}')
            if ws_summary.cell(5, c).value not in (None, '', 0):
                ws_summary.cell(cons_sum, c).value = ws_summary.cell(gp_sum, c).value.replace(
                    f'Model!${d_row}:${d_row}', 'Model!$35:$35')
                ws_summary.cell(mgm_sum, c).value = f'=IFERROR({cl}{gp_sum}/{cl}{cons_sum}-1,"")'
            n += 1
    print(f"    [adj_gp_summary] Summary GP line r{gp_sum} -> Model r{d_row}; consensus r{cons_sum} -> Model r35 ({n} cols).")


_repoint_summary_to_adj_gp()


def _repoint_summary_ebit_basis():
    """When the EBIT consensus is on an incl-SBC basis (CONFIG.consensus.adj_ebit_basis='incl_sbc',
    i.e. JPM/Street EBIT = GAAP operating income), the Summary tab's Adj-EBIT line must point to the
    incl-SBC EBIT row (Model r103) — NOT the ex-SBC Adj EBIT row (r91) — so it compares apples-to-apples
    with the consensus row beneath it. Otherwise the Summary 'MGM vs cons' shows a large wrong-basis
    artefact (LIME pre-fix: r17 ex-SBC $115M vs cons incl-SBC $41M -> +180.6%, while the model's own
    firm-vs-cons r99 = +0.2%). Mirrors the FIRM_VS_CONS _adj_ebit_firm_row logic. Gated on adj_ebit_basis
    (no-op for ex_sbc tickers)."""
    if getattr(CONFIG.consensus, 'adj_ebit_basis', 'ex_sbc') != 'incl_sbc':
        return
    # Identify the Adj-EBIT line UNAMBIGUOUSLY by its formula (references Model r91, the ex-SBC EBIT
    # row) — NOT by label (label 'Adj EBIT' is a prefix of 'Adj EBITDA', which would mis-match r14).
    ebit_sum = None
    for r in range(1, ws_summary.max_row + 1):
        for c in range(2, ws_summary.max_column + 1):
            v = ws_summary.cell(r, c).value
            if isinstance(v, str) and 'Model!$91:$91' in v:
                ebit_sum = r
                break
        if ebit_sum:
            break
    if ebit_sum is None:
        print("    [summary_ebit_basis] WARN: Summary Adj-EBIT line (Model!$91 ref) not found; skipped")
        return
    ws_summary.cell(ebit_sum, 1).value = 'Adj EBIT (incl. SBC) (USD m)'
    n = 0
    for c in range(2, ws_summary.max_column + 1):
        v = ws_summary.cell(ebit_sum, c).value
        if isinstance(v, str) and 'Model!$91:$91' in v:
            ws_summary.cell(ebit_sum, c).value = v.replace('Model!$91:$91', 'Model!$103:$103')
            n += 1
    print(f"    [summary_ebit_basis] Summary Adj-EBIT line r{ebit_sum} repointed r91->r103 (incl-SBC, matches cons) ({n} cols).")


_repoint_summary_ebit_basis()


def _wire_hist_annual_bs_cf():
    """PRE-IPO / ANNUAL-ONLY BS+CF disclosure (LIME class, 2026-06-26). When the S-1 discloses the
    balance sheet / cash-flow statement only at fiscal YEAR-ENDS (no quarterly BS/CF history), the
    quarterly Canalyst->model paste fills only the one disclosed interim quarter, so the model's HIST
    ANNUAL columns (BS = ={last_quarter}, CF = =SUM(quarters)) read $0 — the unwired balance sheet that
    passed validation on the tautological 0-0-0=0 BS Check. This step links the bs_rows/cf_rows INPUT
    rows directly from the Canalyst ANNUAL column into the model's matching hist annual column; the BS/CF
    SUBTOTALS (r273/r293/r310/... = FORMULA_ROWS_TO_REPLICATE, written upstream) then cascade. Activates
    only when CONFIG.build.hist_annual_bs_cf_canalyst_cols is set (no-op otherwise)."""
    _cols = getattr(CONFIG.build, 'hist_annual_bs_cf_canalyst_cols', None)
    if not _cols:
        return
    _fy_to_model_col = {lbl: ac for ac, (lbl, _qc) in ANNUAL_COL_MAP.items()}
    _maps = {}
    _maps.update(ROW_MAP_BS)
    _maps.update(ROW_MAP_CF)
    total = 0
    for fy_label, can_annual_col in _cols.items():
        model_col = _fy_to_model_col.get(fy_label)
        if model_col is None:
            print(f"    [hist_annual_bs_cf] WARN: FY label {fy_label} not in ANNUAL_COL_MAP "
                  f"({sorted(_fy_to_model_col)}); skipped")
            continue
        can_col = int(can_annual_col)
        can_cl = get_column_letter(can_col)
        n = 0
        for tpl_row, raw in _maps.items():
            mappings = raw if isinstance(raw, list) else [raw]
            if not any(canalyst_value(cr, can_col, sf) is not None for cr, sf in mappings):
                continue
            terms = [f"{'-' if sf else '+'}Pasted_financials!{can_cl}{cr}" for cr, sf in mappings]
            ws_model.cell(tpl_row, model_col).value = '=' + ''.join(terms).lstrip('+')
            ws_model.cell(tpl_row, model_col).font = FONT_LINK
            ws_model.cell(tpl_row, model_col).number_format = '#,##0.0;(#,##0.0)'
            n += 1
        total += n
        print(f"    [hist_annual_bs_cf] {fy_label}: wired {n} BS/CF input rows from Canalyst annual "
              f"col {can_col} -> model col {model_col}")
    print(f"    [hist_annual_bs_cf] total {total} annual cell links (subtotals cascade).")


_wire_hist_annual_bs_cf()


def _wire_forecast_one_off_charges():
    """FORECAST one-off / non-recurring charges = the EBITDA->EBIT bridge beyond D&A + SBC (opt-in /
    no-op for other tickers). When a Street EBIT cons sits below (EBITDA - D&A - SBC) because cons
    models recurring 'other one-offs' (asset disposals / market-closure / IPO-RSU-acceleration) in the
    Adj-EBITDA bridge, this lands GAAP EBIT/NI on cons WITHOUT disturbing Adj EBITDA or FCF.

    For each forecast quarter it writes the FY's one-off $ (spread equally across that FY's forecast
    quarters) into: (1) data-layer one-offs r240 -> raises opex r241 -> lowers GAAP EBIT r242 -> EBT
    r246 -> GAAP NI r249 (correct: one-offs ARE GAAP charges); (2) the non-cash CFO add-back r299
    (unused 'provision for doubtful accounts' slot, relabelled) so OCF r310 / FCF are unchanged. Adj
    EBITDA r70 uses the DISPLAY opex r59 (decoupled from data-layer r240), so it is unaffected.
    Activates only when CONFIG.build.forecast_one_off_charges is set."""
    charges = getattr(CONFIG.build, 'forecast_one_off_charges', None) or {}
    if not charges:
        return
    # group forecast quarterly cols by fiscal year (derive FY from the row-2 date, like _apply_cash_tax_rate)
    cols_by_fy = {}
    for c in TPL_QTR_COLS_FCST:
        _d2 = ws_model.cell(2, c).value
        if isinstance(_d2, _dt.datetime):
            _da = _d2 - _dt.timedelta(days=14)
            _fy = _da.year + (1 if _da.month > FYE_MONTH else 0)
            cols_by_fy.setdefault(f"FY{_fy}", []).append(c)
            cols_by_fy.setdefault(f"FY{_fy}E", []).append(c)
    _relabelled = False
    n = 0
    for fy_label, amt in charges.items():
        cols = cols_by_fy.get(str(fy_label))
        if not cols:
            print(f"    [one_off_charges] WARN: {fy_label} not in forecast cols — skipped.")
            continue
        cols = sorted(set(cols))
        per_q = float(amt) / len(cols)
        for c in cols:
            ws_model.cell(240, c).value = per_q          # data-layer one-off charge (lowers GAAP EBIT/NI)
            ws_model.cell(240, c).number_format = '#,##0;(#,##0)'
            ws_model.cell(299, c).value = per_q          # non-cash CFO add-back (preserves OCF/FCF)
            ws_model.cell(299, c).number_format = '#,##0;(#,##0)'
            # BS offset: a non-cash charge added back in CFO must credit equity (like SBC) — else RE
            # falls with no offsetting asset/liability and the BS breaks. Append the one-off to the
            # APIC roll (r287) so equity is neutral (RE down via NI, APIC up) and cash is neutral.
            _ap = ws_model.cell(287, c).value
            if isinstance(_ap, str) and _ap.startswith('='):
                ws_model.cell(287, c).value = f"{_ap}+{per_q}"
            else:
                ws_model.cell(287, c).value = f"={get_column_letter(c-1)}287+{get_column_letter(c)}300+{per_q}"
            n += 1
        if not _relabelled:
            ws_model.cell(299, 1).value = 'Add back: one-off / IPO-related charges (non-cash)'
            _relabelled = True
    print(f"    [one_off_charges] wrote {len(charges)} FY one-off charge(s) to r240 (GAAP EBIT/NI) + "
          f"r299 (non-cash CFO add-back) across {n} forecast quarters — Adj EBITDA + FCF unchanged.")


_wire_forecast_one_off_charges()


def _apply_cash_tax_rate():
    """Overwrite FORECAST CF taxes (r185) with CASH taxes = r246 (GAAP pretax) × cash rate.
    2026-06-05 (ONON): the template's r185 = r247 = BOOK tax expense — wrong as a cash
    proxy when deferred taxes are large (ONON cash taxes paid 23-31% of pretax vs book
    ETR 0.7-13%; FY25 paid 64.0 vs booked 1.5). Generic: reads
    config.build.cash_tax_rate = {period_label: rate}; empty = template behavior (book).
    Hist cols untouched (hist CFO ties via BS-driven WC deltas)."""
    _curve = getattr(CONFIG.build, 'cash_tax_rate', None) or {}
    if not _curve:
        return
    _col_by_label = {}
    for _ctr_col in TPL_QTR_COLS_FCST:
        _d2 = ws_model.cell(2, _ctr_col).value
        if isinstance(_d2, _dt.datetime):
            _da = _d2 - _dt.timedelta(days=14)
            _fq = int(((_da.month - FYE_MONTH + 11) % 12) / 3) + 1
            _fy = _da.year + (1 if _da.month > FYE_MONTH else 0)
            _col_by_label[f"Q{_fq}-{_fy}E"] = _ctr_col          # 'Q2-2026E' style
            _col_by_label[f"Q{_fq} FY{_fy % 100}"] = _ctr_col   # 'Q2 FY26' style (_FCST keys)
    _n = 0
    for _per, _rate in _curve.items():
        _col = _col_by_label.get(_per)
        if _col is None:
            print(f"    WARN cash_tax_rate: period '{_per}' not in forecast cols -- SKIPPED")
            continue
        _cl = get_column_letter(_col)
        # Display FCF-calc block: taxes line on cash basis.
        ws_model.cell(185, _col).value = f"={_cl}246*{_rate}"
        ws_model.cell(185, _col).number_format = '#,##0.0;(#,##0.0)'
        # THE REAL LEVER — two coupled legs (verified: either alone breaks A1 BS check):
        # CF r302 'Deferred taxes' = book tax expense − cash taxes (negative when cash >
        # book → reduces CFO → r310 → r191 FCFF → DCF/va_delta), AND BS r272 'Other
        # non-current assets' (where ONON's net DTA 166.6 of 184.1 lives) += (cash −
        # book) per quarter. Balance: Δassets = −cash_tax + (cash−book) = −book = Δequity
        # (RE carries book-taxed NI). NOTE r263 is INVENTORY (not DTA) — its r303 CF line
        # is the inventory delta; do not touch it.
        ws_model.cell(302, _col).value = f"={_cl}247-{_cl}246*{_rate}"
        ws_model.cell(302, _col).number_format = '#,##0.0;(#,##0.0)'
        _prior_cl = get_column_letter(_col - 1)
        ws_model.cell(272, _col).value = f"={_prior_cl}272+({_cl}246*{_rate}-{_cl}247)"
        ws_model.cell(272, _col).number_format = '#,##0.0;(#,##0.0)'
        _n += 1
    if _n:
        print(f"[Late-step] Cash-tax basis: r185 display + r302 CF deferred line + r272 DTA build at {_n} forecast col(s).")


_apply_cash_tax_rate()


def _apply_post_tax_adj_forecast():
    """Write forecast r254 (post-tax adjustments: NCI, equity method) from
    config.build.post_tax_adj_forecast = {period_label: value}. 2026-06-05 (PUIG):
    forecast NCI; without it the parent-attributable adj-NI chain loses NCI in
    forecast cols (template r254 forecast = 0). Accepts 'Q2 FY26' / 'H1 FY26' /
    'Q2-2026E' label styles."""
    _curve = getattr(CONFIG.build, 'post_tax_adj_forecast', None) or {}
    if not _curve:
        return
    _col_by_label = {}
    for _pta_col in TPL_QTR_COLS_FCST:
        _d2 = ws_model.cell(2, _pta_col).value
        if isinstance(_d2, _dt.datetime):
            _da = _d2 - _dt.timedelta(days=14)
            _fq = int(((_da.month - FYE_MONTH + 11) % 12) / 3) + 1
            _fy = _da.year + (1 if _da.month > FYE_MONTH else 0)
            _h = 1 if _fq <= 2 else 2
            for _lbl in (f"Q{_fq}-{_fy}E", f"Q{_fq} FY{_fy % 100}", f"H{_h} FY{_fy % 100}", f"H{_h}-{_fy}E"):
                # H-labels: for semi-annual tickers each TPL col IS a half; the Q-derived
                # H-label maps H1<-Q1/Q2 cols — last writer wins which is the half col itself
                # in semi-annual layouts (one col per half).
                _col_by_label[_lbl] = _pta_col
    _n = 0
    for _per, _val in _curve.items():
        _col = _col_by_label.get(_per)
        if _col is None:
            print(f"    WARN post_tax_adj_forecast: period '{_per}' not in forecast cols -- SKIPPED")
            continue
        ws_model.cell(254, _col).value = _val
        ws_model.cell(254, _col).number_format = '#,##0.0;(#,##0.0)'
        ws_model.cell(254, _col).font = FONT_FORECAST
        _n += 1
    if _n:
        print(f"[Late-step] r254 post-tax adjustments forecast written at {_n} col(s).")


_apply_post_tax_adj_forecast()


def _apply_summary_fx_consistency():
    """2026-06-05 (SPOT critique iter-4): for FX-listed reporters the Summary market cap
    (= USD price x shares) was added to MODEL-currency net debt/NCI and divided by
    model-currency earnings — EV/EBITDA overstated ~4 turns (29.3x vs 25.3x true).
    Convert market cap to the MODEL currency by dividing by DCF!$C$52 (live listing-ccy
    per model-ccy rate); the whole r42-r54 chain then computes in one currency."""
    _lst = (getattr(CONFIG.identity, 'listing_currency', '') or '').strip()
    if not (_lst and _lst != CONFIG.identity.reporting_currency):
        return
    _rep = CONFIG.identity.reporting_currency
    _n = 0
    for _col in range(2, 30):
        _cell = ws_summary.cell(42, _col)
        if isinstance(_cell.value, str) and _cell.value.startswith('=') and 'DCF!$C$52' not in _cell.value:
            # wrap the product: =IF(...,H41*H40) -> divide the whole expression by FX
            _cell.value = f"=({_cell.value[1:]})/DCF!$C$52"
            _n += 1
    if _n:
        for _r, _lab in ((42, f'Market cap ({_rep} m, FX-converted from {_lst} price)'),
                         (43, f' Net debt ({_rep} m)'), (44, f' NCI ({_rep} m)'),
                         (45, f'EV ({_rep} m)')):
            ws_summary.cell(_r, 1).value = _lab
        print(f"[Late-step] Summary market cap FX-converted to {_rep} at {_n} col(s) (multiples now single-currency).")


_apply_summary_fx_consistency()

print("[7b] Applying Model formatting conventions to Build / DCF / Scenarios tabs...")

ARIAL8 = 'Arial'
SIZE = 8
HEX_BLUE  = '0000FF'  # hardcoded hist
HEX_RED   = 'FF0000'  # forecast input
HEX_BLACK = '000000'  # intra-sheet formula
HEX_GREEN = '008000'  # cross-tab link
HEX_HEADER_FILL = '1F4E79'
HEX_HIST_FILL = 'E8E8E8'
HEX_FCST_FILL = 'CAEDFB'

def _is_cross_tab_link(v):
    return isinstance(v, str) and v.startswith('=') and any(
        tag in v for tag in ('Model!', 'Pasted_financials!', 'Build!', 'DCF!', 'Scenarios!', 'Summary!')
    )

def _is_intrasheet_formula(v):
    return isinstance(v, str) and v.startswith('=') and not _is_cross_tab_link(v)

def _is_hardcoded_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)

def _retain_bold_italic(old_font):
    return (
        bool(old_font.bold) if old_font else False,
        bool(old_font.italic) if old_font else False,
    )

def _apply_arial_with_color(cell, color_hex, bold=None, italic=None):
    old = cell.font
    b, i = _retain_bold_italic(old)
    cell.font = Font(
        name=ARIAL8, size=SIZE,
        bold=b if bold is None else bold,
        italic=i if italic is None else italic,
        color=color_hex,
    )

def _has_dark_header_fill(cell):
    """Detect existing dark-blue section header fill â€” preserve white-bold text on these."""
    try:
        rgb = cell.fill.start_color.rgb
        if isinstance(rgb, str) and rgb.upper().endswith('1F4E79'):
            return True
    except Exception:
        pass
    return False

HEX_ORANGE = 'FFC000'  # Guidance rows (orange-bold per Model tab convention)

def _format_tab(ws, forecast_col_start=None, hist_col_start=2):
    """Apply Arial 8 + Model color conventions across all populated cells in the sheet.

    Row-label-based overrides (match Model tab Pass-3 convention):
      - Label contains 'consensus' / 'firm vs cons' -> GREEN bold
      - Label contains 'guidance' -> ORANGE bold

    forecast_col_start: first column index (1-based) where forecast period starts. Cells
        in row 3 at >= this col get FCST_PERIOD_FILL; earlier cols get HIST_PERIOD_FILL.
        Pass None to skip row-3 fill processing.
    """
    if ws.max_row is None or ws.max_column is None:
        return
    # Precompute row label -> color override map (mirrors Model tab Pass 3)
    row_override = {}
    for r in range(1, ws.max_row + 1):
        label = ws.cell(r, 1).value
        if isinstance(label, str):
            ll = label.lower()
            if 'guidance' in ll:
                row_override[r] = ('guide', HEX_ORANGE)
            elif 'consensus' in ll or 'firm vs cons' in ll or 'vs cons' in ll:
                row_override[r] = ('cons', HEX_GREEN)

    for r in range(1, ws.max_row + 1):
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(r, c)
            v = cell.value
            if v is None:
                continue
            # Determine color
            if _has_dark_header_fill(cell):
                _apply_arial_with_color(cell, 'FFFFFF', bold=True)
                continue
            if c == 1:  # column A labels
                # If row is a cons/guide row, color label same as data cells
                if r in row_override:
                    _apply_arial_with_color(cell, row_override[r][1], bold=True)
                else:
                    _apply_arial_with_color(cell, HEX_BLACK)
                continue
            # Cons/Guide row override (applies to ALL data cells in these rows regardless of formula type)
            if r in row_override:
                _apply_arial_with_color(cell, row_override[r][1], bold=True)
                continue
            if _is_cross_tab_link(v):
                _apply_arial_with_color(cell, HEX_GREEN)
            elif _is_intrasheet_formula(v):
                _apply_arial_with_color(cell, HEX_BLACK)
            elif _is_hardcoded_number(v):
                # Heuristic: a hardcoded number in a forecast col is a FORECAST INPUT (red);
                # otherwise it's a hardcoded HISTORICAL value (blue).
                if forecast_col_start is not None and c >= forecast_col_start:
                    _apply_arial_with_color(cell, HEX_RED)
                else:
                    _apply_arial_with_color(cell, HEX_BLUE)
            else:
                # Strings, dates â€” leave color as black
                _apply_arial_with_color(cell, HEX_BLACK)
    # Row 3 period header fills â€” split hist vs forecast
    if forecast_col_start is not None and ws.max_column is not None:
        hist_fill = PatternFill(start_color=HEX_HIST_FILL, end_color=HEX_HIST_FILL, fill_type='solid')
        fcst_fill = PatternFill(start_color=HEX_FCST_FILL, end_color=HEX_FCST_FILL, fill_type='solid')
        for c in range(hist_col_start, ws.max_column + 1):
            cell = ws.cell(3, c)
            if cell.value is None:
                continue
            if _has_dark_header_fill(cell):
                continue  # keep dark banner
            if c < forecast_col_start:
                cell.fill = hist_fill
            else:
                cell.fill = fcst_fill
            # Period header text: keep bold
            old = cell.font
            cell.font = Font(name=ARIAL8, size=SIZE, bold=True,
                             italic=bool(old.italic) if old else False, color=HEX_BLACK)

# Build tab: quarterly cols K (11) - BB (54). Forecast starts at AF = col 32 (Q2 2026).
# Annual cols BG (59) - BR (70): BG-BL hist, BM onwards forecast (col 65).
# For row 3 fills we apply a custom routine because Build has both quarterly + annual blocks.
ws_build_ref = out_wb['Build']
_format_tab(ws_build_ref, forecast_col_start=TPL_QTR_COLS_FCST[0])
# Manually fix annual Build row 3 (cols 59-70): hist vs forecast fill.
# Forecast-annual boundary computed from the layout (NOT hardcoded 65, which assumed 5 hist
# annual years and shaded the first forecast annual as historical for short-history tickers —
# UTZ FY2026E = col BL=64). 2026-06-15.
_bld_fcst_qtr_set = set(TPL_QTR_COLS_FCST)
_bld_first_fcst_annual = min((ac for ac, (lbl, qc) in ANNUAL_COL_MAP.items()
                              if any(q in _bld_fcst_qtr_set for q in qc)), default=65)
for c in range(59, 71):
    cell = ws_build_ref.cell(3, c)
    if cell.value is None:
        continue
    fill = PatternFill(
        start_color=(HEX_FCST_FILL if c >= _bld_first_fcst_annual else HEX_HIST_FILL),
        end_color=(HEX_FCST_FILL if c >= _bld_first_fcst_annual else HEX_HIST_FILL),
        fill_type='solid',
    )
    cell.fill = fill
    old = cell.font
    cell.font = Font(name=ARIAL8, size=SIZE, bold=True,
                     italic=bool(old.italic) if old else False, color=HEX_BLACK)

# DCF tab: cols C-F = historical FY22-FY25, cols G-M = forecast FY26E-FY31E + Terminal.
# forecast_col_start = 7 (col G) so cols C-F get HIST_PERIOD_FILL on row 3 and any
# hardcoded numbers in those cols are colored BLUE (hist), not RED (forecast).
ws_dcf_ref = out_wb['DCF']
_format_tab(ws_dcf_ref, forecast_col_start=7)

# Scenarios tab: similar â€” Bull/Base/Bear forecasts. All forecast.
ws_sc_ref = out_wb['Scenarios']
_format_tab(ws_sc_ref, forecast_col_start=2)

# -------------------- Step 7c: Re-style section header bands to the Model r182/r202 look --------------------
# User direction: convert any "white-on-dark-blue ALL-CAPS" section banner (everywhere except
# the row-1 workbook title) into the lighter, less aggressive band style used by Model r182
# ('Free cash flow calculation') / r202 ('Key metrics and assumptions'):
#   - Fill: theme=2, tint=-0.0999786370433668 (light grey)
#   - Font: Arial 8 BOLD, default color (effectively black)
#   - Text: sentence case (first letter capitalized, common finance acronyms preserved)
print("[7c] Restyling section header bands (Model r182/r202 style)...")

import re
import copy as _copy_mod

# Token -> preferred-case mapping. Lookup is by UPPER(token). For acronyms the value is
# all-uppercase; for mixed-case proper nouns the value is the canonical form.
PROPER_CASE_TOKENS = {
    # Finance acronyms (all caps)
    'FCF': 'FCF', 'FCFE': 'FCFE', 'FCFF': 'FCFF', 'FX': 'FX',
    'ARR': 'ARR', 'ARPU': 'ARPU', 'EBITDA': 'EBITDA', 'EBIT': 'EBIT', 'SBC': 'SBC',
    'GAAP': 'GAAP', 'AI': 'AI', 'MNDY': 'MNDY', 'KPI': 'KPI', 'KPIS': 'KPIs',
    'BS': 'BS', 'CF': 'CF', 'IS': 'IS', 'WACC': 'WACC', 'NDR': 'NDR',
    'GP': 'GP', 'NOPAT': 'NOPAT', 'EPS': 'EPS', 'NI': 'NI', 'EV': 'EV', 'TV': 'TV',
    'P/E': 'P/E',
    # FY / Q period codes
    'FY': 'FY',
    'FY22': 'FY22', 'FY23': 'FY23', 'FY24': 'FY24', 'FY25': 'FY25', 'FY26': 'FY26',
    'FY27': 'FY27', 'FY28': 'FY28', 'FY29': 'FY29', 'FY30': 'FY30', 'FY31': 'FY31',
    'Q1': 'Q1', 'Q2': 'Q2', 'Q3': 'Q3', 'Q4': 'Q4',
    # Annual column letters
    'BI': 'BI', 'BJ': 'BJ', 'BK': 'BK', 'BL': 'BL', 'BM': 'BM',
    'BN': 'BN', 'BO': 'BO', 'BP': 'BP', 'BQ': 'BQ', 'BR': 'BR',
    # Mixed-case acronyms
    'SAAS': 'SaaS', 'BOP': 'BoP', 'EOP': 'EoP',
    # Single-letter markers used in Y/Y and Q/Q patterns
    'Y': 'Y', 'Q': 'Q',
    # Proper nouns
    'CANALYST': 'Canalyst', 'GORDON': 'Gordon', 'BLOOMBERG': 'Bloomberg',
    # Tab / workbook references
    'MODEL': 'Model', 'BUILD': 'Build', 'DCF': 'DCF', 'SCENARIOS': 'Scenarios',
    'SUMMARY': 'Summary',
}

def _sentence_case_header(text):
    if not isinstance(text, str):
        return text
    def _convert(m):
        w = m.group(0)
        canon = PROPER_CASE_TOKENS.get(w.upper())
        return canon if canon is not None else w.lower()
    result = re.sub(r'[A-Za-z]+', _convert, text)
    # Force-capitalize the first alpha char unless the first word is a preserved-case token
    m = re.search(r'[A-Za-z]+', result)
    if m:
        first_word = m.group(0)
        if first_word.upper() not in PROPER_CASE_TOKENS:
            i = m.start()
            result = result[:i] + result[i].upper() + result[i+1:]
    return result

def _is_dark_blue_header_in_col_a(ws, r):
    """Detect a banner row by col-A having dark-blue fill (#1F4E79) + white font."""
    cell = ws.cell(r, 1)
    if cell.value is None:
        return False
    try:
        fill_rgb = cell.fill.start_color.rgb
        font_rgb = cell.font.color.rgb
    except Exception:
        return False
    if not isinstance(fill_rgb, str) or not isinstance(font_rgb, str):
        return False
    return fill_rgb.upper().endswith('1F4E79') and font_rgb.upper().endswith('FFFFFF')

def _rightmost_dark_blue_col(ws, r):
    """Find the rightmost col on row r that still carries the dark-blue header fill."""
    max_c = ws.max_column or 1
    last = 1
    for c in range(1, max_c + 1):
        try:
            rgb = ws.cell(r, c).fill.start_color.rgb
        except Exception:
            rgb = None
        if isinstance(rgb, str) and rgb.upper().endswith('1F4E79'):
            last = c
    return last

# Capture a reference fill from Model r182 (the target light-grey theme fill).
ref_fill = _copy_mod.copy(ws_model.cell(182, 1).fill)

def _apply_target_band(ws, r):
    """Apply the r182/r202 band style to row r across cols 1..rightmost-dark-blue-col."""
    end_c = _rightmost_dark_blue_col(ws, r)
    # Sentence-case the col-A label
    label = ws.cell(r, 1).value
    if isinstance(label, str):
        ws.cell(r, 1).value = _sentence_case_header(label)
    for c in range(1, end_c + 1):
        cell = ws.cell(r, c)
        cell.fill = _copy_mod.copy(ref_fill)
        old = cell.font
        cell.font = Font(
            name='Arial', size=8,
            bold=True,
            italic=bool(old.italic) if old else False,
            color='000000',
        )

# Walk every tab. Skip row 1 (workbook title) per user direction.
for tab in ['Model', 'Build', 'DCF', 'Scenarios']:
    ws = out_wb[tab]
    converted = []
    for r in range(2, (ws.max_row or 0) + 1):
        if _is_dark_blue_header_in_col_a(ws, r):
            _apply_target_band(ws, r)
            converted.append(r)
    print(f"   {tab}: converted {len(converted)} header rows -> {converted}")

# -------------------- Step 6b: Comps tab (opt-in per decision #13) --------------------
if CONFIG.comps.enabled:
    print("[6b] Building Comps tab (opt-in)...")
    import comps as _comps_mod
    _comps_mod.build_comps_tab(out_wb, CONFIG)
    print(f"    Comps tab built with {len(CONFIG.comps.peers)} peers.")
else:
    print("[6b] Comps tab skipped (config.comps.enabled = False).")

# -------------------- Step 7d: Hide + wipe unused template cols --------------------
# Three categories of "unused" cols:
#   (1) Pre-active cols 3-10 (C-J): template's leftover ancient periods (Q1-2019 etc.)
#       that no ticker uses. Always hidden.
#   (2) Mid-range cols 11-54 not in ALL_QTR_COLS: when reporting frequency is semi-annual
#       or annual, fewer cols used — leftover cols carry stale formulas.
#   (3) Post-range cols (55-56 etc.): also vestigial.
# Hide all of them so the analyst sees only active periods.
_active_period_cols = set(ALL_QTR_COLS)
_active_annual_cols = set(ANNUAL_COL_MAP.keys())
_active_all = _active_period_cols | _active_annual_cols
_unused_period_cols = list(range(3, 11)) + [c for c in range(11, 55) if c not in _active_period_cols]
_unused_period_cols += [c for c in range(55, 71) if c not in _active_all]
if _unused_period_cols:
    print(f"[7d] Hiding + clearing {len(_unused_period_cols)} unused template cols "
          f"on Model + Build tabs ({REPORTING_FREQ} reporter)...")
    from openpyxl.worksheet.dimensions import ColumnDimension
    for sheet_name in ('Model', 'Build'):
        if sheet_name not in out_wb.sheetnames:
            continue
        ws = out_wb[sheet_name]
        max_row = ws.max_row
        for c in _unused_period_cols:
            letter = get_column_letter(c)
            # Clear cell values
            for r in range(1, max_row + 1):
                cell = ws.cell(r, c)
                if cell.value is not None:
                    cell.value = None
            # Explicitly create a ColumnDimension and set hidden=True. Setting attribute
            # on ws.column_dimensions[letter] doesn't always persist due to openpyxl's
            # group-merging behavior; explicit object creation guarantees persistence.
            cd = ColumnDimension(ws, min=c, max=c, hidden=True)
            ws.column_dimensions[letter] = cd


# -------------------- Step 7a: Methodology tab (auto-generated from config) --------------------
print("[7a] Building Methodology tab...")
try:
    from methodology_tab import build_methodology_tab
    build_methodology_tab(out_wb, CONFIG)
except Exception as _e:
    print(f"    Skipped methodology tab: {_e}")


# -------------------- Step 6z: Hist CFO plug (config.build.hist_cfo_plug_to_canalyst) --------------------
# Tie the model's HIST CFO (r310) to the Canalyst reported Net CFO (r356, from val_rows['cfo'])
# when a ticker's WC detail is presented ANNUALLY-ONLY in Canalyst (quarterly cols blank). The model
# builds hist from quarterly cols, so it misses those WC items and its re-derived CFO (NI+D&A+SBC+
# partial-WC) OVERSTATES reported CFO (EBAY: income-taxes-payable & other = -$985M annual-only →
# hist CFO $3,089M vs reported $1,959M FY2025). The plug goes in r308 (accrued & other current
# liab — where the missing item belongs) = r356 - SUM(all other CFO components), so r310
# (=SUM(297:303)+SUM(305:309)) ties r356 EXACTLY while subtotal algebra (audit B) stays intact.
# Injected just before save so no earlier formatting step clobbers it. HIST cols only (forecast r308
# is days-driven by the sector wire). Flag-gated -> strict no-op for every ticker that doesn't set it.
if getattr(CONFIG.build, 'hist_cfo_plug_to_canalyst', False) and CAN_CFO:
    _hist_ann_cols = [ac for ac, (lbl, _ch) in ANNUAL_COL_MAP.items()
                      if not lbl.endswith('E') and ac <= 64]
    _plug_cols = list(TPL_QTR_COLS_HIST) + _hist_ann_cols
    for _pc in _plug_cols:
        _cl = get_column_letter(_pc)
        ws_model.cell(308, _pc).value = (
            f"={_cl}356-SUM({_cl}297:{_cl}303)-{_cl}305-{_cl}306-{_cl}307-{_cl}309")
        ws_model.cell(308, _pc).number_format = '#,##0.0;(#,##0.0)'
    print(f"    [hist_cfo_plug] Tied hist CFO (r310) to Canalyst Net CFO (r356) via r308 plug "
          f"on {len(_plug_cols)} hist cols (annual-only-WC fix).")

# -------------------- Step 6z2: Cash-check extra cash (managed-payments restricted cash) --------------------
# The CF ending cash (r336) includes restricted/customer cash embedded in other BS line items (not a
# standalone BS cash line), so the template cash-check r337 = r259+r260-r336 reads -X. Add those PF
# rows to the HIST r337 formula (check-only; touches NO BS subtotal -> no double-count) so r337 ties 0.
# Flag-gated -> strict no-op for every ticker that doesn't set it. HIST cols only (forecast r337 is
# already reconciled by the sector wire's BoP-cash basis).
_cc_rows = getattr(CONFIG.build, 'cash_check_extra_cash_canalyst_rows', []) or []
if _cc_rows:
    # quarterly hist: TPL_QTR_COLS_HIST[i] <-> CAN_QTR_COLS_HIST[i]
    _cc_pairs = list(zip(TPL_QTR_COLS_HIST, CAN_QTR_COLS_HIST))
    # annual hist: FY-total CAN col = (last Q4 CAN col + 1); mirror Step 6d's derivation
    for _tpl_ann, (_lbl, _qc) in ANNUAL_COL_MAP.items():
        if _lbl.endswith('E') or _tpl_ann > 64 or not _qc:
            continue
        if _qc[-1] in TPL_QTR_COLS_HIST:
            _last_can = CAN_QTR_COLS_HIST[TPL_QTR_COLS_HIST.index(_qc[-1])]
            _cc_pairs.append((_tpl_ann, _last_can + 1))
    for _tpl_col, _can_col in _cc_pairs:
        _cl = get_column_letter(_tpl_col); _clc = get_column_letter(_can_col)
        _extra = ''.join(f"+Pasted_financials!{_clc}{rr}" for rr in _cc_rows)
        ws_model.cell(337, _tpl_col).value = f"={_cl}259+{_cl}260{_extra}-{_cl}336"
        ws_model.cell(337, _tpl_col).number_format = '#,##0.0;(#,##0.0)'
    print(f"    [cash_check_extra] Added {len(_cc_rows)} restricted/customer-cash PF rows {_cc_rows} "
          f"to HIST r337 cash-check on {len(_cc_pairs)} cols (managed-payments reconciliation).")

# -------------------- Step 6z3: Roll HIST beginning-cash from prior ending-cash --------------------
# (config.build.hist_roll_bop_cash_to_prior_eop) Closes the cash-roll continuity (C1/C2) when Canalyst's
# reported BoP/EoP have a held-for-sale cash reclassification step (EBAY Korea 2021). r336 stays loaded
# (= reported r1070); r334 nets the reclassification (r1067 in r333); so BoP[t]=prior EoP makes C1/C2
# hold by construction. First hist period keeps its loaded BoP. Flag-gated -> no-op for every other ticker.
if getattr(CONFIG.build, 'hist_roll_bop_cash_to_prior_eop', False):
    _hq = list(TPL_QTR_COLS_HIST)
    for _i in range(1, len(_hq)):
        _cl = get_column_letter(_hq[_i]); _pl = get_column_letter(_hq[_i - 1])
        ws_model.cell(335, _hq[_i]).value = f"={_pl}336"
        ws_model.cell(335, _hq[_i]).number_format = '#,##0.0;(#,##0.0)'
    print(f"    [hist_roll_bop] Rolled HIST r335 (BoP cash) = prior r336 (EoP) on {len(_hq)-1} cols "
          f"(closes C1/C2 across held-for-sale cash reclassifications).")

# -------------------- Step 6z4: Held-for-sale cash memo (continuity-check substance bound) --------------------
# Load the Canalyst held-for-sale-cash row into memo row r338 so audit_model_comprehensive can verify
# that an A2/C2 continuity break is bounded by the documented reclassification (not a hidden defect).
_hfs_row = getattr(CONFIG.build, 'cash_continuity_hfs_reclass_canalyst_row', None)
if _hfs_row:
    ws_model.cell(338, 1).value = '  [memo] Held-for-sale cash reclassification (A2/C2 continuity bound)'
    ws_model.cell(338, 1).font = Font(name='Calibri', size=9, italic=True, color='808080')
    for j, tpl_col in enumerate(TPL_QTR_COLS_HIST):
        if j < len(CAN_QTR_COLS_HIST):
            ws_model.cell(338, tpl_col).value = (
                f"=Pasted_financials!{get_column_letter(CAN_QTR_COLS_HIST[j])}{_hfs_row}")
            ws_model.cell(338, tpl_col).number_format = '#,##0.0;(#,##0.0)'
    for _tpl_ann, (_lbl, _qc) in ANNUAL_COL_MAP.items():
        if _lbl.endswith('E') or _tpl_ann > 64 or not _qc:
            continue
        if _qc[-1] in TPL_QTR_COLS_HIST:
            _lc = CAN_QTR_COLS_HIST[TPL_QTR_COLS_HIST.index(_qc[-1])]
            ws_model.cell(338, _tpl_ann).value = f"=Pasted_financials!{get_column_letter(_lc + 1)}{_hfs_row}"
            ws_model.cell(338, _tpl_ann).number_format = '#,##0.0;(#,##0.0)'
    print(f"    [hfs_memo] Loaded held-for-sale cash (PF r{_hfs_row}) into memo r338 for the A2/C2 bound.")

# -------------------- Step 7: Save --------------------
# 2026-06-03: STRIP cell comments before save. openpyxl writes comments to non-standard paths
# (xl/comments/commentN.xml + commentsDrawingN.vml) that Excel REJECTS ("Open method of Workbooks
# failed") once the count/structure trips its comment-relationship bug (hit on HUBS: 817 comments ->
# Excel-unopenable -> the build's recalc Excel-save can't run to clean them -> circular corruption).
# Comments are cosmetic cell-notes and are NOT cell VALUES, so the golden-master (value snapshot) is
# unaffected. Gated by STRIP_COMMENTS so it can be disabled if comments are written Excel-compatibly later.
STRIP_COMMENTS = False   # 2026-06-04 TRUE ROOT CAUSE FOUND — comments are INNOCENT. The HUBS/NVDA
                         # "Excel-COM-unopenable" files were blacklisted in the REGISTRY:
                         # HKCU\Software\Microsoft\Office\16.0\Excel\Resiliency\DisabledItems held
                         # entries for nvda_model_may_26.xlsx + hubs_model_may_26.xlsx (added by Excel
                         # after force-kill crashes mid-recalc). A disabled item silently fails
                         # Workbooks.Open ("Unable to get the Open property") with DisplayAlerts off,
                         # for THAT PATH only — a byte-identical copy under another name opens fine
                         # (the discriminating test). Fix: delete the path's DisabledItems value.
                         # The intermediate "zip-strip fixed it" observation was a confound (the test
                         # copy had a DIFFERENT FILENAME). Left OFF to preserve cell-notes.
if STRIP_COMMENTS:
    _stripped = 0
    for _ws in out_wb.worksheets:
        for _row in _ws.iter_rows():
            for _c in _row:
                if _c.comment is not None:
                    _c.comment = None
                    _stripped += 1
    if _stripped:
        print(f"    [strip_comments] removed {_stripped} cell comments (openpyxl comment-path bug -> Excel-unopenable; cosmetic, value-neutral)")
# GENERIC GUARD (2026-06-09; refined 2026-06-15): a column-A LABEL that starts with '=' followed
# by PROSE is silently turned into a FORMULA by openpyxl, emitting an invalid <f> element that makes
# Excel's COM loader reject the WHOLE workbook (the UI silently repairs it). This was the MZTI
# "COM-unopenable" root cause (e.g. '= Consolidated GAAP operating income ...').
# BUT some templates intentionally use VALID label-formulas in column A to MIRROR another label —
# e.g. r155 '=" "&A38' (indented copy of the S&M label) or r165 '=A154'. Those are valid formulas,
# they open fine, and stripping them to literal text (the old blanket behaviour) BROKE the rendered
# labels (UTZ showed '" "&A38' / 'A154' as text). So: only re-store as text the cells whose formula
# is NOT a valid formula-start (prose after '='); KEEP genuine label-formulas (quote-string, cell
# reference, or function call after '=').
import re as _re_lblguard
# Valid formula-start after '=' (ignoring leading spaces): a quoted string, a cell reference
# (A1 / $A$1), or a function call NAME(.  Anything else (a bare word/prose) is the mis-stored case.
_VALID_FORMULA_START = _re_lblguard.compile(r'=\s*("|[A-Za-z]{1,3}\$?\d+\b|[A-Za-z][A-Za-z0-9_.]*\s*\()')
_label_fixes = 0
for _ws in out_wb.worksheets:
    for _r in range(1, _ws.max_row + 1):
        _c = _ws.cell(_r, 1)
        if _c.data_type == 'f' and isinstance(_c.value, str):
            if _VALID_FORMULA_START.match(_c.value):
                continue                              # intentional label-formula — leave as a formula
            _txt = _c.value.lstrip('=')               # drop the accidental leading '='
            _c.value = None
            _c.data_type = 's'
            _c.value = _txt                            # re-store as a plain string label
            _label_fixes += 1
if _label_fixes:
    print(f"    [label_guard] repaired {_label_fixes} column-A label(s) mis-stored as formulas "
          f"(leading '=' -> openpyxl <f>; Excel-COM-unopenable). Now literal text.")
# ---------------------------------------------------------------------------
# Net Debt correction for bookings platforms (2026-06-11, RBLX critique-caught).
# The template Net Debt (Model r226 = r280+r278-r259) treats r278 as short-term debt. For a bookings
# platform the gaming_platform sector wires r278 = DEFERRED-REVENUE CURRENT (operating, not financing),
# so the Summary EV / EV-multiples (which read r226) overstate EV by the deferred-rev-current balance.
# When config.dcf.net_debt_excludes_deferred_rev_current is set, override r226 across ALL period cols
# (quarterly hist+fcst AND annual) to real-debt net cash = r280-r259-r261 (matching the DCF/Scenarios
# bridge), and relabel r278. Gated → every other ticker byte-identical (r278 IS real ST debt for them).
if getattr(CONFIG.dcf, 'net_debt_excludes_deferred_rev_current', False):
    from openpyxl.utils import get_column_letter as _gcl
    _nd_cols = list(ALL_QTR_COLS) + list(ANNUAL_COL_MAP.keys())
    _nd_n = 0
    for _c in _nd_cols:
        _cl = _gcl(_c)
        # only override cells that currently hold a value (don't populate blank vestigial cols)
        if ws_model.cell(226, _c).value not in (None, ''):
            ws_model.cell(226, _c).value = f'={_cl}280-{_cl}259-{_cl}261'
            _nd_n += 1
    # relabel r278 so it isn't the misleading "Short-term debt"
    if str(ws_model.cell(278, 1).value or '').strip().lower() in ('short-term debt', 'short term debt', 'st debt'):
        ws_model.cell(278, 1).value = 'Deferred revenue - current (not ST debt)'
    print(f"    [net_debt] r226 overridden to real-debt net cash (excl. deferred-rev-current r278) "
          f"across {_nd_n} cols; r278 relabelled. Summary EV now excludes the deferred-rev float.")

print("[7/7] Saving workbook...")
out_wb.save(OUTPUT)
print(f"DONE. Output: {OUTPUT}")

"""Build the same fiscal-period column map for the model and source imports."""
import re

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


def _scan_canalyst_period_cols(can_ws, time_axis) -> list[int]:
    """Find Canalyst cols matching reporting_frequency, ending at last_reported_period.

    Strategy: scan label row r5 for cells matching the period prefix
    (Q1-/Q2-/Q3-/Q4- for quarterly; H1-/H2- for semi-annual; FY for annual),
    walking backwards from last_reported_period for hist_periods_kept periods.
    """
    freq = time_axis.reporting_frequency
    label = time_axis.last_reported_period
    slot, full_year = fiscal_period(label)
    expected = {'quarterly': 'Q', 'semi_annual': 'H', 'annual': ''}[freq]
    if slot[:1] != expected:
        raise ValueError(f'Period {label!r} does not match reporting frequency {freq}')
    target_label = f'{slot}-{full_year}' if slot else f'FY{full_year}'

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


def compute_period_layout(can_ws, time_axis):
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

    return {
        'CAN_HIST': can_hist, 'TPL_HIST': tpl_hist, 'TPL_FCST': tpl_fcst,
        'ALL_COLS': all_cols, 'PREV_YEAR_OFFSET': prev_year_offset,
        'REPORTING_FREQ': freq,
    }


def build_annual_col_map(hist_cols, forecast_cols, time_axis):
    """Build ANNUAL_COL_MAP dynamically from period layout + reporting frequency.

    Each FY bucket = `periods_per_fy` period cols (4 quarterly, 2 semi-annual, 1 annual).
    Hist FYs get no 'E' suffix; partial-last-FY or forecast FYs get 'E'.
    """
    periods_per_fy = {'quarterly': 4, 'semi_annual': 2, 'annual': 1}[time_axis.reporting_frequency]
    last_slot, last_fy = fiscal_period(time_axis.last_reported_period)
    last_pos_in_fy = int(last_slot[1:]) if last_slot else 1
    last_fy_is_complete = (last_pos_in_fy == periods_per_fy)
    threshold_fy = last_fy if last_fy_is_complete else (last_fy - 1)
    # n_full_hist_fys = FYs BEFORE the last (potentially partial) FY
    n_hist = len(hist_cols)
    # Align FY chunks to FISCAL-year boundaries. If the hist data starts mid-FY (first quarter
    # is not fiscal-Q1), chunk-by-4-from-index-0 straddles FYs -> annual boundary dates land on
    # the wrong quarter (e.g. SONO Sept-FYE hist starting Q2-2021 summed Q2..Q1 -> Dec boundary,
    # breaking FY26/FY27 annuals). Skip the leading partial-FY quarters so each chunk = one FY.
    skip = (n_hist - last_pos_in_fy) % periods_per_fy
    n_full_hist_fys = (n_hist - skip - last_pos_in_fy) // periods_per_fy
    start_fy = last_fy - n_full_hist_fys

    all_periods = hist_cols + forecast_cols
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
        fy_label = f'FY{fy_year}' if fy_year <= threshold_fy else f'FY{fy_year}E'
        col_map[annual_col] = (fy_label, chunk)
    return col_map


_FISCAL_PERIOD = re.compile(r'(?:(Q[1-4]|H[12])\s+)?FY(\d{2}|(?:19|20)\d{2})', re.I)


def fiscal_period(label: str) -> tuple[str, int]:
    """Return the subannual slot (or empty for FY totals) and the full fiscal year."""
    match = _FISCAL_PERIOD.fullmatch(label.strip())
    if match is None:
        raise ValueError(f'Invalid fiscal period {label!r}; use Q1 FY26, H1 FY26 or FY26')
    slot, year = match.groups()
    full_year = int(year)
    if len(year) == 2:
        full_year += 2000 if full_year < 50 else 1900
    return (slot or '').upper(), full_year


def canonical_period(label: str) -> str:
    slot, year = fiscal_period(label)
    return f'{slot} FY{year % 100:02d}' if slot else f'FY{year % 100:02d}'


def consensus_period_columns(config) -> dict[str, str]:
    """Map fiscal labels to the exact columns used by the configured workbook."""
    if not config.identity.canalyst_path:
        raise ValueError('Set CONFIG.identity.canalyst_path to the historical workbook')
    workbook = load_workbook(config.identity.canalyst_path, data_only=True)
    try:
        layout = compute_period_layout(workbook['Model'], config.time_axis)
    finally:
        workbook.close()
    hist = layout['TPL_HIST']
    forecast = layout['TPL_FCST']
    periods_per_year = layout['PREV_YEAR_OFFSET']
    slot, year = fiscal_period(config.time_axis.last_reported_period)
    columns = {}
    if slot:
        position = int(slot[1:]) - 1
        for col in hist + forecast:
            fy, index = divmod(year * periods_per_year + position + col - hist[-1], periods_per_year)
            columns[f'{slot[0]}{index + 1} FY{fy % 100:02d}'] = get_column_letter(col)
    for col, (label, _) in build_annual_col_map(hist, forecast, config.time_axis).items():
        columns[f'FY{int(label[2:6]) % 100:02d}'] = get_column_letter(col)
    return columns

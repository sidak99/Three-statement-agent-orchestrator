"""Stage 1 — research aggregation prototype for the 3-statement Orchestrator Agent.

Per Alt-Data/skills/3statement_orchestrator_agent.md Stages 1, 1b, and 2 (KPI
draft section), this script does the MECHANICAL portion of Stage 1: open the
Canalyst file, extract company / currency / fiscal-year / cadence metadata,
classify the sector by scanning Canalyst row labels, and emit two artefacts:

  1. `<TICKER>_stage1_notes.md`         — analyst-facing research notes
                                          (scaffolding ready for CP1 review)
  2. `<ticker>_stage1_draft_config.py`  — Python file with Identity + TimeAxis
                                          populated; remaining slots stubbed

What this script does NOT do (deferred to downstream agent stages):
  - WebFetch IR site / press release / 10-K (Stage 1b)
  - Trace Canalyst IS/BS/CF Check formulas → CanalystRowMaps (Stage 1b)
  - Pull guidance + shareholder letters (Stage 3)
  - Pull VA consensus (Stage 4)
  - Build forecast curves (Stage 5)

CLI:
    python stage1_research.py <TICKER>
                              [--canalyst-path <override>]
                              [--out-dir <override>]

The default canalyst path is read from CONFIG (if a draft config already exists)
or derived from Alt-Data/Finance/<TICKER>/Models/Canalyst/*.xlsx (first match).
"""
from __future__ import annotations
import argparse
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import openpyxl


# ---------------------------------------------------------------------------
# Canalyst metadata extraction
# ---------------------------------------------------------------------------

@dataclass
class CanalystMetadata:
    """Mechanical metadata pulled from the Canalyst Model tab r1-r5."""
    company_name: str
    ticker_exchange: str        # e.g. 'HUBS US', 'ONON CH'
    ticker: str                 # parsed from ticker_exchange
    exchange: str               # parsed from ticker_exchange (US/CH/LN/etc.)
    reporting_currency: str
    fiscal_year_end_month: int
    last_reported_period: str   # 'Q1 FY26' / 'H2 FY25' / 'FY25'
    reporting_frequency: str    # 'quarterly' / 'semi_annual' / 'annual'
    is_13_week_quarter: bool    # KTB-style non-calendar quarter cadence
    period_end_dates: list      # list of datetime — for trace / debug
    period_labels: list[str]    # list of 'Q1-2013' / 'H1-2023' / 'FY2019' style labels
    # Data-bearing period detection (Gap 2/3 fix 2026-05-26)
    data_periods_count: int     # # of Q/H/FY cols with non-zero revenue
    earliest_data_period_end: Optional[datetime]  # end-date of earliest non-zero rev period
    suggested_pre_ipo_date: Optional[str]  # 'YYYY-MM-DD' if IPO-era; None if mature
    suggested_hist_periods_kept: int       # adapted: min(data_periods, 21) — fewer for IPO-era


def _parse_ticker_exchange(s: str) -> tuple[str, str]:
    """'HUBS US' -> ('HUBS', 'US'). 'ONON CH' -> ('ONON', 'CH'). 'ONON' -> ('ONON', '')."""
    if not s:
        return ('', '')
    parts = str(s).strip().split()
    if len(parts) == 1:
        return (parts[0].upper(), '')
    return (parts[0].upper(), parts[1].upper())


def _detect_frequency_and_last(period_labels: list[str],
                                 period_end_dates: list,
                                 fye_month: int = 12) -> tuple[str, str]:
    """Scan a list of Canalyst r5 labels; return (reporting_frequency, last_reported_period).

    Canalyst stores per-period cols for BOTH historicals and forecasts (forecast cols
    have the same Q1-/H1-/FY label format, just with future end-dates in r4). Strategy:
      - Detect frequency from which prefix family appears (Q-cols / H-cols / FY-only).
      - Walk RIGHT-to-LEFT through MATCHING labels and take the rightmost period whose
        end-date in r4 is on or before today (i.e., a period that has already been
        REPORTED, not forecast).

    Returns the period in NORMALIZED form: 'Q1 FY26' (space, not hyphen; 2-digit FY).
    FY is the COMPANY'S fiscal year (shifted by fye_month if non-calendar).
    """
    has_q = any(isinstance(v, str) and v.startswith(('Q1-', 'Q2-', 'Q3-', 'Q4-')) for v in period_labels)
    has_h = any(isinstance(v, str) and v.startswith(('H1-', 'H2-')) for v in period_labels)

    # Semi-annual reporters (PUIG, some European tickers) have BOTH Q and H cols in
    # Canalyst — the Q-cols are Canalyst-generated splits of the half. Companies that
    # actually report quarterly NEVER publish H-rollups (redundant). So H presence
    # → semi_annual cadence regardless of Q presence.
    if has_h:
        freq = 'semi_annual'
        prefixes = ('H1-', 'H2-')
    elif has_q:
        freq = 'quarterly'
        prefixes = ('Q1-', 'Q2-', 'Q3-', 'Q4-')
    else:
        freq = 'annual'
        prefixes = ('FY',)

    today = datetime.now()
    last_raw = None
    # Walk right-to-left through (label, end_date) pairs; pick the rightmost period
    # whose end-date is ≤ today (i.e., already reported, not forecast).
    for v, d in zip(reversed(period_labels), reversed(period_end_dates)):
        if not (isinstance(v, str) and v.startswith(prefixes)):
            continue
        if d is None or not isinstance(d, datetime):
            continue
        if d <= today:
            last_raw = v
            break

    if last_raw is None:
        # Fallback: rightmost label of right family, ignoring date filter
        for v in reversed(period_labels):
            if isinstance(v, str) and v.startswith(prefixes):
                last_raw = v
                break
    if last_raw is None:
        raise ValueError(f"Could not find any period label matching {prefixes} in r5")

    # Normalize 'Q1-2026' / 'FY2026' → FISCAL-year suffix. For non-calendar FYE, the
    # Canalyst calendar year may need shifting: a period ending in Apr 2026 for a
    # Jan-FYE company is FY27 (since the FY ending Jan 2027 contains that quarter).
    # Apply shift: fy_offset = +1 if period end-month > fye_month, else 0.
    if last_raw.startswith('FY'):
        cal_year = int(last_raw.replace('FY', ''))
        fy_suffix = cal_year - 2000 if cal_year >= 2000 else cal_year - 1900
        return (freq, f'FY{fy_suffix:02d}')
    period_tok, cal_year_str = last_raw.split('-')
    cal_year = int(cal_year_str)
    # Canalyst's r5 label already uses the FISCAL year (not calendar). For Jan-FYE
    # tickers like NVDA/MDB, Canalyst labels Apr 2026 quarter as "Q1-2027" because
    # NVDA's FY27 = Feb 2026 - Jan 2027. No additional shift needed.
    # (Earlier bug 2026-05-26: had "if period_end.month > fye_month: cal_year += 1"
    # which double-counted for Jan-FYE — produced FY28 for NVDA Q1 FY27.)
    fy_suffix = cal_year - 2000 if cal_year >= 2000 else cal_year - 1900
    return (freq, f'{period_tok} FY{fy_suffix:02d}')


def _detect_fiscal_year_end_month(period_end_dates: list, period_labels: list[str]) -> int:
    """Find a Q4 (or H2 or FY) period END date — its MONTH is the fiscal year end.

    For 13-week quarters (KTB Apr 4 = fiscal Q1 not calendar Q2): the END date can
    fall a few days into the next calendar month. Subtract 14 days before reading
    MONTH (matches the builder's date-14 convention at build_3statement_model.py:395).
    """
    target_prefixes = ('Q4-', 'H2-', 'FY')
    for label, end_date in zip(period_labels, period_end_dates):
        if isinstance(label, str) and label.startswith(target_prefixes) and end_date is not None:
            # date-14 normalizes 13-week quarter overflow
            try:
                shifted = end_date.replace(day=1)  # avoid month-end overflow on Feb
                month = end_date.month if end_date.day > 14 else (end_date.month - 1 or 12)
                return month
            except Exception:
                continue
    return 12  # fallback: calendar Dec FYE


def _detect_13_week_quarter(period_end_dates: list, period_labels: list[str]) -> bool:
    """True if any quarter END date is NOT a calendar-month-end (28-31) in months 3/6/9/12.

    Calendar Q-ends: Mar 31 / Jun 30 / Sep 30 / Dec 31. 13-week patterns deviate:
      - KTB:  Q1 ends Apr 4, Q2 ends Jul 4, Q3 ends Oct 3, Q4 ends Jan 2 (rolls into next month)
      - WWW:  Q1 ends Mar 29, Q2 ends Jun 28 (Sunday-aligned, still in 3/6/9/12 but day <28)
    Heuristic: flag 13-week if ANY quarter end-date is outside the calendar Q-end window
    {months 3/6/9/12, days 28-31}.
    """
    for label, end_date in zip(period_labels, period_end_dates):
        if not (isinstance(label, str) and label.startswith(('Q1-', 'Q2-', 'Q3-', 'Q4-'))):
            continue
        if end_date is None:
            continue
        if end_date.month not in (3, 6, 9, 12):
            return True   # rolls into next calendar month (KTB pattern)
        if end_date.day < 28:
            return True   # mid-month Sunday-aligned (WWW pattern)
    return False


def extract_canalyst_metadata(canalyst_path: Path) -> CanalystMetadata:
    """Open the Canalyst xlsx and pull all mechanical metadata from Model r1-r5."""
    wb = openpyxl.load_workbook(str(canalyst_path), data_only=True, read_only=True)
    if 'Model' not in wb.sheetnames:
        raise ValueError(f"Expected 'Model' tab in {canalyst_path.name}; sheets: {wb.sheetnames}")
    ws = wb['Model']

    # r1c1 = company name; r2c1 = ticker+exchange. Reporting currency lives in r5c1
    # for foreign reporters (Canalyst's data basis — e.g. ONON CHF), but Tegus also
    # writes r3c1 = stock-price currency (USD for the ONON US ADR). Prefer r5c1 when
    # it's a recognizable 3-letter code; fall back to r3c1.
    company_name = str(ws.cell(1, 1).value or '').strip()
    ticker_exchange = str(ws.cell(2, 1).value or '').strip()
    ticker, exchange = _parse_ticker_exchange(ticker_exchange)
    r3_curr = str(ws.cell(3, 1).value or '').strip().upper()
    r5_curr = str(ws.cell(5, 1).value or '').strip().upper()
    KNOWN_CURRS = {'USD', 'EUR', 'GBP', 'CHF', 'JPY', 'CAD', 'AUD', 'CNY', 'HKD', 'SEK', 'NOK', 'DKK', 'KRW', 'INR'}
    if r5_curr in KNOWN_CURRS:
        reporting_currency = r5_curr
    elif r3_curr in KNOWN_CURRS:
        reporting_currency = r3_curr
    else:
        reporting_currency = 'USD'

    # r4 = period end dates; r5 = labels. Sweep cols up to a generous limit.
    period_end_dates: list = []
    period_labels: list[str] = []
    for c in range(3, 300):  # Canalyst usually has ~80-200 period cols
        d = ws.cell(4, c).value
        lbl = ws.cell(5, c).value
        if d is None and lbl is None:
            continue
        period_end_dates.append(d if isinstance(d, datetime) else None)
        period_labels.append(str(lbl) if lbl is not None else '')

    if not period_labels:
        raise ValueError(f"No period labels found in r5 of {canalyst_path.name}")

    fye_month = _detect_fiscal_year_end_month(period_end_dates, period_labels)
    freq, last_period = _detect_frequency_and_last(period_labels, period_end_dates, fye_month)
    is_13wk = _detect_13_week_quarter(period_end_dates, period_labels)

    # Detect data-bearing periods (Gap 2/3 surface 2026-05-26).
    # NOTE: BIRK has 19 quarterly periods of revenue in Canalyst — but most were
    # reconstructed from S-1 filings (BIRK IPO'd Oct 2023). "Earliest non-zero
    # revenue" is NOT a reliable IPO signal. Leave pre_ipo_date defaulted to None
    # and hist_periods_kept defaulted to 21; surface the data count in notes so
    # analyst can decide at CP1 whether to override.
    data_count, earliest_data_end = _count_data_bearing_periods(
        ws, period_end_dates, period_labels, freq)
    suggested_pre_ipo = None
    suggested_hist = 21
    # Only auto-set hist_periods_kept lower if there's GENUINELY less data than default
    if data_count and data_count < 21:
        suggested_hist = data_count

    wb.close()
    return CanalystMetadata(
        company_name=company_name,
        ticker_exchange=ticker_exchange,
        ticker=ticker,
        exchange=exchange,
        reporting_currency=reporting_currency,
        fiscal_year_end_month=fye_month,
        last_reported_period=last_period,
        reporting_frequency=freq,
        is_13_week_quarter=is_13wk,
        period_end_dates=period_end_dates,
        period_labels=period_labels,
        data_periods_count=data_count or 0,
        earliest_data_period_end=earliest_data_end,
        suggested_pre_ipo_date=suggested_pre_ipo,
        suggested_hist_periods_kept=suggested_hist,
    )


def _count_data_bearing_periods(ws, period_end_dates: list, period_labels: list[str],
                                  freq: str) -> tuple[int, Optional[datetime]]:
    """Count cols with non-zero revenue data. Returns (count, earliest_data_end_date).

    Strategy: find a row labeled 'Total revenue', 'Net revenue', or similar (the
    primary IS line); walk the same cols we know about; count cells where revenue > 0
    AND end-date is in the past (i.e., reported, not forecast).
    """
    today = datetime.now()
    # Find revenue row (scan rows 1..500 for label match)
    rev_row = None
    for r in range(1, 500):
        label = ws.cell(r, 1).value
        if not isinstance(label, str):
            continue
        l = label.lower().strip()
        if l in ('total revenue, mm', 'net revenue, mm', 'revenue, mm',
                 'total revenue', 'net revenue', 'net sales, mm'):
            rev_row = r
            break
    if rev_row is None:
        return (0, None)

    # Reload (we're in read_only mode but can re-iter): match the same col positions
    # we used for period_labels. period_labels were built starting at col 3.
    count = 0
    earliest: Optional[datetime] = None
    for idx, (label, end_date) in enumerate(zip(period_labels, period_end_dates)):
        if not isinstance(label, str):
            continue
        # Only count cols matching the active frequency's prefix family
        if freq == 'quarterly' and not label.startswith(('Q1-', 'Q2-', 'Q3-', 'Q4-')):
            continue
        if freq == 'semi_annual' and not label.startswith(('H1-', 'H2-')):
            continue
        if freq == 'annual' and not label.startswith('FY'):
            continue
        # End-date must be in the past (reported)
        if not isinstance(end_date, datetime) or end_date > today:
            continue
        # Read the revenue value at col = idx + 3 (period_labels started at col 3)
        v = ws.cell(rev_row, idx + 3).value
        if isinstance(v, (int, float)) and v != 0:
            count += 1
            if earliest is None or end_date < earliest:
                earliest = end_date
    return (count, earliest)


# ---------------------------------------------------------------------------
# Sector classification (heuristic, from Canalyst row labels)
# ---------------------------------------------------------------------------

SECTOR_TELLS = {
    'SaaS': [
        ('ARR', 5),
        ('Net Revenue Retention', 4), ('Net Dollar Retention', 4), ('NRR', 3),
        ('Subscription revenue', 4),
        ('Customers EOP', 3), ('Customers with', 3), ('Paying customers', 2),
        ('Gross retention', 3),
        ('RPO', 2), ('Remaining performance obligation', 3),
        ('Calculated billings', 3),
        ('Cohort', 1), ('cohort', 1),
    ],
    'E-commerce': [
        ('Active buyers', 5), ('Active Buyers', 5),
        ('GMS', 5), ('GMV', 5), ('Gross merchandise', 4),
        ('Take rate', 5), ('take rate', 5),
        ('Marketplace revenue', 4), ('Marketplace GMS', 4),
        ('Active sellers', 3), ('Sellers', 1),
        ('Repeat buyers', 3), ('Habitual buyers', 3),
        ('Transaction fee', 2),
    ],
    'Consumer brand': [
        ('Wholesale revenue', 4), ('Wholesale Revenue', 4),
        ('DTC revenue', 4), ('Direct-to-consumer', 4),
        ('Brand revenue', 3), ('Brand Revenue', 3),
        ('Inventory days', 3), ('Inventory Days', 3),
        ('Stores', 1), ('Retail stores', 2), ('# of stores', 3),
        ('Same-store sales', 4), ('Comparable sales', 3),
        ('Average store revenue', 2),
        ('Owned', 1),  # 'Owned retail' / 'Owned brands' often consumer
        # 2026-06-06 (MZTI) — packaged-food / consumer-staples tells (generic CPG vocabulary):
        ('Foodservice revenue', 5), ('Foodservice Revenue', 5), ('Food service revenue', 4),
        ('sales volumes growth', 4),   # volume-in-pounds/units disclosure = CPG hallmark
        ('Retail revenue growth', 3),
        ('Shelf-stable', 3), ('Refrigerated', 2), ('Frozen', 2),
        ('Private label', 3),
        ('revenue organic growth', 2),
    ],
    'Subscription internet': [
        ('Premium subscribers', 4), ('Paid subscribers', 4),
        ('MAU', 4), ('Monthly Active Users', 4), ('DAU', 3),
        ('ARPU', 3), ('ARPPU', 3),
        ('Streaming hours', 3),
        ('Ad-supported', 3), ('Ad-Supported', 3),
        ('Ad ARPU', 4), ('Premium ARPU', 4),
        ('Free-to-paid', 3), ('Conversion rate', 1),
    ],
    # Phase 5 sector tells — added 2026-05-26
    'Semis': [
        ('Datacenter revenue', 5), ('Data Center', 4), ('Gaming revenue', 4),
        ('Pro Visualization', 4), ('Professional Visualization', 4),
        ('Automotive revenue', 3),
        ('Inventory days', 3),
        ('Wafer', 3), ('Foundry', 3),
        ('Semiconductor', 4), ('semiconductor', 4),
        ('Discrete GPU', 4), ('Integrated GPU', 3),
        ('Gross margin reconciliation', 2),
        ('Hyperscaler', 3),
        # Tickers + segment labels
        ('Compute', 2), ('Networking', 2),
        ('ASIC', 3), ('FPGA', 3),
    ],
    'Industrial': [
        ('Backlog', 5), ('Order book', 4), ('Orders', 3),
        ('Book-to-bill', 5), ('Book to bill', 5),
        ('Organic revenue growth', 4), ('Organic growth', 4),
        ('Aerospace', 4), ('Defense', 3),
        ('Renewable Energy', 4), ('Renewables', 3),
        ('Pension obligation', 4), ('Pension assets', 3),
        ('Service revenue', 3), ('Equipment revenue', 3),
        ('Contract assets', 4), ('Contract liabilities', 4),
        ('Mark-to-market', 2),
        ('Engine deliveries', 3), ('Shop visits', 3),  # GE Aerospace specific
    ],
    'Healthcare': [
        ('Members', 4), ('Total medical members', 5), ('Member months', 4),
        ('PMPM', 5), ('Per member per month', 5),
        ('Medical Loss Ratio', 5), ('MLR', 4), ('Benefit Ratio', 5),
        ('Medical costs', 3), ('Health benefits', 3),
        ('Medicare Advantage', 5), ('Commercial members', 4), ('Medicaid', 4),
        ('Star ratings', 3), ('Star Ratings', 3),
        ('Premium revenue', 4),
        ('Claims', 3), ('Days claims payable', 4),
        ('Optum', 3),  # UNH-specific
        ('Risk-adjusted', 3),
    ],
}


def classify_sector(canalyst_path: Path) -> tuple[str, dict, list[str]]:
    """Scan Canalyst Model tab col A (rows 6..400) for sector-telling labels.

    Returns: (top_sector, scores_per_sector, evidence_quotes_for_top_sector).

    Confidence interpretation:
      - >15: high confidence
      - 8-15: medium (analyst should confirm at CP1)
      - <8: low — research insufficient, may need filings before CP1
    """
    wb = openpyxl.load_workbook(str(canalyst_path), data_only=True, read_only=True)
    ws = wb['Model']

    scores: dict[str, int] = {s: 0 for s in SECTOR_TELLS}
    evidence: dict[str, list[str]] = {s: [] for s in SECTOR_TELLS}

    for r in range(6, 500):
        label = ws.cell(r, 1).value
        if label is None or not isinstance(label, str):
            continue
        for sector, tells in SECTOR_TELLS.items():
            for keyword, weight in tells:
                if keyword in label:
                    scores[sector] += weight
                    if len(evidence[sector]) < 8:
                        evidence[sector].append(f"r{r}: {label}")
                    break  # don't double-score same row for same sector
    wb.close()

    top_sector = max(scores, key=scores.get)
    return top_sector, scores, evidence[top_sector]


# ---------------------------------------------------------------------------
# KPI candidates (lift from sector default + augment from Canalyst rows)
# ---------------------------------------------------------------------------

def list_kpi_candidates(canalyst_path: Path, top_sector: str) -> list[dict]:
    """For the proposed sector, list Canalyst rows whose labels match KPI keywords.

    Returns a list of candidate KPI rows with (row_number, label) for analyst review.
    The sector module's DEFAULT_KPIS gives the conceptual list; this function maps
    those concepts to actual Canalyst rows for THIS specific Canalyst file.
    """
    # Group keywords by sector — these are the SHAPES we look for
    kpi_keyword_groups = {
        'SaaS': {
            'customer_count': ['Customers EOP', 'Customers with', 'Paying customers', 'Total customers'],
            'cohort_50k': ['$50K', '50K ARR', '50K+ ARR'],
            'cohort_100k': ['$100K', '100K ARR', '100K+ ARR'],
            'cohort_500k': ['$500K', '500K ARR', '500K+ ARR'],
            'ndr_overall': ['Net Revenue Retention', 'Net Dollar Retention', 'NRR', 'NDR'],
            'arpu': ['Average subscription revenue', 'ARPU', 'Subscription revenue per customer'],
            'billings': ['Calculated billings', 'Total billings', 'Bookings'],
            'rpo': ['RPO', 'Remaining performance obligation', 'Remaining performance'],
            'gross_retention': ['Gross retention', 'Gross Retention'],
        },
        'E-commerce': {
            'active_buyers': ['Active buyers', 'Active Buyers'],
            'gms': ['GMS', 'GMV', 'Gross merchandise'],
            'take_rate': ['Take rate', 'take rate'],
            'gms_per_buyer': ['GMS per buyer', 'GMS/buyer'],
            'active_sellers': ['Active sellers', 'Active Sellers'],
            'repeat_buyers': ['Repeat buyers', 'Habitual buyers'],
            'transaction_fee': ['Transaction fee', 'Transaction fees'],
            'marketplace_rev': ['Marketplace revenue', 'Marketplace Revenue'],
            'seller_services_rev': ['Services revenue', 'Seller Services revenue'],
        },
        'Consumer brand': {
            'wholesale_rev': ['Wholesale revenue', 'Wholesale Revenue'],
            'dtc_rev': ['DTC revenue', 'Direct-to-consumer revenue', 'Direct to consumer'],
            'brand_rev': ['Brand revenue', 'Brand Revenue'],
            'stores': ['# of stores', 'Stores', 'Retail stores'],
            'comp_sales': ['Same-store sales', 'Comparable sales', 'Comp sales'],
            'inventory_days': ['Inventory days', 'Inventory Days'],
            'channel_mix': ['Channel mix', 'Channel revenue'],
            'geo_segments': ['Americas', 'EMEA', 'APAC', 'North America', 'Europe'],
            # 2026-06-06 (MZTI) — packaged-food / CPG shapes (segment revenue + volume disclosure):
            'segment_rev': ['Retail Revenue', 'Foodservice Revenue', 'Retail revenue', 'Foodservice revenue'],
            'segment_volume_growth': ['sales volumes growth'],
            'organic_growth': ['organic growth rate', 'Organic Growth Rate'],
            'segment_oi': ['Retail operating income', 'Foodservice operating income'],
        },
        'Subscription internet': {
            'paid_subs': ['Premium subscribers', 'Paid subscribers'],
            'mau': ['MAU', 'Monthly Active Users'],
            'dau': ['DAU', 'Daily Active Users'],
            'arpu_premium': ['Premium ARPU', 'ARPU premium'],
            'arpu_ad': ['Ad ARPU', 'Advertising ARPU'],
            'ad_rev': ['Ad-supported', 'Advertising revenue', 'Ad-Supported'],
            'streaming_hrs': ['Streaming hours', 'Hours watched', 'Hours streamed'],
            'conversion': ['Free-to-paid', 'Conversion'],
        },
        'Semis': {
            'segment_revenue_datacenter': ['Datacenter revenue', 'Data Center', 'Compute & Networking'],
            'segment_revenue_gaming':     ['Gaming revenue', 'Gaming Graphics'],
            'segment_revenue_pro_vis':    ['Pro Visualization', 'Professional Visualization'],
            'segment_revenue_automotive': ['Automotive revenue', 'Auto'],
            'segment_revenue_networking': ['Networking', 'OEM & Other'],
            'inventory_days':             ['Inventory days', 'Inventory Days'],
            'gross_margin_pct':           ['Gross margin', 'Gross Margin'],
            'asp_per_unit':               ['ASP', 'Average sell', 'Average Selling Price'],
        },
        'Industrial': {
            'orders':                   ['Orders', 'Order intake'],
            'backlog':                  ['Backlog', 'Total backlog'],
            'book_to_bill':             ['Book-to-bill', 'Book to bill'],
            'segment_revenue_split':    ['Aerospace revenue', 'Defense revenue', 'Renewable Energy', 'Commercial revenue'],
            'organic_growth_pct':       ['Organic revenue growth', 'Organic growth'],
            'pension_obligation':       ['Pension obligation', 'Net pension', 'Postretirement benefit'],
        },
        'Healthcare': {
            'total_members':            ['Total medical members', 'Total members', 'Members'],
            'members_commercial':       ['Commercial members'],
            'members_ma':               ['Medicare Advantage members', 'MA members'],
            'members_medicaid':         ['Medicaid members'],
            'pmpm_revenue':             ['PMPM', 'Per member per month', 'Premium PMPM'],
            'medical_loss_ratio':       ['Medical Loss Ratio', 'MLR', 'Benefit Ratio'],
            'medical_claims_liability': ['Medical claims liability', 'Unpaid claims liabilities',
                                          'Health care costs payable'],
        },
    }

    target_groups = kpi_keyword_groups.get(top_sector, {})
    if not target_groups:
        return []

    wb = openpyxl.load_workbook(str(canalyst_path), data_only=True, read_only=True)
    ws = wb['Model']
    candidates: list[dict] = []
    seen_rows: set[int] = set()

    for r in range(6, 500):
        label = ws.cell(r, 1).value
        if label is None or not isinstance(label, str):
            continue
        for kpi_key, keywords in target_groups.items():
            if r in seen_rows:
                break
            for kw in keywords:
                if kw in label:
                    candidates.append({
                        'kpi_concept': kpi_key,
                        'canalyst_row': r,
                        'canalyst_label': label.strip(),
                    })
                    seen_rows.add(r)
                    break
    wb.close()
    return candidates


# ---------------------------------------------------------------------------
# Artifact generation
# ---------------------------------------------------------------------------

def render_research_notes_md(
    meta: CanalystMetadata,
    top_sector: str,
    sector_scores: dict[str, int],
    sector_evidence: list[str],
    kpi_candidates: list[dict],
) -> str:
    """Render the analyst-facing research notes markdown.

    Structure mirrors the Stage 2 CP1 review (per orchestrator spec §Stage 2):
      - Detected metadata (filled, no TODO)
      - Sector hypothesis + score table + evidence (analyst confirms)
      - KPI candidates + Canalyst rows (analyst picks for Build tab)
      - Revenue formula hypothesis (analyst confirms)
      - IR + filings URLs (analyst-supplied; Stage 1b will WebFetch)
      - BuildTabPlan stub (drafted from sector defaults; analyst tweaks at CP1)
      - Open questions (analyst answers before downstream stages)
    """
    today = datetime.now().strftime('%Y-%m-%d')
    confidence = (
        'HIGH'   if sector_scores[top_sector] >= 15 else
        'MEDIUM' if sector_scores[top_sector] >= 8  else
        'LOW'
    )
    rev_formula = {
        'SaaS': 'Revenue = Customers × ARPU  (or:  Σ cohort_ARR × days_in_period/365)',
        'E-commerce': 'Revenue = Active Buyers × GMS_per_buyer × Take Rate',
        'Consumer brand': 'Revenue = Σ (Brand × Channel × Geography);  margin decomposes by channel mix',
        'Subscription internet': 'Revenue = (Premium subs × Premium ARPU) + (Ad-supported MAU × Ad ARPU)',
    }.get(top_sector, '(unknown sector — analyst to define)')

    md = []
    md.append(f"# Stage 1 Research Notes — {meta.ticker}\n")
    md.append(f"**Generated**: {today}  (`stage1_research.py`)\n")
    md.append("\n---\n\n")

    md.append("## 1. Detected metadata  (mechanical, from Canalyst Model r1-r5)\n\n")
    md.append(f"| Field | Value | Source |\n")
    md.append(f"|---|---|---|\n")
    md.append(f"| Company name | {meta.company_name} | Model!A1 |\n")
    md.append(f"| Ticker | {meta.ticker} | Model!A2 |\n")
    md.append(f"| Exchange suffix | {meta.exchange or '(none)'} | Model!A2 |\n")
    md.append(f"| Reporting currency | {meta.reporting_currency} | Model!A3 |\n")
    md.append(f"| Fiscal year end month | {meta.fiscal_year_end_month} (= {datetime(2000, meta.fiscal_year_end_month, 1).strftime('%b')}) | Model!r4 dates |\n")
    md.append(f"| Reporting frequency | **{meta.reporting_frequency}** | Model!r5 label scan |\n")
    md.append(f"| Last reported period | **{meta.last_reported_period}** | Model!r5 rightmost label |\n")
    md.append(f"| 13-week fiscal quarters? | {'YES — date-14 normalization needed' if meta.is_13_week_quarter else 'No (calendar Q-ends)'} | Model!r4 day inspection |\n")
    md.append(f"| Data-bearing periods | {meta.data_periods_count} (revenue > 0 across Q-cols) | non-zero-revenue scan |\n")
    if meta.earliest_data_period_end:
        md.append(f"| Earliest revenue-bearing period | {meta.earliest_data_period_end.strftime('%Y-%m-%d')} | Often includes pre-IPO S-1 reconstructed data |\n")
    if meta.suggested_hist_periods_kept != 21:
        md.append(f"| **`hist_periods_kept` auto-set** | **{meta.suggested_hist_periods_kept}** | Capped by data availability (default would be 21) |\n")
    md.append("\n")

    md.append("## 2. Sector classification\n\n")
    md.append(f"**Hypothesis**: `{top_sector}`  (confidence: **{confidence}**)\n\n")
    md.append("**Score table** (higher = more evidence):\n\n")
    md.append("| Sector | Score |\n|---|---|\n")
    for s, score in sorted(sector_scores.items(), key=lambda kv: -kv[1]):
        marker = '  ◀ proposed' if s == top_sector else ''
        md.append(f"| {s} | {score}{marker} |\n")
    md.append("\n")
    md.append(f"**Evidence rows from Canalyst Model tab col A** (top {len(sector_evidence)} for proposed sector):\n\n")
    if sector_evidence:
        for ev in sector_evidence:
            md.append(f"- `{ev}`\n")
    else:
        md.append("- (none found — sector hypothesis is weak; analyst should review filings before CP1)\n")
    md.append("\n")
    md.append("**Action at CP1**: confirm sector OR override (legal values: `SaaS`, `E-commerce`, "
              "`Consumer brand`, `Subscription internet`, `Semis`, `Industrial`, `Healthcare`, `Other`).\n\n")

    md.append("## 3. Revenue formula hypothesis\n\n")
    md.append(f"`{rev_formula}`\n\n")
    md.append("**Action at CP1**: confirm the company actually reports these drivers, OR adjust formula.\n\n")

    md.append("## 4. KPI candidates (Canalyst rows matching sector-typical KPI keywords)\n\n")
    if kpi_candidates:
        md.append("| KPI concept | Canalyst row | Canalyst label |\n|---|---|---|\n")
        for c in kpi_candidates:
            md.append(f"| {c['kpi_concept']} | r{c['canalyst_row']} | `{c['canalyst_label']}` |\n")
    else:
        md.append("_(no candidates auto-detected — analyst must populate from filings)_\n")
    md.append("\n")
    md.append("**Action at CP1**: pick the KPIs to surface in the Build tab; confirm Canalyst row "
              "references; flag any KPI in the sector default list that this company doesn't report.\n\n")

    md.append("## 5. External-source URLs (Stage 1b: WebFetch + read; analyst supplies if missing)\n\n")
    md.append("| Source | URL | Status |\n|---|---|---|\n")
    md.append(f"| IR site root | _TODO_ | pending |\n")
    md.append(f"| Latest press release | _TODO — search '{meta.ticker} latest quarter results press release'_ | pending |\n")
    md.append(f"| Latest shareholder letter | _TODO (digital/internet tickers)_ | pending |\n")
    md.append(f"| Latest 10-K (or 20-F / Annual Report) | _TODO — sec.gov search '{meta.company_name}'_ | pending |\n")
    md.append(f"| Latest 10-Q (or half-year report) | _TODO_ | pending |\n")
    md.append(f"| Earnings call transcript (latest) | _TODO — Seeking Alpha / Tegus_ | pending |\n")
    md.append(f"| Investor Day deck (most recent) | _TODO — IR site /events_ | pending |\n")
    md.append("\n")
    md.append("Stage 1b traces each filing's IS/BS/CF check formula → populates `CanalystRowMaps`.\n\n")

    md.append("## 6. BuildTabPlan stub (drafted; analyst tweaks at CP1)\n\n")
    md.append(f"The draft config (`{meta.ticker.lower()}_stage1_draft_config.py`) imports "
              f"`SUGGESTED_SECTIONS` from `sector_kpis/{_sector_module_name(top_sector)}.py` "
              f"as the starting layout. Sections are placeholder — re-design per the company's "
              f"actual operating drivers using KPI candidates above.\n\n")
    md.append("**Action at CP1**: review proposed sections; per [[feedback-sector-specific-kpi-build]], "
              "Build tab must reflect THIS company's revenue formula (not a generic sector template).\n\n")

    md.append("## 7. Open questions for analyst\n\n")
    md.append(f"- [ ] Is **{top_sector}** the right sector classification? (see score table §2)\n")
    md.append(f"- [ ] Does the company report quarterly OR semi-annually OR annually? "
              f"(detected: **{meta.reporting_frequency}**)\n")
    if meta.is_13_week_quarter:
        md.append(f"- [ ] Confirm the 13-week fiscal-quarter cadence — first calendar dates: "
                  f"{[d.strftime('%Y-%m-%d') for d in meta.period_end_dates[-12:] if d]}\n")
    md.append(f"- [ ] **`is_fx_reporter`**: detected currency = **{meta.reporting_currency}**. "
              f"Set to True ONLY if >20% revenue from non-reporting-currency markets AND mgmt "
              f"discusses FX impact. Default is False (analyst confirms).\n")
    md.append(f"- [ ] **`pre_ipo_date`**: did this ticker IPO within the last ~5 years? "
              f"If yes, set 'YYYY-MM-DD' so audit_model_comprehensive can carve out pre-IPO "
              f"FAILs as COSMETIC (see [[archetype-fail-framework]]). "
              f"Canalyst has {meta.data_periods_count} data-bearing quarterly periods "
              f"earliest revenue end-date is `{meta.earliest_data_period_end.strftime('%Y-%m-%d') if meta.earliest_data_period_end else 'n/a'}`. "
              f"NOTE: Canalyst often back-fills pre-IPO data from S-1 — earliest data ≠ IPO date.\n")
    if meta.suggested_hist_periods_kept != 21:
        md.append(f"- [ ] **`hist_periods_kept` auto-set to {meta.suggested_hist_periods_kept}** "
                  f"(default 21; capped by data availability). Increase only if Canalyst has more "
                  f"data than detected.\n")
    else:
        md.append(f"- [ ] `hist_periods_kept = 21` (default; sufficient data in Canalyst). "
                  f"Override if you want to trim pre-IPO context (e.g., BIRK GT uses 13).\n")
    md.append(f"- [ ] Guidance frequency: `quarterly` (default) / `semi_annual` / `annual_only` "
              f"(some non-US tickers like PUIG guide only annually)\n")
    md.append(f"- [ ] Confirm management's most recent guidance ladder (Stage 3 will pull values)\n")
    md.append(f"- [ ] Identify peers for the Comps tab (opt-in; default peer list: "
              f"see `sector_kpis/{_sector_module_name(top_sector)}.SUGGESTED_PEERS`)\n")
    md.append("\n---\n\n")
    md.append("## Next steps (orchestrator agent stages)\n\n")
    md.append("- **Stage 1b** — WebFetch the URLs in §5; trace Canalyst IS/BS/CF Check formulas; "
              "populate `CanalystRowMaps.is_rows / bs_rows / cf_rows` in the draft config.\n")
    md.append("- **Stage 2 — CP1** — analyst reviews this notes file + draft config; approves sector, "
              "KPIs, fiscal cadence, Build tab plan.\n")
    md.append("- **Stage 3** — pull guidance from latest press release + shareholder letter + transcript; "
              "populate `GuidanceData`.\n")
    md.append("- **Stage 4** — pull VA consensus (KV + NMV/IS); populate `ConsensusData`.\n")
    md.append("- **Stage 5 — CP2** — analyst reviews + approves forecast curves.\n")
    md.append("- **Stage 6** — build the workbook (`python build_3statement_model.py "
              f"{meta.ticker}`).\n")
    md.append("- **Stage 7** — audit + methodology brief + critique loop (G12 gate enforces "
              "trust ≥0.85 before VALIDATED).\n")

    return ''.join(md)


def _sector_module_name(sector: str) -> str:
    """Map sector label → sector_kpis/ module filename stem."""
    return {
        'SaaS': 'saas',
        'E-commerce': 'ecommerce',
        'Consumer brand': 'consumer_brand',
        'Subscription internet': 'subscription_internet',
        'Semis': 'semis',
        'Industrial': 'industrial',
        'Healthcare': 'healthcare',
    }.get(sector, 'saas')  # fallback to saas; analyst overrides at CP1


def render_draft_config_py(meta: CanalystMetadata, top_sector: str,
                            canalyst_path: Path, ticker: str) -> str:
    """Render the Stage 1 draft TickerConfig Python file.

    Only Identity + TimeAxis are populated (mechanical fields from Canalyst).
    BuildTabPlan / BuildAssumptions / DCFAssumptions / Scenarios / Guidance /
    Consensus / Comps / CanalystRowMaps are stubbed for Stages 1b..5 to fill.
    """
    ticker_l = ticker.lower()
    sector_mod = _sector_module_name(top_sector)
    today = datetime.now().strftime('%Y-%m-%d')
    # is_fx_reporter heuristic (Gap 1 fix 2026-05-26): default to False; analyst overrides
    # at CP1 if needed. The previous heuristic (non-USD currency OR non-US exchange) was
    # too aggressive — flagged BIRK (EUR reporter, US-listed ADR) as fx_reporter despite
    # primarily EUR revenue. Better to leave False and surface as CP1 question.
    is_fx = False

    # Output / template paths follow Alt-Data convention
    finance_dir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models')

    return rf'''"""STAGE 1 DRAFT CONFIG — {ticker} ({meta.company_name})

Auto-generated {today} by `stage1_research.py`.

ONLY Identity + TimeAxis are filled (mechanical metadata from Canalyst Model r1-r5).
DO NOT BUILD WITH THIS CONFIG AS-IS — the following slots are stubbed and must be
populated by downstream orchestrator stages:

  - Stage 1b:  CanalystRowMaps.is_rows / bs_rows / cf_rows (trace Check formulas)
  - Stage 2:   BuildTabPlan.sections (analyst designs at CP1)
  - Stage 3:   GuidanceData.values (latest press release + transcript)
  - Stage 4:   ConsensusData.values (Visible Alpha SCH/KV + NMV/IS)
  - Stage 5:   BuildAssumptions.* curves (analyst approves at CP2)
  - Stage 5:   DCFAssumptions (WACC + terminal margins + perp growth)
  - Stage 5:   Scenarios (Bull / Base / Bear with named driver overrides)

Sector hypothesis: {top_sector}
"""
from __future__ import annotations
import sys
from pathlib import Path

# Add Builders/3-statement to path so ticker_config + sector_kpis are importable.
# This config file lives at Alt-Data/Finance/<TICKER>/Models/; the builder lives at
# Alt-Data/Builders/3-statement/.
_BUILDER_DIR = Path(r'C:\Users\SidSingh\Alt-Data\Builders\3-statement')
sys.path.insert(0, str(_BUILDER_DIR))

from ticker_config import (
    TickerConfig, Identity, TimeAxis, BuildTabPlan, BuildSection,
    BuildAssumptions, DCFAssumptions, ScenarioCase, Scenarios,
    ConsensusData, GuidanceData, CompsConfig, CanalystRowMaps,
)


# =================================================================
# Identity  (Stage 1 — FILLED from Canalyst Model r1-r5)
# =================================================================
IDENTITY = Identity(
    ticker={ticker!r},
    company_name={meta.company_name!r},
    sector={top_sector!r},                # CP1: analyst confirms
    fiscal_year_end_month={meta.fiscal_year_end_month},
    reporting_currency={meta.reporting_currency!r},
    is_fx_reporter={is_fx},                # CP1: analyst overrides if >20% intl revenue
    canalyst_path=Path({str(canalyst_path)!r}),
    template_path=Path({str(finance_dir / 'Model_Template_May_26.xlsx')!r}),
    output_path=Path({str(finance_dir / f'{ticker}_Model_May_26.xlsx')!r}),
)


# =================================================================
# TimeAxis  (Stage 1 — FILLED from Canalyst metadata)
# =================================================================
TIME_AXIS = TimeAxis(
    reporting_frequency={meta.reporting_frequency!r},
    last_reported_period={meta.last_reported_period!r},
    hist_periods_kept={meta.suggested_hist_periods_kept},  # adapted: {meta.data_periods_count} data-bearing periods in Canalyst
    forecast_periods=23,                    # default 5.75-yr quarterly forecast
    hist_annual_years=6,
    forecast_annual_years=6,
    pre_ipo_date={meta.suggested_pre_ipo_date!r},  # auto-suggested from earliest non-zero revenue period; CP1 confirm
    # guidance_frequency='quarterly',       # CP1: 'semi_annual' or 'annual_only' for some tickers
)


# =================================================================
# CanalystRowMaps  (Stage 1b — STUB; trace Canalyst IS/BS/CF Check formulas)
# =================================================================
CANALYST_ROW_MAPS = CanalystRowMaps(
    is_rows={{}},
    bs_rows={{}},
    cf_rows={{}},
    validation_rows={{}},
)


# =================================================================
# BuildTabPlan  (Stage 2 — STUB; analyst designs at CP1)
# =================================================================
# Per [[feedback-sector-specific-kpi-build]], Build tab must reflect THIS company's
# revenue formula, not a generic sector template. The stub below imports the sector
# default; redesign at CP1.
from sector_kpis.{sector_mod} import SUGGESTED_SECTIONS, DEFAULT_KPIS
BUILD_PLAN = BuildTabPlan(sections=list(SUGGESTED_SECTIONS))
KPIS = list(DEFAULT_KPIS)


# =================================================================
# BuildAssumptions  (Stage 5 — STUB; placeholder curves)
# =================================================================
BUILD = BuildAssumptions()  # populate forecast curves at CP2


# =================================================================
# DCF  (Stage 5 — STUB; placeholder; analyst fills at CP2)
# =================================================================
DCF = DCFAssumptions(
    risk_free_rate=0.045,
    equity_risk_premium=0.043,
    beta=1.0,
    pretax_cost_of_debt=0.055,
    debt_weight=0.0,
    terminal_fcf_margin=0.20,
    terminal_sbc_margin=0.05,
    perp_growth_rate=0.030,
    rationale_notes=['STAGE 1 DRAFT — analyst fills at CP2'],
)


# =================================================================
# Scenarios  (Stage 5 — STUB)
# =================================================================
SCENARIOS = Scenarios(
    bull=ScenarioCase(name='Bull', description='STAGE 1 DRAFT — fill at CP2'),
    base=ScenarioCase(name='Base', description='STAGE 1 DRAFT — fill at CP2'),
    bear=ScenarioCase(name='Bear', description='STAGE 1 DRAFT — fill at CP2'),
)


# =================================================================
# Consensus  (Stage 4 — STUB; populate from VA SCH/KV + NMV/IS)
# =================================================================
CONSENSUS = ConsensusData(values={{}}, kpi_values={{}})


# =================================================================
# Guidance  (Stage 3 — STUB; pull from latest press release + shareholder letter)
# =================================================================
GUIDANCE = GuidanceData(values={{}}, archetype='in_line')  # CP1 sets archetype


# =================================================================
# Comps  (Stage 0b — STUB; opt-in at agent's Stage 0)
# =================================================================
COMPS = CompsConfig(enabled=False)


# =================================================================
# Final assembled config
# =================================================================
CONFIG = TickerConfig(
    identity=IDENTITY,
    time_axis=TIME_AXIS,
    kpis=KPIS,
    build_plan=BUILD_PLAN,
    build=BUILD,
    dcf=DCF,
    scenarios=SCENARIOS,
    consensus=CONSENSUS,
    guidance=GUIDANCE,
    comps=COMPS,
    canalyst_row_maps=CANALYST_ROW_MAPS,
)


if __name__ == '__main__':
    errs = CONFIG.validate()
    if errs:
        print(f"STAGE 1 DRAFT validation: {{len(errs)}} pending slots (expected):")
        for e in errs: print(f"  - {{e}}")
    else:
        print("STAGE 1 DRAFT validates (means downstream slots already filled).")
'''


# ---------------------------------------------------------------------------
# Canalyst path discovery
# ---------------------------------------------------------------------------

def find_canalyst_path(ticker: str, override: Optional[Path] = None) -> Path:
    """Locate the Canalyst xlsx for a ticker. Override wins; else search standard paths."""
    if override:
        if not override.exists():
            raise FileNotFoundError(f"Canalyst override path does not exist: {override}")
        return override

    search_dirs = [
        Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models\Canalyst'),
        Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Canalyst'),
        Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models'),  # MNDY pattern
    ]
    for d in search_dirs:
        if d.exists():
            xlsxs = list(d.glob('*.xlsx'))
            # Filter: skip lock files, our own output workbooks, templates, audit logs
            xlsxs = [f for f in xlsxs if not (
                f.name.startswith('~$')
                or f.name.startswith(f'{ticker}_Model')
                or f.name.startswith('Model_Template')
            )]
            if xlsxs:
                # Canalyst files typically include the ticker + 'US'/'CH'/'SM' suffix.
                # If multiple xlsx files, prefer one with the ticker in name.
                ticker_matches = [f for f in xlsxs if ticker.upper() in f.name.upper()]
                if ticker_matches:
                    ticker_matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                    return ticker_matches[0]
                xlsxs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                return xlsxs[0]
    raise FileNotFoundError(
        f"No Canalyst xlsx found for {ticker} in any of: {[str(d) for d in search_dirs]}. "
        f"Provide --canalyst-path explicitly."
    )


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Stage 1 research aggregation for the 3-stmt orchestrator')
    ap.add_argument('ticker', help='Ticker symbol, e.g. HUBS')
    ap.add_argument('--canalyst-path', type=Path, default=None,
                    help='Override Canalyst xlsx path (default: search standard dirs)')
    ap.add_argument('--out-dir', type=Path, default=None,
                    help='Override output dir (default: Alt-Data/Finance/<TICKER>/Models)')
    args = ap.parse_args()

    ticker = args.ticker.upper()

    # 1. Locate the Canalyst file
    canalyst_path = find_canalyst_path(ticker, args.canalyst_path)
    print(f"[stage1_research] Canalyst: {canalyst_path}")

    # 2. Extract metadata
    meta = extract_canalyst_metadata(canalyst_path)
    print(f"[stage1_research] Detected: company={meta.company_name!r}, "
          f"ticker={meta.ticker!r}, currency={meta.reporting_currency!r}, "
          f"freq={meta.reporting_frequency!r}, last_period={meta.last_reported_period!r}, "
          f"FYE_month={meta.fiscal_year_end_month}, 13wk={meta.is_13_week_quarter}")

    # Cross-check ticker against folder
    if meta.ticker and meta.ticker != ticker:
        print(f"[stage1_research] WARNING: Canalyst ticker is {meta.ticker!r} but folder is {ticker!r}. "
              f"Using folder name for output paths.")

    # 3. Classify sector
    top_sector, scores, evidence = classify_sector(canalyst_path)
    print(f"[stage1_research] Sector hypothesis: {top_sector} (score={scores[top_sector]})")

    # 4. List KPI candidates
    kpi_candidates = list_kpi_candidates(canalyst_path, top_sector)
    print(f"[stage1_research] KPI candidates found: {len(kpi_candidates)}")

    # 5. Write artefacts
    out_dir = args.out_dir or Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models')
    out_dir.mkdir(parents=True, exist_ok=True)

    notes_path = out_dir / f'{ticker}_stage1_notes.md'
    config_path = out_dir / f'{ticker.lower()}_stage1_draft_config.py'

    notes_md = render_research_notes_md(meta, top_sector, scores, evidence, kpi_candidates)
    notes_path.write_text(notes_md, encoding='utf-8')
    print(f"[stage1_research] Wrote {notes_path}")

    draft_py = render_draft_config_py(meta, top_sector, canalyst_path, ticker)
    config_path.write_text(draft_py, encoding='utf-8')
    print(f"[stage1_research] Wrote {config_path}")

    print(f"\n[stage1_research] Stage 1 complete. Next: review {notes_path.name}, then run Stage 1b "
          f"(filings + CanalystRowMaps trace).")


if __name__ == '__main__':
    main()

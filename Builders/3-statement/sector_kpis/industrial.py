"""Industrial sector KPI defaults — GE / ETN / RTX / HON / EMR / PH / DE / CAT etc.

Canonical industrial metrics:
  - Order book / Backlog ($M)
  - Book-to-bill ratio (orders / sales)
  - Organic revenue growth (excludes M&A + FX)
  - Segment revenue (e.g. GE Aerospace / Vernova / Renewable Energy)
  - Operating margin by segment
  - Contract assets / Contract liabilities (ASC 606 percentage-of-completion)
  - Pension obligations (large BS item; service cost vs interest cost)
  - Free cash flow conversion (typically 90-100% of NI for industrials)

Industrial-specific accounting quirks vs SaaS/Consumer:
  - ASC 606 PERCENTAGE-OF-COMPLETION revenue recognition (long-cycle projects).
    Contract Assets = unbilled receivables; Contract Liabilities = customer advances/
    deferred revenue. These are NOT same as standard AR/DefRev.
  - Pension obligations: service cost in opex; interest cost + return on plan assets
    in non-op income. Mark-to-market on plan assets adjusts equity (OCI).
  - Order book LEADS revenue by 6-12 months for large-cycle products (jet engines,
    turbines). Watch book-to-bill > 1.0 for revenue acceleration ahead.

Reference tickers: GE (post-spin: Aerospace + Vernova), ETN (electrification),
RTX (Pratt & Whitney + Collins + Raytheon), HON (aerospace + automation).
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition, BuildSection


DEFAULT_KPIS: list[KPIDefinition] = [
    # ===== Order book / backlog =====
    KPIDefinition(
        key='orders',
        label='Orders ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-Q / press_release',
        forecast_method='yy_growth',
        notes='Quarterly orders booked. Leading revenue indicator by 6-12 months for long-cycle businesses.',
    ),
    KPIDefinition(
        key='backlog',
        label='Backlog ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-Q / press_release',
        forecast_method='derived',
        notes='End-of-period order book. = Prior backlog + new orders - revenue recognized.',
    ),
    KPIDefinition(
        key='book_to_bill',
        label='Book-to-bill ratio',
        units='ratio',
        number_format='0.00',
        historical_source='derived: orders / sales',
        forecast_method='hold_flat',
        notes='Critical leading indicator. >1.0 = revenue accelerating; <1.0 = decelerating. '
              'Trough cycles: B:B 0.7-0.9; peak: 1.2+.',
    ),
    KPIDefinition(
        key='backlog_quarters_cover',
        label='Backlog quarters-of-cover',
        units='quarters',
        number_format='0.0',
        historical_source='derived: backlog / qtrly revenue',
        forecast_method='hold_flat',
        notes='Forward revenue visibility. Aerospace: 4-8Q typical. Defense: 6-12Q. '
              'Watch for compression (orders slowing).',
    ),

    # ===== Segment revenue + margins =====
    KPIDefinition(
        key='segment_revenue_split',
        label='Segment revenue ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-Q segment',
        forecast_method='yy_growth',
        notes='GE: Aerospace + Vernova; RTX: Pratt+Collins+Raytheon. Forecast per segment.',
    ),
    KPIDefinition(
        key='segment_op_margin',
        label='Segment operating margin %',
        units='%',
        number_format='0.0%',
        historical_source='10-Q segment',
        forecast_method='qq_growth',
        notes='Track per-segment. Aerospace: 20-25%; defense: 12-15%; renewables: -5 to 5% currently.',
    ),
    KPIDefinition(
        key='organic_growth_pct',
        label='Organic revenue growth (Y/Y, ex-M&A + FX)',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='qq_growth',
        notes='Headline metric. Strips out acquisition contribution + currency. Cite GE/RTX call.',
    ),

    # ===== FCF + cash conversion =====
    KPIDefinition(
        key='fcf_conversion',
        label='FCF conversion (FCF / Adj NI)',
        units='%',
        number_format='0%',
        historical_source='derived',
        forecast_method='hold_flat',
        notes='Industrials target ~100%. Below 90% = WC build / capex acceleration / working capital issues.',
    ),
    KPIDefinition(
        key='pension_obligation',
        label='Net pension obligation ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-K footnote',
        forecast_method='hold_flat',
        notes='Underfunded plans = future cash drag. Watch discount rate assumptions in 10-K.',
    ),
]


SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(
        label='Order book + backlog',
        kpi_keys=['orders', 'backlog', 'book_to_bill', 'backlog_quarters_cover'],
        rationale='LEADING revenue indicators. Book-to-bill > 1.0 = revenue accelerating. '
                   'Backlog × 1/(quarters-cover) drives forward revenue.',
    ),
    BuildSection(
        label='Segment revenue + margin split',
        kpi_keys=['segment_revenue_split', 'segment_op_margin'],
        rationale='Industrials are conglomerates; forecast per-segment. Aerospace vs defense vs '
                   'renewables have very different growth + margin profiles.',
    ),
    BuildSection(
        label='Organic growth + FX',
        kpi_keys=['organic_growth_pct'],
        rationale='Strips out M&A + currency. Anchor forecast to mgmt organic growth guide.',
    ),
    BuildSection(
        label='FCF conversion',
        kpi_keys=['fcf_conversion'],
        rationale='Industrials target ~100% FCF/NI. Compression flags WC issues or capex cycle.',
    ),
    BuildSection(
        label='Pension obligation tracking',
        kpi_keys=['pension_obligation'],
        rationale='Large BS item for mature industrials. Track funded-status changes; rising discount '
                   'rates compress liability (FY22-23).',
    ),
    # Standard tail: cost % / BS days / capital alloc / FCF margin
]


TYPICAL_GUIDANCE_METRICS = [
    'revenue',
    'organic_growth_pct',
    'adj_op_income',
    'adj_eps',
    'fcf',
    'capex',
]


VA_CONSENSUS_SCHEDULES = {
    'SCH/KV': ['Revenue - Operating',
                'Operating profit/(loss) - Operating',
                'Net income - Operating',
                'EPS - Diluted - Operating',
                'Free cash flow - Operating'],
    'NMV/IS': ['Gross profit/(loss) - Operating',
                'EBITDA - Operating',
                'EBIT - Operating'],
}


SUGGESTED_PEERS = ['GE', 'ETN', 'RTX', 'HON', 'EMR', 'PH', 'DE', 'CAT', 'LMT']


SECTOR_NOTES = [
    'ASC 606 percentage-of-completion: Contract Assets ≠ AR; Contract Liabilities ≠ DefRev. '
    'These bundle UNBILLED RECEIVABLES + CUSTOMER ADVANCES. Map to firm-template slot r283 '
    '(Other LT liabilities) and r265/r272 (Other assets) — NOT r262/r279.',
    'Pension service cost vs interest cost split: service cost in opex (compresses GM); '
    'interest cost + return on plan assets in non-op income (r244 Other income). Mgmt often '
    'guides "ex mark-to-market" Adj EPS — strip out the M-t-M when modeling.',
    'Book-to-bill > 1.0 forward-leads revenue. Watch GE Aerospace order intake quarterly. '
    'Backlog × (1 / qtrs-cover) = quarterly revenue run-rate.',
    'M&A is COMMON — track integration revenue separately. GE post-spin pro-forma comparisons '
    'are not directly comparable to prior year.',
    'Defense backlog has LONGER conversion (8-12Q); commercial aerospace 4-6Q.',
]


INDUSTRIAL_REPORTED_LINE_EXTENSIONS = {
    # ASC 606 line items
    'contract assets': 265,            # Other current assets bucket
    'contract liabilities': 283,        # Other LT liabilities (often combined cur+LT in reported)
    'contract liabilities, current': 279,  # When split, current goes to DefRev slot
    'unbilled receivables': 265,
    'customer advances': 283,
    # Pension
    'net pension obligation': 283,
    'pension and other postretirement benefit obligations': 283,
    'pension service cost': 238,        # G&A slot for service cost
    'pension interest cost': 244,        # Other income (non-op)
    'mark-to-market on pension plan assets': 244,
    # Segment-specific
    'aerospace segment revenue': 232,
    'defense segment revenue': 232,
    'commercial revenue': 232,
}


def wire_industrial_model_forecast(ws_model, ws_build, config, ctx):
    """Industrial Model tab forecast wiring. Delegates to consumer_brand for v1 since
    the Model forecast mechanics (margin% × revenue, BS days × revenue) match.
    Industrial-specific quirks (ASC 606 contract assets/liabilities, pension service
    vs interest cost split) require analyst overrides in <ticker>_overrides.py;
    Stage 6 wire-up handled inline by the generic consumer_brand wire function. Will
    be specialized when GE / RTX ticker built end-to-end.
    """
    from . import consumer_brand
    consumer_brand.wire_consumer_brand_model_forecast(ws_model, ws_build, config, ctx)


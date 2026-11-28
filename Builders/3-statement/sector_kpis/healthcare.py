"""Healthcare insurer / managed-care sector KPI defaults — UNH / ELV / HUM / CI / CVS.

Canonical health-insurer metrics:
  - Total members (millions) — primary revenue lever
  - Per-member-per-month (PMPM) revenue
  - Medical Loss Ratio (MLR / Benefit Ratio) — core profitability metric
  - SG&A ratio (operating efficiency)
  - Operating margin
  - Segment splits (Commercial / Medicare Advantage / Medicaid)

Sector-specific accounting quirks:
  - Medical claims liabilities (IBNR — Incurred But Not Reported) — large BS reserve
    that releases/builds based on actuarial estimates. Material P&L impact.
  - Premium revenue (recognized as services provided over coverage period)
  - Rebate accruals (pharma rebates, MLR rebates to enrollees)
  - Investment income on float (insurance reserves invested)
  - Risk-based capital + statutory reserves (regulatory floor)

Reference tickers: UNH (UnitedHealthcare + Optum); ELV (Anthem Blue Cross blue family);
HUM (Medicare-heavy); CI (Cigna + Express Scripts PBM).
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ticker_config import KPIDefinition, BuildSection


DEFAULT_KPIS: list[KPIDefinition] = [
    # ===== Membership =====
    KPIDefinition(
        key='total_members',
        label='Total medical members (M)',
        units='M',
        number_format='#,##0.0',
        historical_source='press_release / 10-Q',
        forecast_method='yy_growth',
        notes='Primary revenue lever. Track by segment: Commercial / Medicare Advantage / Medicaid / Individual.',
    ),
    KPIDefinition(
        key='members_commercial',
        label='Commercial members (M)',
        units='M',
        number_format='#,##0.0',
        historical_source='press_release / 10-Q',
        forecast_method='qq_growth',
        notes='Employer-sponsored + individual exchanges. Watch attrition vs new sales.',
    ),
    KPIDefinition(
        key='members_ma',
        label='Medicare Advantage members (M)',
        units='M',
        number_format='#,##0.0',
        historical_source='press_release / 10-Q',
        forecast_method='qq_growth',
        notes='Higher PMPM than commercial. Annual open enrollment drives Q1 swings. CMS Star ratings critical.',
    ),
    KPIDefinition(
        key='members_medicaid',
        label='Medicaid members (M)',
        units='M',
        number_format='#,##0.0',
        historical_source='press_release / 10-Q',
        forecast_method='qq_growth',
        notes='State contracts. Watch redetermination cycles + new state wins/losses.',
    ),

    # ===== PMPM economics =====
    KPIDefinition(
        key='pmpm_revenue',
        label='PMPM revenue ($/member/month)',
        units='$',
        number_format='"$"#,##0',
        historical_source='derived: premium_rev / (avg_members × 12)',
        forecast_method='qq_growth',
        notes='Premium revenue per enrolled member per month. Watch mix shift (MA PMPM > commercial).',
    ),
    KPIDefinition(
        key='pmpm_medical_cost',
        label='PMPM medical cost ($/member/month)',
        units='$',
        number_format='"$"#,##0',
        historical_source='derived',
        forecast_method='qq_growth',
        notes='Cost of medical claims per member per month. Includes hospital + physician + pharma.',
    ),

    # ===== Loss ratios =====
    KPIDefinition(
        key='medical_loss_ratio',
        label='Medical Loss Ratio (MLR / Benefit Ratio) %',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
        notes='Medical claims / premium revenue. Target 81-83% for managed care. >85% = compression; '
              '<80% = risk of MLR rebates to enrollees (regulated minimum).',
    ),
    KPIDefinition(
        key='sga_ratio',
        label='SG&A ratio %',
        units='%',
        number_format='0.0%',
        historical_source='derived',
        forecast_method='hold_flat',
        notes='Operating leverage indicator. Target 13-15% for scaled players. Watch tech-platform '
              'amortization (Optum, Sapphire, Anthem Connect).',
    ),
    KPIDefinition(
        key='operating_margin',
        label='Operating margin %',
        units='%',
        number_format='0.0%',
        historical_source='press_release',
        forecast_method='hold_flat',
        notes='Premium - medical costs - SG&A. Target 6-9%. UNH ~8% historically.',
    ),

    # ===== Reserves =====
    KPIDefinition(
        key='medical_claims_liability',
        label='Medical claims liability ($M)',
        units='$M',
        number_format='#,##0',
        historical_source='10-K balance sheet',
        forecast_method='hold_flat',
        notes='IBNR + reported-but-unpaid claims reserve. Large BS item. Watch days-claims-payable trend.',
    ),
    KPIDefinition(
        key='days_claims_payable',
        label='Days claims payable',
        units='days',
        number_format='0',
        historical_source='derived: claims_liab × 91 / medical_costs',
        forecast_method='hold_flat',
        notes='Reserve adequacy. Target 45-55 days. Falling = reserve release (boosts current EPS); '
              'rising = reserve build (pressures current EPS).',
    ),
]


SUGGESTED_SECTIONS: list[BuildSection] = [
    BuildSection(
        label='Membership growth',
        kpi_keys=['total_members', 'members_commercial', 'members_ma', 'members_medicaid'],
        rationale='Members × PMPM = revenue. Forecast by segment (each has different growth + PMPM).',
    ),
    BuildSection(
        label='PMPM economics',
        kpi_keys=['pmpm_revenue', 'pmpm_medical_cost'],
        rationale='Per-member-per-month decomposition. Watch MA vs commercial mix; PMPM grows ~5% '
                   'with medical inflation but mix shift accelerates.',
    ),
    BuildSection(
        label='Loss ratios + operating margin',
        kpi_keys=['medical_loss_ratio', 'sga_ratio', 'operating_margin'],
        rationale='Core profitability lens. MLR target 81-83%; watch utilization trends (post-COVID '
                   'pent-up demand normalization affects MLR).',
    ),
    BuildSection(
        label='Claims reserves + days-payable',
        kpi_keys=['medical_claims_liability', 'days_claims_payable'],
        rationale='Reserve adequacy + cash conversion. Days-claims-payable trend signals reserve '
                   'release/build cycles that flow through EPS.',
    ),
    # Standard tail: cost % / BS days / capital alloc / FCF margin
]


TYPICAL_GUIDANCE_METRICS = [
    'revenue',
    'medical_loss_ratio',
    'adj_eps',
    'fcf',
    'operating_margin',
]


VA_CONSENSUS_SCHEDULES = {
    'SCH/KV': ['Revenue - Operating',
                'Operating profit/(loss) - Operating',
                'Net income - Operating',
                'EPS - Diluted - Operating',
                'Free cash flow - Operating'],
    'NMV/IS': ['Gross profit/(loss) - Operating',
                'EBITDA - Operating'],
}


SUGGESTED_PEERS = ['UNH', 'ELV', 'HUM', 'CI', 'CVS', 'CNC']


SECTOR_NOTES = [
    'Medical claims liability (IBNR) is a HUGE BS item — Q3-23 UNH $30B+. Maps to firm-template '
    'r276 Accrued or r283 Other LT liab (depends on cur/noncur split in 10-K).',
    'PMPM × Member-months = premium revenue. PMPM grows with medical inflation (~5% normal); MA '
    'PMPM ~3x commercial PMPM, so mix shift to MA drives reported PMPM growth.',
    'MLR target 81-83%. Below 80% triggers MLR rebates to enrollees (ACA requirement); above 85% '
    'signals utilization spike (e.g., post-COVID pent-up demand surge in 2023).',
    'Q1 quarter is OUTLIER for membership: annual open enrollment + Medicare Advantage shifts. '
    'Normalize Y/Y on Q2-Q4 sequential trends.',
    'Optum (UNH) is BIG and growing — separate it from UnitedHealthcare in segment splits.',
    'CMS Star ratings drive MA bonus payments — 4.0+ stars = ~5% revenue uplift. Track via '
    'CMS published ratings.',
]


# Consumed by stage1b_value_match.py via load_sector_extensions() (wired 2026-06-11, UNH).
# Keys may be section-scoped with an 'is|' / 'bs|' / 'cf|' prefix to disambiguate labels
# that collide across statements (level on the BS vs change in the CF, or pre-tax NCI on
# the IS vs equity NCI on the BS). Sector entries take precedence over the global dict.
HEALTHCARE_REPORTED_LINE_EXTENSIONS = {
    # Healthcare-specific BS items
    'medical claims liability': 276,        # Accrued bucket
    'medical claims liabilities': 276,
    'unpaid claims liabilities': 276,
    'health care costs payable': 276,
    'medical and other accruals': 276,
    'bs|medical costs payable': 276,        # UNH label — the IBNR/claims reserve (level)
    'cf|medical costs payable': 308,        # UNH label — change in claims reserve (accrued-change slot)
    'bs|accounts payable and accrued liabilities': 275,  # combined AP line -> AP slot (276 holds claims liab)
    'bs|other current liabilities': 278,    # claims-adjacent payables; r276 taken by medical costs payable
    'unearned revenues': 279,               # Premium received in advance
    'unearned premiums': 279,
    'risk-based capital': 283,
    'bs|other current receivables': 264,    # pharma-rebate receivables etc. (prepaid/other slot family)
    'bs|other liabilities': 283,            # other non-current liabilities (bare label form)
    'bs|redeemable noncontrolling interests': 292,    # mezzanine NCI -> NCI slot (bundle with nonredeemable at CP1)
    'bs|nonredeemable noncontrolling interests': 292, # longer key so it doesn't lose to the 'redeemable...' substring
    'cf|other noncash, net': 303,           # other non-cash add-backs
    # Insurance segment-specific IS items
    'premium revenue': 232,
    'services revenue': 232,
    'medical costs': 233,                    # Cost of claims (COGS equivalent)
    'benefits expense': 233,
    'cost of products and services sold': 233,
    'is|cost of products sold': 235,         # UNH OptumRx drug COGS — own opex slot (relabelled)
    'operating costs': 238,                  # SG&A bucket
    'is|loss on sale of subsidiary and subsidiaries held for sale': 245,  # non-operating, pre-tax
    'is|earnings attributable to noncontrolling interests': 254,          # post-tax NCI line
    # CF items
    'cf|net earnings': 297,
    'share-based compensation': 300,         # hyphenated variant (global dict has space form)
    'cf|loss on sale of subsidiary and subsidiaries held for sale': 303,  # non-cash add-back family
}


def build_healthcare_build_tab(out_wb, can_ws, config, ctx):
    """Healthcare Build tab (UNH first exercise, 2026-06-12).

    Delegates to the SEMIS build tab — the structural cousin for an ASC-280 segment
    company: standard driver rows (cost %, BS days, capital allocation, FCF margin via
    consumer_brand) + REPORTABLE SEGMENTS (segment revenue + OI + margin, hist-tied,
    forecast via per-FY `oi_margin_forecast_curve` — the healthcare margin-RECOVERY
    story) + REVENUE BY PLATFORM (for a payer: line-of-business rows, e.g. UNH
    E&I / M&R / C&S / Global / Optum segments / eliminations, each forecast by an
    independent YoY curve calibrated from members x PMPM) summing to a bottoms-up
    'Total platform revenue' that DRIVES Model r232 (M2 gate).

    Healthcare KPI context (members by line, PMPM, LOB MLRs, DCP) lives in the ticker
    config's curve rationale + methodology; the LOB platform rows ARE the members x PMPM
    output at the grain the company discloses.
    """
    from . import semis
    return semis.build_semis_build_tab(out_wb, can_ws, config, ctx)


def wire_healthcare_model_forecast(ws_model, ws_build, config, ctx):
    """Healthcare insurer Model tab forecast wiring (2026-06-12, UNH first exercise).

    Delegates to the SEMIS wire: consumer_brand cost%/BS/CF wiring + the r232 override
    that points consolidated revenue at the Build tab's bottoms-up 'Total platform
    revenue' (Σ line-of-business rows). The MLR expresses through the medical-costs
    cost curve (template COGS slot r233 = MCR x premium share of revenue); claims
    reserve (MCP) flows through the accrued-days driver against the r276 slot.
    """
    from . import semis
    semis.wire_semis_model_forecast(ws_model, ws_build, config, ctx)

    # UNH-class payers report D&A as a SEPARATE operating-cost line in the IS (template slot
    # r239, relabelled). The consumer_brand wire drives no r239 forecast (restructuring slot
    # defaults to 0), which silently EXCLUDES D&A from forecast GAAP EBIT (+$4.2bn/yr at UNH,
    # caught by va_delta 2026-06-12). Drive r239 forecast = the Build 'd&a % of revenue' driver
    # x revenue — same driver row that feeds r61/r298, so EBITDA stays correct (r103 = r70 - r61).
    # Gated: only fires when the config maps an IS row at slot 239 (hist D&A present).
    if 239 in (config.canalyst_row_maps.is_rows or {}):
        from openpyxl.utils import get_column_letter
        TPL_QTR_COLS_FCST = ctx['TPL_QTR_COLS_FCST']
        _da_row = None
        for rr in range(1, ws_build.max_row + 1):
            v = ws_build.cell(rr, 1).value
            if isinstance(v, str) and v.strip().lower().startswith('d&a % of revenue'):
                _da_row = rr
                break
        if _da_row is not None:
            for tpl_col in TPL_QTR_COLS_FCST:
                cl = get_column_letter(tpl_col)
                ws_model.cell(239, tpl_col).value = f"=Build!{cl}{_da_row}*{cl}232"
                ws_model.cell(239, tpl_col).number_format = '#,##0.0;(#,##0.0)'


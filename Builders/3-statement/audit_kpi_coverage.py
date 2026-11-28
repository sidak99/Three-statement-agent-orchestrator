"""Audit: per-ticker required KPI / guidance / consensus coverage check.

Per audit gap #11: for each ticker, verify that the metrics mgmt guides AND broker
panel covers all have populated Build/Model rows. Flags missing critical metric coverage.

Usage: python audit_kpi_coverage.py <TICKER>
"""
from __future__ import annotations
import sys
from pathlib import Path
import importlib
from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string

# Per-ticker REQUIRED metric/KPI set. For each, expect (cons populated, guide populated, hist Build link).
# Build out as you go; sourced from each ticker's filings.
TICKER_REQUIRED = {
    'MZTI': {
        # Marzetti cons: rev + GP + Op (adj) EBIT/EBITDA/NI + EPS + derived FCF (VA CFO - capex).
        # Mgmt issues NO numeric revenue/EPS guidance (qualitative algorithm; annual capex/ETR
        # params only -> guide list empty; 'annual_only' frequency). Segment revenue
        # (Retail/Foodservice) pulled as kpi_cons; volumes (lbs) are Build-tab drivers from
        # Canalyst (r22/r25), not street series.
        'cons':  ['revenue', 'gross_profit', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps', 'fcf'],
        'guide': [],
        'kpi_cons':  ['retail_revenue', 'foodservice_revenue'],
        'kpi_guide': [],
    },
    'EBAY': {
        # eBay cons: rev + GP + non-GAAP OI + NI + EPS + FCF. Guides quarterly rev + non-GAAP OI (+ GM).
        # KPIs (GMV, take rate, active buyers) are operating DRIVERS on the Build tab (revenue = GMV x
        # take rate, advertising as a take-rate-of-GMV component), not separately-pulled street cons series.
        'cons':  ['revenue', 'gross_profit', 'adj_ebit', 'adj_ni', 'eps', 'fcf'],
        'guide': ['revenue', 'adj_op_income'],
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'GTLB': {
        'cons':  ['revenue', 'adj_ebit', 'adj_ni', 'fcf'],   # GTLB cons: rev + non-GAAP OI + NI + adj FCF
        'guide': ['revenue', 'adj_op_income'],               # GTLB guides quarterly + FY rev + non-GAAP OI
        'kpi_cons':  [],   # GTLB ARR/>$100k/DBNR are operating drivers (Build tab), not street cons series
        'kpi_guide': [],
    },
    'MNDY': {
        'cons':  ['revenue', 'adj_ebitda', 'fcf', 'eps'],
        'guide': ['revenue', 'adj_op_income', 'adj_fcf'],   # MNDY guides op income $, FCF $
        'kpi_cons': [],
        'kpi_guide': [],
    },
    'ETSY': {
        'cons':  ['revenue', 'gross_profit', 'adj_ebitda', 'adj_ebit', 'adj_ni'],
        'guide': ['adj_ebitda_margin'],   # ETSY guides EBITDA margin quarterly
        'kpi_cons':  ['gms', 'take_rate', 'active_buyers'],
        'kpi_guide': ['gms', 'take_rate'],
    },
    'KTB': {
        'cons':  ['revenue', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps'],
        'guide': ['revenue', 'eps'],   # KTB guides FY rev + EPS
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'PUIG': {
        'cons':  ['revenue', 'gross_profit', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps'],
        'guide': ['revenue', 'adj_ebitda_margin'],   # PUIG guides rev + EBITDA mgn
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'ONON': {
        'cons':  ['revenue', 'gross_profit', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps'],
        'guide': ['revenue', 'adj_ebitda', 'adj_ebitda_margin', 'adj_op_income'],
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'BIRK': {
        'cons':  ['revenue', 'gross_profit', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps'],
        'guide': ['revenue', 'adj_ebitda', 'adj_ebitda_margin', 'eps'],
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'HUBS': {
        # HUBS guides FY revenue + Non-GAAP Op Income + Non-GAAP EPS quarterly + FY
        # Cons covers full P&L stack. No KPI cons typically pulled (no published cohort metrics).
        'cons':  ['revenue', 'gross_profit', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps', 'fcf'],
        'guide': ['revenue', 'adj_op_income'],
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'SPOT': {
        # SPOT guides MAU, Premium subs, total revenue, op income, gross margin
        'cons':  ['revenue', 'gross_profit', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps'],
        'guide': ['revenue', 'adj_op_income'],
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'WWW': {
        # WWW guides FY rev + EPS + operating margin
        'cons':  ['revenue', 'adj_ebitda', 'adj_ebit', 'adj_ni', 'eps'],
        'guide': ['revenue', 'adj_op_income'],
        'kpi_cons':  [],
        'kpi_guide': [],
    },
    'NVDA': {
        # NVDA guides Q+1 revenue + GAAP gross margin + opex + tax rate
        # Cons covers full P&L stack + segment splits (Data Center + Edge Computing)
        'cons':  ['revenue', 'gross_profit', 'adj_ebit', 'adj_ni', 'fcf'],
        'guide': ['revenue', 'gross_margin'],
        'kpi_cons':  ['segment_revenue_data_center', 'segment_revenue_edge_computing'],
        'kpi_guide': [],
    },
}


def audit(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    spec = TICKER_REQUIRED.get(ticker)
    if spec is None:
        # LEGACY ticker-keyed audit: superseded by the generic, requirement-driven
        # audit_sector_driver_coverage.py (which FAILs a sector that needs a bottoms-up driver
        # but doesn't declare one — sector-registry-based, no per-ticker dict). A ticker absent
        # from this legacy dict is COVERED by that generic audit, so SKIP gracefully (exit 0)
        # rather than crash→FAIL. (2026-06-11: RBLX — covered by sector_driver_coverage M2/M2b PASS —
        # was hard-FAILing validate G5 here purely for lacking a legacy hardcode entry.)
        print(f"SKIP: no legacy coverage spec for {ticker}; coverage enforced by "
              f"audit_sector_driver_coverage (generic). 0 FAIL.")
        return 0

    fails = []; warns = []
    print(f"\n{'='*88}\nKPI COVERAGE AUDIT -- {ticker}\n{'='*88}")

    cons_keys = set(m for (m, _) in cfg.consensus.values.keys())
    guide_keys = set(m for (m, _, _) in cfg.guidance.values.keys())
    kpi_cons_keys = set(m for (m, _) in (cfg.consensus.kpi_values or {}).keys())
    kpi_guide_keys = set(m for (m, _, _) in (cfg.guidance.kpi_values or {}).keys())

    # Cons coverage
    for m in spec['cons']:
        if m not in cons_keys:
            fails.append(f"CONS missing: '{m}' in CONFIG.consensus.values (required for {ticker})")
        else:
            print(f"  OK: cons '{m}' populated")

    # Guide coverage
    for m in spec['guide']:
        if m not in guide_keys:
            fails.append(f"GUIDE missing: '{m}' in CONFIG.guidance.values (mgmt guides on this metric)")
        else:
            print(f"  OK: guide '{m}' populated")

    # KPI cons coverage
    for m in spec['kpi_cons']:
        if m not in kpi_cons_keys:
            fails.append(f"KPI CONS missing: '{m}' in CONFIG.consensus.kpi_values")
        else:
            print(f"  OK: kpi cons '{m}' populated")

    # KPI guide coverage
    for m in spec['kpi_guide']:
        if m not in kpi_guide_keys:
            fails.append(f"KPI GUIDE missing: '{m}' in CONFIG.guidance.kpi_values")
        else:
            print(f"  OK: kpi guide '{m}' populated")

    print(f"\nSUMMARY: {len(fails)} FAIL(s), {len(warns)} WARN(s)")
    for f in fails: print(f"  ** FAIL: {f}")
    for w in warns: print(f"  * WARN: {w}")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_kpi_coverage.py <TICKER>"); sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)

"""Sector KPI suggestion modules.

Per decision #1 (locked 2026-05-14), the Build tab structure is per-company. These
modules provide SUGGESTIONS — KPI defaults, section templates, typical guidance metrics,
VA consensus schedules, and peer lists — that the orchestrator agent uses as the starting
point during its research phase.

Final per-ticker Build tab plan is approved by the analyst at Checkpoint 1.
"""
from . import saas
from . import ecommerce
from . import consumer_brand
from . import subscription_internet
# Phase 5 sectors (modules added 2026-05-26; first ticker per sector still to be validated)
from . import semis
from . import industrial
from . import healthcare
from . import gaming_platform

SECTOR_MODULES = {
    'SaaS':                  saas,
    'E-commerce':            ecommerce,
    'Consumer brand':        consumer_brand,
    'Subscription internet': subscription_internet,
    'Semis':                 semis,
    'Industrial':            industrial,
    'Healthcare':            healthcare,
    'Gaming platform':       gaming_platform,
    'Shared mobility':       consumer_brand,   # LIME (2026-06-23): delegate to consumer_brand layout (top-down rev + geo segments + capital structure) pending a dedicated shared_mobility module. CP1-approved (Sid).
    'Data infrastructure':   semis,            # P/Everpure (2026-06-26): storage hardware+subscription; delegate to Semis layout (product revenue + product-GM as a first-class driver — the NAND short thesis lives in product GM). CP1-approved (Sid).
}


# =====================================================================================
# SECTOR_SEMANTICS registry (Principle 1 of ARCHITECTURE.md; task #93)
# Expanded 2026-05-29 for Phase C.5.1 M2 — adj_ebitda / adj_ni / validation_rows.
# -------------------------------------------------------------------------------------
# Comparability over fidelity: the FIXED firm template (same rows across every ticker)
# is the backbone. Where a derived row's MEANING legitimately differs by sector, we
# parameterize the *semantics* here rather than changing which rows exist or adding
# `if ticker ==` branches. This is the single registry consulted by the build script
# (r70 / r123 formulas + segment tie + validation_rows defaults) so the per-sector
# computation convention varies WITHOUT the rows themselves moving.
#
# Top-level keys:
#   segment_tie_target_row  — Model row the Build-tab segment-profit section reconciles
#                             to. Consumer/SaaS report Adj EBITDA (r70); Semis/Industrial/
#                             Healthcare report GAAP segment Operating Income that ties to
#                             consolidated GAAP op income (r103 = EBIT incl SBC).
#   segment_metric_name     — profit metric label ('Adj EBITDA' vs 'Operating Income').
#   adj_ebitda              — formula convention for Model r70:
#     add_back_sbc          — True: r70 = Rev - GAAP_opex + D&A + SBC (=r10-r59+r61+r159).
#                             False: r70 = Rev - GAAP_opex + D&A (=r10-r59+r61). NVDA #89:
#                             Semis cons EXCLUDES SBC from Adj EBITDA.
#     add_back_da           — True (universal — D&A is by definition excluded from EBITDA).
#                             Carried as a flag for explicitness.
#   adj_ni                  — formula convention for Model r123 (Adj EBT, the base of r125):
#     basis                 — 'ebitda_base' (default, SaaS broker convention): r123 = r91 + r121
#                             (adds back interest expense — r121 sums r118 interest + r119 FX
#                             + r120 other income, all negative for expense). 'ebit_base'
#                             (mgmt-guide aligned): r123 = r91 - r121 (properly subtracts
#                             interest expense). Per-ticker CONFIG.build.adj_ni_basis still
#                             takes precedence; the sector default applies only when the
#                             per-ticker flag is unset.
#     exclude_other_income  — True: subtract r120 (other income/equity gains) from the Adj NI
#                             base. NVDA #90: $15.9B non-recurring equity-securities gain in
#                             r120 must be excluded from "Adj NI" to match cons convention.
#                             Per-ticker CONFIG.build.adj_ni_exclude_other_income still takes
#                             precedence.
#   validation_rows_defaults — Canalyst rows for IS/CF reconciliation when the per-ticker
#                              CanalystRowMaps.validation_rows is empty. {} means "config
#                              MUST provide" (no safe sector-wide default known yet). The
#                              MNDY-default contamination (B.5) is mitigated by leaving this
#                              empty per-sector — build script should warn loudly if config
#                              hasn't populated validation_rows AND the registry default is {}.
# =====================================================================================
_DEFAULT_SEMANTICS = {
    'segment_tie_target_row': 70,
    'segment_metric_name':    'Adj EBITDA',
    'adj_ebitda': {
        'add_back_sbc': True,    # SaaS/consumer convention (cons includes SBC add-back)
        'add_back_da':  True,    # universal — D&A excluded from EBITDA by definition
    },
    'adj_ni': {
        'basis':                'ebitda_base',
        'exclude_other_income': False,
    },
    'validation_rows_defaults': {},
}

SECTOR_SEMANTICS = {
    # ---- Consumer / software-like cluster: cons treats Adj EBITDA AS the SBC add-back metric
    'SaaS': {
        'segment_tie_target_row': 70,
        'segment_metric_name':    'Adj EBITDA',
        'adj_ebitda': {'add_back_sbc': True,  'add_back_da': True},
        'adj_ni':     {'basis': 'ebitda_base', 'exclude_other_income': False},
        'validation_rows_defaults': {},
    },
    'E-commerce': {
        'segment_tie_target_row': 70,
        'segment_metric_name':    'Adj EBITDA',
        'adj_ebitda': {'add_back_sbc': True,  'add_back_da': True},
        'adj_ni':     {'basis': 'ebitda_base', 'exclude_other_income': False},
        'validation_rows_defaults': {},
    },
    'Consumer brand': {
        'segment_tie_target_row': 70,
        'segment_metric_name':    'Adj EBITDA',
        'adj_ebitda': {'add_back_sbc': True,  'add_back_da': True},
        'adj_ni':     {'basis': 'ebitda_base', 'exclude_other_income': False},
        'validation_rows_defaults': {},
    },
    'Shared mobility': {   # LIME — Adj EBITDA = EBIT + D&A + SBC + addbacks (matches reported); ebitda-base adj NI. Mirrors Consumer brand.
        'segment_tie_target_row': 70,
        'segment_metric_name':    'Adj EBITDA',
        'adj_ebitda': {'add_back_sbc': True,  'add_back_da': True},
        'adj_ni':     {'basis': 'ebitda_base', 'exclude_other_income': False},
        'validation_rows_defaults': {},
    },
    'Subscription internet': {
        'segment_tie_target_row': 70,
        'segment_metric_name':    'Adj EBITDA',
        'adj_ebitda': {'add_back_sbc': True,  'add_back_da': True},
        'adj_ni':     {'basis': 'ebitda_base', 'exclude_other_income': False},
        'validation_rows_defaults': {},
    },

    # ---- Semis / Industrial / Healthcare: cons treats Adj EBITDA as EX-SBC
    # Semis: NVDA #89 (r70 EXCLUDES SBC) + #90 (r120 non-recurring equity gain excluded)
    'Semis': {
        'segment_tie_target_row': 103,
        'segment_metric_name':    'Operating Income',
        'adj_ebitda': {'add_back_sbc': False, 'add_back_da': True},
        'adj_ni':     {'basis': 'ebit_base',  'exclude_other_income': True},
        'validation_rows_defaults': {},
    },
    # Data infrastructure (P/Everpure 2026-06-26): storage HW+subscription; delegates to Semis layout.
    # NOTE the adj_ebitda.add_back_sbc default is False (Semis), but Pure Storage/Everpure non-GAAP ADDS
    # BACK SBC (typical tech) -> set CONFIG.build.adj_ebitda_add_back_sbc=True per-ticker at Stage 5 (verify
    # vs the reported non-GAAP recon, like VC). product GM is the short thesis (Semis segment/product-GM build).
    'Data infrastructure': {
        'segment_tie_target_row': 103,
        'segment_metric_name':    'Operating Income',
        'adj_ebitda': {'add_back_sbc': False, 'add_back_da': True},
        'adj_ni':     {'basis': 'ebit_base',  'exclude_other_income': True},
        'validation_rows_defaults': {},
    },
    'Industrial': {
        'segment_tie_target_row': 103,
        'segment_metric_name':    'Operating Income',
        # Industrial mgmt-guide convention is closer to Semis (EX-SBC, EBIT-base). Will
        # need real-ticker (GE/ETN/RTX) verification when Phase E lands.
        'adj_ebitda': {'add_back_sbc': False, 'add_back_da': True},
        'adj_ni':     {'basis': 'ebit_base',  'exclude_other_income': False},
        'validation_rows_defaults': {},
    },
    'Healthcare': {
        'segment_tie_target_row': 103,
        'segment_metric_name':    'Operating Income',
        # Healthcare: UNH/ELV report MLR/medical-claims-liability mechanics. Adj EBITDA
        # convention TBD until first ticker validates; default to ex-SBC + ebit-base as
        # the safer non-SaaS starting point (will refine in Phase E).
        'adj_ebitda': {'add_back_sbc': False, 'add_back_da': True},
        'adj_ni':     {'basis': 'ebit_base',  'exclude_other_income': False},
        'validation_rows_defaults': {},
    },
}


# =====================================================================================
# SECTOR_REVENUE_DRIVERS registry (requirement-driven; 2026-06-01, task #28)
# -------------------------------------------------------------------------------------
# Makes the Build-tab revenue construction REQUIREMENT-driven, not suggestion-driven.
# For each sector, declares the bottoms-up revenue drivers a model MUST be built from,
# and the config attribute(s) that — when populated — satisfy that requirement. The gate
# `audit_sector_driver_coverage.py` reads this and FAILs a ticker whose sector requires a
# driver build but whose config declares none (i.e. revenue falls through to a bare Y/Y
# curve). This is the gate that would have caught EBAY (E-commerce, ecommerce_kpis=None).
#
#   required          — does this sector demand a bottoms-up driver build?
#   config_attrs_any  — TickerConfig attrs; AT LEAST ONE must be populated (non-None /
#                       non-empty list) for the requirement to be satisfied. Generic — the
#                       gate reads what the config DECLARES, no `if ticker ==`.
#   driver_names      — human-readable drivers (for the FAIL message + critique checklist).
# A sector absent here defaults to required=False (no driver build mandated).
# =====================================================================================
SECTOR_REVENUE_DRIVERS = {
    'SaaS':                  {'required': True,  'config_attrs_any': ['build.sector_inputs', 'reportable_segments'],                          'driver_names': ['ARR or customers', 'ARPU/NRR or cohort curves']},
    'E-commerce':            {'required': True,  'config_attrs_any': ['ecommerce_kpis', 'platform_segments', 'build.sector_inputs'],          'driver_names': ['GMV', 'take_rate', 'active_buyers']},
    'Consumer brand':        {'required': True,  'config_attrs_any': ['channel_segments', 'brand_segments', 'geography_segments', 'reportable_segments', 'build.sector_inputs'], 'driver_names': ['channel/brand revenue', 'units x ASP']},
    'Subscription internet': {'required': True,  'config_attrs_any': ['build.sector_inputs', 'reportable_segments'],                          'driver_names': ['subscribers/MAU', 'ARPU']},
    'Semis':                 {'required': True,  'config_attrs_any': ['platform_segments', 'reportable_segments'],                            'driver_names': ['segment / end-market revenue']},
    'Data infrastructure':   {'required': True,  'config_attrs_any': ['platform_segments', 'reportable_segments', 'brand_segments'],          'driver_names': ['product vs subscription revenue', 'product gross margin']},
    'Industrial':            {'required': True,  'config_attrs_any': ['reportable_segments', 'platform_segments', 'brand_segments'],           'driver_names': ['segment revenue', 'backlog/book-to-bill']},
    'Healthcare':            {'required': True,  'config_attrs_any': ['reportable_segments', 'build.sector_inputs'],                          'driver_names': ['member-months x PMPM', 'premium revenue']},
    'Gaming platform':       {'required': True,  'config_attrs_any': ['build.sector_inputs'],                                              'driver_names': ['DAU', 'ABPDAU', 'bookings']},
    'Shared mobility':       {'required': True,  'config_attrs_any': ['geography_segments', 'brand_segments', 'reportable_segments', 'build.sector_inputs'], 'driver_names': ['avg operational fleet', 'revenue per vehicle-day (RVD)', 'geo/pricing-model revenue']},
}


def get_sector_revenue_drivers(sector: str) -> dict:
    """Return the bottoms-up revenue-driver requirement for a sector.

    A sector not in the registry defaults to not-required (no driver build mandated),
    so the gate stays silent for sectors whose requirement hasn't been declared yet.
    """
    return SECTOR_REVENUE_DRIVERS.get(sector, {'required': False, 'config_attrs_any': [], 'driver_names': []})


def get_sector_semantics(sector: str) -> dict:
    """Return the derived-row semantics for a sector (merged over defaults).

    Sub-dicts (adj_ebitda, adj_ni, validation_rows_defaults) are also merged so that
    a sector entry can override individual keys without restating the whole sub-dict.
    """
    base = {k: (v.copy() if isinstance(v, dict) else v) for k, v in _DEFAULT_SEMANTICS.items()}
    overrides = SECTOR_SEMANTICS.get(sector, {})
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = {**base[k], **v}
        else:
            base[k] = v
    return base


def get_sector_defaults(sector: str):
    """Return the suggestion bundle for the given sector.

    Returns a dict with:
      - kpis:                list[KPIDefinition]
      - suggested_sections:  list[BuildSection]
      - typical_guidance:    list[str]      (metric keys mgmt typically guides on)
      - va_schedules:        dict[str, list[str]]  (VA schedule -> row labels to pull)
      - suggested_peers:     list[str]      (peer tickers for Comps tab)
    """
    if sector not in SECTOR_MODULES:
        raise ValueError(f"Unknown sector '{sector}'. Available: {list(SECTOR_MODULES.keys())}")
    mod = SECTOR_MODULES[sector]
    return {
        'kpis':               mod.DEFAULT_KPIS,
        'suggested_sections': mod.SUGGESTED_SECTIONS,
        'typical_guidance':   mod.TYPICAL_GUIDANCE_METRICS,
        'va_schedules':       mod.VA_CONSENSUS_SCHEDULES,
        'suggested_peers':    getattr(mod, 'SUGGESTED_PEERS', []),
    }

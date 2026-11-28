"""Per-ticker configuration schema for the generic 3-statement model builder.

The orchestrator agent (see `Alt-Data\\skills\\3statement_orchestrator_agent.md`)
fills in a `TickerConfig` after running KPI selection + forecast-curve checkpoints
with the analyst, then passes it to `build_3statement_model.build(config)`.

Reflects 16 design decisions locked 2026-05-14 / 2026-05-15:
  1. Build tab structure is per-company (BuildTabPlan), drafted in research, approved at CP1
  2. Canalyst quirks live in a per-ticker <ticker>_overrides.py module
  3. Refresh mode (no schema impact — orchestrator state machine)
  4. Free-form `assumption_overrides` per ScenarioCase
  5. Canalyst path convention (handled in Identity.canalyst_path)
  6. Research scope (no schema impact — orchestrator stage logic)
  7. SUPERSEDED by #14 — see below
  8. Explicit `is_fx_reporter: bool` in Identity
  9. Sector module sourcing (no schema impact)
 10. Status metadata in <ticker>_status.json sidecar — NOT in this config
 11. Methodology brief (no schema impact)
 12. Agent invocation (no schema impact)
 13. Comps tab opt-in + peer list
 14. ForecastCurve keys are FY-PERIOD-NAMES (not col letters) — survives rollover
       Quarterly keys:    'Q1 FY26', 'Q2 FY26', 'Q3 FY26', 'Q4 FY26', 'FY26'
       Semi-annual keys:  'H1 FY26', 'H2 FY26', 'FY26'
       Annual keys:       'FY26'
       Builder translates name -> col letter at write time via TimeAxis.
 15. TimeAxis dataclass with `reporting_frequency` field
       Supports 'quarterly' (default), 'semi_annual', 'annual'
       Drives col layout in the Model + Build tabs
 16. Non-calendar FY handled by USING Identity.fiscal_year_end_month
       Builder computes row-2 dates + period labels from this field
       e.g. MDB has fiscal_year_end_month=1 -> Q1 FY27 ends Apr 30 2026
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional


# ---------------------------------------------------------------------------
# Period keys (decision #14): FY-period-names, NOT Excel column letters.
# Builder translates names <-> col letters at write time via TimeAxis.
#
# Period name examples by reporting frequency:
#   quarterly:    'Q1 FY26', 'Q2 FY26', 'Q3 FY26', 'Q4 FY26', 'FY26'
#   semi_annual:  'H1 FY26', 'H2 FY26', 'FY26'
#   annual:       'FY26'
#
# FY number always follows the COMPANY'S fiscal year, not calendar year.
#   MNDY (calendar FY): 'Q1 FY26' = Q ending Mar 31 2026
#   MDB  (Jan FY end):  'Q1 FY27' = Q ending Apr 30 2026 (! 11-month shift)
# ---------------------------------------------------------------------------
PeriodName = str           # e.g. 'Q1 FY26', 'H1 FY26', 'FY26'
ForecastCurve = dict[PeriodName, float]


# ---------------------------------------------------------------------------
# TimeAxis (decision #15) — declares the time window + reporting frequency.
# Builder uses this to compute col layouts (Model + Build) and select which
# Canalyst data falls in hist vs forecast.
# ---------------------------------------------------------------------------

@dataclass
class TimeAxis:
    """Time-window + reporting-cadence declaration. Drives all col layouts."""
    reporting_frequency: Literal['quarterly', 'semi_annual', 'annual'] = 'quarterly'

    # Most recently REPORTED period in Canalyst (e.g. 'Q1 FY26' or 'H2 FY25' or 'FY25').
    # Used by builder to compute hist/forecast cutoff. Updated each rollover.
    last_reported_period: str = ''
    # IR-verified date (YYYY-MM-DD) on which last_reported_period actually printed. Used by
    # audit_time_axis_actuality to confirm the latest "actual" quarter is genuinely reported (not
    # a not-yet-reported quarter treated as hist — the GTLB Q1-FY27 defect). Leave None for
    # quarters comfortably past (>60d since quarter-end); set it when last_reported is within the
    # current earnings window so the gate can verify it printed <= today.
    last_reported_print_date: Optional[str] = None

    # Manual post-build edits present in the OUTPUT workbook that a rebuild WOULD DESTROY (e.g.
    # hand-slotted quarterly actuals per quarterly_actuals_update_skill.md when the config was kept
    # at the prior quarter). Set to a short description string when the workbook carries such edits.
    # The builder prints a LOUD warning before overwriting (the pre-rebuild backup still runs, so it's
    # recoverable). DURABLE FIX is to roll those actuals INTO the config so rebuilds reproduce them and
    # this can return to None. (SNOW 2026-06-03: a rebuild wiped hand-slotted Q1-FY27 actuals.)
    manual_workbook_edits: Optional[str] = None

    # Hist window: how many quarterly / semi-annual periods of history to display.
    # For quarterly: 21 periods = ~5.25 years; for semi_annual: 10 periods = ~5 years.
    # Pre-window history is preserved in the Pasted_financials tab (full Canalyst dump).
    hist_periods_kept: int = 21

    # Forecast horizon (in the same unit as reporting_frequency).
    # For quarterly: 23 = ~5.75 years quarterly forecast.
    # For semi_annual: 12 = 6 years half-year forecast.
    forecast_periods: int = 23

    # 53-WEEK FISCAL YEARS (2026-06-15). Week-based fiscal calendars (FYE = the Sat/Sun nearest a
    # month-end, common for retailers/CPG — UTZ, COST, WMT, etc.) periodically have a 53-week year
    # whose final quarter spans 14 weeks (98 days) instead of 13 (91). List the FISCAL YEARS (the
    # year the FY ends, matching the FYxx label) that are 53-week, so the forecast date axis adds the
    # extra week to that year's Q4 (and shifts all later periods +7 days). Empty = every FY is 52
    # weeks (the prior flat-91-day assumption). The matching REVENUE bump still lives in the segment
    # volume curve; this only fixes the DATE axis. e.g. UTZ FY2026 -> (2026,).
    fiscal_53week_years: tuple = ()

    # Annual columns shown on the right side of Model.
    hist_annual_years: int = 6
    forecast_annual_years: int = 6

    # Pre-IPO date in 'YYYY-MM-DD' format. Hist periods ENDING before this date are
    # pre-public carve-out data — typically reconstructed from S-1 filings and have
    # documented BS/CF reconciliation gaps. audit_model_comprehensive A1/A2/C1/E4
    # hist FAILs in pre-IPO periods are auto-graded COSMETIC.
    # Default None = standard public-track-record ticker.
    pre_ipo_date: str | None = None

    # Analyst-reviewed + accepted hist data FAILs (one-time items, single-quarter Canalyst
    # residuals) that are NOT model defects. audit_model_comprehensive downgrades matching
    # A1/A2/C1/E* hist FAILs from "FAIL" to "ACCEPTED". Each entry must have a documented
    # reason in the methodology WARN-grading section. Capped per [[feedback-always-truthful]]
    # max-3-distinct-root-causes rule — abuse defeats the integrity check.
    # Format: [{'check': 'A1', 'period': 'Q2-2024', 'reason': '...'}, ...]
    accepted_hist_fails: list = field(default_factory=list)
    # Pattern-based accept (added 2026-05-29). For broad multi-period hist artifacts
    # (e.g., ETSY's 2021-2022 acquisition PPA across 23 periods; WWW's Sperry
    # divestiture across 15+ periods). Each entry: {'check': 'A1', 'period_pattern':
    # 'Q[1-4]-202[12]', 'reason': 'ETSY Depop/Elo7/Reverb acquisitions PPA'}.
    accepted_hist_period_ranges: list = field(default_factory=list)

    # Stage-sequence waivers (added 2026-06-03, task #30). The build is meant to be
    # SEQUENTIAL: every stage 1b->6 must have a fresh PASS artifact before the model
    # validates (audit_stage_sequence.py enforces missing=BLOCK). The ONLY way to pass
    # without a stage's artifact is an EXPLICIT, human-approved waiver here. Each entry:
    #   {'stage': '3', 'reason': '<why this stage genuinely does not apply>',
    #    'approved_by': '<human name>', 'date': 'YYYY-MM-DD'}
    # RULES (enforced by audit_stage_sequence): reason must NOT be deferral language
    # ('pending'/'TODO'/'not collected'/'deferred'/'later'/'tbd'); approved_by + date
    # required; a waiver older than STAGE_WAIVER_MAX_AGE_DAYS expires (re-approve). A
    # waived stage forces its downstream consumers to degrade, not assume (e.g. waiving
    # Stage 3 guidance => the archetype half-beat cannot be a free number). Genuine use:
    # a company that gives NO guidance at all. Deferring required work is NOT a waiver.
    stage_waivers: list = field(default_factory=list)

    # Guidance frequency: 'quarterly' (default — most US tickers), 'semi_annual'
    # (KTB, PUIG, European/IPO co's), or 'annual_only' (PUIG, mature Euro consumer).
    # audit_model_comprehensive P1 (quarterly hist guidance) is skipped when frequency
    # is not 'quarterly'. P2 (annual hist guide) is required for all frequencies but
    # auto-graded COSMETIC if pre-IPO ticker has < 2 hist FY cycles.
    guidance_frequency: Literal['quarterly', 'semi_annual', 'annual_only'] = 'quarterly'

    # 2026-05-29: per-ticker tolerance for audit_segment_cross_consistency.py.
    # Default 0.5% is the strict tie-out band. Some tickers have channel + geographic
    # decompositions calibrated independently (different Y/Y curves per segment) that
    # don't quite tie within 0.5%. Raise per-ticker WITH RATIONALE documented in
    # methodology — never raise mechanically to avoid the audit. E.g. ONON 3.5% is
    # accepted because channel B2B/DTC + geographic AMR/EMEA/APAC are projected on
    # mgmt-disclosed regional growth rates that diverge slightly.
    segment_cross_tolerance_pct: float = 0.5


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------

@dataclass
class Identity:
    """Who is this ticker, and how does its fiscal year align?"""
    ticker: str                          # e.g., 'MNDY'
    company_name: str                    # e.g., 'monday.com Ltd'
    sector: str                          # e.g., 'SaaS' (see sector_kpis/ for valid sectors)

    # Fiscal year end month (decision #16).
    # Calendar FY-end Dec = 12; MDB FY-end Jan = 1; MSFT FY-end Jun = 6; AAPL FY-end Sep = 9.
    # Builder uses this to compute each period's end-date (row 2) + period labels (row 3).
    fiscal_year_end_month: int = 12

    reporting_currency: str = 'USD'      # 'USD', 'CHF', 'EUR', 'GBP', etc.
    # 2026-06-05 (SPOT/ONON critique catch): currency of the LISTED share price (Model!A2).
    # SPOT models in EUR but lists in USD (NYSE) — the DCF was dividing EUR PPS by the USD
    # price (upside understated 15-40%); ONON (CHF model / USD listing) same. Empty = same
    # as reporting_currency (no conversion). refresh_stock_prices writes the live FX rate
    # into DCF C52 when set.
    listing_currency: str = ''

    # FX fallback (listing ccy per 1 reporting ccy) written into DCF C52 as the BUILD-TIME
    # placeholder for FX reporters. The prior placeholder was a hardcoded 1.0, so when the
    # live FX fetch in refresh_stock_prices FAILED, the model shipped with C52=1.0 — silently
    # dropping the CHF->USD (etc.) conversion and understating the headline upside by the full
    # FX factor (ONON 2026-06-08: +43.7% shipped instead of the FX-correct +80%). Set this to
    # the last-verified spot so a failed live fetch degrades to a correct-magnitude rate, not
    # 1.0. refresh_stock_prices still OVERWRITES it with the live rate when the fetch succeeds.
    # Only meaningful when listing_currency != reporting_currency. (date the source in config.)
    fx_rate_fallback: Optional[float] = None

    # Decision #8: explicit FX-reporter flag (orthogonal to currency).
    # True even for USD reporters with material FX-sensitive guidance (MNDY = USD/True;
    # ONON = CHF/True; a pure US-only name = USD/False).
    is_fx_reporter: bool = False

    canalyst_path: Optional[Path] = None
    template_path: Optional[Path] = None
    output_path: Optional[Path] = None
    # Fallback A2 stock price used ONLY when refresh_stock_prices.py hasn't run and no price
    # was preserved from the prior workbook. Generic replacement for the old ticker=='MNDY'
    # hardcode (MNDY's was 68.31 = 2026-05-13 close). Other tickers leave None -> A2 blank.
    fallback_stock_price: Optional[float] = None


# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------

@dataclass
class KPIDefinition:
    """A single KPI tracked in the Build tab. Includes how to forecast it."""
    key: str                  # internal key, e.g. 'cohort_10plus_users'
    label: str                # display label, e.g. '10+ users customer count'
    units: str                # '#', '$M', '%', 'days', 'K', etc.
    number_format: str        # Excel format string, e.g. '#,##0' or '0.0%'
    historical_source: str    # 'canalyst:<row>', '10K', 'press_release', 'visible_alpha:KV', 'derived'
    forecast_method: str      # 'qq_growth', 'yy_growth', 'cohort_decay', 'mgmt_guide',
                              # 'analyst_input', 'hold_flat', 'derived'
    qq_growth_curve: Optional[ForecastCurve] = None
    yy_growth_curve: Optional[ForecastCurve] = None
    notes: str = ''           # methodology note attached as a cell comment


# ---------------------------------------------------------------------------
# Build tab plan (decision #1 — per-company, not per-sector)
# ---------------------------------------------------------------------------

@dataclass
class BuildSection:
    """One section of the Build tab. Section row anchors are computed by the builder
    based on the order of sections in `BuildTabPlan.sections` + section spacing.

    Two field groups:
    - DOCS: label / kpi_keys / rationale — for UI + analyst review
    - DISPATCH: builder_fn / builder_params — for renderer (per [[feedback-generic-sector-agnostic-design]])

    If `builder_fn` is empty, the sector module falls back to its legacy hardcoded
    render path (backwards-compat during the saas.py refactor)."""
    label: str = ''
    kpi_keys: list[str] = field(default_factory=list)
    rationale: str = ''
    spacing_rows: int = 2
    # Generic section-library dispatch (added 2026-05-18 per task #106).
    # `builder_fn` is a key in the sector module's SECTION_REGISTRY.
    # `builder_params` is the **kwargs dict passed to that function.
    builder_fn: str = ''
    builder_params: dict = field(default_factory=dict)


@dataclass
class BuildTabPlan:
    """The Build tab layout for this ticker. Drafted by orchestrator research stage;
    approved at Checkpoint 1; consumed by the builder."""
    sections: list[BuildSection] = field(default_factory=list)
    first_data_row: int = 5


@dataclass
class UnitsASPDrivers:
    """Drive TOTAL revenue as total units (products sold) × ASP, with the unit forecast
    grounded in an INSTALLED-BASE flywheel decomposition (new-household + existing-household
    expansion + replacement on the aging installed base). Premiumization/mix drives ASP.

    When set on `BuildAssumptions.units_asp_drivers`, the consumer_brand builder renders a
    units×ASP total-revenue section FIRST (producing a 'Total revenue (units × ASP)' parent
    row), then renders the product/brand categories as MIX-% of that total. Per-category units
    need NOT be disclosed (only total units + blended ASP) — this is the correct shape for
    install-base hardware (e.g. SONO) where the company reports total products-sold + a blended
    ASP but NOT per-category units, and where revenue is structurally a function of installed-base
    dynamics rather than a blended top-line growth rate.

    Revenue identity (units in 000s, ASP in $, revenue in $M): rev$M = units_000s × ASP / 1000.
    The `units_scale_divisor` makes this generic (1000 when units are in 000s and rev is in $M;
    1 when units and rev share the same scale).

    The install-base decomposition (new/expansion/replacement → implied unit growth) is computed
    by the analyst and documented in the methodology; `install_base_ref_rows` surface the disclosed
    install-base series (households, devices/household, registered products) on the Build tab as
    analyst context that JUSTIFIES the `units_yy_curve`. Cross-ref [[feedback_forecast_revenue_finest_disclosed_breakdown]].
    """
    units_canalyst_row: int                                  # hist total units / products sold (SONO r20)
    asp_canalyst_row: int                                    # hist blended ASP (SONO r23)
    units_yy_curve: dict[PeriodName, float] = field(default_factory=dict)  # {period: YoY unit growth}
    asp_yy_curve: dict[PeriodName, float] = field(default_factory=dict)    # {period: YoY ASP growth}
    units_label: str = 'Total products sold (000s units)'
    asp_label: str = 'ASP ($/unit, blended)'
    units_number_format: str = '#,##0'
    asp_number_format: str = '#,##0'
    total_label: str = 'Total revenue (units × ASP)'
    units_scale_divisor: float = 1000.0                      # rev$M = units_000s × ASP / 1000
    # Disclosed install-base series surfaced as analyst-context reference rows (hist only — they
    # justify the unit-growth curve via the flywheel decomposition). Each: (canalyst_row, label, num_format).
    install_base_ref_rows: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Build-tab forecast assumptions (the actual numbers, after CP2)
# ---------------------------------------------------------------------------

@dataclass
class BuildAssumptions:
    """Forecast input assumptions for the Build tab.

    All curves are dict[PeriodName, float] per decision #14:
      e.g. cogs_pct_of_rev = {'Q2 FY26': 0.107, 'Q3 FY26': 0.109, 'FY26': 0.110, ...}

    Sector-specific KPI inputs go in `sector_inputs` (also keyed by KPI key,
    each value is a ForecastCurve dict[PeriodName, float]).
    """
    # Cost / margin curves (apply to ALL sectors)
    cogs_pct_of_rev: ForecastCurve = field(default_factory=dict)
    sm_pct_of_rev: ForecastCurve = field(default_factory=dict)
    marketing_pct_of_rev: ForecastCurve = field(default_factory=dict)
    rd_pct_of_rev: ForecastCurve = field(default_factory=dict)
    ga_pct_of_rev: ForecastCurve = field(default_factory=dict)
    # EXPLICIT opex bundling declaration (2026-06-15). When a MATERIAL opex line is legitimately
    # bundled into another in the forecast (so its own forecast is ~0 while its hist actual is
    # non-trivial), declare it here so audit_forecast_continuity treats the zeroing as intentional
    # (WARN/note) rather than the UTZ-class composition BUG (a material line silently zeroed → FAIL).
    # Each entry: {'line': '<label, e.g. S&M>', 'into': '<receiving line>', 'citation': '<why>'}.
    # PUIG (S&M+A&P+G&A into one), EBAY (an opex line routed elsewhere) use this. Empty = none.
    opex_bundled_lines: list = field(default_factory=list)
    # audit_forecast_continuity: config-declared, CITATION-backed forecast cost-ratio step events
    # (a deal closing mid-forecast, OR a back-solve residual whose target is independently cons-verified).
    # Each entry: {'driver': '<line label, e.g. G&A>'|'all'|<model_row>, 'citation': '<why, verifiable>',
    # 'effective': 'Q3-2026'(optional)}. A FAIL/WARN line whose label matches a declared driver is
    # downgraded to a [DECLARED EVENT] note. NOT an escape hatch — the citation must be checkable (cf.
    # feedback_no_audit_exemption_for_target_defect): GEV declares its segment_up SG&A back-solve because
    # model GP AND Adj EBITDA both independently tie cons, so the residual is cons-determined.
    forecast_step_changes: list = field(default_factory=list)
    # Documented, approval-gated assumption divergences read by assumption_sanity_check_generic:
    # {metric: {'reason': str, 'approved_by': str, 'date': str}}. Lets a forecast ratio legitimately sit
    # outside the hist range (e.g. cons-validated operating leverage as the company scales) ONLY when
    # declared with a reason + approver. An UN-declared out-of-range ratio still hard-FAILs.
    accepted_assumption_divergences: dict = field(default_factory=dict)
    sbc_pct_of_rev: ForecastCurve = field(default_factory=dict)
    da_pct_of_rev: ForecastCurve = field(default_factory=dict)
    capex_pct_of_rev: ForecastCurve = field(default_factory=dict)
    # Capitalized SOFTWARE-DEVELOPMENT capex, % of revenue (LIME 2026-06-26). A SEPARATE cash drag from
    # PP&E/fleet capex (capex_pct_of_rev → r311). When sell-side capex EXCLUDES software dev (JPM's LIME
    # capex line did), the model must still TAKE the software-dev investment as a real cash use, else the
    # forecast BS net cash overstates (FCF/cash too high). Wired to r314 ("Payments for Capitalized
    # Software Development") by _wire_software_dev_capex → drains CFI (r318)→net cash, and is in FCFF
    # (r191 = CFO + capex + r314), so it lowers the TRUE FCF below a sell-side number that omits it.
    # Empty (default) = no-op. Size from the S-1 (LIME: cap-software balance ~$72→85M, 2yr life → ~$44M/yr).
    software_dev_capex_pct_of_rev: ForecastCurve = field(default_factory=dict)
    # Amortize the capitalized software-dev (r270 Intangibles) over this many years (Sid 2026-06-29, LIME).
    # 0 / unset = no-op (capitalize only — but then GAAP EBIT runs above any amortizing sell-side + r270
    # balloons; see _wire_software_dev_capex). When >0, _wire_software_dev_capex amortizes BS-clean: amort
    # EXPENSE in the non-WC Other-opex line (r239, NOT COGS — COGS drives AP→ΔWC cash leak), amort ADD-BACK
    # in D&A (r298, as a SEPARATE term so the PP&E roll r267 isn't double-decremented), and r270 decrement.
    # Adj-EBITDA/FCF-neutral; only GAAP EBIT/NI + the intangible move. Tune the life to tie an amortizing cons.
    software_dev_amort_years: float = 0.0
    # Model r239 "Other operating income / expenses" forecast driver (2026-06-15). Default 0 (the
    # line is episodic for most tickers). Set this when r239 is a RECURRING material opex that must be
    # forecast — e.g. EBAY "Provision for transaction losses" (~4.5% of rev). Leaving it 0 while the
    # actual is material silently drops the cost and overstates GAAP operating income (the EBAY defect
    # caught by audit_forecast_continuity). %-of-revenue curve; opt-in (empty -> r239 forecast = 0).
    other_opex_pct_of_rev: ForecastCurve = field(default_factory=dict)
    fcf_margin: ForecastCurve = field(default_factory=dict)
    buyback_per_qtr: ForecastCurve = field(default_factory=dict)
    effective_tax_rate: ForecastCurve = field(default_factory=dict)
    # Annual interest yield on cash + ST investments. Wired into r244 (Other income) forecast
    # as avg(prior_cash, curr_cash) × yield / 4 per quarter. Default 0 (hold-flat r244 from hist).
    # Set for cash-rich tickers (HUBS $2.7B at ~4% = $108M/yr; cons assumes this growing with cash).
    cash_yield_pct: float = 0.0

    # r244 Other income forecast mode. 'hold_flat' (default) propagates hist; OK when hist is clean.
    # 'zero' explicit zero — use when hist contained one-off losses/gains that won't recur
    # (e.g. PUIG H2-25 -€45M IPO-related FX hit, ETSY Depop charge year).
    # 'yield' forces cash-yield calculation regardless of cash_yield_pct.
    other_income_forecast_mode: str = 'hold_flat'

    # r245 FX/derivative forecast mode. Same options as other_income_forecast_mode.
    # Default 'hold_flat'; set 'zero' when hist FX contained one-off hedge gain/loss.
    fx_forecast_mode: str = 'hold_flat'

    # Explicit per-period overrides for r244 (Net Interest / Other income) and r245 (FX).
    # When set (non-None), wire function uses this exact value for ALL forecast periods,
    # bypassing _forecast_mode logic. Use when hist last period is unrepresentative of run-rate
    # (e.g. PUIG H2-25 r244 -€45M was max drag; 3-yr avg -€21M is more honest baseline).
    other_income_forecast_value: float | None = None
    fx_forecast_value: float | None = None

    # Consolidated-EBITDA driving mode (per [[feedback-segment-to-consolidated-tie]]).
    # 'top_down' (default): Model EBITDA = revenue × (1 - COGS%) - SG&A% × revenue + D&A.
    # 'segment_up': Model SG&A back-solved so Model EBITDA = Σ segment Adj EBITDA + corp overhead.
    #   Only valid when segment EBITDA is configured (brand_segments/geography_segments with
    #   ebitda_canalyst_row set). In segment_up mode, ga_pct_of_rev curve becomes informational —
    #   the wire function recomputes SG&A as a plug.
    #   'segment_oi_up' (2026-06-09, MZTI): segments disclose GAAP OPERATING INCOME (not Adj
    #   EBITDA). Build renders a segment-OI section (rev × oi_margin_forecast_curve) summing to a
    #   'Consolidated GAAP operating income' row; the wire fn back-solves Model r238 SG&A so
    #   Model r103 (GAAP OI) = Σ segment OI - corporate overhead. r70/r91 then derive from r103.
    consolidated_drive_mode: str = 'top_down'

    # Corporate/unallocated overhead forecast curve ($M absolute per forecast period) for the
    # segment_oi_up (or segment_up) build — the reconciling line between Σ segment profit and
    # consolidated. Keyed by FY-period-name. If empty, the renderer holds last-hist % of revenue.
    segment_corp_overhead_curve: dict[PeriodName, float] = field(default_factory=dict)

    # INSTALLED-BASE / units×ASP revenue driver (2026-06-29, SONO). When set, the consumer_brand
    # builder drives TOTAL revenue as total products-sold × ASP (grounded in an install-base
    # flywheel decomposition), then renders product/brand categories as MIX-% of that total —
    # instead of forecasting each category on a blended Y/Y growth rate. Opt-in; None = legacy
    # per-category Y/Y behaviour (no-op for every other ticker). See UnitsASPDrivers.
    units_asp_drivers: Optional['UnitsASPDrivers'] = None

    # Configurable title for the first (brand/product/category) revenue-split section. Default
    # '' → builder uses 'BRAND REVENUE MIX'. Set e.g. 'PRODUCT-CATEGORY REVENUE MIX' for a
    # products company (SONO) where the segments are product categories, not brands.
    brand_section_title: str = ''

    # Sector-specific KPI inputs. Key = KPI key; value = ForecastCurve.
    sector_inputs: dict[str, ForecastCurve] = field(default_factory=dict)

    # SBC-by-line Canalyst row mapping (SaaS / MNDY-style breakdown).
    # Keys are template rows (154 COGS, 155 S&M, 156 Marketing, 157 R&D, 158 G&A).
    # Values are Canalyst rows to load, or None to hardcode 0. Empty dict = skip entirely,
    # which wipes r154-r158 (correct for non-SBC reporters like PUIG).
    sbc_component_canalyst_rows: dict[int, Optional[int]] = field(default_factory=dict)

    # IS SBC EXPENSE override for the Adj EBITDA add-back (r159) at HIST cols.
    # Default None -> r159 = CF SBC (r300, net of amounts capitalized) as before.
    # For high-SBC-capitalizers (e.g. SNOW capitalizes ~$111M/yr into software), the IS SBC
    # EXPENSE (used in the reported non-GAAP op-income bridge) exceeds CF SBC by the capitalized
    # amount. Set this to the Canalyst IS-SBC-expense row so HIST Adj EBITDA ties to reported.
    # CF statement (r300) stays CF SBC so CFO/cash still tie. Forecast r159 unchanged (=r300).
    sbc_is_expense_canalyst_row: Optional[int] = None

    # Additional Non-GAAP add-back Canalyst rows beyond SBC + Restructuring (already templated).
    # Used for items EMBEDDED in GAAP S&M/R&D/G&A (so they appear in GAAP EBIT but need to be
    # added back for Non-GAAP / Adj EBITDA): typically Acquisition-Related Expense + Amortization
    # of Acquired Intangibles for SaaS tickers post-MNDY (HUBS / NOW / CRM / MDB / ZS / etc.).
    #
    # Each entry: (canalyst_row, label_for_audit). Builder injects into Model r70 (Adj EBITDA) formula
    # at hist cols as: `=<existing_formula> + Pasted_financials!{cn_col}<row1> + Pasted_financials!{cn_col}<row2>`.
    # Forecast cols: wire function injects analogous projection (typically % of revenue).
    #
    # MNDY uses []. HUBS uses [(229, 'Amort acquired intangibles'), (435, 'Acquisition-related expenses')].
    # Per [[feedback-non-gaap-adjustments-complete]] / [[feedback-fix-dont-rationalize]] 2026-05-18.
    additional_nongaap_addback_canalyst_rows: list[tuple] = field(default_factory=list)

    # 2026-06-11 (UTZ): RECURRING forecast values for an add-back (default empty -> forecast = 0,
    # the one-time-item behavior). Keyed by canalyst_row -> ordered list of forecast $ per period
    # (matching the forecast cols). Use for a multi-year transformation/restructuring program still
    # winding down: supply a DECLINING curve AND raise the matching GAAP opex curve by the same $ so
    # Adj EBITDA stays = cons while GAAP EBIT/NI/CFO/FCF fall by the (declining) charge.
    nongaap_addback_forecast: dict = field(default_factory=dict)

    # Adj NI pre-tax base convention (2026-05-21 WWW critique).
    # 'ebitda_base' (default — preserves ETSY/MNDY/HUBS validations): r123 = r91 + r121
    #   Inflates Adj NI by ~D&A × (1-tax). Matches SaaS broker conventions where amortization
    #   of intangibles is added back.
    # 'ebit_base': r123 = r91 - r121 (proper EBT subtracting interest expense).
    #   Matches mgmt-guide-EPS-implied Adj NI for consumer/industrial tickers (WWW, PUIG, BIRK).
    # Use 'ebit_base' when ticker's cons broker convention is mgmt-guide-aligned.
    adj_ni_basis: str = 'ebitda_base'

    # 2026-06-05 (WWW): per-ticker ADJ-CHAIN SBC convention overrides (None/False = sector
    # registry default — zero behavior change for existing tickers).
    # adj_ebitda_add_back_sbc: r70 SBC term override. WWW cons EBITDA = adj EBIT (SBC
    #   EXPENSED) + D&A (cons FY26 EBITDA 217.7 - EBIT 189.6 = 28.1 = D&A only) -> False.
    #   ONON (same sector) genuinely adds back SBC -> leave None (sector True).
    # adj_ni_incl_sbc: r123 pre-tax base = r103 (EBIT incl SBC) instead of r91. WWW company
    #   'adjusted' EPS expenses SBC (cons adj NI 128.6/(1-0.18)+interest 26 = 182.8 ~= cons
    #   adj EBIT 189.6 incl-SBC; the ex-SBC bridge needs 222 and fails).
    adj_ebitda_add_back_sbc: Optional[bool] = None
    adj_ni_incl_sbc: bool = False
    # adj_ebitda_canalyst_headline_row: the Pasted_financials row holding the company's REPORTED
    # HEADLINE Adj/Non-GAAP EBITDA — the consensus-tracked construction (the one with a
    # 'Consensus Estimates - <label>' sibling). Sid 2026-06-19: model hist Adj EBITDA (r70) MUST tie
    # this. When set, audit_hist_nongaap_canalyst_sweep benchmarks r70 against this exact row
    # (reliable, blocking) instead of auto-matching (which mass-false-positives — the model's r70
    # basis varies by sector). 0 = not declared -> the sweep stays informational for this ticker.
    # (e.g. UTZ -> 254 'Adjusted EBITDA'; EBAY -> the 'Non-GAAP EBITDA' row.)
    adj_ebitda_canalyst_headline_row: int = 0

    # Exclude non-recurring "other income" (r245 / r120, e.g. gains on non-affiliate equity
    # securities) from the Adj NI pre-tax base (r123). Default False (preserves existing tickers).
    # Set True for sectors whose non-GAAP convention excludes investment mark-to-market gains —
    # e.g. NVDA Semis: Q1 FY27 had $15.9B equity-securities gain that cons' "Adj NI" excludes but
    # GAAP NI includes; without this flag Adj NI overstates by ~$13B (post-tax). 2026-05-26.
    # SECTOR_SEMANTICS seed: this is a per-row computation convention, candidate for the
    # registry (task #93) — display rows unchanged, only the Adj-NI formula varies by sector.
    adj_ni_exclude_other_income: bool = False

    # GAAP EBT (r246) below-EBIT sign convention. Default False -> generic r246 = r242+r243+r244+r245
    # (the below-EBIT items r243/r244/r245 are stored SIGNED, so adding them is correct -- this is
    # how SPOT/EBAY/NVDA/ONON/BIRK/etc. are mapped). Set True for tickers that store interest/other
    # as POSITIVE EXPENSE MAGNITUDES that must be SUBTRACTED: r246 = r242-r243-r244-r245 (e.g. WWW,
    # whose Canalyst "Interest expense / Other items / One-time item" are positive charges). This is
    # a per-ticker STORAGE convention, NOT a function of adj_ni_basis -- WWW/SPOT/EBAY are all
    # 'ebit_base' yet WWW needs subtract while SPOT/EBAY need add. 2026-06-03.
    ebt_subtract_below_ebit: bool = False

    # 2026-06-05: per-ticker Adj-NI tax convention. False (default) = adjustments are
    # TAX-EFFECTED: r125 = AdjEBT×(1−t) (US non-GAAP convention, NVDA). True = company
    # adds back SBC/adjustments PRE-TAX with NO re-tax: r125 = (AdjEBT−SBC)×(1−t)+SBC
    # (ONON IFRS convention: adj NI = NI + SBC; 20-F FY24 242.3+71.5=313.8 ~ reported
    # 317.4). Verify against the company's published adj-NI reconciliation before setting.
    adj_ni_untaxed_addbacks: bool = False

    # 2026-06-05 (PUIG): include r254 post-tax adjustments (NCI, equity method, disc-ops)
    # in Adj NI: r125 = AdjEBT×(1−t) + r254. For tickers whose company/VA adj-NP line is
    # PARENT-attributable (PUIG: VA 'Net income - Operating' FY25 = 587.0 = company adj NP,
    # post-NCI). r254 hist comes from is_rows (e.g. PUIG 254←PF r353 NCI, signed); forecast
    # from post_tax_adj_forecast below.
    adj_ni_post_tax_adjustments: bool = False
    # Forecast values for r254 {period_label: value} (e.g. NCI forecast). Empty = template 0.
    post_tax_adj_forecast: dict = field(default_factory=dict)

    # 2026-06-05 (PUIG): exclude SIGNED one-time below-EBIT lines from the ADJUSTED EBT
    # (r123) at HIST cols only, WITHOUT touching the GAAP chain (r244/r246/r249):
    # [(canalyst_row, flip)] -> r123 = <basis formula> - PF_ref (or + when flip). PUIG:
    # PF r338 'Other finance income' (86.6 FY24 IPO-related / 9.9 FY25) — the leg the
    # company's adj-NP bridge (Annex III) and VA's 'Profit before tax - Operating' exclude.
    adj_ebt_excl_canalyst_rows: list = field(default_factory=list)

    # 2026-06-08 (KTB): POST-TAX additions to Adj NI (r125) — for an AFTER-TAX income line
    # the company includes in adjusted NI but that the EBT×(1−t) chain misses, e.g. EQUITY-
    # METHOD investment income (reported net of tax, below the tax line). KTB cont-ops GAAP NI
    # (Canalyst r372) = EBT 73.6 − tax 18.0 + equity-method income 5.4; the model's
    # r125 = r123×(1−t) omitted the +5.4 → Adj NI/EPS ~10% below reported AND a bearish forecast
    # (cons includes ~$20M/yr of recurring equity income). Each spec = (canalyst_row, label, flip,
    # recurring): flip negates the PF-stored sign (KTB r371 stored −5.399 → flip=True adds +5.4);
    # recurring=True holds the last-hist value flat across the forecast (equity income recurs),
    # recurring=False zeroes the forecast (one-time). Hist reads PF; default [] = no change.
    adj_ni_posttax_add_canalyst_rows: list = field(default_factory=list)

    # 2026-06-05: per-ticker CASH tax rate curve for the FCF calc. The template's CF taxes
    # line (r185) = r247 = BOOK tax expense — wrong as a cash proxy when deferred taxes are
    # large (ONON: book ETR 0.7-13% vs cash taxes paid 23-31% of pretax; FY25 paid 64.0 vs
    # booked 1.5 — DTA build from intercompany-inventory-profit elimination). When set
    # ({period_label: rate}), the builder overwrites FORECAST r185 = r246 (GAAP pretax) ×
    # cash rate, so FCF/DCF reflect cash taxes while the P&L keeps the book rate. Empty
    # dict/None = template behavior (book) — correct where book ~= cash.
    cash_tax_rate: dict = field(default_factory=dict)

    # 2026-05-29: zero out r118-r120 (Interest expense / Other income / FX) in the IS section
    # so r121 (Total other expense) = 0 → r123 Adj EBT = r91 EBIT (or r91 + 0). This decouples
    # Adj NI from finance-item swings (FV mark-to-market on convertibles, derivatives, FX). r246
    # GAAP EBT still picks up r243/r244/r245 for GAAP reconciliation. Default False (preserves
    # existing tickers). Set True for finance-heavy tickers like SPOT where brokers normalize
    # Adj NI to exclude volatile non-cash FV mark-to-market (€478M Q4-2025 FV gain on converts).
    adj_ni_finance_items_zero: bool = False

    # Revenue forecast driver (M2 audit semantics). 'build_tab' (default): Model r232 must
    # reference a Build-tab revenue row (bottoms-up / KPI-driven build; M2 verifies the Build
    # cell is populated, catching the SNOW silent-Y/Y-fallback defect). 'cons_anchor': r232 is
    # an EXPLICIT reference to the consensus revenue row (Model r17) — the validated design for
    # serial-beat-raisers modelled at Base=cons (e.g. NVDA). M2 then verifies r17 is populated
    # (still catches a silent fallback) rather than demanding a Build ref. Generic per-sector
    # semantics, not a ticker hardcode.
    revenue_forecast_driver: str = 'build_tab'   # 'build_tab' | 'cons_anchor'

    # Buyback hist Model rows: which CF rows to sum (and negate) for the Build tab's
    # "Buyback per period" hist row. Defaults to [329] (template's "Repurchase of common stock" slot).
    # ETSY uses [329, 330] (repurchase + tax obligations on equity awards).
    # KTB uses [327] (repurposed to share repurchase per its CF mapping).
    # MNDY uses [329] (default).
    # ONON / non-buyback tickers can leave default; Build tab will just show 0 hist.
    buyback_model_rows: list[int] = field(default_factory=lambda: [329])

    # Net SBC dilution per quarter (M shares). Drives the share-count forecast formula:
    #   basic[t] = basic[t-1] - buyback$ / price + sbc_dilution_per_qtr
    # Per [[feedback_visual_inspection_audit_gap]] — calibrate to recent hist trajectory.
    # Defaults: SaaS ~1.0M (option-heavy comp like MNDY/HUBS); consumer/retail ~0.5M.
    # Override per ticker based on ((latest_diluted - prior_year_diluted) / 4) ex-buyback impact.
    sbc_dilution_per_qtr: float = 0.5

    # Option/RSU/convert overhang (M shares) added to basic (r252) to get diluted (r253) in
    # FORECAST. Default 1.6M. For loss-making-GAAP companies that report non-GAAP diluted EPS
    # on a meaningfully larger share count (e.g. SNOW: WAB 342M -> non-GAAP WAD 374M, gap ~32M
    # incl ~12M from 0%-convert if-converted dilution), set to the actual basic->diluted gap so
    # forecast EPS matches the non-GAAP-diluted basis consensus uses.
    option_overhang: float = 1.6

    # PRE-IPO pro-forma share anchor (M shares). For a pre-IPO ticker whose Canalyst has NO share-
    # count data and whose IPO recapitalises the count (offering + note/preferred conversions), set
    # the POST-IPO pro-forma basic/diluted shares here. The builder (_wire_pro_forma_share_anchor)
    # writes them to the LAST-HIST quarterly r252/r253; the forecast share rows roll forward from
    # that anchor and the DCF per-share uses the post-IPO count. None (default) = no-op (the normal
    # going-concern roll from Canalyst hist shares applies). LIME: 64.026 basic / ~70 diluted.
    pro_forma_shares_basic: Optional[float] = None
    pro_forma_shares_diluted: Optional[float] = None

    # FORECAST one-off / non-recurring charges (the EBITDA->EBIT bridge beyond D&A+SBC). {FY_label: $M}.
    # When a Street EBIT consensus sits well below (EBITDA - D&A - SBC) — i.e. cons models recurring
    # "other one-offs" (asset disposals, market-closure, IPO/RSU-acceleration) in the Adj-EBITDA bridge —
    # set the per-FY one-off here so GAAP EBIT/NI land on cons WITHOUT disturbing Adj EBITDA or FCF. The
    # builder (_wire_forecast_one_off_charges) distributes each FY's $ across its forecast quarters into
    # the data-layer one-offs row r240 (lowers GAAP EBIT r242 -> EBT -> GAAP NI) and adds it back as a
    # NON-CASH CFO adjustment (r299) so OCF/FCF are unchanged. Adj EBITDA (r70) uses the display opex
    # and is decoupled from r240, so it is unaffected. None/empty = no one-offs. Verify the cash/non-cash
    # split at source — a cash one-off should NOT be added back in CFO (it reduces FCF).
    forecast_one_off_charges: dict = field(default_factory=dict)

    # KPI: Adjusted Gross Profit (ex-D&A) as an explicit FORECASTED Model-tab line item. Strong
    # preference (Sid 2026-06-25): when a company reports a headline KPI the Street tracks (Adj Gross
    # Profit for LIME — "gross profit excluding D&A"), MODEL it as its own line with growth + margin,
    # don't leave it as a display/cross-check. When set, the builder (_wire_adjusted_gross_profit)
    # writes Adj GP $ / Y/Y % / Adj GM % into the configured display rows = GAAP GP (gp_source_row) +
    # D&A (da_source_row), across hist + forecast, and the gross_profit consensus comparison + va_delta
    # read the Adj GP $ row (apples-to-apples with the Street's Adj-GP basis, not GAAP GP). None = off.
    # Keys: dollar_row, yy_row, margin_row, gp_source_row(=29), da_source_row(=61), label.
    adjusted_gross_profit: Optional[dict] = None

    # PRE-IPO debt recapitalisation (the financing leg of the IPO). For a pre-IPO ticker whose S-1
    # historical balance sheet carries debt that the IPO recap RETIRES (convertible notes converting
    # to equity + a term loan repaid with offering proceeds), set this so the FORECAST is modelled
    # post-recap: the builder (_wire_ipo_recap) zeroes forecast ST/LT debt (r278/r280), books the
    # note conversion + net IPO proceeds to capital surplus (r287), and books the IPO proceeds inflow
    # + term-loan repayment in financing CF (r325/r320) at the recap column. Pair with
    # DcfInputs.bridge_adjustments so the DCF/Scenarios net-debt reads the same post-recap basis.
    # None (default) = no-op (the going-concern flat debt roll applies). Keys:
    #   recap_period         : the forecast column label where the recap lands (e.g. 'Q2-2026E')
    #   notes_to_equity      : $M of debt CONVERTING to equity (non-cash) — added to r287, removed from debt
    #   term_loan_repaid     : $M of debt REPAID with cash — removed from debt, cash out in financing CF
    #   ipo_proceeds_net     : $M net PRIMARY IPO proceeds — cash in (financing CF) + added to r287
    # BS identity at the recap col: ΔCash(=proceeds−repaid) = ΔEquity(=notes+proceeds) + ΔDebt(=−(notes+repaid)).
    #
    # *** PRIMARY vs SECONDARY OFFERINGS — the cash-to-the-company rule (Sid 2026-06-26, LIME) ***
    # An IPO has two share sources, and ONLY ONE gives the company cash:
    #   • PRIMARY  — NEW shares issued BY THE COMPANY. Cash goes TO THE COMPANY (repays debt / GCP) AND
    #     these shares ADD to the post-IPO share count. The S-1 "net proceeds WE will receive" figure.
    #   • SECONDARY — EXISTING shares sold by SELLING STOCKHOLDERS (founders, Uber, PE). Cash goes to
    #     THEM, NOT the company ("we will not receive any proceeds from the sale by selling stockholders");
    #     these shares ALREADY EXIST so they do NOT add to the share count.
    # THEREFORE:
    #   - `ipo_proceeds_net` = the PRIMARY net proceeds to the company ONLY. NEVER include secondary
    #     proceeds (the company never receives them) — using total-offering proceeds overstates company
    #     cash / debt-paydown / net cash.
    #   - The greenshoe / over-allotment counts toward `ipo_proceeds_net` ONLY if those additional shares
    #     are sold BY THE COMPANY (primary); exclude it if the over-allotment is from selling stockholders.
    #   - `pro_forma_shares_diluted/basic` must reflect the PRIMARY issuance (new shares); secondary
    #     shares are already in the pre-IPO count, so they add no incremental dilution.
    #   - Sanity-tie: post-recap net cash should reconcile to the sell-side EV→equity bridge
    #     (net cash = mktcap − EV). LIME: primary 6,679,791 sh -> $141.6M ($165.8M w/ company greenshoe);
    #     secondary 276,731 sh -> $0 to the company; diluted 72.4M (primary-based) -> net cash ~$310M = JPM.
    #   - NOTE the going-concern leg still HOARDS FCF (no cash-return modelled) so the FORECAST BS net
    #     cash will balloon past the sell-side's out-year net-cash level; the DCF uses the recap-anchored
    #     bridge, not the ballooned BS — but flag the divergence (cf. model_cash_return_or_critique_flags_hoard).
    ipo_recap: Optional[dict] = None

    # PRE-IPO / ANNUAL-ONLY BS+CF DISCLOSURE (LIME class, 2026-06-26). When the source (S-1) discloses
    # the BALANCE SHEET and CASH FLOW statement only at fiscal YEAR-ENDS (no quarterly BS/CF history),
    # the standard quarterly Canalyst->model paste populates only the one disclosed interim quarter, and
    # the model's HIST ANNUAL columns — which derive BS as ={last_quarter} and CF as =SUM(quarters) —
    # read $0 because those quarters carry no disclosed BS/CF. That produced LIME's empty FY2024/FY2025
    # balance sheet that passed validation on a tautological 0-0-0=0 BS Check. Set this to map each
    # disclosed FY-end to the Pasted_financials (Canalyst) ANNUAL column holding that year's reported
    # BS/CF; the builder (_wire_hist_annual_bs_cf) then links the bs_rows/cf_rows INPUT rows directly
    # from that annual column into the model's matching annual column (subtotals cascade). Verify the
    # column indices against the Canalyst file (row-4 = the FY-end date). None (default) = normal
    # quarterly-disclosure case (no-op). Format: {'FY2024': 30, 'FY2025': 35} (FY-label -> Canalyst col).
    hist_annual_bs_cf_canalyst_cols: Optional[dict] = None

    # FUNDAMENTAL REVENUE ENGINE (units x price, LIME class 2026-06-26). When set, the builder step
    # _wire_units_x_price_revenue writes a Build-tab driver block (quantity x price x period) and
    # overwrites the Build revenue row's FORECAST with that product, so revenue is KPI-driven rather
    # than a blended growth rate. Calibrated in config so the product ties consensus/JPM. Format:
    # {'kind':'units_x_price','revenue_build_row':R,'rows':{...},'sam_rows':{...},
    #  '<driver>_fcst':[...23q...],'<driver>_hist':[...],'sam_*_fy':{...}}. None = no-op (default).
    # Enforced by audit_revenue_driver_fundamentals (which FAILs a blended-growth revenue under a
    # quantity x price driver label).
    revenue_driver: Optional[dict] = None

    # GAP A fix (2026-06-26): when a ticker cuts revenue BOTH ways — a primary channel/brand cut that
    # drives the top line AND a geography cut that drives segment_up EBITDA — but has NO brand_segments
    # (so brand_total_row is None), the geography section renders in independent Y/Y mode and can DESYNC
    # from the channel total (BIRK: hand-tied geo curves went stale when the channel was raised). Set
    # this True to render the GEOGRAPHY section in MIX mode against the CHANNEL total
    # (geo_seg = channel_total x geo_mix%), so geography can NEVER desync from the channel revenue.
    # Requires geography segments to carry forecast_mix_curve (the regional mix glide); else the
    # builder holds last-hist mix. No-op (default) for tickers without dual cuts. Replaces the
    # hand-derived geo Y/Y curves; the segment_cross gate remains the backstop.
    derive_geography_from_channel: bool = False

    # Debt amortization ($ per period, applied to LT debt r280). Forecast curve.
    # Cons-implied tax+interest savings often drive NI growth in late years for levered tickers
    # (KTB Helly acquisition $1.4B debt, PUIG IPO-period debt, BIRK post-LBO debt). Without
    # debt paydown modeling, my NI under-shoots cons because interest expense stays flat.
    # Empty dict (default) = no paydown (debt holds flat from last hist).
    debt_paydown_per_period: ForecastCurve = field(default_factory=dict)

    # Annual interest rate on LT debt. Applied to average debt balance each period:
    #   r243 interest expense = -(BoP debt + EoP debt)/2 × rate / periods_per_year
    # When 0 (default), interest expense holds flat from last hist value.
    # KTB term loan ~5%, PUIG IPO debt ~3.5%, BIRK post-LBO debt ~6-7%.
    debt_interest_rate: float = 0.0

    # Hist non-GAAP tax rate override (Optional). When set, the Build "Effective tax rate" row's
    # HISTORICAL cells use this constant instead of the GAAP-derived rate (Model r247/r246). The
    # GAAP effective rate is volatile and can go NEGATIVE in years with discrete tax benefits /
    # investment-gain tax items (e.g. EBAY FY2025 GAAP tax rate = -10.6%), which then inflates the
    # model's re-derived hist non-GAAP NI (r125 = r123 x (1-r124)) ABOVE Adj EBIT — impossible.
    # Set this to the company's DISCLOSED non-GAAP tax rate (EBAY = 16.5%) so hist non-GAAP NI ties
    # to reported. Forecast cells still come from effective_tax_rate. Only affects tickers that set
    # it -> generic-safe (None = unchanged GAAP-derived hist behaviour for every other ticker).
    # 2026-06-02: may also be a {period_label: rate} DICT when the non-GAAP tax rate TRANSITIONED
    # across the hist window (e.g. GTLB ~6% FY25 NOL year -> ~22% FY26). Per-period dict takes
    # precedence; scalar applies to all hist cols; forecast cols always use effective_tax_rate.
    hist_nongaap_tax_rate: Optional[float | dict] = None

    # One-time FORECAST cash-flow items (2026-06-04, generic): announced corporate events that
    # belong in the forecast cash walk — divestiture proceeds, settlement payments, special
    # dividends. List of (period_label, model_row, amount, note). The builder writes `amount`
    # into `model_row` at the forecast column whose period label matches; the row must already
    # be summed by its CF subtotal (e.g. r316 'Net cash used in sale of business' -> CFI r318).
    # e.g. ETSY: [('Q3-2026E', 316, 1200.0, 'Depop sale proceeds (eBay, announced 2026-02-15)')]
    # Optional 5th element = linked BS row: the BS roll-forward cell at that period gets
    # '+{col}{cf_row}' appended so the flow carries to the balance sheet (e.g. convert
    # maturities: CF r320 payment + BS r280 LT-debt reduction).
    one_time_cf_items: list = field(default_factory=list)
    # Recurring dividend forecast (2026-06-06, MZTI — generic; first regular-dividend payer
    # modeled properly). dividend_per_period = $M cash dividends per forecast period (positive
    # numbers; wiring writes the NEGATIVE to the CF row). dividend_model_row = the Model CF row
    # the ticker maps 'Payment of dividends' to (KTB/MZTI convention: r326). 0 = disabled.
    # Wiring: r<div> = -amount (CFF outflow) AND retained earnings r288 roll becomes
    # prior + NI + r<div> (GAAP: dividends reduce RE). Share count is NOT touched —
    # dividends must never ride buyback_per_qtr (fakes share shrink of div$/price per qtr).
    dividend_per_period: dict = field(default_factory=dict)
    dividend_model_row: int = 0
    # Recurring deferred-tax non-cash CFO add (2026-06-06, MZTI — generic). $M per forecast
    # period written to the CF deferred-taxes row (r302), with the SAME amount added to the
    # configured BS liability row's roll (default r283 other-noncurrent-liab/DTL bundle) so the
    # balance sheet stays tied (cash +x, DTL +x). Evidence basis per ticker (MZTI: FY26 9M
    # booked +$25.5M deferred; accelerated tax depreciation + acquired-intangible amort).
    deferred_tax_per_period: dict = field(default_factory=dict)
    deferred_tax_bs_row: int = 283

    # One-time FORECAST balance-sheet adjustments WITHOUT a cash flow (2026-06-04, generic):
    # deconsolidations, gains to equity. List of (period_label, bs_row, amount, note) —
    # '+({amount})' is appended to the BS cell's roll-forward formula at that period.
    # e.g. ETSY Depop close: [('Q3-2026E', 272, -342.0, 'net assets out'), ('Q3-2026E', 288, 858.0, 'gain')]
    one_time_bs_items: list = field(default_factory=list)

    # Hist CFO plug (Optional bool). When True, the builder sets a HIST working-capital row so the
    # model's hist CFO (r310) TIES the Canalyst reported Net CFO (r356, from val_rows['cfo']). Needed
    # when Canalyst presents a ticker's WC changes ANNUALLY-ONLY (quarterly cols blank) — the model
    # builds hist from quarterly cols, so it misses those WC items and its re-derived CFO (NI+D&A+SBC)
    # OVERSTATES reported CFO (e.g. EBAY: income-taxes-payable & other = -$985M annual-only → hist CFO
    # $3,089M vs reported $1,959M). The plug = r356 - SUM(other CFO components), preserving subtotal
    # algebra (r310 still = SUM) while tying reported CFO. Only affects tickers that set it -> generic-
    # safe (False = unchanged for every other ticker; BIRK/ONON have complete quarterly WC, plug ~0).
    hist_cfo_plug_to_canalyst: bool = False

    # Cash-check extra cash rows (managed-payments / restricted-cash reconciliation). The CF ending
    # cash (r336, from r1070 "cash, cash equiv & restricted cash") includes restricted/customer cash
    # that is EMBEDDED in other BS line items (e.g. eBay's customer-accounts cash, restricted cash in
    # other current assets) rather than broken out as a standalone BS cash line — so the template cash
    # check r337 = r259+r260-r336 reads -X (the embedded restricted cash). Listing those Canalyst PF
    # rows here makes the builder ADD them to the HIST r337 check formula (check-only; does NOT touch
    # any BS subtotal, so no double-count) so r337 ties 0. EBAY: [1118 customer-accts cash, 1123
    # restricted-in-other-CA, 1142 restricted-in-other-assets]. Empty -> no-op (every other ticker).
    cash_check_extra_cash_canalyst_rows: list[int] = field(default_factory=list)
    # Pass-1 AA-AE parity-fill columns (quarterly mode only): rows in these cols are filled to
    # parity with their walk-back source col. Generic replacement for the old ticker=='MNDY'
    # PASS1_PARITY_COLS hardcode (MNDY: list(range(27,32)) = cols AA-AE, the last 5 hist qtrs).
    # Empty -> Pass 1 is a no-op (every other ticker). Only applied when REPORTING_FREQ=='quarterly'.
    pass1_parity_cols: list[int] = field(default_factory=list)

    # Roll HIST beginning-cash (r335) = prior period's ending-cash (r336) instead of loading it from
    # Canalyst (r1069). When a ticker has a held-for-sale CASH reclassification (e.g. EBAY Korea 2021,
    # PF r1067), Canalyst's reported BoP[t+1] != EoP[t] (a real balance step), so loading both breaks
    # the cash-roll continuity check (C1/C2). Rolling BoP from prior EoP closes C1/C2 by construction
    # while EoP stays loaded (= reported), PROVIDED net change r334 already nets the reclassification
    # (map PF r1067 into r333). Generic-safe: for continuous tickers r1069[t]==r1070[t-1] so rolling is
    # identical to loading. First hist period keeps its loaded BoP. Default off.
    hist_roll_bop_cash_to_prior_eop: bool = False

    # Held-for-sale cash reclassification row (continuity-check substance bound). During a divestiture
    # held-for-sale period, Canalyst's reported cash BoP/EoP bounce by the held-for-sale CASH (it leaves
    # the "cash, restricted" balance into held-for-sale assets, then returns) — so the cash-roll continuity
    # (C2) and cash check (A2) break by EXACTLY that documented amount. This is IRREDUCIBLE while faithfully
    # loading Canalyst's reported BoP/EoP (proven: no config makes both C1 and C2 zero). Setting this to the
    # Canalyst held-for-sale-cash PF row lets the audit ALLOW an A2/C2 break ONLY when it is bounded by that
    # documented amount (a break exceeding it still FAILs — so it can't mask a real defect). EBAY = 1067.
    cash_continuity_hfs_reclass_canalyst_row: Optional[int] = None

    # Balance-sheet driver days / ratios
    ar_days: ForecastCurve = field(default_factory=dict)
    ap_days: ForecastCurve = field(default_factory=dict)
    inventory_days: ForecastCurve = field(default_factory=dict)   # critical for apparel/CPG
    accrued_days: ForecastCurve = field(default_factory=dict)
    prepaid_pct_of_rev: ForecastCurve = field(default_factory=dict)
    defrev_days: ForecastCurve = field(default_factory=dict)
    # Matched managed-payments / pass-through FLOAT liability that must grow in step with its matched
    # float ASSET (e.g. eBay "Due to customers" r277 vs "funds receivable" r262). When the liability is
    # frozen while the asset grows, the forecast spuriously drains operating CFO one-sidedly. Setting this
    # makes the liability track the asset 1:1 and wires its delta as an offsetting CFO source, so the float
    # nets to ~0 in operating CFO (eBay classifies the net float change in financing). Generic, opt-in:
    # {'liability_row': int, 'asset_row': int, 'cfo_row': int (a free WC row feeding the CFO sum)}.
    matched_float_liability: dict = field(default_factory=dict)
    # Contract-liability / progress-collection forecast growth (Industrial: GEV "Contract liabilities &
    # deferred income" — customer advances on long-cycle orders). The consumer_brand forecast WC only
    # drives AR/prepaid/AP/accrued/defrev; a big contract-liability balance otherwise sits HELD-FLAT, so
    # its progress-collection CFO inflow (the reason FCF >> NI for capital-equipment OEMs) is missed.
    # When set, the bs_row is GROWN with revenue (days-of-revenue level, held ~flat in days so the balance
    # scales with the order book) and its delta is wired into cf_row → operating CFO. Generic, opt-in,
    # default-off → byte-identical for every ticker that doesn't set it.
    # {'bs_row': int, 'cf_row': int (a free WC row feeding the CFO sum), 'days_curve': ForecastCurve}.
    contract_liability_forecast: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# DCF inputs
# ---------------------------------------------------------------------------

@dataclass
class DCFAssumptions:
    risk_free_rate: float                # e.g. 0.0449 = 4.49% 10Y Treasury
    equity_risk_premium: float           # e.g. 0.0423 (Damodaran current year)
    beta: float                          # 5Y monthly beta
    pretax_cost_of_debt: float = 0.055
    debt_weight: float = 0.0
    terminal_fcf_margin: float = 0.30
    terminal_sbc_margin: float = 0.09
    perp_growth_rate: float = 0.03
    rationale_notes: list[str] = field(default_factory=list)
    # ============================================================================
    # Exit multiple alternative for terminal value (per #85 DCF refinements).
    # If set, DCF tab renders Gordon Growth AND Exit Multiple TV side-by-side, then a
    # weighted-average TV row. Analyst can override the weight in the workbook.
    # ============================================================================
    exit_multiple_ev_ebitda: float | None = None       # e.g. 14.0 = 14x EV/Adj EBITDA at FY+5 exit
    exit_multiple_weight: float = 0.5                  # 0.0 = pure Gordon, 1.0 = pure exit, 0.5 = blend
    # Terminal discount convention: by default end-of-explicit (year 6 for 6-yr forecast).
    # Set True for full mid-year (year 5.5) — more theoretically consistent with mid-year explicit CFs.
    terminal_discount_at_midyear: bool = False
    # ============================================================================
    # Equity-bridge adjustments (2026-06-06, MZTI critique catch — generic).
    # The DCF/Scenarios equity bridge reads the LATEST HIST balance sheet. When a corporate
    # event has ALREADY CLOSED between the last reported BS date and the valuation date
    # (M&A cash out, debt drawn, divestiture proceeds), the hist BS is stale and every
    # implied price is wrong by the event's net effect (MZTI: Bachan's closed 2026-05-01 ->
    # cash -$400M +$200M loan = -$14.61/sh; headline upside was +39% vs corrected +15%).
    # Each tuple: (note, cash_delta_$M, debt_delta_$M). Applied to DCF C44/C46 AND all three
    # Scenarios net-cash legs AND the Summary target-price net-cash terms.
    # ============================================================================
    bridge_adjustments: list = field(default_factory=list)
    # 2026-06-11 (RBLX): for BOOKINGS PLATFORMS the BS row r278 holds DEFERRED-REVENUE CURRENT
    # (the gaming_platform sector wires it there), NOT short-term debt — yet the template's Net Debt
    # row (Model r226 = r280+r278-r259) and therefore the Summary EV / EV-multiples wrongly count it as
    # debt, overstating EV by the deferred-rev-current balance. When True, the builder overrides r226
    # across all cols to real-debt net cash (=r280-r259-r261, matching the DCF/Scenarios bridge) and
    # relabels r278. Default False = every other ticker byte-identical (r278 IS real ST debt for them).
    net_debt_excludes_deferred_rev_current: bool = False


# ---------------------------------------------------------------------------
# Scenarios (decision #4 — free-form assumption_overrides)
# ---------------------------------------------------------------------------

@dataclass
class EVMultipleTarget:
    """One EV multiple target for a scenario case."""
    metric: str                          # 'sales', 'fcf', 'ebitda'
    fy_name: PeriodName                  # 'FY27', 'FY28', etc.
    multiple: float


@dataclass
class ScenarioCase:
    """One scenario case (Bull / Base / Bear). Free-form overrides per decision #4."""
    name: str                            # 'Bull' / 'Base' / 'Bear'
    description: str                     # one-line summary
    # Override ANY field in BuildAssumptions. Keys are BuildAssumptions field names
    # (e.g. 'revenue_growth', 'sm_pct_of_rev', 'gross_margin'). Values are ForecastCurves.
    assumption_overrides: dict[str, ForecastCurve] = field(default_factory=dict)
    ev_multiple_targets: list[EVMultipleTarget] = field(default_factory=list)

    # Scenario-level scalar deltas consumed by the Scenarios tab builder ([5c]). The Base
    # case reads revenue + FCF directly off the LIVE model annual cols; Bull/Bear perturb
    # the Base by these deltas (so the tab always ties to the model, never hardcoded paths).
    #   revenue_delta_pct:    level shift to each forecast-year revenue (e.g. +0.08 = +8%)
    #   fcf_margin_delta:     additive shift to each year's FCF margin (e.g. +0.03 = +300bps)
    #   terminal_fcf_margin:  per-scenario terminal FCF margin for the Gordon-growth TV
    #   perp_growth:          per-scenario perpetuity growth (defaults to DCF perp_growth)
    #   exit_ev_sales:        EV/terminal-revenue multiple for the multiples cross-check
    #   exit_multiple_ev_ebitda: per-scenario exit EV/EBITDA multiple for the DCF-TV leg.
    #       Lets a scenario RE-RATE or DE-RATE its terminal multiple independently of the
    #       fundamentals haircut (revenue/margin). Defaults to None = hold the Base/DCF-tab
    #       implied multiple constant (legacy behaviour — every existing ticker unchanged).
    #       Set it to model a multiple-compression Bear (e.g. 11x vs a 15x Base) or a
    #       re-rating Bull. The TV-exit leg is scaled by (scenario_mult / Base DCF mult).
    # Base typically uses 0 deltas (it IS the model). Defaults keep the Base = model.
    revenue_delta_pct: float = 0.0
    fcf_margin_delta: float = 0.0
    terminal_fcf_margin: float | None = None
    perp_growth: float | None = None
    exit_ev_sales: float | None = None
    exit_multiple_ev_ebitda: float | None = None
    # 2026-06-15 (UNH CF#3): DISCRETE one-time FCF charges in a scenario, keyed by forecast-FY
    # label (e.g. {'FY2027E': 1500} = a $1.5bn after-tax cash outflow that year). The Scenarios
    # tab SUBTRACTS the charge from that year's FCF row BEFORE discounting — for a named, dated
    # event-risk (litigation/CIA retroactive repayment, restructuring cash, settlement) that a
    # uniform fcf_margin_delta cannot represent (it's one-time, not a recurring margin shift).
    # Default {} -> no change, every existing ticker byte-identical. Match is on the period label
    # the Scenarios tab writes in row 3 (FYxxxxE); a non-matching key is silently ignored.
    one_time_fcf_charge: dict = field(default_factory=dict)


@dataclass
class Scenarios:
    bull: ScenarioCase
    base: ScenarioCase
    bear: ScenarioCase
    rationale_notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Consensus + Guidance (populated by orchestrator from VA + press releases)
# ---------------------------------------------------------------------------

@dataclass
class ConsensusData:
    """Consensus snapshot imported from a provider or a CSV.

    `values`: standard P&L/CF metrics — keys are `(metric_name, col_letter) -> value`.
       Standard metric names: revenue, gross_profit, adj_ebitda, adj_ebit, adj_ni, fcf, eps.
       These map to fixed Model tab consensus rows (r17 / r35 / r77 / r98 / r130).

    `kpi_values`: sector-specific KPIs — same keying. Rendered in the Build tab next to the KPI row.
       For ETSY: gms, active_buyers, take_rate, gms_per_buyer, marketplace_revenue, etc.
       Build tab renderer creates a "Consensus" row beneath each top-5 KPI.
    """
    values: dict[tuple[str, PeriodName], float] = field(default_factory=dict)
    kpi_values: dict[tuple[str, PeriodName], float] = field(default_factory=dict)
    snapshot_date: str = ''
    schedules: list[str] = field(default_factory=list)
    custom_consensus_date: Optional[str] = None
    broker_panel_note: str = ''
    # 2026-06-09: metrics the ticker GENUINELY has no Street/VA consensus for (verified at source) ->
    # {metric: reason}. audit_data_coverage skips these (and they're absent from `values`, so va_delta
    # skips them too). NOT an exemption for a real gap — for metrics the company/Street doesn't publish
    # a non-GAAP consensus for (e.g. RBLX: VA has Adj EBITDA + GAAP, but NO non-GAAP NI/Adj-EPS/Adj-EBIT).
    metrics_not_tracked: dict = field(default_factory=dict)
    # 2026-06-11: documented Base-vs-cons divergences -> {(metric, col_letter): "citation"}. Read by
    # audit_cons_divergence_evidence: a Base materially above/below cons (beyond the archetype beat band)
    # is an implicit long/short and must cite a transcript/filing/deck OR a documented cons artifact
    # (per feedback_base_case_consensus_anchor). NOT an escape hatch — the citation must be a real
    # benchmark error or guide-backed driver, re-verified by the independent critique (template §4b).
    divergence_evidence: dict = field(default_factory=dict)
    # 2026-05-29: per-ticker FCF cons-basis convention. 'post_sbc' (default) = audit reads
    # model r197 = r191 - SBC (apples-to-apples with Semis / large-SaaS cons FCF which
    # subtracts SBC as cash cost). 'pre_sbc' = audit reads r191 (FCFF ex-SBC, with SBC as
    # non-cash addback) — match consumer-brand convention where cons FCF doesn't subtract SBC.
    fcf_basis: str = 'post_sbc'  # 'post_sbc' | 'pre_sbc'
    # 2026-06-25: quarterly consensus genuinely unavailable (a SINGLE-HOUSE / ANNUAL-ONLY consensus —
    # e.g. a pre-IPO sell-side note that publishes FY estimates only, no quarterly grid). Set to a
    # reason string so audit_data_coverage WAIVES the quarterly-current-FY requirement (as a WARN, not
    # a FAIL) — the annual cons anchors the base. NOT for lazy "didn't capture quarterly" (where a VA
    # quarterly grid exists); only when no quarterly cons exists at source. Empty = quarterly required.
    quarterly_not_available: str = ''
    # 2026-06-05: per-ticker Adj-EBIT cons-basis convention (same class as fcf_basis).
    # 'ex_sbc' (default) = audit reads model r91 (Adj EBIT = EBITDA - D&A, SBC added back).
    # 'incl_sbc' = audit reads r103 (EBIT incl SBC = IFRS/GAAP operating income) — for tickers
    # where the VA "Adj EBIT" line is reported operating profit (no SBC add-back). Verify at
    # source before setting: cons-implied last-actual must tie reported OI, not r91 (ONON
    # Q1-26: cons-implied 120.2 ~= reported OI 117.4; r91 138.7 was +18% off-basis).
    adj_ebit_basis: str = 'ex_sbc'  # 'ex_sbc' | 'incl_sbc'
    # 2026-06-26 (LIME): CONSENSUS COVERAGE HORIZON. The LAST annual column letter for which REAL
    # consensus exists (e.g. 'BM' = FY2029 for a single-house JPM note covering FY26-29). Periods to
    # the RIGHT of this are BEYOND coverage — any cons value there is an EXTRAPOLATION and must NOT be
    # treated as consensus (the base cannot be "anchored" to it; the divergence audit must not compare
    # the model against it — that is circular). audit_consensus_coverage FAILs an un-flagged
    # beyond-coverage cons value; va_consensus_delta + cons_divergence_evidence EXCLUDE beyond-coverage
    # cols. None = coverage spans the full forecast (real VA/multi-broker long-horizon estimates) —
    # nothing is beyond. Declare for single-house / pre-IPO / sparse-coverage names.
    coverage_through: Optional[str] = None
    # Cols beyond `coverage_through` that are KNOWINGLY carried as extrapolations (acknowledged, not
    # masquerading as cons). Listed here -> audit_consensus_coverage does not FAIL them, but the
    # anchor/divergence audits still EXCLUDE them. Prefer REMOVING beyond-coverage cons over flagging.
    extrapolated_cols: Optional[set] = None
    # 2026-06-04 (Sid-approved cons-quality gate): analyst evidence trail for cons-data
    # anomalies — {(metric, period_label): evidence string}. DOCUMENTATION ONLY: printed by
    # audit_cons_quality next to a C5/C6 dual-evidence flag, but NEVER sufficient by itself
    # to flag/downgrade (the mechanical checks must fire).
    quality_notes: dict = field(default_factory=dict)
    # 2026-06-09 (Sid-approved, abuse-guarded): forecast-divergence ACCEPTS — for a model-vs-cons
    # va_delta FAIL where the BENCHMARK (cons) is PROVABLY WRONG (NOT a model "view"). va_delta
    # downgrades a matching FAIL -> WARN only if the entry passes ALL grading guards (else it stays a
    # hard FAIL — an ungraded/vague accept buys nothing). This is the line in [[feedback_base_case_
    # consensus_anchor]] (strong differentiated EVIDENCE, not a plausible view) + [[feedback_no_audit_
    # exemption_for_target_defect]] (don't exempt a defect you merely dislike). A model VIEW (e.g. "my
    # Base is conservative") is NOT eligible — calibrate to cons instead. Each entry is a dict:
    #   {'metric': 'fcf', 'periods': ['FY2027','FY2028'],
    #    'cons_error': 'over_shield_cash_tax'|'thin_panel'|'internally_inconsistent'|'derived_benchmark',
    #    'driver': '<what cons gets wrong, quantified>',
    #    'magnitude_pct_of_gap': 0.6,            # named driver must explain >= GAP_COVER of the gap
    #    'citation': '<primary source: filing/transcript/data artifact> + diagnose:{T}_diagnosis_<m>.json',
    #    'bear_case': '<if cons is right, the upside/risk>',
    #    'approved_by': 'Sid', 'date': 'YYYY-MM-DD'}
    # Guards (enforced in audit_va_consensus_delta._grade_forecast_accepts): cap 3 entries; cons_error
    # must be a recognized type (not free text); citation must reference BOTH a primary source AND a
    # diagnose_gap artifact; magnitude_pct_of_gap >= 0.5; approved_by+date present; reject deferral/view
    # language. The critique agent independently re-verifies the citation. Logged + dashboard-surfaced.
    accepted_forecast_divergences: list = field(default_factory=list)
    source: str = ''
    input_format: str = ''
    period_columns: dict[str, str] = field(default_factory=dict)


@dataclass
class GuidanceData:
    """Management guidance per period.

    `values`: standard metrics — keys are `(metric, col_letter, 'low'|'high'|'mid') -> value`.
       Standard metric names: revenue, adj_op_income, adj_ebitda, adj_ebitda_margin, adj_fcf.
       Wired to Model tab guidance rows r20/21 / r71 / r80 / r82/83 / r194.

    `kpi_values`: sector-specific KPI guidance — same keying.
       For ETSY: gms (Q2 guide $2.48-2.53B), take_rate (~25.7%), etc.
       Build tab renderer creates a "Guidance" row beneath each top-5 KPI.
    """
    values: dict[tuple[str, PeriodName, str], float] = field(default_factory=dict)
    kpi_values: dict[tuple[str, PeriodName, str], float] = field(default_factory=dict)
    source_press_releases: list[str] = field(default_factory=list)
    archetype: str = 'in_line'  # 'serial_beat_raiser' | 'modest_beat_raiser' | 'in_line' |
                                 # 'conservative_reiterater' | 'aggressive'
                                 # Used by audit_va_consensus_delta.py to set fail/warn thresholds.
                                 # See [[feedback-guidance-track-record]].
    empirical_half_beat: dict | None = None
    # Per-ticker override for audit_archetype_forecast_consistency. Keys (all int):
    #   'rev_yy_bps' — half of 2-yr avg revenue beat vs initial guide, bps Y/Y growth
    #   'op_margin_bps' — half of 2-yr avg op-margin beat vs initial guide, bps absolute
    #   'ebitda_margin_bps' — same for EBITDA margin
    # When set, supersedes generic ARCHETYPE_RULES defaults. Derive from FY-1 + FY-2 actuals.


# ---------------------------------------------------------------------------
# Comps tab (decision #13)
# ---------------------------------------------------------------------------

@dataclass
class CanalystRowMaps:
    """Maps from firm-template Model tab data-layer rows to Canalyst rows.

    Each value is either:
      - `(canalyst_row: int, sign_flip: bool)` — single-row mapping (most common)
      - `list[(canalyst_row, sign_flip)]` — multi-row sum (combines several Canalyst
        rows into one template slot, e.g. ETSY Other liab = Finance lease NC + DTL + Other)

    sign_flip=True negates the Canalyst value when loading (some rows store expenses
    as negatives in IFRS reporters). For multi-row mappings, each tuple has its own
    sign_flip — combined as Σ(±row_value).

    These mappings vary per company because Canalyst's row numbering is company-specific.
    """
    is_rows: dict = field(default_factory=dict)  # income statement
    bs_rows: dict = field(default_factory=dict)  # balance sheet
    cf_rows: dict = field(default_factory=dict)  # cash flow
    # Company-reported non-GAAP benchmark rows (Model r178/179/180 <- Canalyst row). Generic
    # replacement for the old ticker=='MNDY' COMPANY_REPORTED_DEFAULTS hardcode (MNDY:
    # {178:434,179:452,180:407}). Empty -> r178-180 wiped (no benchmark) unless is_rows maps them.
    company_reported_rows: dict = field(default_factory=dict)

    # Validation-check Canalyst rows for IS/BS/CF reconciliation (Step 6d).
    # Supported keys:
    #   IS:  'gaap_op_income', 'gaap_ebt', 'gaap_ni'
    #   CF:  'cfo', 'cfi', 'cff', 'net_cash_change', 'end_cash'
    # Defaults to MNDY's rows for IS only (142/365/367) if not overridden — non-MNDY
    # tickers MUST override or checks will load wrong rows.
    validation_rows: dict[str, int] = field(default_factory=dict)

    def all_rows(self) -> dict:
        """Merge IS+BS+CF rows. Values are (can_row, sign_flip) or list of such tuples."""
        return {**self.is_rows, **self.bs_rows, **self.cf_rows}


@dataclass
class EcommerceKPIConfig:
    """E-commerce / marketplace KPI driver config.

    Drives the Build tab's marketplace decomposition:
      Revenue = Active Buyers x LTM GMS/Buyer x Take Rate

    Per-ticker Canalyst row references load hist values; forecast curves are analyst inputs.
    Designed to be reusable across ETSY / EBAY / W / MELI / AMZN (Retail) etc. -- each ticker's
    Canalyst layout differs but the conceptual structure is the same.
    """
    # ===== Canalyst row references (per-ticker, hist data source) =====
    # Buyer build
    active_buyers_row: Optional[int] = None         # e.g. Etsy r215 (Active Buyers)
    new_buyers_row: Optional[int] = None             # New buyers (acquisition)
    reactivated_buyers_row: Optional[int] = None    # Reactivated (engagement)
    repeat_buyers_row: Optional[int] = None         # Repeat buyers (loyalty proxy)
    habitual_buyers_row: Optional[int] = None       # Habitual buyers (deepest loyalty)
    # GMS / engagement
    gms_per_buyer_ltm_row: Optional[int] = None     # LTM GMS / buyer ($)
    gms_per_buyer_qtr_row: Optional[int] = None     # Quarterly GMS / buyer
    gms_row: Optional[int] = None                   # Total GMS
    # Take rate decomposition (% of GMS)
    transaction_fee_pct_row: Optional[int] = None   # Transaction fee % (e.g. 6.5%)
    payment_processing_pct_row: Optional[int] = None # Payment processing fees as % of GMS
    other_fees_pct_row: Optional[int] = None        # Etsy Ads + Etsy Shipping + other as % of GMS
    # Revenue streams (output)
    marketplace_rev_row: Optional[int] = None       # Marketplace revenue (transaction + payment + other)
    seller_services_rev_row: Optional[int] = None   # Seller Services revenue (Pattern + onsite ads)
    # Seller-side metrics
    active_sellers_row: Optional[int] = None
    seller_services_per_seller_row: Optional[int] = None
    # Marketing efficiency (CAC/payback)
    marketing_expense_row: Optional[int] = None     # Marketing $ -- usually maps to Model r235/r236

    # ===== Forecast curves (analyst inputs) =====
    active_buyers_yy: ForecastCurve = field(default_factory=dict)            # Y/Y % buyer count
    gms_per_buyer_ltm_yy: ForecastCurve = field(default_factory=dict)        # Y/Y % engagement
    transaction_fee_pct: ForecastCurve = field(default_factory=dict)         # % of GMS (stable)
    payment_processing_pct: ForecastCurve = field(default_factory=dict)      # % of GMS
    other_fees_pct: ForecastCurve = field(default_factory=dict)              # % of GMS (growth lever)
    seller_services_per_seller_yy: ForecastCurve = field(default_factory=dict) # Y/Y % per-seller spend
    active_sellers_yy: ForecastCurve = field(default_factory=dict)           # Y/Y % seller count
    notes: list[str] = field(default_factory=list)


@dataclass
class BrandSegment:
    """One revenue split-line for the Build tab.

    Used for any line that decomposes total revenue: brand, channel, geography,
    product family, etc. The builder loads `canalyst_row` historical values into the
    Build tab. Forecast method depends on which curve is populated:

    - `forecast_yy_curve` non-empty: forecast = prior_year_same_period * (1 + Y/Y growth)
    - `forecast_mix_curve` non-empty: forecast = total_revenue_row * mix_pct
      (the "total revenue row" is supplied by the renderer — for channel/geo splits,
      it's the Brand-Total row from the brand-revenue section above.)

    Typical use:
      - brand_segments: forecast_yy_curve (each brand forecasted independently)
      - channel_segments, geography_segments: forecast_mix_curve (split rides on brand total)
    """
    name: str                                                        # 'Wrangler', 'US Wholesale', 'U.S. revenue'
    canalyst_row: int                                                # row in Canalyst Model holding quarterly revenue
    label: str = ''                                                  # Build-tab label (defaults to f'{name} revenue ($M)')
    forecast_yy_curve: dict[PeriodName, float] = field(default_factory=dict)
    forecast_mix_curve: dict[PeriodName, float] = field(default_factory=dict)
    notes: str = ''                                                  # e.g. 'Being divested', 'Acquired FY25 Q2'
    # Mix-derived historical series (2026-06-15, UTZ two-segment): when set, the segment's HIST
    # revenue is computed as canalyst_row (a TOTAL-revenue row) x hist_mix_canalyst_row (a mix-%
    # row) per column — for companies that disclose segment MIX% + growth% but no absolute segment-$
    # series (UTZ: total r21 x Branded-Salty mix r30 / Non-Branded mix r31). Forecast still uses the
    # vpm (volume x price/mix) or Y/Y curve as normal. Opt-in: 0 -> unchanged (reads canalyst_row direct).
    hist_mix_canalyst_row: int = 0
    # Segment-margin build (NEW per feedback-segment-margin-build memory 2026-05-16)
    # If ticker discloses segment-level Adj EBITDA + margin, set these so the Build tab
    # renders a 'Geographic / Brand Adj EBITDA' section (rev × margin per segment).
    ebitda_canalyst_row: int = 0                                     # Canalyst row holding segment Adj EBITDA $
    ebitda_margin_canalyst_row: int = 0                              # Canalyst row holding segment Adj EBITDA margin %
    ebitda_margin_forecast_curve: dict[PeriodName, float] = field(default_factory=dict)
                                                                       # Forecast margin curve (decimal e.g. 0.32 = 32%)
                                                                       # If empty, segment margin held flat from last hist.
    # Segment GAAP OPERATING-INCOME build (2026-06-09, MZTI). For companies that disclose
    # segment-level GAAP operating income/margin (not Adj EBITDA). Mirrors the ebitda_* fields.
    # When oi_margin_forecast_curve is set AND build.consolidated_drive_mode='segment_oi_up',
    # the Build renders a 'segment operating income' section (rev × OI margin) summing to a
    # 'Consolidated GAAP operating income' row that DRIVES Model r103 (via an SG&A back-solve).
    oi_canalyst_row: int = 0                                          # Canalyst row holding segment GAAP OI $
    oi_margin_canalyst_row: int = 0                                  # Canalyst row holding segment GAAP OI margin %
    oi_margin_forecast_curve: dict[PeriodName, float] = field(default_factory=dict)
                                                                       # Forecast OI-margin curve (decimal). If empty, held flat from last hist.
    # Volume x price/mix decomposition (2026-06-06, MZTI — generic packaged-food/CPG pattern).
    # When forecast_volume_yy_curve OR forecast_price_mix_curve is non-empty (Y/Y mode only):
    #   forecast revenue = prior_year_same_period * (1 + volume_yy) * (1 + price_mix)
    # The Build tab renders THREE input/derived rows per segment: volume growth (hist from
    # volume_growth_canalyst_row when set), price/mix growth (hist = implied residual
    # (1+rev_yy)/(1+vol_yy)-1), and implied Y/Y (formula). Matches CPG reporters that disclose
    # segment volume in pounds/units shipped (MZTI: Canalyst r22 Retail / r25 Foodservice).
    volume_growth_canalyst_row: int = 0                              # Canalyst row holding hist segment volume growth %
    forecast_volume_yy_curve: dict[PeriodName, float] = field(default_factory=dict)
    forecast_price_mix_curve: dict[PeriodName, float] = field(default_factory=dict)
    # Absolute-revenue override (generic M&A-leg support — acquired stream with NO Canalyst
    # history, e.g. MZTI/Bachan's closed 2026-05-01). For periods present in this dict the
    # Build tab writes the ABS $M value as a red analyst input instead of a Y/Y formula
    # (a Y/Y formula off an empty prior-year cell would render 0). Periods beyond the dict
    # fall back to the segment's Y/Y curve once a prior-year base exists.
    forecast_abs_curve: dict[PeriodName, float] = field(default_factory=dict)


@dataclass
class ReportableSegment:
    """ASC 280 reportable segment with revenue + GAAP operating income (semis / industrial /
    healthcare). Profit metric is GAAP segment operating income that reconciles to consolidated
    GAAP operating income (tie target per SECTOR_SEMANTICS, Model r103) — distinct from the
    consumer/SaaS Adj-EBITDA segment build which ties to Model r70."""
    name: str
    revenue_canalyst_row: int                       # Canalyst PF row holding segment revenue $
    oi_canalyst_row: int = 0                         # Canalyst PF row holding segment operating income $
    oi_margin_canalyst_row: int = 0                  # Canalyst PF row holding segment OI margin %
    label: str = ''                                  # Build-tab label (defaults to '{name} revenue ($M)')
    # 2026-06-12 (UNH, first margin-RECOVERY segment story): optional FY-keyed forecast OI-margin
    # curve ({'FY2026': 0.033, ...}). When set, the Build segment-OI forecast uses the curve's
    # margin for each forecast quarter's FY instead of holding the last-hist margin flat (which is
    # wrong when the thesis IS margin recovery — UNH Optum Health ~1.5% -> 6-8% target). Default
    # empty -> legacy held-flat behavior, fleet byte-identical.
    oi_margin_forecast_curve: dict = field(default_factory=dict)


@dataclass
class PlatformSegment:
    """Revenue-only end-market / platform line (e.g. Data Center, Edge Computing). May carry memo
    sub-rows (e.g. Hyperscale) shown for the periods disclosed (history only, no forecast).

    When `forecast_yy_curve` is set, the segment is forecast BOTTOMS-UP: segment[q] =
    segment[q-4] x (1 + yy_growth[FY of q]). Total platform revenue = Σ segments DRIVES Model
    r232/r10 (the Build tab genuinely drives consolidated revenue, vs cons-anchoring). Curve is
    keyed by FY-period-name (e.g. 'FY2028') → YoY decimal (e.g. 0.40 = +40%). If empty, the
    builder holds the last-hist YoY flat."""
    name: str
    revenue_canalyst_row: int                        # Canalyst PF row holding platform revenue $
    label: str = ''
    memo_rows: list = field(default_factory=list)    # list[(label, canalyst_row)] memo sub-lines (hist only)
    forecast_yy_curve: dict = field(default_factory=dict)   # {FY-name: YoY growth decimal} bottoms-up driver


@dataclass
class SegmentReconciliation:
    """Reconciling rows linking segment operating income to consolidated GAAP op income."""
    all_other_oi_canalyst_row: int = 0      # PF 'All Other Operating Income (loss)' row (SBC + acq + unallocated)
    total_oi_canalyst_row: int = 0          # PF 'Total Operating Income (loss)' row (cross-check vs Model r103)


@dataclass
class CompsConfig:
    enabled: bool = False
    peers: list[str] = field(default_factory=list)
    operating_metrics: list[str] = field(default_factory=lambda: [
        'revenue', 'revenue_growth_yy', 'gross_margin', 'ebitda_margin', 'fcf_margin'
    ])
    valuation_metrics: list[str] = field(default_factory=lambda: [
        'market_cap', 'enterprise_value', 'ev_revenue', 'ev_ebitda', 'pe_ratio'
    ])
    peer_data: dict[tuple[str, str], float] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Top-level config
# ---------------------------------------------------------------------------

@dataclass
class TickerConfig:
    identity: Identity
    time_axis: TimeAxis = field(default_factory=TimeAxis)   # decision #15
    kpis: list[KPIDefinition] = field(default_factory=list)
    build_plan: Optional[BuildTabPlan] = None                # decision #1
    build: BuildAssumptions = field(default_factory=BuildAssumptions)
    dcf: Optional[DCFAssumptions] = None
    scenarios: Optional[Scenarios] = None
    consensus: ConsensusData = field(default_factory=ConsensusData)
    guidance: GuidanceData = field(default_factory=GuidanceData)
    comps: CompsConfig = field(default_factory=CompsConfig)  # decision #13
    canalyst_row_maps: CanalystRowMaps = field(default_factory=CanalystRowMaps)
    brand_segments: list[BrandSegment] = field(default_factory=list)        # consumer-brand sector only
    channel_segments: list[BrandSegment] = field(default_factory=list)      # company-level channel splits
    geography_segments: list[BrandSegment] = field(default_factory=list)    # company-level geographic splits
    ecommerce_kpis: Optional[EcommerceKPIConfig] = None                     # e-commerce sector marketplace KPI build
    reportable_segments: list[ReportableSegment] = field(default_factory=list)   # semis/industrial/healthcare ASC 280 segments (rev + GAAP OI)
    platform_segments: list[PlatformSegment] = field(default_factory=list)       # revenue-only end-market / platform lines
    segment_reconciliation: Optional[SegmentReconciliation] = None               # links segment OI -> consolidated GAAP OI
    # 2026-06-01: COMPANY-REPORTED NON-GAAP ANCHORS (the missing non-GAAP analog of the E1-E4 GAAP
    # variance rows). The model ties hist GAAP EBIT/EBT/NI/CFO to Canalyst-reported (E1-E4), but the
    # NON-GAAP thesis metrics (Adj EBITDA r70 / Adj EBIT r91 / Adj NI r125 / Adj EPS r129) were NEVER
    # mechanically tied to company-reported — only checked for internal algebra (D6) and vs cons (which
    # is hand-populated, so the check can be tautological). `audit_hist_nongaap_reconciliation.py`
    # FAILs if any hist period's model non-GAAP metric deviates from the reported value here by >tol.
    # SOURCE = company press releases / 8-K exhibits (NOT Canalyst r178-180, whose mapping is per-ticker
    # fragile / unpopulated for most tickers). Keyed by Model-tab period label (row 3): 'FY2025',
    # 'Q1-2026', etc. Metric keys: 'adj_eps','adj_ni','adj_ebit','adj_ebitda' (supply whatever the
    # company reports; partial is fine — only supplied metrics are checked).
    #   e.g. {'FY2025': {'adj_eps': 5.52, 'adj_ni': 2583.0}, 'Q1-2026': {'adj_eps': 1.66, 'adj_ni': 760.0}}
    reported_nongaap: dict[str, dict[str, float]] = field(default_factory=dict)
    reported_nongaap_tol: float = 0.025   # default ±2.5% per-period per-metric tolerance

    def validate(self) -> list[str]:
        errs = []
        if not self.identity.ticker:
            errs.append("identity.ticker is required")
        if not self.identity.canalyst_path or not self.identity.canalyst_path.exists():
            errs.append(f"identity.canalyst_path missing or not found: {self.identity.canalyst_path}")
        if self.identity.sector not in ('SaaS', 'E-commerce', 'Consumer brand', 'Subscription internet',
                                         'Subscription_internet',
                                         'Semis', 'Industrial', 'Healthcare', 'Gaming platform', 'Other'):
            errs.append(f"identity.sector '{self.identity.sector}' not in supported list")
        if not 1 <= self.identity.fiscal_year_end_month <= 12:
            errs.append(f"identity.fiscal_year_end_month must be 1..12, got {self.identity.fiscal_year_end_month}")
        if self.time_axis.reporting_frequency not in ('quarterly', 'semi_annual', 'annual'):
            errs.append(f"time_axis.reporting_frequency must be quarterly/semi_annual/annual, "
                        f"got '{self.time_axis.reporting_frequency}'")
        if not self.time_axis.last_reported_period:
            errs.append("time_axis.last_reported_period must be set (e.g. 'Q1 FY26' or 'H2 FY25')")
        if self.dcf is None:
            errs.append("dcf assumptions missing — required before build")
        if self.scenarios is None:
            errs.append("scenarios missing — required before build")
        if self.build_plan is None or not self.build_plan.sections:
            errs.append("build_plan missing or empty — Build tab needs a plan from CP1")
        if self.comps.enabled and not self.comps.peers:
            errs.append("comps.enabled=True but no peers specified")
        return errs

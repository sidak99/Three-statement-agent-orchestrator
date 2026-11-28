"""Stage 2 — Build tab design helper for the 3-statement Orchestrator Agent.

Per `Alt-Data/skills/3statement_orchestrator_agent.md` §Stage 2 and locked work
sequence [[project-phase4-locked-sequence-2026-05-26]] Step 2, drafts a
`BuildTabPlan(sections=[...])` for the ticker by combining:

  1. Stage 0b's `research_data.json` (revenue formula + KPIs management leads
     with + growth pillars + archetype)
  2. Canalyst KPI candidates (re-scanned from the Canalyst Model tab using the
     same sector keyword library as Stage 1)
  3. Sector module's `SUGGESTED_SECTIONS` + `DEFAULT_KPIS`

The Build tab MUST reflect THIS company's operating drivers per
[[feedback-sector-specific-kpi-build]] — analyst confirms at CP1.

Two modes:
- **Enhanced** (research_data.json present + has real synthesis): use the agent's
  Stage 0b synthesis to drive section selection + ticker-specific KPI parameters.
- **Basic** (no research_data, or all TODO placeholders): Canalyst-only fallback
  — sector defaults + Canalyst KPI rows + TODO placeholders for non-mechanical
  parts; analyst fills in at CP1.

CLI:
    python stage2_build_tab_design.py <TICKER> [--research-data <path>]

If `--research-data` is omitted, the helper searches
`Alt-Data/Finance/<TICKER>/Research/*_research_data.json` for the most recent.
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

# Reuse Stage 1's KPI candidate scanner
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage1_research import (
    extract_canalyst_metadata,
    classify_sector,
    list_kpi_candidates,
    find_canalyst_path,
    _sector_module_name,
)


# ---------------------------------------------------------------------------
# Sector → SECTION_REGISTRY mapping
# ---------------------------------------------------------------------------
# As of 2026-05-26 only saas_sections has a SECTION_REGISTRY. For other sectors
# we fall back to kpi_display_section (generic) + the sector-agnostic standard
# tail sections (cost / BS days / capital alloc / FCF margin) — which are
# present in saas_sections.SECTION_REGISTRY and are sector-agnostic.

SECTOR_BUILDER_AVAILABILITY = {
    'SaaS': {
        'cohort_kpis_section': True,
        'ndr_section': True,
        'arpu_direct_section': True,
        'customers_arpu_to_revenue_section': True,
        'kpi_display_section': True,
        'cost_pcts_section': True,
        'bs_days_section': True,
        'capital_alloc_section': True,
        'fcf_margin_section': True,
    },
    'E-commerce': {
        'kpi_display_section': True,
        'cost_pcts_section': True, 'bs_days_section': True,
        'capital_alloc_section': True, 'fcf_margin_section': True,
    },
    'Consumer brand': {
        'kpi_display_section': True,
        'cost_pcts_section': True, 'bs_days_section': True,
        'capital_alloc_section': True, 'fcf_margin_section': True,
    },
    'Subscription internet': {
        'kpi_display_section': True,
        'cost_pcts_section': True, 'bs_days_section': True,
        'capital_alloc_section': True, 'fcf_margin_section': True,
    },
    # Phase 5 sectors — added 2026-05-26. Sector-specific builders are STUBS in
    # semis_sections / industrial_sections / healthcare_sections — they delegate
    # to kpi_display_section until the first ticker in each sector is built
    # end-to-end.
    'Semis': {
        'segment_revenue_section': True,
        'inventory_cycle_section': True,
        'kpi_display_section': True,
        'cost_pcts_section': True, 'bs_days_section': True,
        'capital_alloc_section': True, 'fcf_margin_section': True,
    },
    'Industrial': {
        'backlog_section': True,
        'segment_split_section': True,
        'kpi_display_section': True,
        'cost_pcts_section': True, 'bs_days_section': True,
        'capital_alloc_section': True, 'fcf_margin_section': True,
    },
    'Healthcare': {
        'membership_section': True,
        'pmpm_section': True,
        'mlr_section': True,
        'kpi_display_section': True,
        'cost_pcts_section': True, 'bs_days_section': True,
        'capital_alloc_section': True, 'fcf_margin_section': True,
    },
}


# Per-sector KPI concept → preferred builder_fn (SaaS first; others use kpi_display_section)
SAAS_CONCEPT_TO_BUILDER = {
    'customer_count': 'cohort_kpis_section',
    'cohort_50k':     'cohort_kpis_section',
    'cohort_100k':    'cohort_kpis_section',
    'cohort_500k':    'cohort_kpis_section',
    'arpu':           'arpu_direct_section',
    'ndr_overall':    'ndr_section',
    'gross_retention':'ndr_section',
    'billings':       'kpi_display_section',
    'rpo':            'kpi_display_section',
}


# ---------------------------------------------------------------------------
# research_data.json discovery + validation
# ---------------------------------------------------------------------------

def find_research_data_json(ticker: str, override: Optional[Path] = None) -> Optional[Path]:
    """Find the most recent <YYYY-MM-DD>_research_data.json under
    Alt-Data/Finance/<TICKER>/Research/. Returns None if not found."""
    if override:
        return override if override.exists() else None
    research_dir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Research')
    if not research_dir.exists():
        return None
    candidates = sorted(research_dir.glob('*_research_data.json'), reverse=True)
    return candidates[0] if candidates else None


def load_research_data(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def has_real_synthesis(research_data: dict) -> bool:
    """Detect whether research_data has real content or is just the TODO template.

    Heuristic: check whether operating_drivers.revenue_formula contains '[TODO'.
    If yes → template only; basic mode. If no → real synthesis; enhanced mode.
    """
    drivers = research_data.get('operating_drivers', {})
    rev_formula = drivers.get('revenue_formula', '')
    if isinstance(rev_formula, str) and '[TODO' in rev_formula:
        return False
    # Also check business_model
    bm = research_data.get('business_model', {})
    overview = bm.get('overview', '') if isinstance(bm, dict) else ''
    if isinstance(overview, str) and '[TODO' in overview:
        return False
    return True


# ---------------------------------------------------------------------------
# KPI candidate matching to research_data drivers
# ---------------------------------------------------------------------------

def match_research_drivers_to_canalyst(research_data: dict,
                                        kpi_candidates: list[dict]) -> list[dict]:
    """For each KPI mentioned in research_data.operating_drivers.revenue_drivers
    and growth_strategy.pillars, find the best-matching Canalyst row by label
    similarity.

    Returns: list of {'driver': str, 'canalyst_row': int, 'canalyst_label': str,
                       'kpi_concept': str, 'source': 'revenue_drivers'|'pillars'|'unit_economics'}
    """
    out: list[dict] = []
    drivers = research_data.get('operating_drivers', {})

    # Revenue drivers (the primary KPIs)
    for d in drivers.get('revenue_drivers', []) or []:
        if not isinstance(d, str) or '[TODO' in d:
            continue
        match = _best_canalyst_match(d, kpi_candidates)
        if match:
            out.append({'driver': d, 'source': 'revenue_drivers', **match})

    # Margin drivers (informational; included for trace)
    for d in drivers.get('margin_drivers', []) or []:
        if not isinstance(d, str) or '[TODO' in d:
            continue
        match = _best_canalyst_match(d, kpi_candidates)
        if match:
            out.append({'driver': d, 'source': 'margin_drivers', **match})

    # Growth pillars (mgmt-stated levers)
    pillars = research_data.get('growth_strategy', {}).get('pillars', []) or []
    for p in pillars:
        if isinstance(p, dict):
            name = p.get('name', '')
            if not isinstance(name, str) or '[TODO' in name:
                continue
            match = _best_canalyst_match(name, kpi_candidates)
            if match:
                out.append({'driver': name, 'source': 'pillars', **match})

    return out


def _best_canalyst_match(driver_text: str, kpi_candidates: list[dict]) -> Optional[dict]:
    """Score each KPI candidate against the driver text; return the best.

    Scoring (concept > label > token):
      +5 per driver token that appears in kpi_concept  (strongest signal — semantic category match)
      +3 per driver-label token overlap (after stemming for plurals)
      -10 if label is a Y/Y or Q/Q growth-rate row (we want the primary KPI, not its derivative)
    Threshold for a match: score >= 4
    """
    d_tokens = set(_norm_tokens(driver_text))
    best_score = 0
    best = None
    for c in kpi_candidates:
        label_l = c['canalyst_label'].lower()
        concept_l = c['kpi_concept'].lower()
        l_tokens = set(_norm_tokens(label_l))
        score = 0
        # Concept match (semantic category — strongest signal)
        for word in d_tokens:
            if word in concept_l:
                score += 5
        # Label token overlap (specific row description)
        overlap = d_tokens & l_tokens
        score += len(overlap) * 3
        # Penalize growth-rate / Y/Y / Q/Q rows — those are derivatives, not the KPI itself
        if 'y/y' in label_l or 'q/q' in label_l:
            score -= 10
        if 'growth,' in label_l or 'growth rate' in label_l:
            score -= 10
        if score > best_score:
            best_score = score
            best = {
                'canalyst_row':   c['canalyst_row'],
                'canalyst_label': c['canalyst_label'],
                'kpi_concept':    c['kpi_concept'],
                'match_score':    score,
            }
    return best if best_score >= 4 else None


def _norm_tokens(s: str) -> list[str]:
    """Lowercase + stem (trailing 's' / 'es' strip) tokens, stop-word filtered.
    Catches plurals (customer ↔ customers) without full stemming complexity."""
    STOP = {'the', 'and', 'for', 'with', 'are', 'was', 'were', 'has', 'have',
            'had', 'will', 'would', 'should', 'could', 'thousand', 'million',
            'billion', 'expansion', 'growth'}
    import re
    out = []
    for w in re.findall(r'[a-z0-9]+', s.lower()):
        if len(w) < 3 or w in STOP:
            continue
        # Strip simple plural / -es suffix (customers → customer; boxes → box)
        if w.endswith('ies') and len(w) > 4:
            w = w[:-3] + 'y'
        elif w.endswith('es') and len(w) > 4 and not w.endswith('ses'):
            w = w[:-2]
        elif w.endswith('s') and len(w) > 3 and not w.endswith('ss'):
            w = w[:-1]
        out.append(w)
    return out


# ---------------------------------------------------------------------------
# BuildTabPlan construction
# ---------------------------------------------------------------------------

SECTOR_SPECIFIC_SECTIONS = {
    # 2026-06-06 (MZTI) — Consumer brand previously had NO sector-specific section spec;
    # apparel names passed via kpi_matches only. Packaged-food/CPG names disclose segment
    # volume (lbs/units) + price/mix — the canonical revenue decomposition for the sector.
    'Consumer brand': [
        {
            'label':         'Segment revenue: volume x price/mix',
            'rationale':     'Revenue = SUM segments [ volume growth x price/mix ]. CPG names disclose segment '
                             'volume (pounds/units shipped) quarterly; price/mix = implied residual vs revenue growth. '
                             'Stage 5 forecasts volume + price/mix curves per segment; falls back to single Y/Y curve '
                             'for segments without volume disclosure.',
            'builder_fn':    'segment_volume_price_mix_section',
            'builder_params': {},
        },
        {
            'label':         'Segment operating income + margin',
            'rationale':     'Per-segment OI margin path (mix between segments moves consolidated margin). '
                             'Renders when segment OI rows exist in Canalyst.',
            'builder_fn':    'segment_oi_section',
            'builder_params': {},
        },
    ],
    'Semis': [
        {
            'label':         'Segment revenue decomposition',
            'rationale':     'Data Center (Compute + Networking) vs Edge Computing (Gaming/Pro Vis/Auto/OEM). Stage 5 forecasts each segment, sums to consolidated revenue.',
            'builder_fn':    'segment_revenue_section',
            'builder_params': {'segments': ['data_center_compute', 'data_center_networking', 'edge_computing']},
        },
        {
            'label':         'Inventory cycle indicator',
            'rationale':     'Inventory days = leading indicator. Historical: rising 80→130 days = peak nearing; drawdown signals next downcycle.',
            'builder_fn':    'inventory_cycle_section',
            'builder_params': {},
        },
    ],
    'Industrial': [
        {
            'label':         'Backlog + book-to-bill',
            'rationale':     'Orders / backlog / book-to-bill ratio + qtrs-cover. Forward-leads revenue 4-12 qtrs depending on commercial vs defense mix.',
            'builder_fn':    'backlog_section',
            'builder_params': {},
        },
        {
            'label':         'Segment split',
            'rationale':     'Sub-segment revenue + organic growth %. Stage 5 forecasts each segment separately.',
            'builder_fn':    'segment_split_section',
            'builder_params': {},
        },
    ],
    'Healthcare': [
        {
            'label':         'Membership',
            'rationale':     'Members by line of business (commercial / MA / Medicaid). PMPM × member-months = premium revenue.',
            'builder_fn':    'membership_section',
            'builder_params': {},
        },
        {
            'label':         'PMPM revenue + cost',
            'rationale':     'Premium PMPM × medical-cost PMPM = MLR. Forecast each separately from member growth.',
            'builder_fn':    'pmpm_section',
            'builder_params': {},
        },
        {
            'label':         'Medical Loss Ratio (MLR)',
            'rationale':     'MLR target 81-83%. Below 80% triggers ACA rebates; above 85% signals utilization spike.',
            'builder_fn':    'mlr_section',
            'builder_params': {},
        },
    ],
}


def construct_build_sections(sector: str, kpi_candidates: list[dict],
                              kpi_matches: list[dict],
                              research_data: Optional[dict], mode: str
                              ) -> list[dict]:
    """Build the list of BuildSection dicts (each renderable to Python below).

    Order:
      1. Sector-specific sections (segment / backlog / membership / etc)
      2. Per-KPI sections (driver-by-driver from research_data when enhanced;
         sector-default KPIs when basic)
      3. Revenue derivation section (sector-specific)
      4. Cost % assumptions
      5. BS days
      6. Capital allocation
      7. FCF margin
    """
    sections: list[dict] = []

    # 1. Sector-specific sections (Phase 5 dispatch — Semis/Industrial/Healthcare)
    for s in SECTOR_SPECIFIC_SECTIONS.get(sector, []):
        sections.append(dict(s))

    # 2. Driver-by-driver KPI sections
    if mode == 'enhanced' and kpi_matches:
        # Group matched drivers by Canalyst row (avoid duplicate sections)
        seen_rows = set()
        for m in kpi_matches:
            if m['canalyst_row'] in seen_rows:
                continue
            seen_rows.add(m['canalyst_row'])
            sections.append(_build_kpi_section_for_match(sector, m))
    elif mode == 'basic':
        # Sector-default KPI sections — one per cohort/KPI candidate
        for c in kpi_candidates[:6]:  # cap at 6 to avoid noise
            sections.append(_build_default_kpi_section(sector, c))

    # 2. Standard tail sections (sector-agnostic via saas_sections registry)
    sections.append({
        'label':         'Cost % of revenue assumptions',
        'rationale':     'Standard COGS / S&M / R&D / G&A / SBC / D&A / CapEx % rows. Forecast curves filled by Stage 5.',
        'builder_fn':    'cost_pcts_section',
        'builder_params': {},
    })
    sections.append({
        'label':         'Balance sheet drivers',
        'rationale':     'AR / AP / Accrued days; prepaid + DefRev % of revenue. Stage 5 calibrates to hist 5-yr range.',
        'builder_fn':    'bs_days_section',
        'builder_params': {},
    })
    sections.append({
        'label':         'Capital allocation',
        'rationale':     'Buyback per qtr + effective tax rate + cash yield + option exercise proceeds. Stage 5 fills.',
        'builder_fn':    'capital_alloc_section',
        'builder_params': {},
    })
    sections.append({
        'label':         'Adjusted FCF margin',
        'rationale':     'Forecast FCF margin curve anchored to mgmt guide + sector LT framework. Stage 5 fills.',
        'builder_fn':    'fcf_margin_section',
        'builder_params': {
            'mgmt_note': '[TODO at CP1: mgmt LT FCF margin target, e.g., "HUBS LT target 30% per 2024 Analyst Day Rule of 40"]',
        },
    })

    return sections


def _build_kpi_section_for_match(sector: str, match: dict) -> dict:
    """Build a BuildSection for a research_data-identified driver matched to a
    Canalyst row."""
    if sector == 'SaaS':
        builder_fn = SAAS_CONCEPT_TO_BUILDER.get(match['kpi_concept'], 'kpi_display_section')
    else:
        builder_fn = 'kpi_display_section'

    if builder_fn == 'kpi_display_section':
        return {
            'label':         match['driver'],
            'rationale':     f"Driver per Stage 0b research_data ({match['source']}). "
                              f"Canalyst row r{match['canalyst_row']} = `{match['canalyst_label']}`.",
            'builder_fn':    'kpi_display_section',
            'builder_params': {
                'label': match['driver'],
                'items': [{
                    'label':         match['driver'],
                    'canalyst_row':  match['canalyst_row'],
                    'format':        '#,##0',
                }],
            },
        }
    elif builder_fn == 'cohort_kpis_section':
        anchor = match['kpi_concept'].replace('cohort_', '')
        return {
            'label':         match['driver'],
            'rationale':     f"Cohort/customer count per Stage 0b research_data ({match['source']}). "
                              f"Canalyst row r{match['canalyst_row']}.",
            'builder_fn':    'cohort_kpis_section',
            'builder_params': {
                'label': match['driver'].upper(),
                'cohort_specs': [{
                    'name':         match['driver'],
                    'canalyst_row': match['canalyst_row'],
                    'qq_curve':     '[TODO at CP2: forecast Q/Q growth curve; Stage 5 fills]',
                    'num_format':   '#,##0',
                    'anchor_name':  anchor,
                }],
            },
        }
    elif builder_fn == 'arpu_direct_section':
        return {
            'label':         match['driver'],
            'rationale':     f"ARPU/unit-economics per Stage 0b research_data ({match['source']}). "
                              f"Canalyst row r{match['canalyst_row']}.",
            'builder_fn':    'arpu_direct_section',
            'builder_params': {
                'label':             match['driver'].upper(),
                'canalyst_row_arpu': match['canalyst_row'],
                'growth_curve':      '[TODO at CP2: forecast Q/Q ARPU growth curve]',
                'num_format':        '"$"#,##0',
                'anchor_name':       'arpu_value',
            },
        }
    elif builder_fn == 'ndr_section':
        return {
            'label':         match['driver'],
            'rationale':     f"Retention metric per Stage 0b research_data ({match['source']}). "
                              f"Canalyst row r{match['canalyst_row']}.",
            'builder_fn':    'ndr_section',
            'builder_params': {
                'label': match['driver'].upper(),
                'ndrs': [{
                    'name':           match['driver'],
                    'canalyst_row':   match['canalyst_row'],
                    'forecast_curve': '[TODO at CP2: forecast retention curve]',
                    'anchor_name':    'ndr_overall',
                }],
            },
        }
    else:
        return {
            'label':         match['driver'],
            'rationale':     f"Driver per Stage 0b research_data ({match['source']}). "
                              f"Canalyst row r{match['canalyst_row']}.",
            'builder_fn':    'kpi_display_section',
            'builder_params': {
                'label': match['driver'],
                'items': [{'label': match['driver'], 'canalyst_row': match['canalyst_row'], 'format': '#,##0'}],
            },
        }


def _build_default_kpi_section(sector: str, candidate: dict) -> dict:
    """In basic mode, build a generic kpi_display_section for a Canalyst KPI
    candidate. Analyst rebuilds with proper builder_fn at CP1."""
    return {
        'label':         f"[TODO at CP1] {candidate['kpi_concept']} ({candidate['canalyst_label'][:60]})",
        'rationale':     f"Basic-mode fallback — no Stage 0b research_data. "
                          f"Canalyst row r{candidate['canalyst_row']} matches sector-typical "
                          f"KPI concept '{candidate['kpi_concept']}'. Analyst confirms at CP1 "
                          f"whether this KPI belongs in the Build tab; if yes, replace this "
                          f"placeholder with the appropriate cohort_kpis_section / arpu_direct_section / "
                          f"ndr_section / kpi_display_section per sector module patterns.",
        'builder_fn':    'kpi_display_section',
        'builder_params': {
            'label': candidate['kpi_concept'].upper(),
            'items': [{
                'label':         candidate['canalyst_label'],
                'canalyst_row':  candidate['canalyst_row'],
                'format':        '#,##0',
            }],
        },
    }


# ---------------------------------------------------------------------------
# Rendering: BuildTabPlan Python snippet + trace markdown
# ---------------------------------------------------------------------------

def render_buildplan_py(ticker: str, sections: list[dict], mode: str,
                         sector: str, research_data: Optional[dict]) -> str:
    """Render paste-ready BUILD_PLAN = BuildTabPlan(...) Python snippet."""
    today = datetime.now().strftime('%Y-%m-%d')
    sector_mod = _sector_module_name(sector)
    rev_formula = ''
    if research_data:
        rev_formula = research_data.get('operating_drivers', {}).get('revenue_formula', '') or ''

    lines = []
    lines.append(f'# Stage 2 auto-generated BuildTabPlan — {today}')
    lines.append(f'# Mode: {mode.upper()}')
    lines.append(f'# Sector: {sector}')
    if rev_formula:
        lines.append(f'# Revenue formula (per research_data): {rev_formula}')
    lines.append(f'#')
    lines.append(f'# ANALYST: review at CP1. The Build tab MUST reflect THIS company\'s')
    lines.append(f'# operating drivers per [[feedback-sector-specific-kpi-build]] — '
                  f'this draft is a STARTING POINT.')
    lines.append('')
    lines.append('from ticker_config import BuildTabPlan, BuildSection')
    lines.append(f'from sector_kpis.{sector_mod} import DEFAULT_KPIS')
    lines.append('')
    lines.append('KPIS = list(DEFAULT_KPIS)')
    lines.append('')
    lines.append('BUILD_PLAN = BuildTabPlan(')
    lines.append('    sections=[')
    for s in sections:
        lines.append('        BuildSection(')
        lines.append(f'            label={s["label"]!r},')
        lines.append(f'            rationale={s["rationale"]!r},')
        lines.append(f'            builder_fn={s["builder_fn"]!r},')
        lines.append('            builder_params={')
        for k, v in s['builder_params'].items():
            lines.append(f'                {k!r}: {v!r},')
        lines.append('            },')
        lines.append('        ),')
    lines.append('    ],')
    lines.append(')')
    return '\n'.join(lines) + '\n'


def render_trace_md(ticker: str, mode: str, sector: str,
                     research_data: Optional[dict], rd_path: Optional[Path],
                     kpi_candidates: list[dict], kpi_matches: list[dict],
                     sections: list[dict]) -> str:
    today = datetime.now().strftime('%Y-%m-%d')
    out = []
    out.append(f"# Stage 2 BuildTabPlan trace — {ticker}\n\n")
    out.append(f"**Generated**: {today}  (`stage2_build_tab_design.py`)\n\n")
    out.append(f"**Mode**: **{mode.upper()}**  |  **Sector**: {sector}\n\n")
    out.append("---\n\n")

    # Inputs
    out.append("## Inputs\n\n")
    if mode == 'enhanced':
        out.append(f"- `research_data.json`: `{rd_path}`\n")
        drivers = research_data.get('operating_drivers', {})
        rev_formula = drivers.get('revenue_formula', '')
        out.append(f"- Revenue formula (from research_data): `{rev_formula}`\n")
        rev_drivers = drivers.get('revenue_drivers', []) or []
        out.append(f"- Revenue drivers ({len(rev_drivers)}): " + ', '.join(f'`{d}`' for d in rev_drivers if isinstance(d, str)) + "\n")
        pillars = research_data.get('growth_strategy', {}).get('pillars', []) or []
        pillar_names = [p['name'] for p in pillars if isinstance(p, dict) and 'name' in p]
        out.append(f"- Growth pillars ({len(pillar_names)}): " + ', '.join(f'`{p}`' for p in pillar_names) + "\n")
        archetype = research_data.get('guidance_track_record', {}).get('archetype', '')
        out.append(f"- Archetype (from guidance_track_record): `{archetype}`\n")
    else:
        if rd_path:
            out.append(f"- `research_data.json` found at `{rd_path}` but contains TODO placeholders — falling back to BASIC mode\n")
        else:
            out.append(f"- No `research_data.json` found — falling back to BASIC mode (Canalyst-only)\n")
        out.append("- Stage 0b Deep Dive recommended BEFORE Stage 2 for higher-quality BuildTabPlan. "
                    "Re-run /build_ticker Stage 0b OR drop a fully-populated `research_data.json` at "
                    f"`Alt-Data/Finance/{ticker}/Research/<YYYY-MM-DD>_research_data.json`.\n")
    out.append(f"- Sector module: `sector_kpis/{_sector_module_name(sector)}.py` "
                f"({len(kpi_candidates)} Canalyst KPI candidates detected)\n\n")

    # KPI matches (enhanced mode only)
    if mode == 'enhanced':
        out.append("## Research drivers matched to Canalyst rows\n\n")
        if kpi_matches:
            out.append("| Driver (research_data) | Source | Canalyst row | Canalyst label | KPI concept | Score |\n")
            out.append("|---|---|---|---|---|---|\n")
            for m in kpi_matches:
                out.append(f"| {m['driver']} | {m['source']} | r{m['canalyst_row']} | "
                            f"`{m['canalyst_label'][:60]}` | {m['kpi_concept']} | {m['match_score']} |\n")
        else:
            out.append("_(no matches — research_data drivers don't tokens-overlap with sector KPI candidates "
                        "in Canalyst. Manual driver→row mapping required at CP1.)_\n")
        out.append("\n")

    # Canalyst KPI candidates
    out.append("## Canalyst KPI candidates (sector-typical labels found in Model tab)\n\n")
    if kpi_candidates:
        out.append("| Concept | Canalyst row | Label |\n|---|---|---|\n")
        for c in kpi_candidates[:20]:
            out.append(f"| {c['kpi_concept']} | r{c['canalyst_row']} | `{c['canalyst_label'][:80]}` |\n")
        if len(kpi_candidates) > 20:
            out.append(f"\n_({len(kpi_candidates) - 20} more candidates; see Stage 1 notes for full list.)_\n")
    else:
        out.append("_(no sector-typical KPI keywords matched any Canalyst row. Confirm sector classification "
                    "and/or extend the sector keyword library.)_\n")
    out.append("\n")

    # Proposed sections
    out.append(f"## Proposed BuildSections ({len(sections)} total)\n\n")
    out.append("| # | Label | Builder fn | Rationale |\n|---|---|---|---|\n")
    for i, s in enumerate(sections, 1):
        out.append(f"| {i} | {s['label']} | `{s['builder_fn']}` | {s['rationale'][:120]} |\n")
    out.append("\n")

    # Action items for CP1
    out.append("---\n\n")
    out.append("## CP1 review checklist for analyst\n\n")
    out.append("- [ ] Confirm sector classification (Stage 1's hypothesis vs ground truth)\n")
    if mode == 'basic':
        out.append("- [ ] **Run Stage 0b Deep Dive FIRST** if not yet done — basic mode emits minimal BuildTabPlan "
                    "scaffolding; enhanced mode is much higher fidelity\n")
    out.append("- [ ] Review each proposed BuildSection — confirm it reflects THIS company's revenue formula\n")
    out.append("- [ ] Add ticker-specific sections not covered by sector defaults "
                "(e.g., HUBS Calculated billings + RPO; ETSY GMS decomposition + take rate)\n")
    out.append("- [ ] Replace `[TODO at CP2]` placeholders with forecast curves (Stage 5 fills these via "
                "`stage5_forecast_curves.py` once it ships)\n")
    out.append("- [ ] Replace any `kpi_display_section` placeholders (basic mode) with sector-appropriate "
                "builder_fn (cohort_kpis_section / arpu_direct_section / ndr_section / etc.)\n")
    out.append("- [ ] Verify Canalyst row references for each KPI — Stage 1b trace report shows alternates if available\n")
    out.append("- [ ] Confirm revenue derivation section is sector-correct (SaaS: customers × ARPU; "
                "E-commerce: buyers × GMS/buyer × take rate; Consumer brand: segment_up brand × channel × geo)\n\n")

    out.append("## Limitations / known gaps in this v1\n\n")
    out.append("- Non-SaaS sectors fall back to `kpi_display_section` (generic) for per-KPI display; "
                "the SaaS-equivalent sector-specific section builders (e.g., `ecommerce_sections.py`, "
                "`consumer_brand_sections.py`) aren't yet implemented. Analyst manually upgrades at CP1.\n")
    out.append("- Multi-segment companies (GE, UNH, ONON channel × geo) need segment auto-discovery — "
                "punted to a later Stage 2 enhancement. Analyst hand-codes `brand_segments` / "
                "`channel_segments` / `geography_segments` in the config at CP1.\n")
    out.append("- Revenue derivation section (e.g., `customers_arpu_to_revenue_section` for SaaS) not auto-generated; "
                "analyst adds at CP1 after confirming per-KPI sections.\n")
    return ''.join(out)


# ---------------------------------------------------------------------------
# VALIDATE-MODE (2026-06-11, UTZ): the Stage-2 helper is a NEW-BUILD SCAFFOLDER. Re-running it on a
# hand-built, CP1-approved ticker re-drafts an (often empty) plan and FAILs the check — a false
# negative (the real BuildTabPlan lives in the committed config). When a built config exists, VALIDATE
# IT instead of scaffolding. PASS = a BuildTabPlan with >=3 sections AND >=1 configured sector-specific
# revenue driver (brand/channel/geography segments OR KPIs). `--rescaffold` forces the scaffolder.
# ---------------------------------------------------------------------------

def _load_built_config(ticker: str):
    cfg_path = Path(__file__).resolve().parent / 'config_examples' / f'{ticker.lower()}_config.py'
    if not cfg_path.exists():
        return None, cfg_path
    import importlib.util
    spec = importlib.util.spec_from_file_location(f'{ticker.lower()}_config', cfg_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, 'CONFIG', None), cfg_path


def validate_built_config(ticker: str, out_dir: Path) -> str:
    cfg, cfg_path = _load_built_config(ticker)
    bp = getattr(cfg, 'build_plan', None)
    n_sections = len(getattr(bp, 'sections', []) or []) if bp else 0
    # 2026-06-12 (UNH, first semis-mechanism healthcare ticker): platform_segments /
    # reportable_segments / ecommerce_kpis ARE sector-specific revenue drivers (the same
    # attrs SECTOR_REVENUE_DRIVERS / audit_sector_driver_coverage recognize) — the original
    # list predated them and false-FAILed segment-driven tickers.
    has_drivers = bool(getattr(cfg, 'brand_segments', None) or getattr(cfg, 'channel_segments', None)
                       or getattr(cfg, 'geography_segments', None) or getattr(cfg, 'kpis', None)
                       or getattr(cfg, 'platform_segments', None) or getattr(cfg, 'reportable_segments', None)
                       or getattr(cfg, 'ecommerce_kpis', None))
    checks = [
        {'name': 'sections_present', 'pass': n_sections >= 3,
         'description': 'Built config BuildTabPlan has >=3 sections.', 'n_sections': n_sections},
        {'name': 'sector_specific_present', 'pass': has_drivers,
         'description': 'Config declares >=1 sector-specific revenue driver (brand/channel/geo segments or KPIs).'},
    ]
    pass_status = 'PASS' if all(c['pass'] for c in checks) else 'FAIL'
    check_doc = {
        'ticker': ticker, 'stage': '2', 'gate_type': 'inline_per_stage', 'mode': 'validate_built_config',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), 'config_path': str(cfg_path),
        'pass_status': pass_status,
        'counts': {'fail': sum(1 for c in checks if not c['pass']), 'pass': sum(1 for c in checks if c['pass'])},
        'checks': checks,
        'guidance': ('PASS - validated the committed config BuildTabPlan (CP1-approved); not re-scaffolded.'
                     if pass_status == 'PASS' else
                     'FAIL - built config BuildTabPlan incomplete (<3 sections or no sector driver configured).'),
    }
    cp = out_dir / f'{ticker}_stage2_check.json'
    cp.write_text(json.dumps(check_doc, indent=2, default=str), encoding='utf-8')
    print(f"[stage2] VALIDATE-MODE (built config found): {n_sections} sections, drivers={has_drivers} -> {pass_status}")
    return pass_status


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Stage 2 — Build tab design helper')
    ap.add_argument('ticker', help='Ticker symbol, e.g. HUBS')
    ap.add_argument('--rescaffold', action='store_true',
                    help='Force the new-build scaffolder even if a built config exists (default: '
                         'validate the built config).')
    ap.add_argument('--research-data', type=Path, default=None,
                    help='Override path to research_data.json (default: most recent under '
                          'Alt-Data/Finance/<TICKER>/Research/)')
    ap.add_argument('--canalyst-path', type=Path, default=None,
                    help='Override Canalyst xlsx path')
    ap.add_argument('--out-dir', type=Path, default=None,
                    help='Override output dir (default: Alt-Data/Finance/<TICKER>/Models)')
    ap.add_argument('--sector', default=None,
                    help='Override the keyword sector classification (e.g. consumer_brand) when the '
                         'classifier misreads the ticker (e.g. SONO scores SaaS at 0). Set to the '
                         'sector confirmed at CP1.')
    args = ap.parse_args()

    ticker = args.ticker.upper()

    # 2026-06-11: VALIDATE the committed config when one exists (don't re-scaffold a built ticker).
    _out_dir0 = args.out_dir or Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models')
    _out_dir0.mkdir(parents=True, exist_ok=True)
    if not args.rescaffold:
        _cfg_path = Path(__file__).resolve().parent / 'config_examples' / f'{ticker.lower()}_config.py'
        if _cfg_path.exists():
            ps = validate_built_config(ticker, _out_dir0)
            sys.exit(0 if ps == 'PASS' else 1)

    # Step 1: locate Canalyst + extract metadata (need sector for downstream)
    canalyst_path = find_canalyst_path(ticker, args.canalyst_path)
    print(f"[stage2] Canalyst: {canalyst_path}")
    meta = extract_canalyst_metadata(canalyst_path)
    sector, _scores, _evidence = classify_sector(canalyst_path)
    if args.sector:
        print(f"[stage2] Sector OVERRIDE: {args.sector} (classifier guessed '{sector}')")
        sector = args.sector
    print(f"[stage2] Sector: {sector}; reporting={meta.reporting_currency}/{meta.reporting_frequency}")

    # Step 2: load research_data if available
    rd_path = find_research_data_json(ticker, args.research_data)
    research_data = None
    mode = 'basic'
    if rd_path:
        try:
            research_data = load_research_data(rd_path)
            if has_real_synthesis(research_data):
                mode = 'enhanced'
                print(f"[stage2] Loaded research_data.json: {rd_path} (enhanced mode)")
            else:
                print(f"[stage2] Loaded research_data.json at {rd_path} — TODO placeholders only; basic mode")
        except (json.JSONDecodeError, OSError) as e:
            print(f"[stage2] WARNING: failed to load {rd_path}: {e}. Falling back to basic mode.")
    else:
        print(f"[stage2] No research_data.json found — basic mode")

    # Step 3: scan Canalyst for KPI candidates (re-use Stage 1)
    kpi_candidates = list_kpi_candidates(canalyst_path, sector)
    print(f"[stage2] Canalyst KPI candidates: {len(kpi_candidates)}")

    # Step 4: match research_data drivers to Canalyst rows (enhanced mode only)
    kpi_matches = []
    if mode == 'enhanced':
        kpi_matches = match_research_drivers_to_canalyst(research_data, kpi_candidates)
        print(f"[stage2] Research drivers matched: {len(kpi_matches)}")

    # Step 5: construct BuildSections
    sections = construct_build_sections(sector, kpi_candidates, kpi_matches, research_data, mode)
    print(f"[stage2] Sections drafted: {len(sections)}")

    # Step 6: write artefacts
    out_dir = args.out_dir or Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Models')
    out_dir.mkdir(parents=True, exist_ok=True)
    plan_path  = out_dir / f'{ticker.lower()}_stage2_buildplan.py'
    trace_path = out_dir / f'{ticker}_stage2_trace.md'

    plan_path.write_text(
        render_buildplan_py(ticker, sections, mode, sector, research_data),
        encoding='utf-8',
    )
    print(f"[stage2] Wrote {plan_path}")

    trace_path.write_text(
        render_trace_md(ticker, mode, sector, research_data, rd_path,
                         kpi_candidates, kpi_matches, sections),
        encoding='utf-8',
    )
    print(f"[stage2] Wrote {trace_path}")

    # C.5.2 M4e — emit Stage 2 inline check artifact
    # Per ARCHITECTURE.md Principle 3 + ROADMAP C.5.2. Verifies that the BuildTabPlan
    # actually has sector-specific content + a tail section (cost/BS days/capital alloc/
    # fcf margin), NOT a silent sector-default-only fallback. Catches the silent fallback
    # class where a new-sector ticker gets ONLY consumer_brand defaults rendered.
    check_path = out_dir / f'{ticker}_stage2_check.json'
    n_sections = len(sections)
    # NOTE 2026-06-02: this filter previously read s.get('kind') — but sections store 'builder_fn',
    # so s.get('kind') was always None and EVERY section counted as sector-specific (dead check that
    # never fired). Fixed to 'builder_fn'.
    sector_specific = [s for s in sections if isinstance(s, dict) and
                        s.get('builder_fn') not in ('cost_pcts_section', 'bs_days_section',
                                              'capital_alloc_section', 'fcf_margin_section')]
    # The tail sections are sector-agnostic (cost/BS/capital/FCF). A healthy BuildTabPlan
    # has at least 1 sector-specific section ON TOP of the tail. If sector_specific is empty,
    # the builder will render a generic consumer_brand stub with no operating drivers.
    has_sector_content = len(sector_specific) > 0
    has_tail = n_sections >= 4
    try:
        from sector_kpis import get_sector_revenue_drivers
        _requires_drivers = bool(get_sector_revenue_drivers(sector).get('required'))
    except Exception:
        _requires_drivers = False
    # basic mode = Stage 0b research_data missing/stub -> only sector-default sections. For a sector
    # that REQUIRES a bottoms-up driver build, basic mode means the drivers were never researched ->
    # FAIL. This is the EBAY hole: a sector-default Y/Y Build shipped past the Stage-2 gate.
    _basic_ok = (mode == 'enhanced') or (not _requires_drivers)
    checks = [
        {'name': 'sections_present', 'pass': n_sections >= 5,
         'description': 'BuildTabPlan has >=5 sections (sector-specific + tail).',
         'n_sections': n_sections},
        {'name': 'sector_specific_present', 'pass': has_sector_content,
         'description': 'At least 1 sector-specific section (not all sector-agnostic tail).',
         'n_sector_specific': len(sector_specific),
         'sector_specific_kinds': [s.get('builder_fn') for s in sector_specific]},
        {'name': 'tail_sections_present', 'pass': has_tail,
         'description': 'Sector-agnostic tail rendered (cost / bs / capital / fcf).',
         'n_total': n_sections},
        {'name': 'enhanced_mode_or_documented_basic', 'pass': _basic_ok,
         'description': 'Enhanced mode, OR basic mode for a sector that does not require a driver build.',
         'mode': mode, 'requires_drivers': _requires_drivers,
         'note': ('BASIC mode for a driver-required sector -> Stage 0b research missing; the sector-default '
                  'Build has no operating drivers (EBAY/GTLB class). FAIL.' if (mode == 'basic' and _requires_drivers)
                  else ('basic mode — sector does not mandate a driver build.' if mode == 'basic'
                        else 'enhanced mode — Stage 0b synthesis drove section design.'))},
    ]
    pass_status = 'PASS' if all(c['pass'] for c in checks) else 'FAIL'
    check_doc = {
        'ticker': ticker,
        'stage': '2',
        'gate_type': 'inline_per_stage',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'sector': sector,
        'mode': mode,
        'pass_status': pass_status,
        'counts': {'fail': sum(1 for c in checks if not c['pass']),
                   'pass': sum(1 for c in checks if c['pass'])},
        'checks': checks,
        'guidance': (
            f'PASS - BuildTabPlan rendered {n_sections} sections including {len(sector_specific)} '
            f'sector-specific. Analyst CP1 next: review {trace_path.name} + edit {plan_path.name} '
            f'into the draft config.'
            if pass_status == 'PASS' else
            'FAIL - BuildTabPlan missing sector-specific content. This is the silent-fallback '
            'failure mode where a new-sector ticker would build with consumer_brand defaults only. '
            'Verify Stage 1 sector classification + extend the sector module if needed.'
        ),
    }
    check_path.write_text(
        json.dumps(check_doc, indent=2, default=str), encoding='utf-8',
    )
    print(f"[stage2] Wrote {check_path} - pass_status={check_doc['pass_status']}")

    print(f"\n[stage2] Analyst CP1 next - review {trace_path.name} + edit "
          f"{plan_path.name} into the draft config.")

    if pass_status != 'PASS':
        sys.exit(1)


if __name__ == '__main__':
    main()

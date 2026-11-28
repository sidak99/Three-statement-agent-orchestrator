"""Stage 5 — Forecast curves helper for the 3-statement Orchestrator Agent.

Per `Alt-Data/skills/3statement_orchestrator_agent.md` §Stage 5 + the 5-step
Fundamental Forecast Methodology + persona memories:
  [[feedback-fundamental-forecast-methodology]]  — 5-step framework
  [[feedback-base-case-consensus-anchor]]         — Base must track cons ±3-5%
  [[feedback-track-record-before-tune]]           — half-beat anchor
  [[feedback-guidance-track-record]]              — archetype rules

The methodology IS analyst judgment-driven at CP2; this helper does the
MECHANICAL portion: derive empirical_half_beat from track record, compute
Base case = guide-mid + half-beat per period, flag cons-anchor deviations,
surface Bull/Bear named drivers from research_data, render currency-aware DCF
defaults. The analyst confirms at CP2.

Inputs (all optional; missing inputs degrade gracefully to TODO placeholders):
  --research-data <path>     research_data.json from Stage 0b
  --guidance-dir <dir>       directory with *_stage3_guidance_<period>.md files
  --consensus-snippet <path> <TICKER>_stage4_consensus_snippet.py
  --canalyst-path <path>     Canalyst xlsx (default: standard search)

Outputs:
  <ticker>_stage5_forecast.py   paste-ready BuildAssumptions + Scenarios + DCF
  <TICKER>_stage5_trace.md       sanity-check log + CP2 review prompts
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from project_paths import FINANCE_DIR, models_dir as ticker_models_dir
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage1_research import extract_canalyst_metadata, find_canalyst_path
from stage3_guidance import period_to_col_letter, _excel_col


# ---------------------------------------------------------------------------
# Archetype rules — drives Base case sizing
# ---------------------------------------------------------------------------
# Per [[feedback-guidance-track-record]] + [[feedback-track-record-before-tune]]:
# Base = (guide-mid OR cons-mid) + half-the-avg-beat, applied SEPARATELY to
# revenue AND margin (they can diverge: ETSY 9-of-9 EBITDA mgn beats but mixed
# GMS; ONON serial on both).

ARCHETYPE_DEFAULT_HALF_BEAT = {
    'serial_beat_raiser':    {'rev_yy_bps': 150, 'op_margin_bps': 75, 'ebitda_margin_bps': 75},
    'modest_beat_raiser':    {'rev_yy_bps': 75,  'op_margin_bps': 33, 'ebitda_margin_bps': 33},
    'in_line':               {'rev_yy_bps': 0,   'op_margin_bps': 0,  'ebitda_margin_bps': 0},
    'aggressive':            {'rev_yy_bps': -50, 'op_margin_bps': -25, 'ebitda_margin_bps': -25},
    'conservative_reiterater': {'rev_yy_bps': 200, 'op_margin_bps': 100, 'ebitda_margin_bps': 100},
}


# Currency-aware DCF defaults (Risk-free rate + ERP)
CURRENCY_DCF_DEFAULTS = {
    'USD': {'risk_free_rate': 0.0449, 'equity_risk_premium': 0.0423,
            'rf_source': '10Y US Treasury (Damodaran 2026)'},
    'EUR': {'risk_free_rate': 0.0265, 'equity_risk_premium': 0.0480,
            'rf_source': '10Y German Bund + Spain ERP (Damodaran 2026)'},
    'CHF': {'risk_free_rate': 0.0150, 'equity_risk_premium': 0.0500,
            'rf_source': '10Y Swiss Confederation Bond + Switzerland ERP'},
    'GBP': {'risk_free_rate': 0.0440, 'equity_risk_premium': 0.0500,
            'rf_source': '10Y UK Gilt + UK ERP'},
    'JPY': {'risk_free_rate': 0.0120, 'equity_risk_premium': 0.0530,
            'rf_source': '10Y JGB + Japan ERP'},
}


# ---------------------------------------------------------------------------
# Input loaders
# ---------------------------------------------------------------------------

def load_research_data(ticker: str, override: Optional[Path]) -> tuple[Optional[dict], Optional[Path]]:
    """Find + load research_data.json from Stage 0b."""
    if override:
        if not override.exists():
            return (None, None)
        rd_path = override
    else:
        research_dir = FINANCE_DIR / ticker.upper() / 'Research'
        if not research_dir.exists():
            return (None, None)
        candidates = sorted(research_dir.glob('*_research_data.json'), reverse=True)
        if not candidates:
            return (None, None)
        rd_path = candidates[0]
    try:
        rd = json.loads(rd_path.read_text(encoding='utf-8'))
        return (rd, rd_path)
    except (json.JSONDecodeError, OSError):
        return (None, rd_path)


def load_guidance_snippets(ticker: str, override_dir: Optional[Path]) -> dict:
    """Find + parse all *_stage3_guidance_<period>.md files.

    Returns: dict[(metric, col_letter, kind)] = value
    where kind in {'low', 'high', 'mid'}.
    """
    models_dir = override_dir or ticker_models_dir(ticker)
    if not models_dir.exists():
        return {}

    out: dict[tuple[str, str, str], float] = {}
    for md_path in models_dir.glob(f'{ticker}_stage3_guidance_*.md'):
        text = md_path.read_text(encoding='utf-8', errors='replace')
        # Extract paste-ready snippet block — lines like:
        #     ('revenue', 'AF', 'low'):  897.00,
        for m in re.finditer(
            r"\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]\s*,\s*['\"](low|high|mid)['\"]\s*\)\s*:\s*([\d.]+)",
            text,
        ):
            metric, col, kind, value = m.group(1), m.group(2), m.group(3), float(m.group(4))
            out[(metric, col, kind)] = value
    return out


def load_consensus_snippet(ticker: str, override: Optional[Path]) -> tuple[dict, dict]:
    """Return the standard and sector estimates from a Stage 4 snippet."""
    path = override or (ticker_models_dir(ticker) / f'{ticker}_stage4_consensus_snippet.py')
    snapshot = load_consensus_snapshot(path)
    return (dict(snapshot.values), dict(snapshot.kpi_values)) if snapshot else ({}, {})


def load_consensus_snapshot(path: Path):
    """Read the reviewed Stage 4 snippet including provider metadata."""
    if not path.exists():
        return None
    from ticker_config import ConsensusData

    namespace = {'ConsensusData': ConsensusData}
    try:
        exec(path.read_text(encoding='utf-8'), namespace)
        return namespace.get('CONSENSUS')
    except Exception:
        return None


def csv_forecast_periods(period_columns: dict[str, str], last_reported: str) -> tuple[list[str], list[str]]:
    from model_period_layout import fiscal_period

    last_slot, last_year = fiscal_period(last_reported)
    final_slot = last_slot in ('', 'Q4', 'H2')
    subannual, annual = [], []
    for label in period_columns:
        slot, year = fiscal_period(label)
        if slot and (year, slot) > (last_year, last_slot):
            subannual.append(label)
        if not slot and year >= last_year + int(final_slot):
            annual.append(label)
    return subannual, annual


# ---------------------------------------------------------------------------
# Archetype + half-beat derivation
# ---------------------------------------------------------------------------

def derive_archetype_and_half_beat(research_data: Optional[dict]) -> tuple[str, dict]:
    """From research_data.guidance_track_record, derive archetype + empirical_half_beat.

    Falls back to 'in_line' + zero half-beat if research_data missing or stale.
    """
    if not research_data:
        return ('in_line', ARCHETYPE_DEFAULT_HALF_BEAT['in_line'])
    gtr = research_data.get('guidance_track_record', {}) or {}
    archetype = gtr.get('archetype', '').strip().lower()
    if '[todo' in archetype.lower():
        archetype = 'in_line'
    if archetype not in ARCHETYPE_DEFAULT_HALF_BEAT:
        archetype = 'in_line'

    # If research_data has explicit empirical_half_beat, use that; else default
    explicit = gtr.get('empirical_half_beat', {}) or {}
    default = ARCHETYPE_DEFAULT_HALF_BEAT[archetype]
    half_beat = {**default, **{k: v for k, v in explicit.items() if isinstance(v, (int, float))}}
    return (archetype, half_beat)


def _archetype_researched(research_data: Optional[dict]) -> bool:
    """True if the guidance track record was ACTUALLY researched (a recognized, non-TODO
    archetype recorded in research_data.guidance_track_record), vs silently defaulted to
    'in_line'. Used by the Stage 5 requirement-driven check so Base curves can't be calibrated
    to a default band when the ticker's real beat pattern was never pulled."""
    if not research_data:
        return False
    gtr = research_data.get('guidance_track_record', {}) or {}
    arch = str(gtr.get('archetype', '')).strip().lower()
    return bool(arch) and '[todo' not in arch and arch in ARCHETYPE_DEFAULT_HALF_BEAT


# ---------------------------------------------------------------------------
# Period enumeration
# ---------------------------------------------------------------------------

def forecast_periods(last_reported: str, n_qtr: int = 23,
                      n_annual: int = 6) -> tuple[list[str], list[str]]:
    """Return (quarterly_or_semiannual_periods, annual_periods) ahead of last_reported.

    Supports BOTH quarterly ('Q1 FY26') and semi-annual ('H2 FY25') tickers.
    For semi-annual tickers, the first return list is H-periods (~12 ahead).
    Annual: 6 FYs starting from FY of last_reported.
    """
    # Try quarterly
    mq = re.match(r'Q(\d)\s+FY(\d+)', last_reported)
    if mq:
        q = int(mq.group(1)); fy = int(mq.group(2))
        qtr: list[str] = []
        for _ in range(n_qtr):
            q += 1
            if q > 4: q = 1; fy += 1
            qtr.append(f'Q{q} FY{fy}')
        ann = [f'FY{int(mq.group(2)) + i}' for i in range(n_annual)]
        return (qtr, ann)
    # Try semi-annual
    mh = re.match(r'H(\d)\s+FY(\d+)', last_reported)
    if mh:
        h = int(mh.group(1)); fy = int(mh.group(2))
        n_h = 12  # 12 half-periods = ~6 years
        hper: list[str] = []
        for _ in range(n_h):
            h += 1
            if h > 2: h = 1; fy += 1
            hper.append(f'H{h} FY{fy}')
        ann = [f'FY{int(mh.group(2)) + i}' for i in range(n_annual)]
        return (hper, ann)
    # Try annual
    ma = re.match(r'FY(\d+)', last_reported)
    if ma:
        start_fy = int(ma.group(1))
        ann = [f'FY{start_fy + 1 + i}' for i in range(n_annual)]
        return ([], ann)
    return ([], [])


# ---------------------------------------------------------------------------
# Base case construction
# ---------------------------------------------------------------------------

def build_base_case_revenue(periods: list[str], guidance: dict, consensus: dict,
                             last_reported: str, half_beat: dict,
                             period_columns: dict[str, str] | None = None) -> list[dict]:
    """For each forecast period, derive Base case revenue:
       - If guidance exists for this period: Base = guide-mid + half-beat
       - Elif consensus exists: Base = cons (anchored per [[feedback-base-case-consensus-anchor]])
       - Else: TODO placeholder.

    Returns: list of {'period', 'col', 'guide_mid', 'cons', 'base', 'cons_delta_pct', 'flag', 'source'}
    """
    rev_bps = half_beat.get('rev_yy_bps', 0) / 10000.0  # bps → decimal
    rows = []
    for p in periods:
        col = (
            period_columns.get(p, '') if period_columns is not None
            else period_to_col_letter(p, last_reported=last_reported)
        )
        guide_lo = guidance.get(('revenue', col, 'low'))
        guide_hi = guidance.get(('revenue', col, 'high'))
        guide_mid_pt = guidance.get(('revenue', col, 'mid'))
        guide_mid = (guide_lo + guide_hi) / 2 if guide_lo and guide_hi else guide_mid_pt
        cons = consensus.get(('revenue', col))

        if guide_mid is not None:
            # Base = guide-mid × (1 + half-beat % uplift, applied to Y/Y growth space)
            # Simpler: Base = guide-mid × (1 + rev_bps), interpreting half-beat as a
            # percentage premium to the guide (e.g., 150 bps = 1.5% premium).
            base = guide_mid * (1 + rev_bps)
            source = f'guide-mid + {rev_bps*100:.2f}% half-beat'
        elif cons is not None:
            base = cons
            source = 'cons (no guide for this period)'
        else:
            base = None
            source = '[TODO at CP2: no guide + no cons for this period]'

        cons_delta_pct = None
        flag = ''
        if base is not None and cons is not None and cons > 0:
            cons_delta_pct = (base - cons) / cons * 100
            # Per [[feedback-base-case-consensus-anchor]]: Base must track cons ±3-5%
            if abs(cons_delta_pct) > 5:
                flag = f'MATERIAL ({cons_delta_pct:+.1f}% vs cons — requires named driver)'
            elif abs(cons_delta_pct) > 3:
                flag = f'WARN ({cons_delta_pct:+.1f}% vs cons)'

        rows.append({
            'period':         p, 'col': col,
            'guide_mid':      guide_mid, 'cons': cons, 'base': base,
            'cons_delta_pct': cons_delta_pct, 'flag': flag, 'source': source,
        })
    return rows


def build_base_case_margin(metric: str, periods: list[str], guidance: dict,
                            consensus: dict, last_reported: str,
                            half_beat: dict, period_columns: dict[str, str] | None = None) -> list[dict]:
    """Same shape as build_base_case_revenue but for a margin metric
    (gross_margin / adj_ebitda_margin / adj_op_income).

    For margins, half_beat is in BPS (e.g., 75 bps = 0.0075 absolute).
    """
    if metric == 'gross_margin':
        bps = half_beat.get('op_margin_bps', 0)  # Use op margin band as proxy
    elif metric == 'adj_ebitda_margin':
        bps = half_beat.get('ebitda_margin_bps', 0)
    else:
        bps = half_beat.get('op_margin_bps', 0)
    bps_decimal = bps / 10000.0

    rows = []
    for p in periods:
        col = (
            period_columns.get(p, '') if period_columns is not None
            else period_to_col_letter(p, last_reported=last_reported)
        )
        guide_lo = guidance.get((metric, col, 'low'))
        guide_hi = guidance.get((metric, col, 'high'))
        guide_mid_pt = guidance.get((metric, col, 'mid'))
        guide_mid = (guide_lo + guide_hi) / 2 if guide_lo and guide_hi else guide_mid_pt

        if guide_mid is not None:
            base = guide_mid + bps_decimal
            source = f'guide-mid + {bps}bps half-beat'
        else:
            base = None
            source = f'[TODO at CP2: no guide for {metric} in this period]'
        rows.append({
            'period':    p, 'col': col, 'metric': metric,
            'guide_mid': guide_mid, 'base': base, 'source': source,
        })
    return rows


# ---------------------------------------------------------------------------
# Sanity checks (subset of 6 from spec §Stage 5)
# ---------------------------------------------------------------------------

def run_sanity_checks(rev_rows: list[dict], margin_rows: dict,
                       consensus: dict, guidance: dict,
                       last_reported: str) -> list[dict]:
    """Run the sanity checks that don't require the built workbook.

    v1 implements: #1 forecast YoY vs cons/guide/hist (subset: cons-delta on Base),
    #2 GM%/EBITDA% inside ±200bps of guide band.
    Skipped (need workbook): #3 BS days hist range, #4 PP&E roll, #5 cash trajectory,
    #6 implied DCF multiples vs peers.
    """
    checks = []
    # Check #1: Base case revenue cons-delta
    for r in rev_rows:
        if r['cons_delta_pct'] is None:
            continue
        status = 'PASS'
        msg = f"{r['period']}: Base ${r['base']:,.1f} vs cons ${r['cons']:,.1f} = {r['cons_delta_pct']:+.1f}%"
        if abs(r['cons_delta_pct']) > 5:
            status = 'FAIL'
            msg += ' — MATERIAL divergence; requires named driver per [[feedback-base-case-consensus-anchor]]'
        elif abs(r['cons_delta_pct']) > 3:
            status = 'WARN'
            msg += ' — exceeds 3% tolerance band'
        checks.append({'name': f'#1 Base vs cons / {r["period"]}', 'status': status, 'msg': msg})

    # Check #2: EBITDA margin inside ±200bps of guide band
    if 'adj_ebitda_margin' in margin_rows:
        for r in margin_rows['adj_ebitda_margin']:
            if r['guide_mid'] is None or r['base'] is None:
                continue
            delta_bps = (r['base'] - r['guide_mid']) * 10000
            status = 'PASS' if abs(delta_bps) <= 200 else 'WARN'
            checks.append({
                'name': f'#2 EBITDA margin ±200bps / {r["period"]}',
                'status': status,
                'msg': f"Base {r['base']*100:.1f}% vs guide-mid {r['guide_mid']*100:.1f}% = {delta_bps:+.0f}bps",
            })

    return checks


# ---------------------------------------------------------------------------
# Render: Python snippet + trace report
# ---------------------------------------------------------------------------

def render_forecast_py(ticker: str, mode: str, archetype: str, half_beat: dict,
                       rev_rows: list[dict], margin_rows: dict,
                       research_data: Optional[dict], currency: str) -> str:
    """Render paste-ready BuildAssumptions + Scenarios + DCF snippet."""
    today = datetime.now().strftime('%Y-%m-%d')
    out = []
    out.append(f'# Stage 5 auto-generated forecast curves — {today}')
    out.append(f'# Mode: {mode.upper()}')
    out.append(f'# Archetype: {archetype}')
    out.append(f'# Empirical half-beat: {half_beat}')
    out.append(f'#')
    out.append(f'# ANALYST AT CP2: confirm each curve. Flagged cons-deltas (>±3%) require')
    out.append(f'# named driver per [[feedback-base-case-consensus-anchor]] — that evidence')
    out.append(f'# belongs in Bull/Bear, NOT Base.')
    out.append('')
    out.append('from ticker_config import BuildAssumptions, Scenarios, ScenarioCase, DCFAssumptions')
    out.append('')

    # BuildAssumptions — cost % curves
    out.append('# Cost % curves: revenue Base from guide+half-beat; cost % from hist trajectory')
    out.append('# [TODO at CP2: fill cost_pcts via hist 8-12Q avg + LT framework convergence]')
    out.append('BUILD = BuildAssumptions(')
    out.append('    cogs_pct_of_rev={  # [TODO]')
    out.append('    },')
    out.append('    sm_pct_of_rev={  # [TODO]')
    out.append('    },')
    out.append('    rd_pct_of_rev={  # [TODO]')
    out.append('    },')
    out.append('    ga_pct_of_rev={  # [TODO]')
    out.append('    },')
    out.append('    sbc_pct_of_rev={  # [TODO]')
    out.append('    },')
    out.append('    da_pct_of_rev={  # [TODO]')
    out.append('    },')
    out.append('    capex_pct_of_rev={  # [TODO]')
    out.append('    },')
    out.append('    fcf_margin={  # [TODO]')
    out.append('    },')
    out.append('    buyback_per_qtr={  # [TODO at CP2]')
    out.append('    },')
    out.append('    effective_tax_rate={  # [TODO at CP2]')
    out.append('    },')
    out.append(')')
    out.append('')

    # Scenarios — pull Bull/Bear named drivers from research_data
    scenarios = research_data.get('scenarios', {}) if research_data else {}
    bull = scenarios.get('bull', {}) or {}
    bear = scenarios.get('bear', {}) or {}
    base = scenarios.get('base', {}) or {}

    out.append('SCENARIOS = Scenarios(')
    # Bull
    bull_thesis = bull.get('thesis', '[TODO at CP2: Bull thesis]') if bull else '[TODO at CP2]'
    bull_drivers = [d for d in (bull.get('drivers', []) or []) if isinstance(d, str) and '[TODO' not in d]
    out.append('    bull=ScenarioCase(')
    out.append('        name=\'Bull\',')
    out.append(f'        description={bull_thesis!r},')
    out.append(f'        # NAMED drivers (analyst quantifies the swings at CP2):')
    for d in bull_drivers:
        out.append(f'        #   - {d}')
    if not bull_drivers:
        out.append('        #   [TODO at CP2: add 2-3 named Bull drivers]')
    out.append('        assumption_overrides={},  # CP2: encode each named driver as a curve override')
    out.append('    ),')
    # Base
    base_thesis = base.get('thesis', f'Base = guide ladder per archetype {archetype}; tracks cons ±3-5%')
    out.append('    base=ScenarioCase(')
    out.append('        name=\'Base\',')
    out.append(f'        description={base_thesis!r},')
    out.append('    ),')
    # Bear
    bear_thesis = bear.get('thesis', '[TODO at CP2: Bear thesis]') if bear else '[TODO at CP2]'
    bear_drivers = [d for d in (bear.get('drivers', []) or []) if isinstance(d, str) and '[TODO' not in d]
    out.append('    bear=ScenarioCase(')
    out.append('        name=\'Bear\',')
    out.append(f'        description={bear_thesis!r},')
    out.append('        # NAMED drivers:')
    for d in bear_drivers:
        out.append(f'        #   - {d}')
    if not bear_drivers:
        out.append('        #   [TODO at CP2: add 2-3 named Bear drivers]')
    out.append('        assumption_overrides={},  # CP2: encode each named driver as a curve override')
    out.append('    ),')
    out.append(')')
    out.append('')

    # DCF — currency-aware defaults
    dcf_def = CURRENCY_DCF_DEFAULTS.get(currency, CURRENCY_DCF_DEFAULTS['USD'])
    out.append('DCF = DCFAssumptions(')
    out.append(f'    risk_free_rate={dcf_def["risk_free_rate"]},  # {dcf_def["rf_source"]}')
    out.append(f'    equity_risk_premium={dcf_def["equity_risk_premium"]},')
    out.append('    beta=1.0,  # [TODO at CP2: 5Y monthly vs MSCI World or relevant index]')
    out.append('    pretax_cost_of_debt=0.055,  # [TODO at CP2 if levered]')
    out.append('    debt_weight=0.0,  # [TODO at CP2]')
    out.append('    terminal_fcf_margin=0.20,  # [TODO at CP2: LT FCF margin]')
    out.append('    terminal_sbc_margin=0.05,  # [TODO at CP2: SBC normalization]')
    out.append('    perp_growth_rate=0.030,  # LT nominal GDP')
    out.append('    rationale_notes=[')
    out.append('        # [TODO at CP2: cite mgmt LT framework + cash position + share count assumptions]')
    out.append('    ],')
    out.append(')')

    return '\n'.join(out) + '\n'


def render_trace_md(ticker: str, mode: str, archetype: str, half_beat: dict,
                     rev_rows: list[dict], margin_rows: dict,
                     research_data: Optional[dict], rd_path: Optional[Path],
                     guidance_count: int, consensus_count: int,
                     sanity_checks: list[dict], currency: str) -> str:
    today = datetime.now().strftime('%Y-%m-%d')
    out = []
    out.append(f"# Stage 5 forecast-curves trace — {ticker}\n\n")
    out.append(f"**Generated**: {today}  (`stage5_forecast_curves.py`)\n\n")
    out.append(f"**Mode**: **{mode.upper()}**\n\n")
    out.append("---\n\n")

    out.append("## Inputs\n\n")
    out.append(f"| Source | Status |\n|---|---|\n")
    out.append(f"| research_data.json | {'✓ ' + str(rd_path) if rd_path else '✗ not found — basic mode'} |\n")
    out.append(f"| Stage 3 guidance snippets | {guidance_count} (metric × period × kind) tuples loaded |\n")
    out.append(f"| Stage 4 consensus snippet | {consensus_count} (metric × period) tuples loaded |\n")
    out.append(f"| Reporting currency | {currency} |\n\n")

    out.append("## Archetype + empirical half-beat\n\n")
    out.append(f"- Archetype: **`{archetype}`**\n")
    out.append(f"- Half-beat: revenue Y/Y **+{half_beat.get('rev_yy_bps', 0)} bps** "
                f"/ op margin **+{half_beat.get('op_margin_bps', 0)} bps** "
                f"/ EBITDA margin **+{half_beat.get('ebitda_margin_bps', 0)} bps**\n")
    if research_data:
        gtr = research_data.get('guidance_track_record', {}) or {}
        commentary = gtr.get('commentary', '')
        if isinstance(commentary, str) and '[TODO' not in commentary:
            out.append(f"- Source: research_data.guidance_track_record.commentary: `{commentary}`\n")
    out.append("\nBase case rule per [[feedback-track-record-before-tune]]: "
                "**Base = guide-mid + half-beat**, applied separately to revenue AND margin.\n\n")

    out.append("## Base case revenue trajectory\n\n")
    out.append("| Period | Col | Guide-mid | Cons | Base | Δ vs cons | Flag |\n")
    out.append("|---|---|---|---|---|---|---|\n")
    for r in rev_rows[:23]:  # cap display
        gm = f"${r['guide_mid']:,.1f}" if r['guide_mid'] else '—'
        cons = f"${r['cons']:,.1f}" if r['cons'] else '—'
        base = f"${r['base']:,.1f}" if r['base'] else '—'
        dlt = f"{r['cons_delta_pct']:+.1f}%" if r['cons_delta_pct'] is not None else '—'
        flag = r['flag'] or 'OK'
        out.append(f"| {r['period']} | {r['col']} | {gm} | {cons} | {base} | {dlt} | {flag} |\n")
    out.append("\n")

    if margin_rows:
        out.append("## Base case margin trajectories\n\n")
        for metric, rows in margin_rows.items():
            out.append(f"### {metric}\n\n")
            out.append("| Period | Col | Guide-mid | Base | Source |\n|---|---|---|---|---|\n")
            for r in rows[:23]:
                gm = f"{r['guide_mid']*100:.2f}%" if r['guide_mid'] else '—'
                bs = f"{r['base']*100:.2f}%" if r['base'] else '—'
                out.append(f"| {r['period']} | {r['col']} | {gm} | {bs} | {r['source'][:60]} |\n")
            out.append("\n")

    out.append("## Sanity checks\n\n")
    if not sanity_checks:
        out.append("_(no sanity checks runnable — guidance + consensus data missing)_\n\n")
    else:
        out.append("| Status | Check | Message |\n|---|---|---|\n")
        for c in sanity_checks:
            mark = {'PASS': 'PASS', 'WARN': 'WARN', 'FAIL': 'FAIL'}.get(c['status'], '?')
            out.append(f"| **{mark}** | {c['name']} | {c['msg']} |\n")
        out.append("\n")
        out.append("**Sanity checks NOT runnable in v1** (require built workbook): #3 BS days "
                    "hist range; #4 PP&E roll; #5 cash trajectory; #6 implied DCF multiples vs peers. "
                    "Stage 7 audit suite covers these post-build.\n\n")

    # Bull / Bear named drivers
    out.append("## Bull / Bear named drivers (from research_data.scenarios)\n\n")
    if research_data:
        scenarios = research_data.get('scenarios', {})
        for scen in ('bull', 'bear'):
            data = scenarios.get(scen, {}) or {}
            thesis = data.get('thesis', '')
            drivers = data.get('drivers', []) or []
            out.append(f"### {scen.capitalize()}\n\n")
            if isinstance(thesis, str) and '[TODO' not in thesis:
                out.append(f"**Thesis**: {thesis}\n\n")
            if drivers:
                for d in drivers:
                    if isinstance(d, str) and '[TODO' not in d:
                        out.append(f"- {d}\n")
            else:
                out.append("- _(no named drivers in research_data — analyst supplies at CP2)_\n")
            out.append("\n")
    else:
        out.append("_(no research_data.json — analyst supplies Bull/Bear named drivers at CP2)_\n\n")

    out.append("---\n\n")
    out.append("## CP2 review checklist for analyst\n\n")
    out.append(f"- [ ] Confirm archetype = **`{archetype}`** (from research_data.guidance_track_record). "
                "If wrong, override + recompute half-beat\n")
    out.append("- [ ] Review each Base case revenue row's `Δ vs cons` — any FAIL (>±5%) must be defended "
                "by a named driver per [[feedback-base-case-consensus-anchor]], "
                "and that evidence belongs in Bull/Bear NOT Base\n")
    out.append("- [ ] Fill `[TODO]` cost % curves: COGS / S&M / R&D / G&A / SBC / D&A / Capex. "
                "Anchor to mgmt LT framework + hist 8-12Q avg + sector peer norms\n")
    out.append("- [ ] Fill BS days curves (AR / AP / Accrued / Prepaid / DefRev) — must stay inside hist 5-yr range\n")
    out.append("- [ ] Quantify Bull/Bear named driver swings — each driver maps to a "
                "`scenarios.bull.assumption_overrides` / `bear.assumption_overrides` curve\n")
    out.append("- [ ] Confirm DCF inputs:\n")
    dcf_def = CURRENCY_DCF_DEFAULTS.get(currency, CURRENCY_DCF_DEFAULTS['USD'])
    out.append(f"      - risk_free_rate = {dcf_def['risk_free_rate']*100:.2f}% ({dcf_def['rf_source']})\n")
    out.append(f"      - equity_risk_premium = {dcf_def['equity_risk_premium']*100:.2f}%\n")
    out.append("      - beta — pull 5Y monthly vs MSCI World OR relevant index\n")
    out.append("      - terminal_fcf_margin — anchor to LT mgmt framework\n")
    out.append("      - perp_growth_rate — default 3% (nominal GDP)\n")
    out.append("- [ ] FY30/FY31 cons cells — verify <3 contributors OR >90d staleness flag "
                "per [[feedback-fy30-31-cons-staleness]]\n\n")

    out.append("## v1 limitations\n\n")
    out.append("- **Cost % curve auto-generation** not implemented in v1 — analyst fills TODO placeholders. "
                "v2 should read hist trajectory from Canalyst + apply LT-convergence interpolation.\n")
    out.append("- **Workbook-dependent sanity checks** (PP&E roll, cash trajectory, DCF multiples) "
                "not run in v1 — Stage 7 audit_*.py scripts cover these post-build.\n")
    out.append("- **Bull/Bear `assumption_overrides`** not auto-encoded — named drivers from "
                "research_data are surfaced as comments; analyst manually maps each to a curve override at CP2.\n")
    out.append("- **Currency-aware DCF defaults** cover USD/EUR/CHF/GBP/JPY only. Other currencies "
                "default to USD assumptions — analyst overrides at CP2.\n")
    return ''.join(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _validate_built_config_stage5(ticker: str, out_dir: Path) -> str:
    """VALIDATE-MODE (2026-06-11, UTZ): Stage 5 is a NEW-BUILD SCAFFOLDER (drafts forecast curves +
    TODOs). Re-running it on a hand-built, CP2-approved ticker re-drafts a stub and FAILs the check
    (false negative — the real curves live in the committed config). When a built config exists,
    VALIDATE IT: PASS = the config carries non-empty BuildAssumptions cost curves + a DCF + Scenarios.
    The cons-delta / archetype bands are validated by the dedicated audit_va_consensus_delta gate."""
    cfg_path = Path(__file__).resolve().parent / 'config_examples' / f'{ticker.lower()}_config.py'
    import importlib.util
    spec = importlib.util.spec_from_file_location(f'{ticker.lower()}_config', cfg_path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    cfg = getattr(mod, 'CONFIG', None)
    b = getattr(cfg, 'build', None)
    has_cost = bool(getattr(b, 'cogs_pct_of_rev', None) and getattr(b, 'ga_pct_of_rev', None))
    has_dcf = getattr(cfg, 'dcf', None) is not None
    scn = getattr(cfg, 'scenarios', None)
    has_scn = bool(scn and getattr(scn, 'bull', None) and getattr(scn, 'bear', None))
    checks = [
        {'name': 'forecast_cost_curves_present', 'pass': has_cost,
         'description': 'Built config BuildAssumptions has cogs%/ga% forecast curves.'},
        {'name': 'dcf_present', 'pass': has_dcf, 'description': 'DCFAssumptions configured.'},
        {'name': 'scenarios_present', 'pass': has_scn, 'description': 'Bull + Bear scenarios configured.'},
    ]
    pass_status = 'PASS' if all(c['pass'] for c in checks) else 'FAIL'
    from datetime import datetime as _dt
    check_doc = {
        'ticker': ticker, 'stage': '5', 'gate_type': 'inline_per_stage', 'mode': 'validate_built_config',
        'generated_at': _dt.now().strftime('%Y-%m-%dT%H:%M:%S'), 'config_path': str(cfg_path),
        'pass_status': pass_status,
        'counts': {'fail': sum(1 for c in checks if not c['pass']), 'pass': sum(1 for c in checks if c['pass'])},
        'checks': checks,
        'guidance': ('PASS - validated the committed config forecast curves + DCF + Scenarios (CP2-approved); '
                     'cons-delta/archetype validated by audit_va_consensus_delta. Not re-scaffolded.'
                     if pass_status == 'PASS' else 'FAIL - built config missing forecast curves / DCF / scenarios.'),
    }
    cp = out_dir / f'{ticker}_stage5_check.json'
    cp.write_text(json.dumps(check_doc, indent=2, default=str), encoding='utf-8')
    print(f"[stage5] VALIDATE-MODE (built config): cost={has_cost} dcf={has_dcf} scn={has_scn} -> {pass_status}")
    return pass_status


def main():
    ap = argparse.ArgumentParser(description='Stage 5 — Forecast curves helper')
    ap.add_argument('ticker', help='Ticker symbol')
    ap.add_argument('--rescaffold', action='store_true',
                    help='Force the new-build scaffolder even if a built config exists (default: '
                         'validate the built config).')
    ap.add_argument('--research-data', type=Path, default=None,
                    help='Path to research_data.json (default: most recent in Research/)')
    ap.add_argument('--guidance-dir', type=Path, default=None,
                    help='Directory with *_stage3_guidance_*.md (default: Models/)')
    ap.add_argument('--consensus-snippet', type=Path, default=None,
                    help='Path to <TICKER>_stage4_consensus_snippet.py')
    ap.add_argument('--canalyst-path', type=Path, default=None,
                    help='Override Canalyst xlsx path')
    ap.add_argument('--out-dir', type=Path, default=None,
                    help='Override output dir')
    args = ap.parse_args()

    _tk = args.ticker.upper()
    _out0 = args.out_dir or ticker_models_dir(_tk)
    _out0.mkdir(parents=True, exist_ok=True)
    if not args.rescaffold:
        _cfgp = Path(__file__).resolve().parent / 'config_examples' / f'{_tk.lower()}_config.py'
        if _cfgp.exists():
            _ps = _validate_built_config_stage5(_tk, _out0)
            sys.exit(0 if _ps == 'PASS' else 1)

    ticker = args.ticker.upper()

    # 1. Load Canalyst metadata (need currency + last_reported_period)
    canalyst_path = find_canalyst_path(ticker, args.canalyst_path)
    print(f"[stage5] Canalyst: {canalyst_path}")
    meta = extract_canalyst_metadata(canalyst_path)
    last_reported = meta.last_reported_period
    currency = meta.reporting_currency
    print(f"[stage5] last_reported={last_reported}, currency={currency}")

    # 2. Load research_data.json
    research_data, rd_path = load_research_data(ticker, args.research_data)
    if research_data:
        print(f"[stage5] research_data.json: {rd_path}")
    else:
        print(f"[stage5] No research_data.json found")

    # 3. Load Stage 3 guidance + Stage 4 consensus
    guidance = load_guidance_snippets(ticker, args.guidance_dir or args.out_dir)
    snippet_path = args.consensus_snippet or (_out0 / f'{ticker}_stage4_consensus_snippet.py')
    snapshot = load_consensus_snapshot(snippet_path)
    if snapshot is None and snippet_path.exists():
        ap.exit(1, f'Could not load consensus snippet {snippet_path}\n')
    consensus = snapshot.values if snapshot else {}
    period_columns = None
    if getattr(snapshot, 'input_format', '') == 'csv':
        from stage4_consensus_csv import csv_artifact, csv_fingerprint

        check_path = snippet_path.with_name(f'{ticker}_stage4_check.json')
        input_path = snippet_path.with_name(f'{ticker}_stage4_consensus_input.json')
        try:
            check = json.loads(check_path.read_text(encoding='utf-8'))
            record = json.loads(input_path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            ap.exit(1, f'CSV consensus Stage 4 evidence unavailable: {exc}\n')
        if record != csv_artifact(snapshot, ticker) or check.get('consensus_fingerprint') != csv_fingerprint(snapshot, ticker):
            ap.exit(1, 'CSV consensus differs from the snapshot verified by Stage 4. Reimport the CSV.\n')
        if check.get('pass_status') != 'PASS':
            ap.exit(1, 'CSV consensus must pass Stage 4 before drafting forecasts.\n')
        period_columns = snapshot.period_columns
    print(f"[stage5] Loaded {len(guidance)} guidance tuples, {len(consensus)} consensus tuples")

    # 4. Determine mode
    inputs_present = sum([
        research_data is not None,
        len(guidance) > 0,
        len(consensus) > 0,
    ])
    if inputs_present >= 2:
        mode = 'enhanced'
    elif inputs_present == 1:
        mode = 'partial'
    else:
        mode = 'basic'
    print(f"[stage5] Mode: {mode} ({inputs_present}/3 inputs present)")

    # 5. Derive archetype + half-beat
    archetype, half_beat = derive_archetype_and_half_beat(research_data)
    print(f"[stage5] Archetype: {archetype}; half-beat: {half_beat}")

    # 6. Enumerate forecast periods (quarterly + annual)
    if period_columns is None:
        qtr_periods, ann_periods = forecast_periods(last_reported)
    else:
        qtr_periods, ann_periods = csv_forecast_periods(period_columns, last_reported)
    all_periods = qtr_periods + ann_periods
    print(f"[stage5] Forecast periods: {len(qtr_periods)} Q + {len(ann_periods)} annual")

    # 7. Build Base case revenue trajectory
    rev_rows = build_base_case_revenue(all_periods, guidance, consensus, last_reported, half_beat, period_columns)
    rev_with_base = sum(1 for r in rev_rows if r['base'] is not None)
    print(f"[stage5] Revenue Base case: {rev_with_base}/{len(rev_rows)} periods populated")

    # 8. Build margin trajectories (gross_margin + adj_ebitda_margin)
    margin_rows: dict[str, list[dict]] = {}
    for metric in ('gross_margin', 'adj_ebitda_margin'):
        rows = build_base_case_margin(metric, all_periods, guidance, consensus, last_reported, half_beat, period_columns)
        # Only include if at least one row has guide-mid (else all TODOs — noisy)
        if any(r['guide_mid'] is not None for r in rows):
            margin_rows[metric] = rows
    print(f"[stage5] Margin trajectories: {list(margin_rows.keys())}")

    # 9. Run sanity checks
    sanity_checks = run_sanity_checks(rev_rows, margin_rows, consensus, guidance, last_reported)
    # Requirement-driven (feedback_track_record_before_tune): the archetype + half-beat that
    # calibrate the Base curves MUST come from a RESEARCHED guidance track record, not a silent
    # in_line default. A defaulted archetype means the curves aren't calibrated to THIS ticker's
    # actual guide/beat pattern -> FAIL (forces the track-record research before CP2 sign-off).
    if not _archetype_researched(research_data):
        sanity_checks.append({
            'name': '#0 archetype from researched track record',
            'status': 'FAIL',
            'msg': (f"archetype defaulted to '{archetype}' — research_data.guidance_track_record "
                    f"missing/TODO. Base curves calibrated to a DEFAULT band, not this ticker's "
                    f"guide/beat pattern. Research + record the track record before CP2 "
                    f"(feedback_track_record_before_tune)."),
        })
    pass_n = sum(1 for c in sanity_checks if c['status'] == 'PASS')
    warn_n = sum(1 for c in sanity_checks if c['status'] == 'WARN')
    fail_n = sum(1 for c in sanity_checks if c['status'] == 'FAIL')
    print(f"[stage5] Sanity checks: {pass_n} PASS, {warn_n} WARN, {fail_n} FAIL")

    # 10. Write artefacts
    out_dir = args.out_dir or ticker_models_dir(ticker)
    out_dir.mkdir(parents=True, exist_ok=True)
    forecast_path = out_dir / f'{ticker.lower()}_stage5_forecast.py'
    trace_path = out_dir / f'{ticker}_stage5_trace.md'

    forecast_path.write_text(
        render_forecast_py(ticker, mode, archetype, half_beat, rev_rows, margin_rows,
                            research_data, currency),
        encoding='utf-8',
    )
    print(f"[stage5] Wrote {forecast_path}")

    trace_path.write_text(
        render_trace_md(ticker, mode, archetype, half_beat, rev_rows, margin_rows,
                         research_data, rd_path, len(guidance), len(consensus),
                         sanity_checks, currency),
        encoding='utf-8',
    )
    print(f"[stage5] Wrote {trace_path}")

    # C.5.2 M4d — emit Stage 5 inline check artifact
    # Per ARCHITECTURE.md Principle 3 + ROADMAP C.5.2. Catches cons-delta band
    # violations + archetype non-compliance BEFORE CP2 analyst review. Builder
    # refuses to advance to Stage 6 (workbook build) if pass_status != PASS.
    check_path = out_dir / f'{ticker}_stage5_check.json'
    check_doc = {
        'ticker': ticker,
        'stage': '5',
        'gate_type': 'inline_per_stage',
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'period': last_reported,
        'archetype': archetype,
        'mode': mode,
        'pass_status': 'PASS' if fail_n == 0 else 'FAIL',
        'counts': {'pass': pass_n, 'warn': warn_n, 'fail': fail_n},
        'sanity_checks': sanity_checks,
        'guidance': (
            f'PASS - {pass_n} sanity checks clean ({warn_n} WARN). CP2 analyst review next.'
            if fail_n == 0 else
            f'FAIL - {fail_n} sanity checks violate cons-delta band (>5%) or archetype rules. '
            f'Recalibrate Base curves before CP2 (per [[feedback-base-case-consensus-anchor]] '
            f'+ [[feedback-track-record-before-tune]]).'
        ),
    }
    check_path.write_text(
        json.dumps(check_doc, indent=2, default=str), encoding='utf-8',
    )
    print(f"[stage5] Wrote {check_path} - pass_status={check_doc['pass_status']}")

    print(f"\n[stage5] CP2 next - analyst reviews {trace_path.name} + "
          f"fills TODO curves in {forecast_path.name}, then pastes into draft_config.py.")

    if check_doc['pass_status'] != 'PASS':
        sys.exit(1)


if __name__ == '__main__':
    main()

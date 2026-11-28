"""render_methodology.py - Methodology Writer v1 (defense-in-depth L5).

Mechanically renders the methodology brief from the LIVE model + config + audit
outputs. The analyst EDITS the auto-rendered brief; no hand-writing of numeric
claims allowed.

Catches the BIRK WC days class (hand-written methodology claimed AR=45/Inv=155
while actual config had 28/320 — numeric divergence between brief and live model).
Per defense-in-depth L5 spec in MODEL_BUILD_DEFENSE_IN_DEPTH.md.

Output: <TICKER>_methodology_auto.md (auto-rendered baseline)
Analyst then renames + edits to <TICKER>_methodology.md.

Sections rendered mechanically (read from source of truth):
  1. Header (ticker / archetype / sector / last_reviewed)
  2. Identity + TimeAxis
  3. Audit results summary table (runs each audit, parses summary line)
  4. Forecast curves table (cost%, WC days, capex%, tax rate from config)
  5. DCF inputs (from config DCFAssumptions)
  6. Scenarios (from config Scenarios)
  7. Build Tab assumptions snapshot (from Build tab cells)

Sections left as PLACEHOLDERS (analyst fills):
  - Track record (requires reading press releases)
  - Base case rationale (analyst judgment)
  - WARN grading dispositions
  - Visual inspection sign-off

Usage: python render_methodology.py <TICKER>
"""
from __future__ import annotations

import importlib
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent

AUDIT_SCRIPTS = [
    'audit_model_comprehensive',
    'audit_va_consensus_delta',
    'audit_dcf_scenarios',
    'audit_archetype_compliance',
    'audit_methodology_freshness',
    'audit_data_coverage',
    'audit_build_tab_structure',
    'audit_cons_basis_alignment',
]


def _run_audit(script: str, ticker: str) -> str:
    """Run an audit script + return its SUMMARY line (1-line digest)."""
    try:
        r = subprocess.run(
            [sys.executable, f'{script}.py', ticker],
            cwd=str(REPO), capture_output=True, text=True, timeout=180,
        )
        for line in reversed(r.stdout.split('\n')):
            if 'SUMMARY' in line or 'PASS' in line or 'FAIL' in line:
                return line.strip()
        return r.stdout.split('\n')[-2][:80] if r.stdout else '(no output)'
    except Exception as e:
        return f'(error: {e})'


def render(ticker: str) -> str:
    """Render the methodology brief from live config + audits. Returns markdown string."""
    config_path = REPO / 'config_examples' / f'{ticker.lower()}_config.py'
    if not config_path.exists():
        raise FileNotFoundError(f"config not found: {config_path}")
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / 'config_examples'))
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG

    today = datetime.now().strftime('%Y-%m-%d')
    sector = cfg.identity.sector
    # GuidanceData.archetype is the canonical source
    archetype = getattr(cfg.guidance, 'archetype', 'TBD') if hasattr(cfg, 'guidance') else 'TBD'

    lines = []
    lines.append(f"# {ticker} Methodology Brief")
    lines.append('')
    lines.append(f"**Last reviewed**: {today} (AUTO-RENDERED via `render_methodology.py`)")
    lines.append(f"**Author**: Claude / Sid")
    lines.append(f"**Workbook**: `{Path(str(cfg.identity.output_path))}`")
    lines.append('')
    lines.append(f"ARCHETYPE: {archetype}")
    lines.append(f"ARCHETYPE-REVIEWED: {today}")
    lines.append('')
    lines.append("> This brief was AUTO-RENDERED from the live config + workbook. Numeric claims")
    lines.append("> in the audit tables below were READ from the live audit pipeline at render time;")
    lines.append("> they cannot be hand-written. Analyst edits the prose sections (Track record,")
    lines.append("> Base case rationale, WARN dispositions, Visual inspection sign-off) below.")
    lines.append('')
    lines.append('---')
    lines.append('')

    # ----------- Identity + TimeAxis -----------
    lines.append("## Identity + TimeAxis")
    lines.append('')
    lines.append(f"- Sector: {sector}")
    lines.append(f"- Reporting currency: {cfg.identity.reporting_currency}")
    lines.append(f"- Fiscal year end month: {cfg.identity.fiscal_year_end_month}")
    lines.append(f"- Reporting frequency: {cfg.time_axis.reporting_frequency}")
    lines.append(f"- Last reported period: {cfg.time_axis.last_reported_period}")
    lines.append(f"- Hist periods kept: {cfg.time_axis.hist_periods_kept}")
    lines.append(f"- Forecast periods: {cfg.time_axis.forecast_periods}")
    pre_ipo = getattr(cfg.time_axis, 'pre_ipo_date', None)
    if pre_ipo:
        lines.append(f"- Pre-IPO date filter: {pre_ipo}")
    guide_freq = getattr(cfg.time_axis, 'guidance_frequency', 'quarterly')
    lines.append(f"- Guidance frequency: {guide_freq}")
    lines.append('')

    # ----------- Archetype + Track Record (PLACEHOLDER for analyst) -----------
    lines.append("## Archetype + Track Record")
    lines.append('')
    lines.append(f"**Archetype classification**: {archetype}")
    lines.append('')
    lines.append("**Track record table** (ANALYST EDITS - pull from last 4-5 prints' IR releases):")
    lines.append('')
    lines.append("| Print | Date | Initial guide | Final actual | Beat vs guide |")
    lines.append("|---|---|---|---|---|")
    lines.append("| TBD | TBD | TBD | TBD | TBD |")
    lines.append('')
    lines.append("**5-quarter rolling average beat** (ANALYST COMPUTES after filling track record):")
    lines.append('')
    lines.append("| Metric | Mean beat | Range | Half-beat (Base) |")
    lines.append("|---|---|---|---|")
    lines.append("| Revenue | TBD | TBD | TBD |")
    lines.append("| GAAP GM | TBD | TBD | TBD |")
    lines.append('')

    # ----------- Audit results (AUTO-RENDERED — RUN LIVE) -----------
    lines.append("## Audit results (auto-rendered live)")
    lines.append('')
    lines.append("Each row was generated by running the audit script at render time:")
    lines.append('')
    lines.append("| Audit script | SUMMARY line |")
    lines.append("|---|---|")
    for script in AUDIT_SCRIPTS:
        summary = _run_audit(script, ticker)
        # Truncate to 90 chars + escape pipes
        summary_md = summary.replace('|', '\\|')[:90]
        lines.append(f"| `{script}.py` | {summary_md} |")
    lines.append('')
    lines.append("If any FAIL: fix the underlying defect before claiming this brief is current.")
    lines.append('')

    # ----------- Forecast curves snapshot -----------
    lines.append("## Forecast curves (auto-rendered from config)")
    lines.append('')
    lines.append("Per `BuildAssumptions` in `config_examples/{0}_config.py`:".format(ticker.lower()))
    lines.append('')

    def _summarize_curve(curve_dict, fmt='{:.2%}'):
        """Print first / mid / last value of a forecast curve dict."""
        if not curve_dict:
            return '(not set)'
        items = list(curve_dict.items())
        n = len(items)
        first_k, first_v = items[0]
        last_k, last_v = items[-1]
        mid_idx = n // 2
        mid_k, mid_v = items[mid_idx]
        try:
            return f"{first_k}={fmt.format(first_v)}, {mid_k}={fmt.format(mid_v)}, {last_k}={fmt.format(last_v)} ({n} periods)"
        except Exception:
            return f"{first_k}={first_v}, {mid_k}={mid_v}, {last_k}={last_v} ({n} periods)"

    if hasattr(cfg, 'build'):
        b = cfg.build
        lines.append("**Cost % curves** (% of revenue):")
        lines.append('')
        for fld, fmt in [('cogs_pct_of_rev', '{:.2%}'), ('rd_pct_of_rev', '{:.2%}'),
                          ('sm_pct_of_rev', '{:.2%}'), ('ga_pct_of_rev', '{:.2%}'),
                          ('marketing_pct_of_rev', '{:.2%}'),
                          ('sbc_pct_of_rev', '{:.2%}'), ('da_pct_of_rev', '{:.2%}')]:
            curve = getattr(b, fld, None)
            if curve:
                lines.append(f"- `{fld}`: {_summarize_curve(curve, fmt)}")
        lines.append('')
        lines.append("**Balance sheet days curves**:")
        lines.append('')
        for fld in ('ar_days', 'inventory_days', 'ap_days', 'accrued_days'):
            curve = getattr(b, fld, None)
            if curve:
                lines.append(f"- `{fld}`: {_summarize_curve(curve, '{:.1f}')}")
        lines.append('')
        lines.append("**Capital + tax**:")
        lines.append('')
        for fld, fmt in [('capex_pct_of_rev', '{:.2%}'), ('effective_tax_rate', '{:.2%}'),
                          ('buyback_per_qtr', '{:.0f}'), ('fcf_margin', '{:.2%}')]:
            curve = getattr(b, fld, None)
            if curve:
                lines.append(f"- `{fld}`: {_summarize_curve(curve, fmt)}")
        # Per-ticker overrides
        adj_ni_basis = getattr(b, 'adj_ni_basis', None)
        if adj_ni_basis:
            lines.append(f"- `adj_ni_basis`: {adj_ni_basis}")
        adj_ni_excl_oi = getattr(b, 'adj_ni_exclude_other_income', None)
        if adj_ni_excl_oi is not None:
            lines.append(f"- `adj_ni_exclude_other_income`: {adj_ni_excl_oi}")
        lines.append('')

    # ----------- DCF inputs -----------
    if hasattr(cfg, 'dcf'):
        d = cfg.dcf
        lines.append("## DCF inputs (auto-rendered from config)")
        lines.append('')
        lines.append("| Parameter | Value |")
        lines.append("|---|---|")
        for fld, fmt in [('risk_free_rate', '{:.2%}'), ('equity_risk_premium', '{:.2%}'),
                          ('beta', '{:.2f}'), ('pretax_cost_of_debt', '{:.2%}'),
                          ('debt_weight', '{:.2%}'), ('terminal_fcf_margin', '{:.2%}'),
                          ('terminal_sbc_margin', '{:.2%}'), ('perp_growth_rate', '{:.2%}'),
                          ('exit_multiple_weight', '{:.2f}')]:
            v = getattr(d, fld, None)
            if v is not None:
                try:
                    lines.append(f"| `{fld}` | {fmt.format(v)} |")
                except Exception:
                    lines.append(f"| `{fld}` | {v} |")
        lines.append('')

    # ----------- Scenarios -----------
    if hasattr(cfg, 'scenarios'):
        s = cfg.scenarios
        lines.append("## Scenarios (auto-rendered from config)")
        lines.append('')
        lines.append("| Case | Description | rev_delta_pct | fcf_margin_delta | exit_ev_sales |")
        lines.append("|---|---|---|---|---|")
        for case_name in ('bull', 'base', 'bear'):
            case = getattr(s, case_name, None)
            if case is None:
                continue
            rdp = getattr(case, 'revenue_delta_pct', 0.0)
            fmd = getattr(case, 'fcf_margin_delta', 0.0)
            evs = getattr(case, 'exit_ev_sales', None)
            evs_str = f'{evs:.2f}x' if evs is not None else '—'
            lines.append(f"| **{case.name}** | {case.description[:60]} | {rdp:+.2%} | {fmd:+.2%} | {evs_str} |")
        lines.append('')

    # ----------- WARN grading section (PLACEHOLDER for analyst) -----------
    lines.append("## WARN grading")
    lines.append('')
    lines.append("ANALYST FILLS: read `audit_va_consensus_delta.py` output + grade each WARN per "
                  "[[feedback-grade-every-warn]] format:")
    lines.append('')
    lines.append("```")
    lines.append("- [cosmetic|minor|material|disqualifying] WARN text")
    lines.append("  EVIDENCE: <cite specific cell values / audit row>")
    lines.append("  FIX: <what to do>          (required if material/disqualifying)")
    lines.append("  RATIONALE: <why leaving>   (alternative if not fixing)")
    lines.append("```")
    lines.append('')

    # ----------- Visual inspection (PLACEHOLDER for analyst) -----------
    lines.append("## Visual inspection")
    lines.append('')
    lines.append("ANALYST FILLS: open workbook + verify each tab. NOT a checkmark — cite specific "
                  "observed values per [[feedback-signoffs-require-actual-inspection]].")
    lines.append('')
    lines.append("- Model tab: PENDING")
    lines.append("- Build tab: PENDING")
    lines.append("- DCF tab: PENDING")
    lines.append("- Scenarios tab: PENDING")
    lines.append("- Summary tab: PENDING")
    lines.append("- Comps tab (if applicable): PENDING")
    lines.append('')

    # ----------- Open items (PLACEHOLDER) -----------
    lines.append("## Open items / known limitations")
    lines.append('')
    lines.append("ANALYST FILLS: any items deferred + EVIDENCE row + DISPOSITION.")
    lines.append('')

    # ----------- Footer -----------
    lines.append("---")
    lines.append('')
    lines.append(f"**Generated**: {datetime.now().strftime('%Y-%m-%dT%H:%M:%S')} by `render_methodology.py`")
    lines.append('')

    return '\n'.join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python render_methodology.py <TICKER>")
        sys.exit(2)
    ticker = sys.argv[1].upper()
    content = render(ticker)
    config_mod = importlib.import_module(f'{ticker.lower()}_config')
    out_dir = Path(str(config_mod.CONFIG.identity.output_path)).parent
    out_path = out_dir / f'{ticker}_methodology_auto.md'
    out_path.write_text(content, encoding='utf-8')
    print(f"[render_methodology] Wrote {out_path}")
    print(f"[render_methodology] Length: {len(content)} chars, {content.count(chr(10))} lines")
    print(f"[render_methodology] Analyst next: review auto-render + copy/edit to {out_dir.name}/{ticker}_methodology.md")


if __name__ == '__main__':
    main()

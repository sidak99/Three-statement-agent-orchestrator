"""Stage 4 — VA consensus post-processor for the 3-statement Orchestrator Agent.

Per Alt-Data/skills/3statement_orchestrator_agent.md §Stage 4, this script takes a
JSON-formatted scrape of Visible Alpha SCH/KV + NMV/IS schedules (produced by an
agent-driven Playwright MCP session) and emits a paste-ready `ConsensusData(...)`
Python snippet with period labels mapped to firm-template col letters.

The SCRAPING step (browser automation) is agent-driven via Playwright MCP — see
`stage4_va_scrape_skill.md`. This script handles the post-processing only.

JSON input format:
{
  "ticker": "HUBS",
  "snapshot_date": "2026-05-26",
  "schedules": ["SCH/KV", "NMV/IS"],
  "broker_panel_note": "Real VA panel pulled 2026-05-26. Top contributors: MS, ...",
  "values": [
    {"metric": "revenue", "period": "Q1 FY26", "value": 881.0},
    {"metric": "revenue", "period": "Q2 FY26", "value": 897.7},
    {"metric": "gross_profit", "period": "Q1 FY26", "value": 749.0},
    ...
  ],
  "kpi_values": [
    {"kpi": "total_customers_k", "period": "Q1 FY26", "value": 299.5},
    ...
  ]
}

Recognized standard metrics (map to ConsensusData.values):
  revenue, gross_profit, adj_ebit, adj_ebitda, adj_ni, eps, fcf

KPIs (map to ConsensusData.kpi_values): ticker-specific (anything else).

CLI:
    python stage4_va_post_process.py <TICKER> --input <scrape.json>
                                              [--last-reported "Q1 FY26"]
                                              [--out-dir <override>]
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from project_paths import models_dir as ticker_models_dir
from typing import Optional

# Reuse the period_to_col_letter helper from Stage 3
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage3_guidance import period_to_col_letter


STANDARD_METRICS = {'revenue', 'gross_profit', 'adj_ebit', 'adj_ebitda', 'adj_ni', 'eps', 'fcf'}


def render_consensus_snippet(ticker: str, scrape: dict, last_reported: str) -> tuple[str, dict]:
    """Convert scrape JSON to paste-ready ConsensusData snippet.

    Returns: (snippet_str, stats_dict)
    """
    values_lines: list[str] = []
    kpi_lines: list[str] = []

    val_count = 0
    kpi_count = 0
    skipped: list[str] = []

    for row in scrape.get('values', []):
        metric = row.get('metric', '').strip()
        period = row.get('period', '').strip()
        value = row.get('value')
        if not metric or not period or value is None:
            skipped.append(f"value row missing fields: {row}")
            continue
        col = period_to_col_letter(period, last_reported=last_reported)
        if not col:
            skipped.append(f"could not map period {period!r} to col letter (row: {row})")
            continue
        # Standard metric → values; otherwise → kpi_values
        if metric in STANDARD_METRICS:
            values_lines.append(f"        ({metric!r}, {col!r}): {value},")
            val_count += 1
        else:
            kpi_lines.append(f"        ({metric!r}, {col!r}): {value},")
            kpi_count += 1

    # Also accept KPIs in dedicated 'kpi_values' list
    for row in scrape.get('kpi_values', []):
        kpi = row.get('kpi', '').strip()
        period = row.get('period', '').strip()
        value = row.get('value')
        if not kpi or not period or value is None:
            skipped.append(f"kpi row missing fields: {row}")
            continue
        col = period_to_col_letter(period, last_reported=last_reported)
        if not col:
            skipped.append(f"could not map period {period!r} to col letter (row: {row})")
            continue
        kpi_lines.append(f"        ({kpi!r}, {col!r}): {value},")
        kpi_count += 1

    snapshot = scrape.get('snapshot_date', datetime.now().strftime('%Y-%m-%d'))
    schedules = scrape.get('schedules', ['SCH/KV', 'NMV/IS'])
    broker_note = scrape.get('broker_panel_note', '')

    snippet = []
    snippet.append('CONSENSUS = ConsensusData(')
    snippet.append('    values={')
    snippet.extend(values_lines)
    snippet.append('    },')
    snippet.append('    kpi_values={')
    snippet.extend(kpi_lines)
    snippet.append('    },')
    snippet.append(f'    snapshot_date={snapshot!r},')
    snippet.append(f'    schedules={schedules!r},')
    snippet.append(f'    broker_panel_note={broker_note!r},')
    snippet.append(')')

    stats = {
        'standard_values': val_count,
        'kpi_values': kpi_count,
        'skipped': len(skipped),
        'skipped_reasons': skipped[:10],
    }
    return ('\n'.join(snippet), stats)


def render_trace_report(ticker: str, scrape: dict, snippet: str, stats: dict,
                        last_reported: str) -> str:
    today = datetime.now().strftime('%Y-%m-%d')
    out = []
    out.append(f"# Stage 4 VA Consensus Post-Process Trace — {ticker}\n\n")
    out.append(f"**Generated**: {today}  (`stage4_va_post_process.py`)\n\n")
    out.append(f"**Scrape snapshot_date**: {scrape.get('snapshot_date', 'n/a')}\n\n")
    out.append(f"**Scrape schedules**: {scrape.get('schedules', 'n/a')}\n\n")
    out.append(f"**Last reported period (for col mapping)**: `{last_reported}`\n\n")
    out.append("---\n\n")

    out.append("## Summary\n\n")
    out.append(f"- Standard metric values: **{stats['standard_values']}**\n")
    out.append(f"- KPI values: **{stats['kpi_values']}**\n")
    out.append(f"- Skipped rows: {stats['skipped']}\n")
    if stats['skipped_reasons']:
        out.append("\n**Skipped reasons (first 10):**\n\n")
        for r in stats['skipped_reasons']:
            out.append(f"- `{r}`\n")
    out.append("\n")

    out.append("## Standard metric coverage matrix\n\n")
    coverage: dict[str, set] = {m: set() for m in STANDARD_METRICS}
    for row in scrape.get('values', []):
        m = row.get('metric', '').strip()
        p = row.get('period', '').strip()
        if m in STANDARD_METRICS and p:
            coverage[m].add(p)
    all_periods = sorted({p for ps in coverage.values() for p in ps})
    if all_periods:
        header = '| Metric | ' + ' | '.join(all_periods) + ' |\n'
        sep    = '|---' + '|---' * len(all_periods) + '|\n'
        out.append(header)
        out.append(sep)
        for m in sorted(STANDARD_METRICS):
            cells = ['Y' if p in coverage[m] else '_no_' for p in all_periods]
            out.append(f"| `{m}` | " + ' | '.join(cells) + ' |\n')
    out.append("\n")

    out.append("## Paste-ready ConsensusData snippet\n\n")
    out.append("```python\n")
    out.append(snippet)
    out.append("\n```\n\n")

    out.append("## Next steps (analyst at CP1/CP2)\n\n")
    out.append("- [ ] Verify period→col mapping (col letters depend on TimeAxis.hist_periods_kept)\n")
    out.append("- [ ] If any standard metric has gaps (`_no_` cells), the VA panel may not cover that metric for that period — confirm with the agent's scrape log\n")
    out.append("- [ ] Cross-check FY26 cons revenue vs mgmt's FY26 guide — should be within ±3-5% per [[feedback-base-case-consensus-anchor]]\n")
    out.append("- [ ] Paste snippet into `<ticker>_draft_config.py`, replacing the placeholder CONSENSUS\n")
    return ''.join(out)


def main():
    ap = argparse.ArgumentParser(description='Stage 4 — VA consensus post-processor')
    ap.add_argument('ticker')
    ap.add_argument('--input', type=Path, required=True,
                    help='Path to JSON scrape output from agent-driven Playwright session')
    ap.add_argument('--last-reported', default='Q1 FY26',
                    help="Ticker's last_reported_period for period→col mapping")
    ap.add_argument('--out-dir', type=Path, default=None,
                    help='Override output dir (default: Alt-Data/Finance/<TICKER>/Models)')
    args = ap.parse_args()

    ticker = args.ticker.upper()
    if not args.input.exists():
        print(f"ERROR: scrape JSON not found: {args.input}")
        sys.exit(1)

    scrape = json.loads(args.input.read_text(encoding='utf-8'))
    # Allow ticker in JSON to override CLI arg (or vice versa — alert if mismatch)
    json_ticker = scrape.get('ticker', '').upper()
    if json_ticker and json_ticker != ticker:
        print(f"[stage4_post] WARNING: JSON ticker {json_ticker!r} != CLI ticker {ticker!r}; "
              f"using CLI ticker for output paths")

    print(f"[stage4_post] Processing {len(scrape.get('values', []))} value rows + "
          f"{len(scrape.get('kpi_values', []))} KPI rows")

    snippet, stats = render_consensus_snippet(ticker, scrape, args.last_reported)
    print(f"[stage4_post] Standard metric values: {stats['standard_values']}, "
          f"KPI values: {stats['kpi_values']}, skipped: {stats['skipped']}")

    out_dir = args.out_dir or ticker_models_dir(ticker)
    out_dir.mkdir(parents=True, exist_ok=True)

    trace_path = out_dir / f'{ticker}_stage4_consensus_trace.md'
    snippet_path = out_dir / f'{ticker}_stage4_consensus_snippet.py'

    trace_md = render_trace_report(ticker, scrape, snippet, stats, args.last_reported)
    trace_path.write_text(trace_md, encoding='utf-8')
    print(f"[stage4_post] Wrote {trace_path}")

    snippet_path.write_text(
        f"# {ticker} consensus snippet — Stage 4 auto-generated {datetime.now().strftime('%Y-%m-%d')}\n"
        f"# Paste into <ticker>_draft_config.py, replacing CONSENSUS placeholder.\n\n"
        f"{snippet}\n",
        encoding='utf-8',
    )
    print(f"[stage4_post] Wrote {snippet_path}")

    # Stage 4 inline check artifact (ARCHITECTURE.md Principle 3) — the one stage that had no
    # gate artifact, breaking the per-stage verification chain build_ticker.py iterates. Verifies
    # VA consensus coverage of the core/standard metrics + zero skipped period-col mappings.
    coverage: dict[str, set] = {m: set() for m in STANDARD_METRICS}
    for row in scrape.get('values', []):
        m, p = row.get('metric'), row.get('period')
        if m in STANDARD_METRICS and p:
            coverage[m].add(p)
    metrics_covered = sum(1 for m in STANDARD_METRICS if coverage[m])
    core = {'revenue', 'adj_ebit', 'adj_ni'}   # the metrics a cons-delta gate cannot run without
    core_missing = sorted(m for m in core if not coverage[m])
    checks = [
        {'name': 'core_metrics_covered', 'pass': not core_missing,
         'description': 'VA cons covers the core metrics (revenue, adj_ebit, adj_ni).',
         'core_missing': core_missing},
        {'name': 'standard_coverage', 'pass': metrics_covered >= 4,
         'description': '>=4 of the 7 standard metrics have >=1 cons period.',
         'metrics_covered': metrics_covered, 'standard_values': stats['standard_values']},
        {'name': 'no_skipped_mappings', 'pass': stats['skipped'] == 0,
         'description': 'Every scraped row mapped to a (metric, period) col — 0 skipped.',
         'skipped': stats['skipped'], 'skipped_reasons': stats['skipped_reasons']},
    ]
    pass_status = 'PASS' if all(c['pass'] for c in checks) else 'FAIL'
    check_doc = {'ticker': ticker, 'stage': 4, 'pass_status': pass_status,
                 'generated': datetime.now().strftime('%Y-%m-%d %H:%M'),
                 'standard_values': stats['standard_values'], 'kpi_values': stats['kpi_values'],
                 'checks': checks}
    check_path = out_dir / f'{ticker}_stage4_check.json'
    check_path.write_text(json.dumps(check_doc, indent=2), encoding='utf-8')
    print(f"[stage4_post] Wrote {check_path} (pass_status={pass_status})")

    # Phase H loop-closure: a VA scrape post-process IS a VA pull, so auto-stamp the freshness
    # manifest (pulled_at = scrape snapshot_date) — keeps va_pull_manifest.json current without
    # hand-maintenance, so check_va_freshness / validate_ticker G9 read a true timestamp.
    try:
        import check_va_freshness as cvf
        snap = scrape.get('snapshot_date') or datetime.now().strftime('%Y-%m-%d')
        covered_periods = sorted({r.get('period', '').strip()
                                  for r in scrape.get('values', []) if r.get('period')})
        covered_metrics = sorted({r.get('metric', '').strip()
                                  for r in scrape.get('values', [])
                                  if r.get('metric') in STANDARD_METRICS})
        cvf.record_pull(ticker, pulled_at=snap, va_snapshot_date=snap,
                        last_reported=args.last_reported,
                        metrics=covered_metrics, periods=covered_periods)
        print(f"[stage4_post] Stamped va_pull_manifest.json: {ticker} pulled_at={snap}")
    except Exception as e:
        print(f"[stage4_post] WARN: could not stamp va_pull_manifest.json ({e}) — record manually")


if __name__ == '__main__':
    main()

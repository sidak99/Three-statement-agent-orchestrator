"""render_cp_signoffs.py - generate baseline CP1/CP2/visual_inspection signoff
artifacts from the live model. Analyst then customizes.

Per defense-in-depth L7 (audit_cp_signoffs.py gate). The three artifacts a ticker
needs:
  - <TICKER>_cp1_signoff.md   - sector classification + KPI selection + Canalyst maps
  - <TICKER>_cp2_signoff.md   - forecast curves + DCF + Scenarios sign-off
  - <TICKER>_visual_inspection_log.md - per-tab observed values + anomalies

This script READS the live model + config + audit outputs + emits structured
baseline drafts with REAL cell values populated. Analyst edits prose sections
+ adds anomaly notes.

Usage: python render_cp_signoffs.py <TICKER>
"""
from __future__ import annotations

import argparse
import importlib
import sys
from datetime import datetime
from pathlib import Path

import openpyxl

REPO = Path(__file__).resolve().parent


def render(ticker: str) -> dict:
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    wb_path = Path(str(cfg.identity.output_path))
    wb = openpyxl.load_workbook(wb_path, data_only=True)

    sector = cfg.identity.sector
    archetype = getattr(cfg.guidance, 'archetype', 'TBD') if hasattr(cfg, 'guidance') else 'TBD'
    today = datetime.now().strftime('%Y-%m-%d')

    # Read latest hist values from Model tab. Find latest hist col (last col with
    # non-empty period label + no 'E' marker).
    ws_m = wb['Model']
    latest_hist_col = None
    for c in range(50, 10, -1):
        v = ws_m.cell(3, c).value
        if v and isinstance(v, str) and 'E' not in v:
            latest_hist_col = c
            break

    cells_read = {}
    for r, label in [(10, 'Revenue'), (29, 'Gross profit'), (70, 'Adj EBITDA'),
                      (91, 'Adj EBIT'), (125, 'Adj NI'), (197, 'FCF incl SBC'),
                      (242, 'GAAP Op Income'), (249, 'GAAP NI')]:
        if latest_hist_col:
            v = ws_m.cell(r, latest_hist_col).value
            cells_read[label] = (r, v)

    # CP1 signoff
    cp1 = f"""# {ticker} CP1 Sign-off (BuildTabPlan + Sector + KPIs review)

**Date**: {today}
**Analyst**: Claude / Sid
**Workbook**: {wb_path.name}
**Stage**: post Stage 2 (BuildTabPlan rendered)

## Sector classification (verified)

- Sector: {sector}
- Build tab dispatcher: build_{sector.lower().replace(' ', '_').replace('-', '_')}_build_tab() per sector_kpis/
- Build tab sections rendered: (ANALYST FILLS — list which sections actually render per Stage 2 trace)

## KPI selection (verified)

(ANALYST FILLS — list the actual KPI inputs used for revenue build, e.g. for SaaS:
Build r7 Customer count, Build r13 ARPU LTM. For Consumer: brand/channel/geographic segments.
Cite the canalyst_row source for each.)

## Build tab assumption rows reviewed (red font convention)

Run `audit_build_tab_structure.py {ticker}` and confirm PASS. Reads on:
- Forecast input cells RED font (#C00000)
- Computation cells BLACK font
- No inline literal rates in formulas

## Canalyst row maps reviewed

Run `python stage1b_value_match.py {ticker} --reported <reported.json>` for value-match
verification. Recall + divergences in `{ticker}_stage1b_check.json` + `{ticker}_reported_structure.json`.

## CP1 verdict: PENDING / APPROVED / REJECTED

(ANALYST DECIDES — only APPROVED if all four sections above verified clean.)
"""

    # CP2 signoff
    rev = cells_read.get('Revenue', (None, 'N/A'))[1]
    ebitda = cells_read.get('Adj EBITDA', (None, 'N/A'))[1]
    ni = cells_read.get('Adj NI', (None, 'N/A'))[1]
    fcf = cells_read.get('FCF incl SBC', (None, 'N/A'))[1]
    rev_str = f'{rev:,.1f}M' if isinstance(rev, (int, float)) else 'N/A'
    ebitda_str = f'{ebitda:,.1f}M' if isinstance(ebitda, (int, float)) else 'N/A'
    ni_str = f'{ni:,.1f}M' if isinstance(ni, (int, float)) else 'N/A'
    fcf_str = f'{fcf:,.1f}M' if isinstance(fcf, (int, float)) else 'N/A'

    cp2 = f"""# {ticker} CP2 Sign-off (Forecast curves + DCF + Scenarios review)

**Date**: {today}
**Analyst**: Claude / Sid
**Workbook**: {wb_path.name}
**Stage**: post Stage 5 (forecast curves drafted)

## Latest hist cell evidence (auto-rendered from live model)

- Model r10 Revenue (latest hist): ${rev_str}
- Model r70 Adj EBITDA: ${ebitda_str}
- Model r125 Adj NI: ${ni_str}
- Model r197 FCF incl SBC: ${fcf_str}

## Revenue trajectory (verified against archetype)

- Archetype: {archetype}
- Half-beat target (per ARCHETYPE_DEFAULT_HALF_BEAT): (ANALYST cites half-beat bps for revenue + margin)
- Model Base FY+1 revenue vs cons: (ANALYST CITES delta % from `audit_va_consensus_delta` output)

## Margin trajectory (verified)

(ANALYST FILLS — cite specific FY-by-FY margin curve from config.build + verify each year against cons or hist actual)

## DCF inputs (verified from config)

- risk_free_rate: {getattr(cfg, 'dcf', None).risk_free_rate if hasattr(cfg, 'dcf') and cfg.dcf else 'N/A'}
- beta: {getattr(cfg, 'dcf', None).beta if hasattr(cfg, 'dcf') and cfg.dcf else 'N/A'}
- terminal_fcf_margin: {getattr(cfg, 'dcf', None).terminal_fcf_margin if hasattr(cfg, 'dcf') and cfg.dcf else 'N/A'}
- exit_multiple_weight: {getattr(cfg.dcf, 'exit_multiple_weight', None) if hasattr(cfg, 'dcf') else 'N/A'}

## Scenarios (verified)

- Bull/Base/Bear populated in `config.scenarios`
- Run `audit_dcf_scenarios.py {ticker}` to verify SA-pert + SE-tv-method PASS

## CP2 verdict: PENDING / APPROVED / REJECTED

(ANALYST DECIDES.)
"""

    # Visual inspection log
    visual = f"""# {ticker} Visual Inspection Log

**Date**: {today}
**Analyst**: Claude / Sid
**Workbook**: {wb_path.name}
**Stage**: post Stage 6 (workbook built), pre Stage 7 critique

## Cell evidence (auto-rendered — analyst verifies)

| Model row | Label | Latest hist value |
|---|---|---|
"""
    for label, (row, val) in cells_read.items():
        val_str = f'${val:,.1f}M' if isinstance(val, (int, float)) else str(val)
        visual += f"| r{row} | {label} | {val_str} |\n"

    visual += f"""

## Tabs reviewed (analyst checks each, ADD anomalies)

- Model tab: (ANALYST CHECKS — open + verify cell formats + no #REF + r232 forecast formula references Build)
- Build tab: (ANALYST CHECKS — assumption rows red, computation black, no inline rates)
- DCF tab: (ANALYST CHECKS — WACC plausible, terminal method correct)
- Scenarios tab: (ANALYST CHECKS — Bull/Base/Bear differentiate, DCF Base ties DCF tab)
- Summary tab: (ANALYST CHECKS — mkt cap, EV, P/E, EV/Sales populated, no errors)
- Comps tab (if enabled): (ANALYST CHECKS — peers populated, focal ties Summary)
- Methodology tab (workbook): (ANALYST CHECKS — current archetype label, no stale numbers)

## Anomalies / flags

(ANALYST LISTS — any visible quirks, e.g. blank cells in forecast cols, formatting inconsistencies, unexpected colors)

## Visual inspection verdict: PENDING / CLEAN / FLAGGED

(ANALYST DECIDES — CLEAN if no anomalies + audit dashboard shows READY.)
"""
    return {
        'cp1': cp1,
        'cp2': cp2,
        'visual_inspection_log': visual,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    ap.add_argument('--overwrite', action='store_true', help='Overwrite existing signoff files')
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.path.insert(0, str(REPO))
    artifacts = render(args.ticker)
    cfg_mod = importlib.import_module(f'{args.ticker.lower()}_config')
    out_dir = Path(str(cfg_mod.CONFIG.identity.output_path)).parent
    for kind, content in artifacts.items():
        path = out_dir / f'{args.ticker}_{kind}_signoff.md' if kind in ('cp1', 'cp2') else \
                out_dir / f'{args.ticker}_visual_inspection_log.md'
        if path.exists() and not args.overwrite:
            print(f'[skip] {path.name} exists. Use --overwrite to replace.')
        else:
            path.write_text(content, encoding='utf-8')
            print(f'[wrote] {path.name}')
    print(f'\nAnalyst next: review + customize the rendered baseline + complete the PENDING sections.')


if __name__ == '__main__':
    main()

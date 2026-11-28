"""audit_consensus_coverage.py — consensus values must not extend BEYOND the real coverage horizon
dressed as consensus.

WHY (LIME 2026-06-26): JPM's single-house note covers FY26-29 only, but the config carried FY30/31
consensus values (revenue/EBITDA/FCF) EXTRAPOLATED from the FY29 endpoint + the mgmt LT margin targets
and stored inside `CONSENSUS.values` as if they were consensus. The model was then "validated" against
those fabricated FY30/31 cons (model FY30 FCF vs extrapolated-cons FY30 FCF — circular). No existing
gate checked whether a consensus PERIOD is within the actual coverage horizon — only that the numbers
were internally consistent (audit_cons_quality) or that the model matched them (va_delta). This gate
checks the COVERAGE.

A model MUST forecast beyond cons coverage (the DCF exit year, terminal glide) — that is normal and
fine. What is NOT fine is calling that extension "consensus" and anchoring/validating against it.

RULE:
  - CONFIG.consensus.coverage_through = the LAST annual col letter with REAL consensus (e.g. 'BM'=FY29).
  - Any cons value for a period whose fiscal YEAR is AFTER the coverage year is BEYOND coverage:
      * FAIL if not listed in CONFIG.consensus.extrapolated_cols (it is masquerading as consensus).
      * If it is in extrapolated_cols it is acknowledged (anchor/divergence audits exclude it).
  - If coverage_through is NOT declared but the consensus is plainly LIMITED (single-house / pre-IPO /
    annual-only / 'only coverage' language) AND cons extends to far years -> WARN (declare coverage).
  - Real VA / multi-broker long-horizon coverage (no limited-coverage language) -> PASS (cons IS
    covered through the horizon; declaring coverage_through is optional).

Usage: python audit_consensus_coverage.py <TICKER>
"""
from __future__ import annotations

import importlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string

REPO = Path(__file__).resolve().parent

_LIMITED_RE = re.compile(r'single-house|only coverage|pre-ipo|annual-only|annual only|FY\d{2}-\d{2}\b|extrapolat|beyond.*horizon', re.I)


def _col_year(ws, col_letter):
    """Fiscal year (int) for an annual/quarterly column, from its row-3 evaluated label."""
    try:
        c = column_index_from_string(col_letter)
    except Exception:
        return None
    v = ws.cell(3, c).value
    if not isinstance(v, str):
        return None
    m = re.search(r'(\d{4})', v)
    return int(m.group(1)) if m else None


def audit(ticker: str) -> int:
    ticker = ticker.upper()
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    cons = cfg.consensus
    wb_path = Path(str(cfg.identity.output_path))

    coverage_through = getattr(cons, 'coverage_through', None)
    extrapolated = set(getattr(cons, 'extrapolated_cols', None) or set())
    values = dict(getattr(cons, 'values', {}) or {})

    # limited-coverage signal from the consensus notes
    notes = ' '.join(str(getattr(cons, a, '') or '') for a in
                     ('broker_panel_note', 'quarterly_not_available', 'snapshot_date'))
    notes += ' ' + ' '.join(str(x) for x in (getattr(cons, 'schedules', None) or []))
    limited = bool(_LIMITED_RE.search(notes))

    fails, warns, oks, infos = [], [], [], []

    # evaluated period labels (row 3 is a formula -> need data_only)
    ws = None
    if wb_path.exists():
        try:
            ws = openpyxl.load_workbook(wb_path, data_only=True)['Model']
        except Exception:
            ws = None

    if not values:
        oks.append({'note': 'no consensus values (waived / pre-IPO with empty cons) — coverage N/A'})
    elif coverage_through and ws is not None:
        cov_year = _col_year(ws, coverage_through)
        infos.append({'coverage_through': coverage_through, 'coverage_year': cov_year,
                      'limited_coverage_note': limited})
        if cov_year is None:
            warns.append({'why': f"coverage_through='{coverage_through}' but its period year could not be "
                                 f"resolved from the workbook row-3 labels — verify the col letter."})
        else:
            beyond = {}
            for (metric, col) in values:
                yr = _col_year(ws, str(col))
                if yr is not None and yr > cov_year and str(col) not in extrapolated:
                    beyond.setdefault(str(col), {'year': yr, 'metrics': []})['metrics'].append(metric)
            for col, d in sorted(beyond.items()):
                fails.append({
                    'col': col, 'year': d['year'], 'metrics': d['metrics'],
                    'why': (f"consensus values exist for {col} (FY{d['year']}) which is BEYOND the declared "
                            f"coverage_through={coverage_through} (FY{cov_year}). These are EXTRAPOLATED, not "
                            f"real consensus — the base must not anchor to them and the divergence audit must "
                            f"not compare against them (circular)."),
                    'fix': (f"REMOVE the beyond-coverage cons values, OR add '{col}' to "
                            f"CONFIG.consensus.extrapolated_cols to acknowledge it (the anchor/divergence "
                            f"audits will then exclude it). The MODEL's FY{d['year']} forecast stays as its "
                            f"own driver-based extension."),
                })
            if not beyond:
                oks.append({'note': f'all consensus periods within coverage_through={coverage_through} '
                                    f'(FY{cov_year}); extrapolated_cols={sorted(extrapolated) or "none"}'})
    elif limited:
        # limited coverage but no horizon declared -> can't verify; nudge
        warns.append({'why': "consensus notes indicate LIMITED coverage (single-house / pre-IPO / "
                             "annual-only / extrapolated) but CONFIG.consensus.coverage_through is NOT "
                             "declared — cannot verify that far-out cons periods are within real coverage.",
                      'fix': "Declare coverage_through (last real-cons annual col); the gate will then "
                             "FAIL any extrapolated-beyond-coverage cons unless flagged."})
    else:
        oks.append({'note': 'coverage_through not declared and no limited-coverage signal — assumed full '
                            '(real VA / multi-broker long-horizon). Declare coverage_through if not.'})

    pass_status = 'PASS' if not fails else 'FAIL'
    print('=' * 90)
    print(f'CONSENSUS COVERAGE GATE - {ticker}')
    print('=' * 90)
    for i in infos:
        print(f"  [info] {i}")
    for o in oks:
        print(f"  [OK]   {o.get('note')}")
    for w in warns:
        print(f"  [WARN] {w.get('why','')[:100]}")
    for f in fails:
        print(f"  [FAIL] {f['col']} FY{f['year']} {f['metrics']} -- {f['why'][:80]}")
    print(f"\nSUMMARY: {pass_status} | {len(fails)} FAIL | {len(warns)} WARN | {len(oks)} OK")

    check = {'ticker': ticker, 'audit': 'consensus_coverage', 'gate_type': 'cons_coverage_horizon',
             'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), 'pass_status': pass_status,
             'counts': {'fails': len(fails), 'warns': len(warns), 'oks': len(oks)},
             'fails': fails, 'warns': warns, 'oks': oks, 'infos': infos,
             'guidance': ('PASS - no consensus value extends beyond the declared real coverage horizon.'
                          if pass_status == 'PASS' else
                          'FAIL - consensus values exist beyond the real coverage horizon (extrapolated '
                          'numbers masquerading as consensus). Remove them or flag extrapolated_cols; the '
                          'model forecasts those periods on its own drivers, not against a fake cons.')}
    (wb_path.parent / f'{ticker}_consensus_coverage_check.json').write_text(
        json.dumps(check, indent=2, default=str), encoding='utf-8')
    print(f"[consensus_coverage_check] pass_status={pass_status}")
    return 0 if pass_status == 'PASS' else 1


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_consensus_coverage.py <TICKER>")
        sys.exit(2)
    sys.exit(audit(sys.argv[1].upper()))


if __name__ == '__main__':
    main()

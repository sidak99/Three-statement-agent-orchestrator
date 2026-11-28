"""audit_dashboard.py - per-ticker consolidated audit pass/fail scoreboard.

Reads the *_check.json artifacts emitted by each audit + emits a single
<TICKER>_audit_dashboard.json with PASS/FAIL/WARN per audit + overall status.

Catches the "audit stack is too sprawling to scan visually" problem. Single
JSON gives end-of-build visibility for the orchestrator without re-running audits.

Usage:
    python audit_dashboard.py <TICKER>            # build dashboard from existing JSONs
    python audit_dashboard.py <TICKER> --rerun    # also re-run each audit first

Output: <TICKER>_audit_dashboard.json with structure:
    {
      "ticker": "NVDA",
      "generated_at": "...",
      "audits": {
        "<audit_name>": {
          "pass_status": "PASS" | "FAIL" | "MISSING",
          "any_warn": bool,
          "fails_count": int,
          "warns_count": int,
          "json_path": "...",
          "guidance": "..."
        }
      },
      "summary": {
        "total_audits": N,
        "passed": N,
        "failed": N,
        "missing_artifacts": N,
        "overall_status": "READY" | "BLOCKED"
      }
    }
"""
from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from project_paths import EVIDENCE_DIR

REPO = Path(__file__).resolve().parent

# Audit → check.json filename mapping. Keep in sync with audit_*.py output paths.
AUDITS = [
    # (audit_script_name, check_json_filename_pattern)
    ('audit_build_tab_structure',      '{T}_build_structure_check.json'),
    ('audit_cons_basis_alignment',     '{T}_cons_basis_check.json'),
    ('audit_config_comment_drift',     '{T}_config_comment_drift_check.json'),
    ('audit_segment_cross_consistency', '{T}_segment_cross_check.json'),
    # Phase G3 (2026-05-30): multi-methodology revenue cross-check (alternative-method
    # divergence vs Model r10). Consumer-brand sector implemented; other sectors stub.
    ('audit_revenue_cross_check',      '{T}_revenue_cross_check.json'),
    ('audit_scenarios_dcf_tie',        '{T}_scenarios_dcf_tie_check.json'),
    ('audit_comps_tab',                '{T}_comps_tab_check.json'),
    ('audit_config_sanity',            '{T}_config_sanity_check.json'),
    ('audit_methodology_tab',          '{T}_methodology_tab_check.json'),
    ('audit_pasted_financials_integrity', '{T}_pasted_financials_check.json'),
    ('audit_comps_summary_tie',        '{T}_comps_summary_tie_check.json'),
    ('audit_cp_signoffs',              '{T}_cp_signoffs_check.json'),
    ('audit_build_script_selftest',    '{T}_build_selftest_check.json'),
    # Stage check.json (from C.5.2 M4 inline gates)
    ('stage1b_value_match',            '{T}_stage1b_check.json'),
    ('stage2_build_tab_design',        '{T}_stage2_check.json'),
    ('stage3_guidance',                '{T}_stage3_check.json'),
    ('audit_data_coverage',            '{T}_stage4_check.json'),
    ('stage5_forecast_curves',         '{T}_stage5_check.json'),
    ('audit_model_comprehensive',      '{T}_stage6_check.json'),
    # 2026-06-01 (gap A/F): cons-delta MUST be in the dashboard gate — previously omitted, which let
    # a va_delta FAIL (e.g. EBAY FCF hist) slip past a READY verdict. Aligns dashboard with produce_validation_evidence.
    ('audit_va_consensus_delta',       '{T}_va_delta_check.json'),
    # 2026-06-01 (gap C/D): accept-discipline — every material accepted_hist_period_range must be
    # $-quantified + named (not a vague rationalization); blocks the "rationalized FAIL" vector.
    ('audit_accept_discipline',        '{T}_accept_discipline_check.json'),
    # 2026-06-01: cons-quality — consensus data must be internally consistent (quarterly sums to
    # annual) before va_delta is trusted. Caught GTLB's broken FY2027 quarterly cons (half the annual).
    ('audit_cons_quality',             '{T}_cons_quality_check.json'),
    # 2026-06-01: hist NON-GAAP reconciliation — ties model Adj EBITDA/EBIT/NI/EPS to company-reported
    # (press releases). The missing non-GAAP analog of E1-E4; caught the EBAY zero-finance Adj-EPS +6.2%.
    ('audit_hist_nongaap_reconciliation', '{T}_hist_nongaap_recon_check.json'),
    # 2026-06-01: Stage-1b P&L mapping completeness — names the missing/mis-mapped opex line.
    ('audit_pnl_mapping_completeness',    '{T}_pnl_completeness_check.json'),
]


def build_dashboard(ticker: str, rerun: bool = False) -> dict:
    cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    cfg = cfg_mod.CONFIG
    models_dir = Path(str(cfg.identity.output_path)).parent

    audits_summary = {}
    n_passed = 0
    n_failed = 0
    n_missing = 0
    n_warn = 0

    for audit_name, json_pattern in AUDITS:
        json_path = models_dir / json_pattern.format(T=ticker)
        if rerun:
            # Re-run the audit (best effort — some have different CLI)
            try:
                subprocess.run([sys.executable, f'{audit_name}.py', ticker],
                                cwd=str(REPO), capture_output=True, timeout=120)
            except Exception:
                pass
        if not json_path.exists():
            audits_summary[audit_name] = {
                'pass_status': 'MISSING',
                'json_path': str(json_path),
                'guidance': 'Audit has not been run for this ticker yet.',
            }
            n_missing += 1
            continue
        try:
            doc = json.loads(json_path.read_text(encoding='utf-8'))
            status = doc.get('pass_status', '?')
            warn = doc.get('any_warn', False)
            counts = doc.get('counts', {})
            fails_count = counts.get('fails', counts.get('fail', 0))
            warns_count = counts.get('warns', counts.get('warn', 0))
            audits_summary[audit_name] = {
                'pass_status': status,
                'any_warn': warn,
                'fails_count': fails_count,
                'warns_count': warns_count,
                'json_path': str(json_path),
                'guidance': doc.get('guidance', '')[:200],
            }
            if status == 'PASS':
                n_passed += 1
                if warn or warns_count > 0:
                    n_warn += 1
            else:
                n_failed += 1
        except Exception as e:
            audits_summary[audit_name] = {
                'pass_status': 'PARSE_ERROR',
                'error': str(e),
                'json_path': str(json_path),
            }
            n_missing += 1

    overall = 'READY' if n_failed == 0 and n_missing == 0 else 'BLOCKED' if n_failed > 0 else 'INCOMPLETE'

    # 2026-06-01: the dashboard's audit list is a SUBSET of validate_ticker's full stack (12 audits —
    # archetype_forecast_consistency, fundamental_coherence, etc. — run in validate_ticker but not
    # here). "Dashboard READY" therefore never meant "fully validated", which is exactly how the
    # siblings (GTLB/BIRK/HUBS) were "cleared" with ungated va_delta FAILs. Systematic fix: READY now
    # ALSO requires a fresh `validation_evidence.json` PASS (the producer runs the FULL validate_ticker
    # + comprehensive + va_delta stack). No evidence -> NOT READY, regardless of the subset passing.
    evidence_status = 'absent'
    try:
        ev_path = EVIDENCE_DIR / f'{ticker}_validation_evidence.json'
        cfg_py = REPO / 'config_examples' / f'{ticker.lower()}_config.py'
        if ev_path.exists():
            ev = json.loads(ev_path.read_text(encoding='utf-8'))
            _hf = ev.get('hard_fails', 1)
            if _hf is None:
                _hf = 1
            ev_pass = (ev.get('pass_status') == 'PASS') and (int(_hf) == 0)
            ev_fresh = (not cfg_py.exists()) or ev_path.stat().st_mtime >= cfg_py.stat().st_mtime
            evidence_status = 'PASS+fresh' if (ev_pass and ev_fresh) else ('PASS-but-stale' if ev_pass else f"pass_status={ev.get('pass_status')}")
    except Exception as _e:
        evidence_status = f'error:{_e}'
    if overall == 'READY' and evidence_status != 'PASS+fresh':
        overall = 'INCOMPLETE'  # subset green but no fresh evidence -> not fully validated

    return {
        'ticker': ticker,
        'generated_at': datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'audits': audits_summary,
        'summary': {
            'total_audits': len(AUDITS),
            'passed': n_passed,
            'failed': n_failed,
            'missing_artifacts': n_missing,
            'with_warns': n_warn,
            'validation_evidence': evidence_status,
            'overall_status': overall,
        },
    }


def _print_scoreboard(rows):
    """Multi-ticker compact scoreboard. Each row is (ticker, pass, fail, miss, status)."""
    print(f"\n{'Ticker':<8} {'Pass':>4} {'Fail':>4} {'Miss':>4}  Status")
    print(f"{'-' * 8} {'-' * 4} {'-' * 4} {'-' * 4}  {'-' * 12}")
    for t, p, f, m, st in rows:
        print(f"{t:<8} {p:>4} {f:>4} {m:>4}  {st}")
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper, nargs='+',
                    help='One or more tickers (space-separated). Use "ALL" for the standard 10-ticker tracked set.')
    ap.add_argument('--rerun', action='store_true', help='Re-run each audit before building dashboard')
    args = ap.parse_args()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.path.insert(0, str(REPO))

    # 2026-05-29 evening: multi-ticker mode. ALL = tracked set.
    TRACKED = ['HUBS', 'NVDA', 'MNDY', 'ETSY', 'KTB', 'WWW', 'SPOT', 'PUIG', 'BIRK', 'ONON']
    tickers = TRACKED if (len(args.ticker) == 1 and args.ticker[0] == 'ALL') else args.ticker

    if len(tickers) == 1:
        # Single-ticker mode — preserve existing verbose output
        t = tickers[0]
        dashboard = build_dashboard(t, rerun=args.rerun)
        cfg_mod = importlib.import_module(f'{t.lower()}_config')
        out_dir = Path(str(cfg_mod.CONFIG.identity.output_path)).parent
        out_path = out_dir / f'{t}_audit_dashboard.json'
        out_path.write_text(json.dumps(dashboard, indent=2, default=str), encoding='utf-8')
        print(f"\nAudit Dashboard - {t}")
        print(f"{'=' * 70}")
        s = dashboard['summary']
        print(f"  Total audits: {s['total_audits']}")
        print(f"  Passed:       {s['passed']} (incl. {s['with_warns']} with WARNs)")
        print(f"  Failed:       {s['failed']}")
        print(f"  Missing:      {s['missing_artifacts']}")
        print(f"  Overall:      {s['overall_status']}")
        print(f"{'=' * 70}\n")
        print("Per-audit status:")
        for audit, info in dashboard['audits'].items():
            st = info.get('pass_status', '?')
            wf = info.get('warns_count', 0)
            ff = info.get('fails_count', 0)
            marker = 'PASS' if st == 'PASS' else st
            print(f"  [{marker:<7}] {audit:<35s}  fails={ff} warns={wf}")
        print(f"\n[dashboard] Wrote {out_path}")
        return 0 if dashboard['summary']['overall_status'] == 'READY' else 1

    # Multi-ticker scoreboard mode
    rows = []
    for t in tickers:
        try:
            d = build_dashboard(t, rerun=args.rerun)
            cfg_mod = importlib.import_module(f'{t.lower()}_config')
            out_dir = Path(str(cfg_mod.CONFIG.identity.output_path)).parent
            out_path = out_dir / f'{t}_audit_dashboard.json'
            out_path.write_text(json.dumps(d, indent=2, default=str), encoding='utf-8')
            s = d['summary']
            rows.append((t, s['passed'], s['failed'], s['missing_artifacts'], s['overall_status']))
        except Exception as e:
            rows.append((t, 0, 0, 0, f'ERR: {e!s:.20}'))
    _print_scoreboard(rows)
    return 0 if all(r[2] == 0 and r[3] == 0 for r in rows) else 1


if __name__ == '__main__':
    sys.exit(main())

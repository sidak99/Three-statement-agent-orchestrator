"""assumption_redteam.py — trigger + compact-context engine for the assumption red-team.

Design (Sid 2026-06-08, spec in templates/assumption_redteam_prompt.md): a TRIGGER-GATED, ADVISORY
adversarial pass that challenges the IMPLICIT assumptions a build makes — the open-ended "what
real-world dynamics is this forecast extrapolating past?" that mechanical gates can't catch. This
script does the cheap, deterministic part:

  1. Decide whether the red-team should FIRE for a stage (reads existing audit artifacts + config).
     Clean, in-line builds with nothing flagged -> SKIP (the agent is never spawned -> ~zero cost).
  2. If triggered, assemble a COMPACT context bundle (config forecast curves + a hist-trend summary
     from the model + stored consensus + the audit WARN/FAIL summary) and write it to
     {TICKER}_assumption_redteam_context.json — NOT the whole workbook.

The main agent then spawns a Sonnet red-team agent with templates/assumption_redteam_prompt.md + this
context, and saves the structured findings to {TICKER}_assumption_redteam.json. validate_ticker reads
that artifact and WARNs (advisory) if any disposition is still PENDING — it does NOT block (mechanical
gates remain the hard blockers; cf. feedback_critique_is_soft_gate_mechanical_is_primary).

Usage:
  python assumption_redteam.py <TICKER> --stage 5      # forecast-driver assumptions
  python assumption_redteam.py <TICKER> --stage 1b     # data/axis/basis assumptions
Exit 0 always (advisory). Prints "TRIGGERED" + signals, or "SKIP".
"""
import sys
import json
import argparse
import importlib
import statistics
import subprocess
from pathlib import Path

import openpyxl
from openpyxl.utils import column_index_from_string as _ci

REPO = Path(__file__).resolve().parent

# WC + below-the-line driver rows (template-standard) for the hist-trend summary.
# (label, numerator row, denominator row or None, kind)  kind: 'days'|'pct'|'level'
_TREND_ROWS = [
    ('inventory_days', 263, 24, 'days'),
    ('ar_days',        262, 10, 'days'),
    ('ap_days',        275, 24, 'days'),
    ('accrued_days',   276, 10, 'days'),
    ('prepaid_pct',    264, 10, 'pct'),
    ('net_finance',    243, None, 'level'),
    ('gross_margin',    29, 10, 'pct'),
    ('adj_ebitda_mgn',  70, 10, 'pct'),
    ('etr',            247, 246, 'pct'),
]


def _load_cfg(ticker):
    sys.path.insert(0, str(REPO / 'config_examples'))
    return importlib.import_module(f'{ticker.lower()}_config').CONFIG


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8', errors='replace'))
    except Exception:
        return None


def _run_audit_summary(script, ticker):
    """Run an audit, return (n_fail, n_warn) parsed from its SUMMARY line (or None if absent)."""
    p = REPO / f'{script}.py'
    if not p.exists():
        return None
    try:
        r = subprocess.run(['python', f'{script}.py', ticker], capture_output=True, text=True,
                            cwd=str(REPO), timeout=120)
        import re
        out = r.stdout
        nf = re.search(r'(\d+)\s*FAIL', out)
        nw = re.search(r'(\d+)\s*WARN', out)
        return (int(nf.group(1)) if nf else 0, int(nw.group(1)) if nw else 0)
    except Exception:
        return None


def _hist_trend(ws, hist_cols):
    """Compact hist-trend summary: last 8 quarters per driver -> mean/median/latest/min/max + seasonality."""
    def num(r, c):
        v = ws.cell(row=r, column=c).value
        return v if isinstance(v, (int, float)) else None
    out = {}
    cols = hist_cols[-8:]
    for label, nr, dr, kind in _TREND_ROWS:
        vals = []
        for c in cols:
            n = num(nr, c)
            if n is None:
                continue
            if dr is None:
                vals.append(round(n, 2))
            else:
                d = num(dr, c)
                if not d:
                    continue
                vals.append(round(n / d * (91.0 if kind == 'days' else 1.0), 4 if kind == 'pct' else 1))
        if len(vals) < 3:
            continue
        med = statistics.median(vals)
        out[label] = {
            'last8': vals, 'mean': round(statistics.fmean(vals), 4), 'median': round(med, 4),
            'latest': vals[-1], 'min': min(vals), 'max': max(vals),
            'latest_vs_median_pct': round((vals[-1] - med) / med, 3) if med else None,
            'seasonal_ratio': round(max(vals) / min(vals), 2) if min(vals) > 0 else None,
        }
    return out


def _config_curves(cfg):
    """The forecast driver dicts (compact — first 6 forecast values each)."""
    b = cfg.build
    curves = {}
    for attr in ['cogs_pct_of_rev', 'ga_pct_of_rev', 'da_pct_of_rev', 'capex_pct_of_rev',
                 'effective_tax_rate', 'ar_days', 'ap_days', 'accrued_days', 'inventory_days',
                 'prepaid_pct_of_rev', 'sbc_pct_of_rev']:
        d = getattr(b, attr, None)
        if isinstance(d, dict) and d:
            vals = list(d.values())
            curves[attr] = {'first6': vals[:6], 'flat': len(set(vals)) == 1, 'n': len(vals)}
    extras = {}
    for attr in ['debt_interest_rate', 'consolidated_drive_mode', 'fcf_basis',
                 'additional_nongaap_addback_canalyst_rows']:
        v = getattr(b, attr, None) if attr != 'fcf_basis' else getattr(cfg.consensus, 'fcf_basis', None)
        if v:
            extras[attr] = (len(v) if isinstance(v, (list, dict)) else v)
    return curves, extras


def build(ticker, stage):
    cfg = _load_cfg(ticker)
    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)
    ws = wb['Model']
    hist_cols, fcst_cols = [], []
    for c in range(2, ws.max_column + 1):
        h = ws.cell(row=3, column=c).value
        if not isinstance(h, str):
            continue
        hl = h.strip()
        if hl[:1] == 'Q' and ('-' in hl or (len(hl) > 1 and hl[1:2].isdigit())) and 'FY2' not in hl.replace(' ', ''):
            (fcst_cols if hl.endswith('E') else hist_cols).append(c)

    signals = []
    # ---- triggers ----
    if stage == '5':
        vad = _read_json(cfg.identity.output_path.parent / f'{ticker}_va_delta_check.json')
        if vad and (vad.get('pass_status') == 'FAIL' or vad.get('n_fail', vad.get('fails', 0))):
            signals.append(f"va_delta pass_status={vad.get('pass_status')} (model diverges from cons beyond band)")
        wc = _run_audit_summary('audit_wc_driver_trend', ticker)
        if wc and wc[1] > 0:
            signals.append(f"audit_wc_driver_trend {wc[1]} WARN (WC driver off-trend / spot-anchored)")
        for aud in ['audit_guidance_sanity', 'audit_cons_quality']:
            s = _run_audit_summary(aud, ticker)
            if s and (s[0] > 0 or s[1] > 0):
                signals.append(f"{aud} {s[0]} FAIL / {s[1]} WARN")
    elif stage == '1b':
        ta = cfg.time_axis
        if getattr(ta, 'pre_ipo_date', None):
            signals.append(f"pre_ipo_date={ta.pre_ipo_date} (IPO-transition artifacts in hist base)")
        for attr in ['one_time_bs_items', 'one_time_cf_items']:
            if getattr(cfg.build, attr, None):
                signals.append(f"{attr} set (corporate-event cash/BS items in the walk)")
        if getattr(cfg.dcf, 'bridge_adjustments', None):
            signals.append("dcf.bridge_adjustments set (deal closed after last BS date)")
        if not getattr(cfg.build, 'additional_nongaap_addback_canalyst_rows', None):
            signals.append("no additional_nongaap_addback_canalyst_rows — verify hist Adj EBITDA/EBIT tie REPORTED non-GAAP (not GAAP+D&A)")
        ta_act = _run_audit_summary('audit_time_axis_actuality', ticker)
        if ta_act and ta_act[0] > 0:
            signals.append(f"audit_time_axis_actuality {ta_act[0]} FAIL (axis stale / reported quarter as forecast)")
        # consensus basis recorded?
        sd = getattr(cfg.consensus, 'snapshot_date', None)
        note = (getattr(cfg.consensus, 'broker_panel_note', '') or '').lower()
        if 'median' not in note:
            signals.append("consensus not recorded as MEDIAN-verified (broker_panel_note lacks 'median') — divergence claims need a median-vs-mean check")

    curves, extras = _config_curves(cfg)
    context = {
        'ticker': ticker, 'stage': stage,
        'archetype': getattr(cfg.guidance, 'archetype', None),
        'sector': cfg.identity.sector,
        'triggered': bool(signals), 'trigger_signals': signals,
        'forecast_curves': curves, 'build_extras': extras,
        'hist_trend_last8': _hist_trend(ws, hist_cols),
        'stored_consensus': {f'{k[0]}|{k[1]}': v for k, v in (getattr(cfg.consensus, 'values', {}) or {}).items()},
        'consensus_snapshot': getattr(cfg.consensus, 'snapshot_date', None),
        'consensus_note': getattr(cfg.consensus, 'broker_panel_note', None),
        'guidance_archetype': getattr(cfg.guidance, 'archetype', None),
    }
    out_path = cfg.identity.output_path.parent / f'{ticker}_assumption_redteam_context.json'
    out_path.write_text(json.dumps(context, indent=2, default=str), encoding='utf-8')

    print(f"\n{'='*88}\nASSUMPTION RED-TEAM TRIGGER -- {ticker}  stage={stage}\n{'='*88}")
    if signals:
        print(f"  TRIGGERED ({len(signals)} signal(s)):")
        for s in signals:
            print(f"    * {s}")
        print(f"  Context written: {out_path.name}")
        print(f"  NEXT: spawn the Sonnet red-team agent (templates/assumption_redteam_prompt.md + this "
              f"context) -> save findings to {ticker}_assumption_redteam.json")
    else:
        print("  SKIP — no trigger signals (clean/in-line build); red-team agent not needed.")
        print(f"  Context written anyway (for audit trail): {out_path.name}")
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker')
    ap.add_argument('--stage', choices=['1b', '5'], default='5')
    a = ap.parse_args()
    sys.exit(build(a.ticker.upper(), a.stage))

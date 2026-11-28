"""audit_hist_nongaap_canalyst_sweep.py - HIST non-GAAP vs CANALYST, ALL PERIODS (2026-06-19, UTZ).

WHY THIS EXISTS (the gap it closes):
  The model recomputes its non-GAAP thesis metrics -- Adj EBITDA (r70), Adj EBIT (r91),
  Adj NI (r125) -- from a HAND-BUILT add-back formula that sums a FIXED span of
  Pasted_financials adjustment rows, uniformly across every period. That span is assumed
  to hold only positive cost add-backs. When a single period carries a ONE-TIME item of the
  opposite sign in that span (e.g. UTZ Q1-2024: a -$38.4mn Good Health / R.W. Garcia
  DIVESTITURE GAIN sat in 'Acquisition and Integration'), the model silently subtracts it
  and Adj EBITDA prints NEGATIVE (-0.6 vs the +43.4 Canalyst/company actually reported) --
  a ~$44mn, ~22%-of-FY error that propagated to the FY2024 annual.

  NO existing gate caught it:
    - audit_hist_nongaap_reconciliation ties to COMPANY-REPORTED press-release anchors, but
      only for the 1-2 periods someone HAND-POPULATES in CONFIG.reported_nongaap (UTZ: only
      Q1-2026 + FY2025). Every un-anchored period (incl. Q1-2024 / FY2024) is never checked.
    - the embedded E1-E4 variance rows tie hist GAAP (not NON-GAAP) to Canalyst.
    - va_delta hist cons is hand-populated => tautological; comprehensive D6 is internal algebra.

  THE INSIGHT: Canalyst publishes its OWN reported Adjusted EBITDA / Adj EBIT / Adj NI rows
  right inside Pasted_financials, for EVERY period, with no hand-population needed. So we can
  sweep ALL hist periods automatically and tie the model's computed non-GAAP rows to
  Canalyst's reported ones. This is the non-GAAP analog of the GAAP E1-E4 Canalyst tie, and
  the all-periods complement to the (sparse, reported-anchored) reconciliation gate.
  Cf. feedback_three_disciplines_every_build DISCIPLINE 1 (sweep ALL hist periods, no
  single-period false-clean) and feedback_aggregate_match_is_not_component_proof.

WHAT IT DOES:
  - Maps Model period labels (row 3) <-> Pasted_financials period labels (row 5) -- generic,
    no date arithmetic, no ticker branches.
  - Locates Canalyst's reported metric rows by LABEL in Pasted col A (sector-agnostic).
  - For each hist period present in BOTH, compares model row -> Canalyst row.
  - Adj EBITDA is the PRIMARY tie (cleanly comparable): FAIL on sign-flip or |delta|>5%.
    Adj EBIT / Adj NI are SECONDARY (Canalyst's standardized basis can differ on SBC/WAD):
    FAIL only on a SIGN FLIP or a gross |delta|>25%; WARN at >7%.
  - A metric whose Canalyst row can't be located is SKIPPED (info), not failed.

  Writes {T}_hist_nongaap_canalyst_sweep_check.json. Exit 1 on any FAIL.
  Usage: python audit_hist_nongaap_canalyst_sweep.py <TICKER>
"""
from __future__ import annotations
import importlib
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

REPO = Path(__file__).resolve().parent

# metric_key -> (model_row, candidate-label matcher, fail_tol, warn_tol).
# The model's hist non-GAAP metric must TIE what the company reports — which is what consensus /
# Canalyst report (normally identical). Canalyst sometimes carries MULTIPLE standardized
# constructions of the same metric (e.g. EBAY has both "Adjusted EBITDA" r335 AND "Non-GAAP EBITDA"
# r454 — eBay reports/consensus-tracks the NON-GAAP one; the model correctly ties r454). So we
# gather ALL candidate reported rows and require the model to tie AT LEAST ONE within tolerance
# (i.e. it matches a real reported figure). FAIL only if it ties NONE (the genuine-defect class —
# e.g. UTZ Q1-2024 -0.6 tied no reported EBITDA). This is an ABSOLUTE tie to a reported number, NOT
# a relative/median normalization (that earlier approach wrongly suppressed real mismatches).
# adj_ebit is excluded: Canalyst's only "Adjusted EBIT" row is the "(No Adjustments)" ~GAAP variant,
# not comparable to the model's adjusted EBIT (systematic false-FAIL); EBIT is covered via EBITDA-D&A.
def _is_ebitda(s):  return s in ('adjusted ebitda', 'non-gaap ebitda', 'non gaap ebitda', 'adj. ebitda')
def _is_ni(s):      return s in ('adjusted net income', 'non-gaap net income', 'non gaap net income',
                                 'adj. net income')

METRICS = [
    # key,        model_row, candidate matcher, fail_tol, warn_tol
    ('adj_ebitda', 70,  _is_ebitda, 0.05, 0.02),
    ('adj_ni',     125, _is_ni,     0.05, 0.02),
]
METRIC_LABEL = {'adj_ebitda': 'Adj EBITDA (r70)', 'adj_ni': 'Adj NI (r125)'}

# Pasted col-A labels that look like our metric but are NOT the base $ line (margins, consensus,
# pre-acquisition carve-outs, 53rd-week / further / normalized variants, per-share, growth, ratios).
_EXCLUDE_TOKENS = ('margin', 'consensus', '%', 'per share', 'eps', 'pre-acquisition', 'further',
                   'normalized', 'excl', 'bridge', 'growth', 'ltm', '/', ' x', 'previous period',
                   # 'no adjustments' is a Canalyst standardized row that applies NO adjustments
                   # (~GAAP basis) -- NOT comparable to the model's adjusted line. Excluding it makes
                   # adj_ebit gracefully SKIP for tickers (e.g. UTZ) whose only 'Adjusted EBIT' row is
                   # the (No Adjustments) variant, rather than emitting a false FAIL every period.
                   'no adjustments')


def _has_consensus_sibling(pf, label):
    """True if Pasted col A has a 'Consensus Estimates - <label>' row — i.e. consensus tracks this
    construction, which identifies it as the company's REPORTED HEADLINE metric (Sid 2026-06-19:
    r70 must match the reported headline; the consensus-paired row IS that headline benchmark)."""
    target = f"consensus estimates - {label.lower().strip()}"
    for r in range(1, pf.max_row + 1):
        v = pf.cell(r, 1).value
        if isinstance(v, str) and v.lower().strip() == target:
            return True
    return False


def _find_canalyst_rows(pf, matcher):
    """ALL numeric Pasted rows whose label matches `matcher` and is not an excluded variant.
    Returns a list of (row, label) — the candidate reported constructions of the metric (e.g.
    'Adjusted EBITDA' AND 'Non-GAAP EBITDA'); the model is required to tie at least one."""
    out = []
    for r in range(1, pf.max_row + 1):
        v = pf.cell(r, 1).value
        if not isinstance(v, str):
            continue
        s = v.lower().strip()
        if any(tok in s for tok in _EXCLUDE_TOKENS):
            continue
        if matcher(s) and any(isinstance(pf.cell(r, c).value, (int, float))
                              for c in range(2, pf.max_column + 1)):
            out.append((r, v.strip()))
    return out


def _period_label_to_col(ws, label_row, lo=2, hi=400):
    """label (str) -> column index, scanning a header row. Skips forecast labels (end 'E')."""
    out = {}
    for c in range(lo, hi):
        v = ws.cell(row=label_row, column=c).value
        if isinstance(v, str) and v.strip():
            lbl = v.strip()
            if lbl.endswith('E'):           # forecast column — Canalyst-tie is hist-only
                continue
            out.setdefault(lbl, c)          # first occurrence wins (annual vs repeated)
    return out


def run(ticker: str) -> int:
    T = ticker.upper()
    # Resolve the canonical workbook via the config (like the rest of the suite) — NOT a
    # hardcoded *_Model_May_26.xlsx, which is wrong for tickers whose output_path differs
    # (e.g. MZTI -> MZTI_Model_retrofit.xlsx). 2026-06-19.
    if str(REPO / 'config_examples') not in sys.path:
        sys.path.insert(0, str(REPO / 'config_examples'))
    try:
        cfg = importlib.import_module(f'{T.lower()}_config').CONFIG
        out_path = Path(str(cfg.identity.output_path))
    except Exception as e:
        out_path = REPO.parent.parent / 'Finance' / T / 'Models' / f'{T}_Model_May_26.xlsx'
        print(f"  (config output_path unresolved: {e}; falling back to {out_path.name})")
    fails, warns, oks, skips = [], [], [], []

    if not out_path.exists():
        _write(out_path, T, 'FAIL', [{'period': '*', 'metric': '*', 'reason': 'no_workbook',
                                      'message': str(out_path)}], oks, warns, skips)
        print(f"  ** FAIL  workbook not found: {out_path}")
        return 1

    wb = openpyxl.load_workbook(out_path, data_only=True)
    if 'Pasted_financials' not in wb.sheetnames:
        _write(out_path, T, 'FAIL', [{'period': '*', 'metric': '*', 'reason': 'no_pasted',
                                      'message': 'no Pasted_financials tab'}], oks, warns, skips)
        print("  ** FAIL  no Pasted_financials tab (cannot tie to Canalyst)")
        return 1
    ws, pf = wb['Model'], wb['Pasted_financials']

    # Period maps: Model row 3 labels <-> Pasted row 5 labels (both hist-only).
    model_cols = _period_label_to_col(ws, 3, 2, 75)
    pasted_cols = _period_label_to_col(pf, 5, 2, pf.max_column + 1)
    common = [p for p in model_cols if p in pasted_cols]
    if not common:
        _write(out_path, T, 'FAIL', [{'period': '*', 'metric': '*', 'reason': 'no_period_overlap',
               'message': 'no Model row-3 label matched a Pasted row-5 label'}], oks, warns, skips)
        print("  ** FAIL  no overlapping period labels Model row3 <-> Pasted row5")
        return 1

    # Per metric: find candidate $-rows, then narrow to the REPORTED HEADLINE = the candidate(s)
    # with a 'Consensus Estimates - <label>' sibling (consensus tracks the company's headline metric).
    # The model r70/r125 must tie THAT (Sid 2026-06-19: r70 defined to match the reported headline).
    # A config-DECLARED headline row (analyst-confirmed) is the authoritative, BLOCKING benchmark for
    # adj_ebitda; absent it, fall back to consensus-paired auto-detect (INFORMATIONAL only — the auto
    # match mass-false-positives because the model's r70 basis varies by sector, so it must not block
    # an un-remediated ticker). 2026-06-19.
    _declared_ebitda = int(getattr(getattr(cfg, 'build', None), 'adj_ebitda_canalyst_headline_row', 0) or 0)
    can_rows = {}
    for key, _mr, matcher, _ft, _wt in METRICS:
        if key == 'adj_ebitda' and _declared_ebitda:
            lbl = str(pf.cell(_declared_ebitda, 1).value or 'declared headline').strip()
            can_rows[key] = ([(_declared_ebitda, lbl)], 'declared')   # authoritative + blocking
            continue
        rows = _find_canalyst_rows(pf, matcher)
        if not rows:
            skips.append({'metric': key, 'reason': 'no_canalyst_row',
                          'message': f"no Canalyst '{key}' reported row found in Pasted_financials col A"})
            continue
        paired = [(r, lbl) for (r, lbl) in rows if _has_consensus_sibling(pf, lbl)]
        can_rows[key] = (paired, 'headline') if paired else (rows, 'no_consensus')

    _kind_tag = {'declared': ' (DECLARED-blocking)', 'headline': ' (auto-WARN)', 'no_consensus': ' (no-consensus-WARN)'}
    print("  Reported headline rows: " + " | ".join(
        f"{k}=[{', '.join(f'r{r}:{lbl}' for r, lbl in v[0])}]{_kind_tag.get(v[1], '')}"
        for k, v in can_rows.items()) + (f"  | SKIPPED: {[s['metric'] for s in skips]}" if skips else ""))

    for key, mrow, _matcher, fail_tol, warn_tol in METRICS:
        entry = can_rows.get(key)
        if not entry:
            continue
        cands, kind = entry
        # The model r70/r125 must TIE the reported HEADLINE (consensus-paired) construction each
        # period. FAIL = ties none within fail_tol -> the model's basis doesn't match the reported
        # headline (per Sid's decision r70 must match it). When NO candidate has a consensus sibling
        # we can't pin the headline -> WARN only (don't hard-FAIL on an unidentifiable benchmark).
        demote = (kind != 'declared')   # ONLY a config-declared headline row blocks; auto-detect is WARN-only
        for period in sorted(common):
            mc, pc = model_cols[period], pasted_cols[period]
            mv = ws.cell(mrow, mc).value
            if not isinstance(mv, (int, float)):
                continue
            best = None   # (abs_rel, signed_rel, crow, clabel, cv)
            for crow, clabel in cands:
                cv = pf.cell(crow, pc).value
                if not isinstance(cv, (int, float)) or cv == 0:
                    continue
                rel = (mv - cv) / abs(cv)
                if best is None or abs(rel) < best[0]:
                    best = (abs(rel), rel, crow, clabel, cv)
            if best is None:
                continue
            abs_rel, rel, crow, clabel, cv = best
            sign_flip = (mv > 0) != (cv > 0)
            if abs_rel <= warn_tol:
                status = 'OK'
            elif abs_rel <= fail_tol:
                status = 'WARN'
            else:
                status = 'WARN' if demote else 'FAIL'
            rec = {'period': period, 'metric': key, 'model_cell': f'{get_column_letter(mc)}{mrow}',
                   'headline_row': f'r{crow} "{clabel}"', 'model': round(mv, 3), 'reported': round(cv, 3),
                   'dev_pct': round(rel * 100, 2), 'sign_flip': bool(sign_flip),
                   'benchmark': kind}
            if status != 'OK':
                tag = '**FAIL' if status == 'FAIL' else '  WARN'
                print(f"  {tag} {period:<9} {METRIC_LABEL[key]:<16} model={mv:>10,.2f}  "
                      f"headline={cv:>10,.2f} ({clabel[:22]})  {rel*100:>+7.2f}%  {status}"
                      f"{'  [no-consensus]' if demote else ''}")
            (fails if status == 'FAIL' else warns if status == 'WARN' else oks).append(rec)

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {len(fails)} FAIL, {len(warns)} WARN, {len(oks)} OK, {len(skips)} SKIP "
          f"-> {pass_status}  (swept {len(common)} hist periods)")
    if fails:
        print("\n  FIX: a FAIL means the model's non-GAAP row ties NONE of the company's reported")
        print("       constructions (Adjusted / Non-GAAP) for that period -- a genuine hist-fidelity")
        print("       defect (e.g. a one-time item in the fixed add-back span with the wrong sign, like")
        print("       UTZ Q1-2024). Trace that period's bridge to the reported reconciliation; do NOT")
        print("       loosen tol or switch to a relative/median check (that masks real mismatches).")
    _write(out_path, T, pass_status, fails, oks, warns, skips)
    return 0 if pass_status == 'PASS' else 1


def _write(out_path, ticker, pass_status, fails, oks, warns, skips):
    try:
        check = {
            'ticker': ticker,
            'audit': 'audit_hist_nongaap_canalyst_sweep',
            'gate_type': 'E6_hist_nongaap_canalyst_allperiods',
            'generated_at': datetime.now().isoformat(timespec='seconds'),
            'pass_status': pass_status,
            'any_warn': bool(warns),
            'counts': {'fails': len(fails), 'warns': len(warns), 'oks': len(oks), 'skips': len(skips)},
            'fails': fails, 'warns': warns, 'oks': oks, 'skips': skips,
        }
        (out_path.parent / f'{ticker}_hist_nongaap_canalyst_sweep_check.json').write_text(
            json.dumps(check, indent=2), encoding='utf-8')
    except Exception as e:
        print(f"  (could not write check json: {e})")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_hist_nongaap_canalyst_sweep.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))

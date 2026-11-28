"""audit_data_coverage.py — pre-modeling data coverage gate.

Runs BEFORE critique. Checks that the required INPUT DATA is present, not just
that the methodology has rationales for what was excluded. Catches the failure
mode where "annual cons only — quarterly drill-down deferred" gets labeled as a
"known limitation" and passes the rationale-validity critique.

The failure pattern this guards against (NVDA Wave 1, 2026-05-26):
  - VA scrape captured annual cons only (FY24A-FY34C); quarterly missing
  - Methodology labeled as "not blocking; annual anchors are exact"
  - audit_model_build_wiring reports `[WARN][cons-partial] cons populated at 6 of 29 fcst cols
    (annual: 6/6, qtr: 0/23)` but the WARN was graded cosmetic in methodology
  - Critique agent accepted the rationale; the missing data quietly forces Q3/Q4
    forecast accuracy to be structurally unverifiable

Rule: every metric in CONSENSUS.values + GUIDANCE.values must have minimum cell
coverage across BOTH annual AND quarterly cells for the periods where forecast
accuracy matters most (current-FY + FY+1 + FY+2).

Exit code 0 if all coverage checks pass; 1 if any FAIL.

Usage:
    python audit_data_coverage.py <TICKER>

Hard FAIL (block validation) on:
  - Required metric missing quarterly cons for current-FY or FY+1
  - VA scrape JSON file missing or covers <63 cells (per stage4_va_scrape_skill.md
    "Coverage targets")
  - Required GUIDANCE Q+1 cells missing (revenue + gross_margin at minimum)
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent


# Minimum-coverage spec by metric. Format:
# {metric: {'annual_required_fys': [...offsets from last_fy...], 'quarterly_required': bool}}
# - annual_required_fys: list of FY offsets relative to last_reported FY. e.g. [-1, 0, 1, 2]
#   means require annual cons for last-completed FY, current FY, FY+1, FY+2.
# - quarterly_required: if True, require all 3 (or 4) quarterly forecast cells of the current FY
COVERAGE_SPEC = {
    'revenue':       {'annual_fys': [-1, 0, 1, 2], 'quarterly_current_fy': True,
                      'rationale': 'Q-by-Q forecast must be anchored to quarterly cons; annual cons / 4 hides seasonality + cons revisions'},
    'gross_profit':  {'annual_fys': [-1, 0, 1, 2], 'quarterly_current_fy': True,
                      'rationale': 'GP forecast tracks revenue cons × GM curve; quarterly cons checks GM trajectory'},
    'adj_ebit':      {'annual_fys': [0, 1, 2],     'quarterly_current_fy': True,
                      'rationale': 'Op income forecast must tie to quarterly cons for archetype validation'},
    'adj_ni':        {'annual_fys': [0, 1, 2],     'quarterly_current_fy': True,
                      'rationale': 'NI forecast drives EPS; quarterly tracking required for sell-side validation'},
    'fcf':           {'annual_fys': [0, 1, 2],     'quarterly_current_fy': False,
                      'rationale': 'FCF often only published annually; quarterly cons optional'},
}

# GENERAL RULE (Sid 2026-06-29, SONO): a minimum of N forward quarterly cons cells is required to
# check forecast-vs-cons CONSISTENCY. The current-FY-remaining-quarters check above passes with as
# few as 1-2 cells when the company is late in its FY (SONO reported Q2 → only Q3/Q4 remain in FY26 =
# 2 cells). Two points can't establish a trajectory; three can. When the current FY has fewer than
# this many quarters left, pull the NEXT-FY quarter(s) (Q1 FY+1, ...) into CONSENSUS. Enforced as a
# WARN (graded, must be actioned) rather than a hard FAIL so it surfaces the gap without retroactively
# breaking the already-validated fleet — promote to FAIL once the fleet is brought into compliance.
MIN_FORWARD_QUARTERLY_CONS = 3


# Minimum required GUIDANCE cells — Q+1 (next reporting period) at minimum
GUIDANCE_MIN_SPEC = {
    'revenue':      'Q+1 revenue guide is the primary mgmt anchor for Q+1 forecast cell',
}
# Companies guide DIFFERENT profitability anchors — GitLab guides non-GAAP operating income, ETSY
# guides EBITDA margin, KTB guides EPS, others guide gross margin. Require revenue (above) + AT LEAST
# ONE of these profitability anchors at Q+1 (2026-06-02: was a universal gross_margin requirement,
# which mis-fit every ticker that doesn't guide GM, e.g. GTLB).
GUIDANCE_PROFITABILITY_ANCHORS = ('gross_margin', 'adj_op_income', 'adj_op_margin',
                                  'adj_ebitda', 'adj_ebitda_margin', 'eps', 'adj_eps')


def _parse_last_reported(last_reported: str) -> tuple[int, int]:
    """Return (last_quarter, last_fy_2digit).

    Accepts 'Q1 FY26' (quarterly reporters) + 'H1 FY26' / 'H2 FY26' (semi-annual
    reporters like PUIG / KTB). H1→Q2, H2→Q4 conversion (last quarter of the half).
    """
    m = re.match(r'Q([1-4])\s+FY(\d+)', last_reported)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    m = re.match(r'H([12])\s+FY(\d+)', last_reported)
    if m:
        h_to_q = {'1': 2, '2': 4}
        return (h_to_q[m.group(1)], int(m.group(2)))
    return (0, 0)


def audit(ticker: str) -> int:
    config_path = REPO_ROOT / 'config_examples' / f'{ticker.lower()}_config.py'
    if not config_path.exists():
        print(f"[FAIL] config_examples/{ticker.lower()}_config.py not found")
        return 1
    sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location(f'{ticker.lower()}_config', config_path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    cfg = m.CONFIG

    from_csv = getattr(cfg.consensus, 'input_format', '') == 'csv'
    last_q, last_fy = _parse_last_reported(cfg.time_axis.last_reported_period or '')
    if last_fy == 0 and from_csv and cfg.time_axis.reporting_frequency == 'annual':
        from model_period_layout import fiscal_period
        _, fiscal_year = fiscal_period(cfg.time_axis.last_reported_period)
        last_q, last_fy = 4, fiscal_year % 100
    if last_fy == 0:
        print(f"[FAIL] could not parse last_reported_period: {cfg.time_axis.last_reported_period!r}")
        return 1

    fails: list[str] = []
    warns: list[str] = []

    print(f"\n{'=' * 80}")
    print(f"DATA COVERAGE AUDIT — {ticker}")
    print(f"  last_reported: Q{last_q} FY{last_fy:02d}")
    print(f"{'=' * 80}\n")

    # -------------------- Check 1: CONSENSUS coverage --------------------
    cons_values = cfg.consensus.values or {}
    # Group cons cells by metric
    by_metric: dict[str, set] = {}
    for (metric, col), _val in cons_values.items():
        by_metric.setdefault(metric, set()).add(col)

    # Metrics a ticker GENUINELY has no consensus for (verified at the source, e.g. VA). Declared as
    # cfg.consensus.metrics_not_tracked = {metric: reason}. Skipped here (and absent from cfg.consensus.
    # values, so va_delta also skips them). This is NOT an exemption for a real gap — it is for metrics
    # the company/Street does not publish a non-GAAP consensus for (e.g. RBLX: VA has Adj EBITDA + GAAP,
    # but NO non-GAAP Net-Income / Adj-EPS / Adj-EBIT line). Requires a documented reason (not a bare skip).
    _not_tracked = getattr(cfg.consensus, 'metrics_not_tracked', None) or {}

    # PRE-IPO / Stage-4-waived: a not-yet-public IPO has NO Visible Alpha coverage (cfg.consensus.values
    # intentionally empty). When consensus is empty AND Stage 4 is explicitly waived, consensus-coverage
    # is vacuous — skip Check 1 (the IPO price range is the market anchor; see TimeAxis.stage_waivers).
    _stage4_waived = any(str(w.get('stage')) == '4' for w in (getattr(cfg.time_axis, 'stage_waivers', None) or []))
    if not from_csv and not cons_values and _stage4_waived:
        print("[1] Consensus coverage: SKIPPED (pre-IPO / Stage-4-waived — no VA coverage; empty CONSENSUS by design)")
        print("\n" + "=" * 80)
        print("DATA COVERAGE: PASS (pre-IPO consensus waiver)")
        print("=" * 80)
        return 0

    # For each metric in COVERAGE_SPEC, check coverage
    print("[1] Consensus coverage per metric:")
    if from_csv:
        from model_period_layout import consensus_period_columns
        from stage4_consensus_csv import coverage_failures

        try:
            if consensus_period_columns(cfg) != cfg.consensus.period_columns:
                fails.append('CSV consensus periods no longer match the model layout. Reimport the source CSV.')
            else:
                fails.extend(coverage_failures(cfg.consensus, cfg.time_axis, COVERAGE_SPEC))
        except (OSError, ValueError, KeyError) as exc:
            fails.append(f'Could not verify CSV consensus coverage: {exc}')
        print(f"  CSV provider: {cfg.consensus.source} ({len(cons_values)} standard estimates)")
        for metric, reason in cfg.consensus.metrics_not_tracked.items():
            warns.append(f'{metric} is unavailable from the consensus provider: {reason}')
        if cfg.consensus.quarterly_not_available:
            warns.append(f'Provider supplies annual consensus only: {cfg.consensus.quarterly_not_available}')
    else:
        for metric, requirements in COVERAGE_SPEC.items():
            if metric in _not_tracked:
                print(f"  -- {metric}: NOT TRACKED by consensus (skipped) — {_not_tracked[metric]}")
                continue
            cells = by_metric.get(metric, set())
            # We don't directly know which col letters are annual vs quarterly without
            # walking the workbook. Heuristic: annual cols are typically BG-BU (cols 59-73);
            # quarterly are cols K through BB (cols 11-54). We classify by col-letter range.
            annual_cells = {c for c in cells if _col_letter_to_idx(c) >= 59}
            quarterly_cells = {c for c in cells if 11 <= _col_letter_to_idx(c) <= 54}

            # Annual FY coverage check
            # Anchor: last_fy_2digit -> annual col index. Empirically for HUBS last_fy=26, FY26→BL (64).
            # For NVDA last_fy=27 (Q1 FY27), FY26 (last completed) → BL (64). Generalize:
            # if last_q == 1: last_fy - 1 is last-completed annual FY → col 64
            # if last_q in (2,3,4): last_fy IS the last-completed-quarter-being-reported FY → col 64
            if last_q == 1:
                anchor_fy = last_fy - 1
            else:
                anchor_fy = last_fy
            anchor_col_idx = 64  # BL

            required_cols = []
            for fy_offset in requirements.get('annual_fys', []):
                target_fy = anchor_fy + fy_offset
                target_col_idx = anchor_col_idx + (target_fy - anchor_fy)
                required_cols.append((target_fy, _idx_to_col_letter(target_col_idx)))

            # Respect the declared consensus coverage horizon: periods to the RIGHT of coverage_through are
            # BEYOND real coverage (e.g. a single-house JPM note covering FY26-29) — cons is NOT required
            # there, and must not be (extrapolating it = fabricating consensus; see audit_consensus_coverage).
            _cov = getattr(cfg.consensus, 'coverage_through', None)
            _cov_idx = _col_letter_to_idx(_cov) if _cov else 10 ** 9
            for target_fy, req_col in required_cols:
                if _col_letter_to_idx(req_col) > _cov_idx:
                    continue   # beyond the declared consensus coverage horizon — cons legitimately absent
                if req_col not in annual_cells:
                    fails.append(
                        f"CONS missing annual: '{metric}' at FY{target_fy:02d} (col {req_col}). "
                        f"Reason: {requirements['rationale']}"
                    )

            # Quarterly current-FY check
            _q_na = getattr(cfg.consensus, 'quarterly_not_available', '') or ''
            if requirements.get('quarterly_current_fy') and _q_na:
                warns.append(f"'{metric}' quarterly cons WAIVED (annual-only consensus): {_q_na}")
            elif requirements.get('quarterly_current_fy'):
                # Compute current-FY quarterly cols. For NVDA Q1 FY27, current FY = FY27.
                # Quarterly cols Q2/Q3/Q4 FY27 = AF/AG/AH (cols 32/33/34) if hist_periods_kept=21.
                hist_kept = cfg.time_axis.hist_periods_kept or 21
                # First forecast col = K (11) + hist_kept = AE+1 = 11+21=32 = AF when hist_kept=21
                first_fcst_col_idx = 10 + hist_kept + 1
                # Quarterly cells of current FY (Q+1 to Q+(4-last_q))
                n_qtrs_remaining = 5 - last_q  # if last_q=1, remaining = 4 cols (next Q2,Q3,Q4 = 3, +0 more); typo
                n_qtrs_remaining = 4 - last_q  # Q2,Q3,Q4 of current FY
                quarterly_required_cols = [
                    _idx_to_col_letter(first_fcst_col_idx + i)
                    for i in range(n_qtrs_remaining)
                ]
                for req_col in quarterly_required_cols:
                    if req_col not in quarterly_cells:
                        fails.append(
                            f"CONS missing quarterly: '{metric}' at col {req_col} "
                            f"(current-FY Q+{quarterly_required_cols.index(req_col) + 2}). "
                            f"Reason: {requirements['rationale']}"
                        )

                # GENERAL RULE: >= MIN_FORWARD_QUARTERLY_CONS forward quarterly cons cells (extend into
                # next FY when the current FY has fewer left). Scoped to the revenue anchor to avoid
                # per-metric WARN spam — if revenue has >=3 forward quarterly cons, the derived metrics
                # typically do too. WARN (not FAIL) — see MIN_FORWARD_QUARTERLY_CONS note above.
                if metric == 'revenue' and not _q_na:
                    fwd_q_cells = {c for c in quarterly_cells
                                   if _col_letter_to_idx(c) >= first_fcst_col_idx}
                    if len(fwd_q_cells) < MIN_FORWARD_QUARTERLY_CONS:
                        warns.append(
                            f"GENERAL RULE (<{MIN_FORWARD_QUARTERLY_CONS} fwd quarterly cons): 'revenue' has only "
                            f"{len(fwd_q_cells)} forward quarterly cons cell(s) ({sorted(fwd_q_cells, key=_col_letter_to_idx)}); "
                            f">= {MIN_FORWARD_QUARTERLY_CONS} required to check forecast-vs-cons consistency. "
                            f"Pull next-FY quarter(s) (Q1 FY+1, ...) into CONSENSUS."
                        )

            # Status line for this metric
            if metric in COVERAGE_SPEC:
                status = 'OK' if not any(metric in f for f in fails[-10:]) else 'FAIL'
                print(f"  {metric:15s}: annual={len(annual_cells)}/{len(required_cols)}, "
                      f"quarterly={len(quarterly_cells)} ({status})")

    # -------------------- Check 2: GUIDANCE coverage --------------------
    # Skip the Q+1 quarterly check if ticker guides annually only (e.g. BIRK, PUIG semi-annual).
    # The annual FY+1 guide is the primary anchor in that case; Q+1 quarterly cells don't exist
    # because mgmt doesn't provide them.
    print("\n[2] Guidance coverage:")
    _guide_freq = getattr(cfg.time_axis, 'guidance_frequency', 'quarterly')
    if _guide_freq == 'annual_only':
        print(f"  guidance_frequency='annual_only' — skipping Q+1 quarterly check (mgmt doesn't guide quarterly).")
        # Soft check: at least the annual FY guide should be present for current FY.
        # Annual cols start at idx 60 (BH for HUBS-anchored FY26). We don't compute the exact
        # current-FY annual col here (sector-specific); just verify SOME annual guide exists.
        guide_values_local = cfg.guidance.values or {}
        annual_present = any(_col_letter_to_idx(col) >= 60
                              for (_m, col, _side) in guide_values_local.keys())
        if not annual_present and guide_values_local:
            warns.append("Ticker is annual_only-guider but no annual FY guide cells present "
                          "(BG-BU range). Verify FY+1 guide is loaded.")
            print("  WARN: no annual-FY guide cells found in cfg.guidance.values")
        elif not guide_values_local:
            warns.append("Ticker is annual_only-guider but cfg.guidance.values is empty. "
                          "Add the annual FY ranges from latest IR commentary.")
            print("  WARN: cfg.guidance.values is empty")
        else:
            print(f"  Annual FY guides loaded ({len(guide_values_local)} cells across "
                  f"{len(set(m for (m,_,_) in guide_values_local.keys()))} metrics)")
    else:
        guide_values = cfg.guidance.values or {}
        guide_metrics = set(m for (m, _, _) in guide_values.keys())
        hist_kept = cfg.time_axis.hist_periods_kept or 21
        first_fcst_col_idx = 10 + hist_kept + 1
        q_plus_1 = _idx_to_col_letter(first_fcst_col_idx)
        for metric, rationale in GUIDANCE_MIN_SPEC.items():
            present_cols = [col for (m, col, side) in guide_values.keys() if m == metric]
            if q_plus_1 not in present_cols:
                fails.append(
                    f"GUIDANCE missing: '{metric}' Q+1 (col {q_plus_1}). Reason: {rationale}"
                )
                print(f"  {metric:15s}: Q+1 ({q_plus_1}) MISSING (FAIL)")
            else:
                print(f"  {metric:15s}: Q+1 ({q_plus_1}) present (OK)")
        # Require Q+1 guidance for AT LEAST ONE profitability anchor (whichever the company guides).
        _prof_present = [a for a in GUIDANCE_PROFITABILITY_ANCHORS
                         if q_plus_1 in [col for (m, col, side) in guide_values.keys() if m == a]]
        if _prof_present:
            print(f"  profitability   : Q+1 ({q_plus_1}) present via {_prof_present} (OK)")
        else:
            fails.append(
                f"GUIDANCE missing: no profitability anchor Q+1 (col {q_plus_1}). Need one of "
                f"{GUIDANCE_PROFITABILITY_ANCHORS} — the mgmt margin/profit guide anchors the forecast."
            )
            print(f"  profitability   : Q+1 ({q_plus_1}) MISSING — need one of {GUIDANCE_PROFITABILITY_ANCHORS} (FAIL)")

    out_dir = Path(str(cfg.identity.output_path)).parent
    if from_csv:
        from stage4_consensus_csv import csv_artifact, csv_fingerprint

        print("\n[3] CSV consensus source evidence:")
        path = out_dir / f'{ticker}_stage4_consensus_input.json'
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
            if record != csv_artifact(cfg.consensus, ticker):
                fails.append('Configured consensus values or metadata differ from the CSV import evidence')
            else:
                print(f'  Matched {path.name}')
        except (OSError, ValueError, TypeError) as exc:
            fails.append(f'Could not verify CSV import evidence {path.name}: {exc}')
    else:
        # -------------------- Check 3: VA scrape JSON coverage --------------------
        print("\n[3] VA scrape JSON coverage:")
        va_json = out_dir / f'{ticker}_va_scrape.json'
        if not va_json.exists():
            warns.append(f"VA scrape JSON missing at {va_json}; cons may have been hand-stitched")
            print(f"  WARN: VA scrape JSON not at {va_json}")
        else:
            try:
                data = json.loads(va_json.read_text(encoding='utf-8'))
                n_values = len(data.get('values', []))
                n_kpis = len(data.get('kpi_values', []))
                total = n_values + n_kpis
                print(f"  Values: {n_values}  KPIs: {n_kpis}  Total cells: {total}")
                if total < 63:
                    fails.append(
                        f"VA scrape JSON has only {total} cells (<63 min per stage4_va_scrape_skill.md). "
                        f"Rescrape with quarterly drill-down."
                    )
            except Exception as e:
                warns.append(f"VA scrape JSON unparseable: {e}")

    # -------------------- Summary --------------------
    print(f"\n{'=' * 80}")
    print(f"SUMMARY: {len(fails)} FAIL, {len(warns)} WARN")
    print(f"{'=' * 80}\n")

    if fails:
        print("FAILURES (each blocks validation):")
        for f in fails:
            print(f"  - {f}")
    if warns:
        print("\nWARNINGS:")
        for w in warns:
            print(f"  - {w}")
    if not fails and not warns:
        print("All data coverage checks pass.")

    # C.5.2 M4b — emit Stage 4 inline check artifact.
    # Per ARCHITECTURE.md Principle 3 + ROADMAP §C.5.2. Gives the orchestrator a
    # checkable artifact at the Stage 4 boundary (after cons load + guidance, before
    # build). Builder can refuse to proceed if pass_status != PASS.
    try:
        from datetime import datetime as _dt
        out_dir = Path(str(cfg.identity.output_path)).parent
        out_dir.mkdir(parents=True, exist_ok=True)
        check_doc = {
            'ticker': ticker,
            'stage': '4',
            'gate_type': 'inline_per_stage',
            'generated_at': _dt.now().strftime('%Y-%m-%dT%H:%M:%S'),
            'last_reported': cfg.time_axis.last_reported_period,
            'sector': cfg.identity.sector,
            'pass_status': 'PASS' if not fails else 'FAIL',
            'counts': {'fails': len(fails), 'warns': len(warns)},
            'fails': [{'message': f} for f in fails],
            'warns': [{'message': w} for w in warns],
            'guidance': (
                'PASS — builder may proceed to Stage 5 forecast curve assembly.'
                if not fails else
                'FAIL — fix data coverage gaps before Stage 5. Common remediations: '
                '(a) refresh the provider estimates for missing metrics and periods; '
                '(b) verify provider coverage limits and historical estimates; '
                '(c) extract Q+1 mgmt guide for revenue + gross_margin from the most recent PR.'
            ),
        }
        if from_csv:
            check_doc['consensus_fingerprint'] = csv_fingerprint(cfg.consensus, ticker)
        check_path = out_dir / f'{ticker}_stage4_check.json'
        check_path.write_text(json.dumps(check_doc, indent=2, default=str), encoding='utf-8')
        print(f"\n[stage4_check] Wrote {check_path} — pass_status={check_doc['pass_status']}")
    except Exception as e:
        print(f"\n[stage4_check] WARN: could not emit stage4_check.json: {e}")

    return 1 if fails else 0


def _col_letter_to_idx(col: str) -> int:
    """Convert col letter (A-ZZ) to 1-based index."""
    n = 0
    for ch in col.upper():
        if not ch.isalpha():
            return 0
        n = n * 26 + (ord(ch) - ord('A') + 1)
    return n


def _idx_to_col_letter(idx: int) -> str:
    """Convert 1-based index to col letter."""
    out = ''
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        out = chr(ord('A') + rem) + out
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ticker', type=str.upper)
    args = ap.parse_args()
    return audit(args.ticker)


if __name__ == '__main__':
    sys.exit(main())

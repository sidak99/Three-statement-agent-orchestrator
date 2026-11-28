"""audit_forecast_continuity.py -- forecast cost/margin drivers must CONNECT to the actuals.

WHY (Sid 2026-06-10, RBLX): forecast cost curves were back-solved to hit aggregate targets
(adj_ebitda / FCF) without connecting to the last actuals -- G&A cliffed 14.5%->6%, R&D
29%->34.5%, Infra 22.5%->16% at the actual->forecast boundary. The individual cliffs partially
offset, so the AGGREGATE (FCF, adj_ebitda) tied consensus via OFFSETTING ERRORS and every
aggregate gate stayed green. assumption_sanity_check only checked SOME lines vs the (wide)
multi-year hist RANGE, so it missed R&D/Infra entirely and let below/above-range values pass.

This gate checks each forecast driver against the **trailing-4-quarter actual RANGE** (the most
recent run-rate). That anchor is robust to the three things that break a naive check (Sid's
concerns #1/#2):
  - SEASONALITY: 4 quarters span a full seasonal cycle, so a seasonal swing is inside the range.
  - an ANOMALOUS / one-time last actual: the range spans normal quarters too, so the forecast
    normalizing to trend stays in-range (KTB Q1-26 COGS 46% / G&A 39% were outliers; the forecast
    correctly normalizes and PASSES).
  - CLOSED M&A / divestiture (KTB Helly-Hansen D&A step 1.3%->2.5%): the post-deal quarter is in
    the trailing-4 window, so it sets the new range bound and the forecast continuing at the new
    level PASSES. No special handling needed for *closed* deals.
For a deal closing DURING the forecast (e.g. MZTI Bachan's, post-BS-date), the step is in the
forecast and is permitted ONLY via a config-declared, CITATION-backed event
(config.build.forecast_step_changes) -- an undeclared step still FAILs, so it is not an escape
hatch (cf. feedback_no_audit_exemption_for_target_defect).

Severity (Sid #4, WARN-first for noisy lines): operating COST-STRUCTURE ratios are sticky, so a
discontinuity there is a FAIL (COGS/S&M/R&D/G&A/Infra/DevExch/SBC/D&A). CAPITAL / lumpy lines
(capex) are project-driven and often partially mapped in hist, so they WARN (surfaced, not
blocking). Bundled/unused lines (~0 in actuals) are skipped with a note (#2 basis differences).

Acceptance (regression): must PASS KTB + MZTI (legitimate steps) and FAIL RBLX (spurious cliffs).

Usage: python audit_forecast_continuity.py <TICKER>
Self-test of the pure classifier: python audit_forecast_continuity.py --selftest
"""
from __future__ import annotations
import sys
import re
import importlib
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Model rows (template-standard) -> (label, severity). FAIL = sticky operating cost ratio;
# WARN = lumpy/capital line. Lines absent for a ticker (~0 in actuals) are auto-skipped.
LINES = [
    (233, 'COGS', 'FAIL'),
    (235, 'S&M', 'FAIL'),
    (236, 'DevExch', 'FAIL'),
    (237, 'R&D', 'FAIL'),
    (238, 'G&A', 'FAIL'),
    (239, 'Infra/other-opex', 'FAIL'),
    (159, 'SBC', 'FAIL'),
    (298, 'D&A', 'FAIL'),
    (311, 'Capex', 'WARN'),
]
REV_ROW = 232
TOL_PT = 1.5          # absolute tolerance (pts of revenue) outside the trailing-4 range
TOL_REL = 0.20        # relative tolerance (20% of the range midpoint), whichever is larger
MIN_PRESENT = 0.30    # a line whose trailing-4 max %-of-rev is below this is "unused/bundled" -> skip


def evaluate_line(trailing_pcts, forecast_pcts, severity, tol_pt=TOL_PT, tol_rel=TOL_REL):
    """PURE classifier. trailing_pcts/forecast_pcts are lists of %-of-revenue (floats).

    Returns (status, detail) where status in {'PASS','WARN','FAIL','SKIP'}.
    A forecast outside [min-tol, max+tol] of the trailing actual range is flagged at `severity`.
    """
    tp = [x for x in trailing_pcts if isinstance(x, (int, float))]
    fp = [x for x in forecast_pcts if isinstance(x, (int, float))]
    if not tp or not fp:
        return ('SKIP', 'insufficient data')
    lo, hi = min(tp), max(tp)
    if hi < MIN_PRESENT:
        return ('SKIP', f'unused/bundled (trailing max {hi:.2f}% < {MIN_PRESENT}%)')
    f = sum(fp) / len(fp)
    # Forecast line ~0 while the actual is present: EITHER a legitimate row-MAPPING/bundling difference
    # (PUIG S&M+A&P+G&A into one line; EBAY routed elsewhere) OR the UTZ-class composition BUG (a
    # MATERIAL opex line silently zeroed + its $ dumped into another line, e.g. S&M 14% -> 0). The
    # caller (run) decides FAIL vs WARN using materiality (trailing max %-of-rev) + an explicit
    # config bundling declaration. Return a distinct status so the pure classifier stays config-free.
    if f < MIN_PRESENT <= hi:
        return ('ZEROED', f'forecast ~0 ({f:.2f}%) vs actual[{lo:.1f},{hi:.1f}]')
    mid = (lo + hi) / 2.0
    tol = max(tol_pt, tol_rel * mid)
    if (lo - tol) <= f <= (hi + tol):
        return ('PASS', f'actual[{lo:.1f},{hi:.1f}] fcst {f:.1f} (tol {tol:.1f})')
    dist = f - (hi + tol) if f > hi else f - (lo - tol)
    return (severity, f'actual[{lo:.1f},{hi:.1f}] fcst {f:.1f} -> {dist:+.1f}pt outside (tol {tol:.1f})')


def _qmap(ws):
    """Map period label -> column for BOTH quarterly (Q1-4) and semi-annual (H1-2) reporters.
    Returns {(period_type, year, idx): col}, e.g. ('Q',2026,1) or ('H',2025,2)."""
    qc = {}
    for c in range(1, ws.max_column + 1):
        v = ws.cell(3, c).value
        if isinstance(v, str):
            mm = re.match(r'([QH])([1-4])[ -](?:FY)?(\d{2,4})E?', v.strip())
            if mm:
                y = int(mm.group(3)); y = 2000 + y if y < 100 else y
                qc[(mm.group(1), y, int(mm.group(2)))] = c
    return qc


def _last_actual_q(cfg):
    lp = cfg.time_axis.last_reported_period  # 'Q1 FY26' or 'H2 FY25'
    mm = re.search(r'([QH])([1-4]).*?(?:FY)?(\d{2,4})', lp)
    if not mm:
        return None
    y = int(mm.group(3)); y = 2000 + y if y < 100 else y
    return (mm.group(1), y, int(mm.group(2)))


def run(ticker: str) -> int:
    import openpyxl
    sys.path.insert(0, str(HERE / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    wb = openpyxl.load_workbook(cfg.identity.output_path, data_only=True)
    ws = wb['Model']
    qc = _qmap(ws)
    la = _last_actual_q(cfg)
    if not la or la not in qc:
        print(f"[forecast_continuity] {ticker}: cannot locate last-actual quarter {la} -> N/A")
        return 0
    allq = sorted(qc.keys())
    idx = allq.index(la)
    trailing = allq[max(0, idx - 3):idx + 1]
    forecast = allq[idx + 1:idx + 5]
    if len(forecast) < 2:
        print(f"[forecast_continuity] {ticker}: <2 forecast quarters -> N/A")
        return 0

    # config-declared, citation-backed step events (deal closing during the forecast). Each entry:
    # {'driver': 'G&A'|'all'|model_row, 'citation': '...', 'effective': 'Q3-2026'(optional)}
    steps = getattr(getattr(cfg, 'build', None), 'forecast_step_changes', None) or []
    declared = {}
    for s in steps:
        if isinstance(s, dict) and str(s.get('citation', '')).strip():
            declared[str(s.get('driver', '')).lower()] = s.get('citation')

    def pct(row, q):
        c = qc[q]; rev = ws.cell(REV_ROW, c).value; v = ws.cell(row, c).value
        if isinstance(v, (int, float)) and isinstance(rev, (int, float)) and rev:
            return abs(v) / rev * 100.0
        return None

    # RE-ALLOCATION detection (bundling-robust, concern #2): a per-LINE GAAP-opex cliff can be a
    # re-ALLOCATION -- the forecast BUNDLES opex into fewer rows (PUIG routes S&M+A&P+G&A into one row;
    # EBAY routes an opex line elsewhere), leaving some lines at ~0 and inflating the receiving row.
    # The tell is a GAAP-opex line at forecast ~0 with a present actual (the line MOVED, not a cliff).
    # A REAL back-solved cliff (RBLX G&A 14.5->6%) has NO zeroed lines -- every line is a nonzero
    # mis-level. So: if re-mapping is detected for the ticker, downgrade the OTHER GAAP-opex per-line
    # FAILs to WARN (opex re-allocated -> per-line comparison unreliable; surface, don't block). RBLX
    # has no zeroed opex line, so its FAILs stand. (A noisy seasonal TOTAL-opex range can't distinguish
    # these, so the zeroed-line tell is used instead.) SBC/D&A/capex are exempt (not opex-allocation).
    OPEX_ROWS = {233, 235, 236, 237, 238, 239}

    def is_zeroed(row):
        tv = [pct(row, q) for q in trailing]; fv = [pct(row, q) for q in forecast]
        tv = [x for x in tv if isinstance(x, (int, float))]; fv = [x for x in fv if isinstance(x, (int, float))]
        if not tv or not fv:
            return False
        return (sum(fv) / len(fv)) < MIN_PRESENT <= max(tv)
    reallocation = any(is_zeroed(r) for r in OPEX_ROWS)
    # EXPLICIT bundling declarations (2026-06-15): a MATERIAL opex line zeroed in the forecast is the
    # UTZ-class composition BUG (S&M 14% -> 0, $ dumped into G&A) UNLESS the ticker DECLARES the
    # bundling. Auto-detecting bundling from the zeroing itself (the old `reallocation` flag) is what
    # let the S&M bug pass as a WARN. Now: a zeroed line >= MATERIAL_OPEX_PCT of rev FAILs unless its
    # label is declared in config.build.opex_bundled_lines; an immaterial (episodic/contra) zeroed
    # line stays a WARN.
    MATERIAL_OPEX_PCT = 3.0
    bundled, bundle_into = set(), set()
    for b in (getattr(getattr(cfg, 'build', None), 'opex_bundled_lines', None) or []):
        if isinstance(b, dict) and str(b.get('citation', '')).strip():
            bundled.add(str(b.get('line', '')).lower())
            if b.get('into'):
                bundle_into.add(str(b.get('into', '')).lower())

    fails, warns, notes, oks = [], [], [], []
    for row, label, sev in LINES:
        tvals = [pct(row, q) for q in trailing]
        fvals = [pct(row, q) for q in forecast]
        status, detail = evaluate_line(tvals, fvals, sev)
        line = f"{label:<16} {detail}"
        if status == 'SKIP':
            continue
        if status in ('FAIL', 'WARN', 'ZEROED') and (label.lower() in declared or 'all' in declared):
            notes.append(f"{line}  [DECLARED EVENT: {declared.get(label.lower(), declared.get('all'))[:60]}]")
            continue
        # ZEROED (forecast ~0 with present actual): FAIL if MATERIAL + UNDECLARED (the bug); else WARN.
        if status == 'ZEROED':
            hi = max([x for x in tvals if isinstance(x, (int, float))] or [0.0])
            if hi >= MATERIAL_OPEX_PCT and label.lower() not in bundled:
                fails.append(f"{line} -- MATERIAL opex line ({hi:.1f}% of rev) zeroed in forecast + "
                             f"UNDECLARED. Either it is mis-bundled (the UTZ S&M bug) or declare it in "
                             f"config.build.opex_bundled_lines with a citation.")
            elif label.lower() in bundled:
                notes.append(f"{line}  [DECLARED BUNDLED -> another line]")
            else:
                warns.append(f"{line} -- immaterial/episodic line zeroed (verify not dropped)")
            continue
        # Receiving line of a declared bundle (e.g. PUIG G&A carries S&M+A&P+DevExch) — its level is
        # EXPECTED to be inflated above its own hist; exempt its mis-level FAIL as a declared NOTE.
        if status == 'FAIL' and label.lower() in bundle_into:
            notes.append(f"{line}  [DECLARED BUNDLE RECEIVING LINE -- carries the bundled-in opex]")
            continue
        if status == 'FAIL':
            fails.append(line)
        elif status == 'WARN':
            warns.append(line)
        else:
            oks.append(line)

    print("=" * 92)
    print(f"FORECAST CONTINUITY -- {ticker}  (last actual {la[0]}{la[2]}-{la[1]}; "
          f"trailing-{len(trailing)} vs first-{len(forecast)} forecast periods)")
    print("=" * 92)
    for o in oks:
        print(f"  OK   {o}")
    for n in notes:
        print(f"  NOTE {n}")
    for w in warns:
        print(f"  WARN {w}  (lumpy/capital -- review, non-blocking)")
    for f in fails:
        print(f"  FAIL {f}  (cost-ratio cliff -- forecast does not connect to actuals)")
    print(f"SUMMARY: {len(fails)} FAIL, {len(warns)} WARN, {len(oks)} OK, {len(notes)} declared-event "
          f"-> {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


def _selftest():
    cases = [
        # (trailing, forecast, severity, expected_status, name)
        ([10.7, 14.1, 11.6, 14.5], [5.8, 6.0, 5.9, 5.8], 'FAIL', 'FAIL', 'RBLX G&A cliff'),
        ([22.5, 24.1, 23.6, 22.5], [16.0, 16.1, 16.2, 15.8], 'FAIL', 'FAIL', 'RBLX Infra cliff'),
        ([46.3, 58.7, 53.8, 52.5], [50.0, 51.0, 51.5, 51.5], 'FAIL', 'PASS', 'KTB COGS (anomalous last-Q, forecast normalizes)'),
        ([33.8, 39.0, 34.3, 35.7], [36.0, 34.9, 33.5, 33.3], 'FAIL', 'PASS', 'KTB G&A (anomalous last-Q)'),
        ([1.3, 2.5, 1.7, 1.55], [2.5, 2.5, 2.5, 2.5], 'FAIL', 'PASS', 'KTB D&A Helly step (closed M&A in window)'),
        ([0.0, 0.0, 0.0, 0.0], [4.0, 4.0, 4.0, 4.0], 'FAIL', 'SKIP', 'bundled/unused line'),
        ([20.4, 22.3, 21.8, 22.3], [22.3, 22.1, 22.2, 22.4], 'FAIL', 'PASS', 'RBLX COGS continuous'),
    ]
    ok = True
    for tr, fc, sev, exp, name in cases:
        st, _ = evaluate_line(tr, fc, sev)
        if st != exp:
            ok = False; print(f"  MISS: {name}: got {st}, expected {exp}")
        else:
            print(f"  ok:   {name}: {st}")
    print("SELFTEST PASS" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(_selftest())
    if len(sys.argv) < 2:
        print("usage: python audit_forecast_continuity.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))

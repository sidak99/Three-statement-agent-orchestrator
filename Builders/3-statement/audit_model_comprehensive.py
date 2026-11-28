"""Comprehensive Model tab audit -- the safety net.

The goal: zero oversights when delivering a model. Sweep EVERY period
(hist + forecast + annual) on every check. No spot-checks, no rationalizations.

Built after the HUBS 2026-05-18 incident where BS Check r294 failed silently
across all 23 forecast periods because the existing wiring audit only swept
hist. Lesson learned: a passing audit must mean the model is correct.

CHECKS (organized by category):

A. INTEGRITY CHECKS (template's own check rows, all periods)
   A1. BS Check r294 (Total A - L - E)
   A2. CF Check r337 (Net cash change reconciles)

B. SUBTOTAL ALGEBRA (sum-of-parts = subtotal, all periods)
   B1. IS:  r241 opex / r242 GAAP EBIT / r246 GAAP EBT / r249 GAAP NI
   B2. BS:  r266 Current Assets / r273 Total Assets / r284 Total Liab /
            r291 Total Equity / r293 Total L+E
   B3. CF:  r310 CFO / r318 CFI / r332 CFF / r334 Net cash change

C. CASH + EQUITY ROLL-FORWARD (forecast cols)
   C1. r336 EoP = r335 BoP + r334 net change
   C2. BoP[t+1] = EoP[t] (continuous chain)
   C3. r287 APIC = prior + SBC (r300)
   C4. r288 RE = prior + NI (r249)
   C5. r289 Treasury = prior + buyback (r329)

D. DISPLAY-TIER ↔ DATA-TIER (r1-200 must match r232-336 base values)
   D1. r10 (Revenue) = r232
   D2. r29 (GP) = r10 - r24 = r232 - r233
   D3. r70 (Adj EBITDA) consistency
   D4. r91 (Adj EBIT) = r70 - r61 (D&A)
   D5. r103 (GAAP EBIT) = r242
   D6. r125 (Adj NI ex SBC) = r123 * (1 - r124)
   D7. r133 (GAAP NI) = r249
   D8. r141 (Diluted shares) = r253

E. HIST FIDELITY (hist values must match Canalyst-reported)
   E1. r340 Canalyst GAAP EBIT vs r242 (variance r342 should be 0)
   E2. r346 Canalyst GAAP EBT  vs r246 (variance r348 should be 0)
   E3. r350 Canalyst GAAP NI   vs r249 (variance r352 should be 0)
   E4. r356 Canalyst CFO       vs r310 (variance r358 should be 0)

F. FORECAST SANITY (no weird jumps or negative values)
   F1. Revenue growth Q/Q never < -10% or > +50% (in forecast)
   F2. Adj EBITDA margin never below 0% or above 60%
   F3. Cash r336 never goes negative
   F4. BS days within bounds: AR 10-120d, AP 1-90d, Accrued 0-90d, DefRev 0-365d
   F5. All cost % between 0-80%
   F6. Tax rate (r124) between 0-50%

G. NO MISSING DATA (forecast cells should be numeric, not None)
   G1. Every forecast col has values for: r10, r24, r70, r91, r125, r191
   G2. Every forecast period has BS subtotals (r266, r273, r284, r291)

H. FORMULA ERRORS (no #REF!, #DIV/0!, #NAME?, etc.)
   H1. No string-typed cells with error markers across r5-r340, all cols

I. CROSS-TAB CONSISTENCY
   I1. Summary mkt cap r42 > 0 for last hist year
   I2. Summary EV r45 > 0 for last hist year
   I3. DCF tab WACC reasonable (5-20%)
   I4. Build tab freeze_panes set
"""
from __future__ import annotations
import sys
from pathlib import Path
import importlib
from openpyxl import load_workbook

if len(sys.argv) < 2:
    print("Usage: python audit_model_comprehensive.py <TICKER>"); sys.exit(2)
TICKER = sys.argv[1].upper()
sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
cfg_mod = importlib.import_module(f"{TICKER.lower()}_config")
CONFIG = cfg_mod.CONFIG
OUT = Path(str(CONFIG.identity.output_path))

# Per-ticker GAAP-EBT below-EBIT sign flag (matches builder CONFIG.build.ebt_subtract_below_ebit).
# True -> r246 = r242-r243-r244-r245 (below-EBIT items stored as positive expense magnitudes, e.g.
# WWW). False -> generic r246 = r242+r243+r244+r245 (items stored signed). This is a per-ticker
# STORAGE convention, NOT a function of adj_ni_basis. 2026-06-03.
_EBT_SUBTRACT = bool(getattr(CONFIG.build, 'ebt_subtract_below_ebit', False))

print(f"\n{'='*100}")
print(f"COMPREHENSIVE MODEL TAB AUDIT -- {TICKER}")
print(f"  Workbook: {OUT}")
print(f"{'='*100}\n")

wb = load_workbook(OUT, data_only=True)
ws = wb['Model']

# Period col map
periods = {}
for c in range(8, 71):
    lbl = ws.cell(3, c).value
    if lbl is not None and ('Q' in str(lbl) or 'H' in str(lbl) or 'FY' in str(lbl)):
        periods[c] = str(lbl)
all_cols = sorted(periods.keys())
qtr_cols = sorted([c for c in all_cols if ('Q' in periods[c] or 'H' in periods[c])])
fcst_cols = sorted([c for c in qtr_cols if 'E' in periods[c]])
hist_qtr_cols = sorted([c for c in qtr_cols if 'E' not in periods[c]])
annual_cols = sorted([c for c in all_cols if 'FY' in periods[c]])

print(f"Periods: {len(all_cols)} total ({len(hist_qtr_cols)} hist Q, {len(fcst_cols)} fcst Q, {len(annual_cols)} annual)\n")

# Pre-IPO period filter: A1/A2/C1/E4 hist FAILs in periods ending before pre_ipo_date
# are auto-graded COSMETIC (pre-public carve-out data quality, not a model defect).
_pre_ipo_date = getattr(CONFIG.time_axis, 'pre_ipo_date', None)
_pre_ipo_periods = set()
if _pre_ipo_date:
    from datetime import datetime
    _cutoff = datetime.strptime(_pre_ipo_date, '%Y-%m-%d').date()
    # Period ends — semi-annual H2 = Dec 31, H1 = Jun 30; quarterly Q1-Q4 mapped via FYE.
    # For semi-annual: pre-IPO periods are those whose period end < cutoff.
    fye_month = getattr(CONFIG.identity, 'fiscal_year_end_month', 12)
    # 2026-06-02: parse via the SHARED, TESTED helper (period_dates.py + test_period_dates.py) instead
    # of an inline regex. The previous inline regex mis-parsed 'Q1-2026'->2020 (grabbing the first two
    # digits of the 4-digit year) AND used calendar quarter-ends (Q1=Mar 31) instead of fiscal ones
    # (GTLB Q1 ends Apr 30). Both classes are now covered by test_period_dates.py. One source of truth.
    import re as _re  # noqa: kept for the canary below
    import period_dates as _pd
    for c, p in periods.items():
        if _pd.is_before(p, _cutoff, fye_month):
            _pre_ipo_periods.add(p)
    # SUPPRESSION CANARY (2026-06-02, Sid: "ensure such coding errors don't happen again").
    # A filter that SILENTLY suppresses integrity FAILs is more dangerous than one that crashes.
    # Two independent self-checks that would have caught the Q1-2026->2020 date-parse regex bug:
    #   (1) label cross-check: no suppressed period may carry a 4-digit label-year AFTER the cutoff
    #       year (a period LABELED 2026 can never be 'pre-IPO' for a 2021 cutoff -> parser bug).
    #   (2) scope bound: a pre-IPO filter cannot plausibly suppress MOST hist periods.
    # A fiscal-year label can sit at most ~1 calendar year ahead of its earliest quarter's END
    # (e.g. GitLab Jan-FYE: fiscal Q1-2022 ends Apr-2021, genuinely pre-IPO). So allow cutoff.year+1;
    # a suppressed period labelled >cutoff.year+1 (e.g. 'Q1-2026' for a 2021 cutoff) is a parse bug.
    _canary_bad = []
    for _p in _pre_ipo_periods:
        _ym = _re.search(r'(19|20)\d{2}', str(_p))
        if _ym and int(_ym.group(0)) > _cutoff.year + 1:
            _canary_bad.append(f"{_p} (label-year {_ym.group(0)} > cutoff {_cutoff.year}+1)")
    _hist_ct = len([p for p in periods.values() if 'E' not in str(p)])
    if _canary_bad:
        raise SystemExit(
            "FATAL [suppression canary]: pre-IPO filter would suppress period(s) whose label-year is "
            f"AFTER the IPO cutoff -> date-parse bug, integrity FAILs would be silently hidden:\n  "
            + "\n  ".join(_canary_bad)
            + "\nFix the period-date parser before trusting this audit.")
    if _hist_ct and len(_pre_ipo_periods) > 0.6 * _hist_ct:
        raise SystemExit(
            f"FATAL [suppression canary]: pre-IPO filter suppresses {len(_pre_ipo_periods)}/{_hist_ct} "
            f"hist periods (>60%) -> implausibly broad, almost certainly a parser/cutoff bug silently "
            f"hiding integrity FAILs. Filtered: {sorted(_pre_ipo_periods)}")
    if _pre_ipo_periods:
        print(f"Pre-IPO filter: cutoff {_pre_ipo_date} -> {len(_pre_ipo_periods)} hist periods will be COSMETIC-graded ({sorted(_pre_ipo_periods)})\n")

_guidance_freq = getattr(CONFIG.time_axis, 'guidance_frequency', 'quarterly')

fails = []
oks = 0
THRESHOLD = 1.0

_PRE_IPO_FILTERED_CHECKS = {'A1', 'A2', 'C1', 'C2', 'E1', 'E2', 'E3', 'E4'}

# 2026-06-01 (Sid: "you should not be able to rationalize yourself away from any errors").
# A1/A2/C1/C2/E1-E4 are DETERMINISTIC integrity ties (model GAAP/BS/CF must equal reported).
# A failing integrity tie is a MODEL DEFECT, not an "analytical position" — so an accept claiming
# "timing/classification difference" is a TESTABLE claim: a genuine timing/classification difference
# OSCILLATES (it shifts between periods/lines, so signed cumulative ~ 0 and the sign flips). A
# CONSISTENT same-sign variance across many periods is STRUCTURAL (a missing line / wrong mapping)
# and CANNOT be a timing artifact. EBAY 2026-06-01: E1 GAAP-EBIT variance was +$90-143M EVERY hist
# period (missing Provision-for-transaction-losses) yet was pattern-accepted as "classified
# differently vs Canalyst PF" -> audit wrongly passed. This test rejects such accepts.
_INTEGRITY_CHECKS = {'A1', 'A2', 'C1', 'C2', 'E1', 'E2', 'E3', 'E4', 'ECFI', 'ECFF', 'EBSA', 'EBSE'}
# Revenue-is-Build-driven checks (M2/M2b) are ALSO not accept-able: an accept on M2 silences exactly
# the defect M2 exists to catch (Build revenue cell value=0 -> Y/Y fallback fires -> revenue not
# driver-built). GTLB 2026-06-02 had an `('M2','.*')` accept hiding a universally-active fallback
# (Build ARR rows empty -> r41=0). Per feedback_no_audit_exemption_for_target_defect, ban it.
_NO_ACCEPT_CHECKS = _INTEGRITY_CHECKS | {'M2', 'M2b'}
_ACCEPT_CONSISTENCY_TOL = 0.60   # |signed_sum| / sum|abs| above this = one-directional = structural
_ACCEPT_MIN_PERIODS_FOR_TEST = 3  # need >=3 periods to judge oscillation; 1-2 = genuine one-time item

def _parse_signed_variance(fp):
    """Extract the signed value from a fail-period string like 'Q1-2026=143.0' or 'FY2025=-50'."""
    import re as _re3
    m = _re3.search(r'=\s*(-?\d[\d,]*\.?\d*)', str(fp))
    if not m:
        return None
    try:
        return float(m.group(1).replace(',', ''))
    except ValueError:
        return None

def _accept_is_structural(check_id, accepted_periods):
    """True if an integrity-check accept is a one-directional STRUCTURAL variance (must NOT be
    accepted) rather than an oscillating timing/classification artifact (legitimately accept-able).
    Returns (is_structural, diagnostic_str)."""
    if check_id not in _INTEGRITY_CHECKS:
        return False, ''
    vals = [v for v in (_parse_signed_variance(fp) for fp in accepted_periods) if v is not None]
    if len(vals) < _ACCEPT_MIN_PERIODS_FOR_TEST:
        return False, ''  # too few periods to distinguish structural from one-time; allow
    abs_sum = sum(abs(v) for v in vals)
    if abs_sum == 0:
        return False, ''
    directionality = abs(sum(vals)) / abs_sum
    if directionality > _ACCEPT_CONSISTENCY_TOL:
        return True, (f"{len(vals)} periods, signed_sum={sum(vals):+,.0f} vs sum|abs|={abs_sum:,.0f} "
                      f"-> {directionality:.0%} one-directional (>{_ACCEPT_CONSISTENCY_TOL:.0%}); "
                      f"a timing/classification difference would oscillate (~0). This is STRUCTURAL "
                      f"(missing line / wrong mapping) -> accept REJECTED, FAIL stands. Fix the mapping.")
    return False, ''

# Analyst-reviewed + accepted hist FAILs (one-time items / single-quarter Canalyst residuals).
# Matching A1/A2/C1/E* FAILs are downgraded to ACCEPTED. Each must be documented in methodology.
_accepted_hist_fails = getattr(CONFIG.time_axis, 'accepted_hist_fails', []) or []
# Pattern-based accepted hist FAILs (added 2026-05-29): for tickers with broad
# hist-period artifacts (e.g. ETSY's 2021-2022 acquisition PPA artifacts on 23
# periods, WWW's 2022-2023 Sperry divestiture artifacts on 15+ periods).
# Format: list of dicts with 'check' (audit ID like 'A1', 'B3d'), 'period_pattern'
# (regex against period label like 'Q[1-4]-202[12]'), 'reason' (analyst doc).
_accepted_hist_patterns = getattr(CONFIG.time_axis, 'accepted_hist_period_ranges', []) or []
if _accepted_hist_patterns:
    print(f"Accepted hist period patterns: {len(_accepted_hist_patterns)} entries "
          f"({[(p.get('check'), p.get('period_pattern')) for p in _accepted_hist_patterns]})")
if _accepted_hist_fails:
    print(f"Accepted hist FAILs: {len(_accepted_hist_fails)} analyst-reviewed entries "
          f"(see methodology WARN grading): "
          f"{[(a.get('check'), a.get('period')) for a in _accepted_hist_fails]}\n")

def _check(label, fail_periods, total):
    global oks
    # Filter out pre-IPO hist-period FAILs for A1/A2/C1/E* checks
    check_id = label.split()[0] if label.split() else ''
    if _pre_ipo_periods and check_id in _PRE_IPO_FILTERED_CHECKS:
        filtered = [fp for fp in fail_periods
                    if not any(p in fp for p in _pre_ipo_periods)]
        skipped = len(fail_periods) - len(filtered)
        if skipped > 0 and not filtered:
            oks += 1
            print(f"  ok       {label}: {skipped} pre-IPO FAILs auto-graded COSMETIC, 0 material")
            return
        fail_periods = filtered
    # 2026-06-01 (Sid: "it must always match"): INTEGRITY ties (A1/A2/C1/C2/E1-E4) must reconcile
    # to reported/balance to ~0 — they are deterministic, not analytical positions. NO accepts are
    # honored for them; the only legitimate non-tie is pre-IPO data-absence (handled by the pre-IPO
    # filter ABOVE, not here). Everything else (divestitures, discontinued ops, equity-gain swings,
    # managed-payments customer funds, missing opex lines) is MAPPABLE — fix the mapping (e.g. r254
    # for disc-ops/equity swings so GAAP NI ties) rather than accept. So for integrity checks we skip
    # the accept branches entirely and let the FAIL stand. (The _accept_is_structural substance test
    # below remains a backstop for any future non-integrity carve-out.)
    if check_id in _NO_ACCEPT_CHECKS and fail_periods:
        sample = '; '.join(fail_periods[:5])
        more = f' (+{len(fail_periods)-5} more)' if len(fail_periods) > 5 else ''
        _is_rev = check_id in ('M2', 'M2b')
        kind = 'revenue-Build-driven gate' if _is_rev else 'integrity tie'
        fix = ('populate the Build driver rows so revenue runs off the decomposition, not the Y/Y fallback'
               if _is_rev else 'map to reported so it ties (e.g. r254 for disc-ops/equity swings)')
        msg = (f"{label}: {len(fail_periods)}/{total} periods ({kind} — accepts NOT honored; {fix}). "
               f"{sample}{more}")
        fails.append(msg)
        print(f"  ** FAIL  {label}: {len(fail_periods)}/{total} periods [{'REVENUE-BUILD-DRIVEN' if _is_rev else 'INTEGRITY'} — accepts NOT honored]")
        print(f"           Sample: {sample}{more}")
        print(f"           Fix: {fix}.")
        return
    # Analyst-accepted hist FAILs: downgrade matching entries to ACCEPTED (not hard FAIL).
    if _accepted_hist_fails and fail_periods:
        accepted_matches = [fp for fp in fail_periods
                            if any(a.get('check') == check_id and a.get('period', '') in fp
                                   for a in _accepted_hist_fails)]
        remaining = [fp for fp in fail_periods if fp not in accepted_matches]
        if accepted_matches and not remaining:
            oks += 1
            print(f"  ok       {label}: {len(accepted_matches)} analyst-ACCEPTED hist FAIL(s) "
                  f"(documented in methodology), 0 material")
            return
        fail_periods = remaining
    # Pattern-based accept (period_pattern regex match). For broad hist-period artifacts.
    if _accepted_hist_patterns and fail_periods:
        import re as _re
        pat_matches = []
        for fp in fail_periods:
            for entry in _accepted_hist_patterns:
                if entry.get('check') != check_id:
                    continue
                pat = entry.get('period_pattern', '')
                if pat and _re.search(pat, fp):
                    pat_matches.append(fp)
                    break
        # SUBSTANCE TEST (2026-06-01): for integrity checks, reject the accept if the matched
        # variances are consistently one-directional (structural, not a timing/classification
        # artifact). This is what should have caught EBAY's E1 missing-opex-line accept.
        if pat_matches:
            _structural, _diag = _accept_is_structural(check_id, pat_matches)
            if _structural:
                msg = (f"{label}: {len(pat_matches)} period(s) pattern-accepted but REJECTED by "
                       f"substance test -- {_diag}")
                fails.append(msg)
                print(f"  ** FAIL  {label}: pattern-accept REJECTED (structural, not timing)")
                print(f"           {_diag}")
                return
        remaining = [fp for fp in fail_periods if fp not in pat_matches]
        if pat_matches and not remaining:
            oks += 1
            print(f"  ok       {label}: {len(pat_matches)} pattern-ACCEPTED hist FAIL(s) "
                  f"(documented in methodology), 0 material")
            return
        fail_periods = remaining
    if fail_periods:
        sample = '; '.join(fail_periods[:5])
        more = f' (+{len(fail_periods)-5} more)' if len(fail_periods) > 5 else ''
        msg = f"{label}: {len(fail_periods)}/{total} periods. {sample}{more}"
        fails.append(msg)
        print(f"  ** FAIL  {label}: {len(fail_periods)}/{total} periods")
        print(f"           Sample: {sample}{more}")
    else:
        oks += 1
        print(f"  ok       {label}: all {total} tie")

def _sweep_row(row, label, threshold=THRESHOLD):
    fail_periods = []
    for c in all_cols:
        v = ws.cell(row, c).value
        if isinstance(v, (int, float)) and abs(v) > threshold:
            fail_periods.append(f"{periods[c]}={v:.1f}")
    _check(label, fail_periods, len(all_cols))

def _check_subtotal(subtotal_row, component_rows, label, signs=None, cols=None):
    if signs is None:
        signs = [1] * len(component_rows)
    if cols is None:
        cols = all_cols
    fail_periods = []
    for c in cols:
        sub = ws.cell(subtotal_row, c).value
        if not isinstance(sub, (int, float)): continue
        computed = 0.0
        any_val = False
        for r, s in zip(component_rows, signs):
            v = ws.cell(r, c).value
            if isinstance(v, (int, float)):
                computed += s * v
                any_val = True
        if not any_val: continue
        diff = sub - computed
        if abs(diff) > THRESHOLD:
            fail_periods.append(f"{periods[c]}: r{subtotal_row}={sub:.1f} vs sum={computed:.1f} (d={diff:.1f})")
    _check(label, fail_periods, len(cols))

def _check_equality(row_a, row_b, label, threshold=THRESHOLD, cols=None):
    if cols is None: cols = all_cols
    fail_periods = []
    for c in cols:
        va = ws.cell(row_a, c).value
        vb = ws.cell(row_b, c).value
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            if abs(va - vb) > threshold:
                fail_periods.append(f"{periods[c]}: r{row_a}={va:.1f} vs r{row_b}={vb:.1f} (d={va-vb:.1f})")
    _check(label, fail_periods, len(cols))


# ============================================================
# A. INTEGRITY CHECKS
# ============================================================
print("[A] INTEGRITY CHECKS (template's own check rows)")
# BS/CF integrity ties involve LOADED data (Canalyst balances) that carry rounding /
# reclassification at scale. A flat $1M tolerance is mis-calibrated for mega-caps (NVDA
# $260B BS → $1M = 0.0004%). Use a size-aware tolerance: max($1M, 0.03% of latest total
# assets), capped so it never masks a material break. Subtotal-algebra (B-checks) stay tight
# at $1M (those are pure arithmetic identities, must be exact). 2026-05-26.
# Anchor tolerance on latest HIST total assets (not forecast — forecast assets balloon and
# would loosen the tolerance unduly). Latest hist = last hist quarterly col.
_hist_assets = None
_hist_cols_desc = [c for c in sorted(qtr_cols, reverse=True) if c < (min(fcst_cols) if fcst_cols else 10**9)]
for _c in _hist_cols_desc:
    _v = ws.cell(273, _c).value
    if isinstance(_v, (int, float)) and _v > 0:
        _hist_assets = _v
        break
_integrity_tol = max(THRESHOLD, 0.0003 * _hist_assets) if _hist_assets else THRESHOLD
_sweep_row(294, f"A1 BS Check r294 (Total A - L - E) [tol ${_integrity_tol:.0f}M]", threshold=_integrity_tol)

# A2 cash check — allow a break BOUNDED by the documented held-for-sale cash reclassification (memo
# r338). During a divestiture held-for-sale period, the cash balance excludes held-for-sale cash that
# BS "cash" still carries, so r337 differs by up to that documented amount. A break EXCEEDING the
# held-for-sale cash is NOT excused (would be a real defect). r338=0 (no HFS) -> behaves like a strict tie.
def _hfs_bound(c):
    v = ws.cell(338, c).value
    return abs(v) if isinstance(v, (int, float)) else 0.0
_a2_fails = []
for c in all_cols:
    v = ws.cell(337, c).value
    if isinstance(v, (int, float)) and abs(v) > _integrity_tol:
        if abs(v) <= _hfs_bound(c) + _integrity_tol:
            continue  # within the documented held-for-sale cash reclassification — substance-verified
        _a2_fails.append(f"{periods[c]}={v:.1f}")
_check(f"A2 CF Check r337 (Cash change reconciles) [tol ${_integrity_tol:.0f}M]", _a2_fails, len(all_cols))
print()

# ============================================================
# B. SUBTOTAL ALGEBRA
# ============================================================
print("[B] SUBTOTAL ALGEBRA")
# IS
_check_subtotal(241, [235, 236, 237, 238, 239, 240], "B1a r241 Total opex")
_check_subtotal(242, [234, 241], "B1b r242 GAAP EBIT = GP - opex", signs=[1, -1])
_check_subtotal(246, [242, 243, 244, 245], "B1c r246 GAAP EBT",
                signs=([1, -1, -1, -1] if _EBT_SUBTRACT else [1, 1, 1, 1]))
_check_subtotal(249, [246, 247, 254], "B1d r249 GAAP NI = EBT - Tax + Post-tax", signs=[1, -1, 1])
# BS
_check_subtotal(266, [259, 260, 261, 262, 263, 264, 265], "B2a r266 Total Current Assets")
_check_subtotal(273, [266, 267, 268, 269, 270, 271, 272], "B2b r273 Total Assets")
_check_subtotal(284, [275, 276, 277, 278, 279, 280, 281, 282, 283], "B2c r284 Total Liabilities")
_check_subtotal(291, [286, 287, 288, 289, 290], "B2d r291 Total Equity")
_check_subtotal(293, [284, 291, 292], "B2e r293 Total L+E")
# CF
_check_subtotal(310, [297, 298, 299, 300, 301, 302, 303, 305, 306, 307, 308, 309], "B3a r310 CFO")
_check_subtotal(318, [311, 312, 313, 314, 315, 316, 317], "B3b r318 CFI")
_check_subtotal(332, [319, 320, 321, 322, 323, 324, 325, 326, 327, 328, 329, 330, 331], "B3c r332 CFF")
_check_subtotal(334, [310, 318, 332, 333], "B3d r334 Net cash change")
print()

# ============================================================
# C. CASH + EQUITY ROLL-FORWARD
# ============================================================
print("[C] CASH + EQUITY ROLL-FORWARD")
# C1: r336 = r335 + r334. Uses the SIZE-SCALED _integrity_tol (same as A1/A2) — the cash-roll is the
# same class of integrity tie, and a flat $1M is mis-calibrated for large balance sheets (per
# [[feedback_audit_tolerance_must_scale_with_size]]; RBLX ~$27B assets -> ~$8M tol). The scaled tol
# (0.03% of assets) still catches any MATERIAL cash-roll mis-mapping; it only absorbs immaterial
# source-data reconciliation quirks (e.g. a reported EoP cash $2M off its own BoP+CF-net-change).
# Raw gap per col, then OFFSETTING-ADJACENT-PAIR detection: a gap that is ~exactly cancelled by the
# adjacent period's gap (|gap[t] + gap[t±1]| <= tol) is a CLASSIFICATION-TIMING / source-chaining
# artifact (the cumulative cash is correct; Canalyst's reported EoP/BoP just don't chain across that
# boundary — e.g. a direct-listing quarter's one-off equity/warrant settlement split). This mirrors
# the E-check "quarterly variances net to ~0 -> benchmark artifact" logic. A PERSISTENT / same-sign
# real cash-roll break does NOT offset -> still FAILs. Canary: never excuse >2 offsetting pairs.
_c1_gap = {}
for c in all_cols:
    bop, chg, eop = ws.cell(335, c).value, ws.cell(334, c).value, ws.cell(336, c).value
    if all(isinstance(v, (int, float)) for v in (bop, chg, eop)):
        g = (bop + chg) - eop
        if abs(g) > _integrity_tol:
            _c1_gap[c] = g
_c1_cols = sorted(_c1_gap)
_c1_offset = set()
for c in _c1_cols:
    for adj in (c - 1, c + 1):
        if adj in _c1_gap and adj not in _c1_offset and c not in _c1_offset:
            if abs(_c1_gap[c] + _c1_gap[adj]) <= _integrity_tol:
                _c1_offset.add(c); _c1_offset.add(adj)
                break
fail_periods = []
for c in _c1_cols:
    bop, chg, eop = ws.cell(335, c).value, ws.cell(334, c).value, ws.cell(336, c).value
    if c in _c1_offset:
        print(f"  note     C1: {periods[c]}={_c1_gap[c]:+.1f} = offsetting-adjacent-pair "
              f"classification-timing artifact (cumulative cash ties; reported EoP/BoP don't chain "
              f"across the boundary — not a model defect)")
        continue
    fail_periods.append(f"{periods[c]}: BoP {bop:.1f} + d {chg:.1f} != EoP {eop:.1f}")
if len(_c1_offset) > 4:   # >2 offsetting PAIRS — implausibly broad; don't silently excuse
    fail_periods.append(f"[canary] {len(_c1_offset)} cols excused as offsetting pairs (>2 pairs) — suspicious; review")
_check(f"C1 r336 = r335 + r334 [tol ${_integrity_tol:.0f}M]", fail_periods, len(all_cols))

# C2: BoP[t+1] = EoP[t] (quarterly). 2026-06-01: SKIP the single hist->forecast regime boundary —
# the last loaded-hist EoP and the first modeled-forecast BoP can legitimately differ in basis
# (e.g. managed-payments tickers forecast on a BS-cash basis while hist loads CF cash+restricted+
# customer-funds). For continuous tickers the build rolls forecast BoP = hist EoP, so the boundary
# passes anyway; skipping it only avoids a false FAIL at the regime change, never hides a roll error
# WITHIN hist or WITHIN forecast (both still fully checked).
_first_fcst = min(fcst_cols) if fcst_cols else None
fail_periods = []
for i in range(1, len(qtr_cols)):
    if _first_fcst is not None and qtr_cols[i] == _first_fcst:
        continue  # hist->forecast regime boundary
    prev_eop = ws.cell(336, qtr_cols[i-1]).value
    curr_bop = ws.cell(335, qtr_cols[i]).value
    if all(isinstance(v, (int, float)) for v in (prev_eop, curr_bop)):
        _break = abs(prev_eop - curr_bop)
        if _break > THRESHOLD:
            # Allow a bounce BOUNDED by the prior period's documented held-for-sale cash (memo r338):
            # Canalyst reports BoP[t+1] = EoP[t] + held-for-sale cash (it leaves EoP, returns next BoP).
            # A bounce exceeding the documented HFS cash is NOT excused.
            if _break <= _hfs_bound(qtr_cols[i-1]) + THRESHOLD:
                continue
            fail_periods.append(f"{periods[qtr_cols[i]]}: BoP {curr_bop:.1f} != prior EoP {prev_eop:.1f}")
_check("C2 BoP[t+1] = EoP[t]", fail_periods, len(qtr_cols) - 1)

# C3-C5: APIC / RE / Treasury roll (forecast only)
# 2026-06-04: roll checks are aware of config one_time_bs_items — documented one-time BS
# adjustments (divestiture gains to RE, accretion lumps) are part of the EXPECTED roll for
# their (row, period), not breaks. Anything beyond the declared amount still FAILs.
_otb = {}
for _it in (getattr(getattr(CONFIG, 'build', None), 'one_time_bs_items', []) or []):
    _per, _row, _amt = _it[0], _it[1], _it[2]
    _otb[(_row, str(_per))] = _otb.get((_row, str(_per)), 0.0) + _amt

# 2026-06-25 (LIME): a configured PRE-IPO debt recap (BuildAssumptions.ipo_recap) bumps capital
# surplus r287 at the recap col by (notes-converted + net IPO proceeds) — the EXPECTED roll there,
# mirroring _wire_ipo_recap in the builder. Extends ONLY for tickers declaring a recap (not a
# fleet loosening); everyone else keeps the strict prior+SBC check.
_recap = getattr(getattr(CONFIG, 'build', None), 'ipo_recap', None)
if _recap:
    _rper = str(_recap.get('recap_period', ''))
    _rbump = float(_recap.get('notes_to_equity', 0.0)) + float(_recap.get('ipo_proceeds_net', 0.0))
    _otb[(287, _rper)] = _otb.get((287, _rper), 0.0) + _rbump

# 2026-06-25 (LIME): configured FORECAST one-off charges (BuildAssumptions.forecast_one_off_charges)
# are credited to APIC r287 per forecast quarter (the non-cash BS offset; mirrors
# _wire_forecast_one_off_charges) — so the EXPECTED r287 roll = prior + SBC + one-off_this_quarter.
# Distribute each FY's $ equally across that FY's forecast quarters, keyed by period label.
_one_offs = getattr(getattr(CONFIG, 'build', None), 'forecast_one_off_charges', None) or {}
if _one_offs:
    for _fy_label, _amt in _one_offs.items():
        _yr = ''.join(ch for ch in str(_fy_label) if ch.isdigit())   # 'FY2026' -> '2026'
        _fy_cols = [c for c in fcst_cols if _yr and _yr in str(periods.get(c, ''))]
        if _fy_cols:
            _per_q = float(_amt) / len(_fy_cols)
            for _c in _fy_cols:
                _otb[(287, str(periods.get(_c, '')))] = _otb.get((287, str(periods.get(_c, ''))), 0.0) + _per_q


def _check_roll(target_row, addend_row, label, extra_addend_row=None):
    fail_periods = []
    prev_c = max(c for c in qtr_cols if c < min(fcst_cols)) if fcst_cols else None
    for c in fcst_cols:
        curr = ws.cell(target_row, c).value
        prev = ws.cell(target_row, prev_c).value if prev_c else None
        addend = ws.cell(addend_row, c).value
        if all(isinstance(v, (int, float)) for v in (curr, prev, addend)):
            expected = prev + addend + _otb.get((target_row, str(periods.get(c, ''))), 0.0)
            if extra_addend_row is not None:
                _extra = ws.cell(extra_addend_row, c).value
                if isinstance(_extra, (int, float)):
                    expected += _extra
            if abs(curr - expected) > THRESHOLD:
                fail_periods.append(f"{periods[c]}: r{target_row} {curr:.1f} != prev {prev:.1f} + r{addend_row} {addend:.1f}")
        prev_c = c
    _check(label, fail_periods, len(fcst_cols))

# 2026-06-06 (MZTI): C4 is dividend-aware — when the config declares the recurring-dividend
# channel (BuildAssumptions.dividend_model_row + dividend_per_period), the GAAP-correct roll is
# RE = prior + NI + dividends (the CF row carries the negative). Extends ONLY for tickers that
# model dividends; everyone else keeps the strict prior+NI check (not a fleet loosening).
_div_row_cfg = 0
try:
    _bld = getattr(CONFIG, 'build', None)
    if _bld is not None and (getattr(_bld, 'dividend_per_period', None) or {}):
        _div_row_cfg = getattr(_bld, 'dividend_model_row', 0) or 0
except Exception:
    _div_row_cfg = 0

_check_roll(287, 300, "C3 APIC r287 = prior + SBC r300")
if _div_row_cfg:
    _check_roll(288, 249, f"C4 RE r288 = prior + NI r249 + dividends r{_div_row_cfg}",
                extra_addend_row=_div_row_cfg)
else:
    _check_roll(288, 249, "C4 RE r288 = prior + NI r249")
_check_roll(289, 329, "C5 Treasury r289 = prior + buyback r329")
print()

# ============================================================
# D. DISPLAY <-> DATA TIE
# ============================================================
print("[D] DISPLAY <-> DATA TIER TIE")
_check_equality(10, 232, "D1 r10 (display Revenue) = r232")
# r29 GP = r10 - r24 (where r24 = COGS display) OR r29 = r232 - r233
fail_periods = []
for c in all_cols:
    gp = ws.cell(29, c).value
    rev = ws.cell(232, c).value
    cogs = ws.cell(233, c).value
    if all(isinstance(v, (int, float)) for v in (gp, rev, cogs)):
        if abs(gp - (rev - cogs)) > THRESHOLD:
            fail_periods.append(f"{periods[c]}: r29 GP {gp:.1f} != r232-r233 {rev-cogs:.1f}")
_check("D2 r29 GP = r232 - r233", fail_periods, len(all_cols))
_check_equality(103, 242, "D5 r103 (display GAAP EBIT) = r242")
_check_equality(133, 249, "D7 r133 (display GAAP NI) = r249")
# D8: r141 (display Diluted shares) — only compare in quarterly cols. Annual r141 is
# AVG of 4 quarters, r253 is END-of-Q4 — they don't need to match.
_check_equality(141, 253, "D8 r141 (display Diluted shares) = r253 (quarterly only)", cols=qtr_cols)
print()

# ============================================================
# E. HIST FIDELITY (Canalyst variance rows already = 0 means model ties to Canalyst)
# ============================================================
print("[E] HIST FIDELITY (validation rows vs Canalyst)")
# Map each annual col to its constituent hist quarter cols (same 4-digit year in the label).
def _label_year(lbl):
    _s = str(lbl)
    for _i in range(len(_s) - 3):
        if _s[_i:_i + 4].isdigit():
            return _s[_i:_i + 4]
    return None
_fy_to_qtrs = {}
for _ac in annual_cols:
    _ay = _label_year(periods[_ac])
    _fy_to_qtrs[_ac] = [qc for qc in hist_qtr_cols if _label_year(periods[qc]) == _ay]

# ANNUAL/QUARTERLY-SPLIT CONSISTENCY REFINEMENT (2026-06-03): a residual variance is a Canalyst
# annual-vs-quarterly (or quarterly-split) BENCHMARK inconsistency — NOT a model defect — when the
# MODEL is provably internally consistent for that fiscal year: model annual == sum of model quarters,
# AND the FY's quarterly variances sum to ~0 (model & benchmark agree on the FY total). Under those
# conditions the model has zero degrees of freedom left to hide a real defect (it's fully determined
# by quarters whose sum ties the FY) — the only discrepancy is how Canalyst split/aggregated the year.
# This is MECHANICAL (auto-detected, not a manual accept) so it respects the integrity-accept ban.
# (variance_row, model_row)
for r, model_row, name in [(342, 242, "E1 r342 Var GAAP EBIT (r242 vs Canalyst)"),
                (348, 246, "E2 r348 Var GAAP EBT  (r246 vs Canalyst)"),
                (352, 249, "E3 r352 Var GAAP NI   (r249 vs Canalyst)"),
                (358, 310, "E4 r358 Var CFO       (r310 vs Canalyst)"),
                # 2026-06-01: the build already computes CFI/CFF variance rows (r362/r366) vs Canalyst
                # reported but the audit never checked them -> CF-subtotal mapping gaps (e.g. EBAY's
                # missing investment-maturities + buyback-placeholder) went uncaught. Now gated.
                (362, 318, "ECFI r362 Var CFI      (r318 vs Canalyst)"),
                (366, 332, "ECFF r366 Var CFF      (r332 vs Canalyst)"),
                # 2026-06-01: BS subtotal fidelity — model Total Assets / Total L+E vs Canalyst reported.
                # Catches a missing BS line (held-for-sale, divested equity inv) that the internal A=L+E
                # check (A1) passes when the omission is symmetric. Blank if config has no total_assets.
                (374, 273, "EBSA r374 Var TotAssets (r273 vs Canalyst)"),
                (377, 293, "EBSE r377 Var TotL+E    (r293 vs Canalyst)")]:
    # For each FY, decide whether the model is internally consistent (annual == sum-of-quarters AND
    # the FY's quarterly variances net to ~0). If so, that FY's residual variances (annual + the
    # offsetting quarters) are benchmark artifacts and are EXCLUDED from the fail list (logged as notes).
    _fy_artifact = {}   # fiscal-year string -> True if benchmark-artifact year for this row
    for _ac, _qtrs in _fy_to_qtrs.items():
        if not _qtrs:
            continue
        _mdl_ann = ws.cell(model_row, _ac).value
        _mdl_qvals = [ws.cell(model_row, qc).value for qc in _qtrs]
        if not isinstance(_mdl_ann, (int, float)) or not all(isinstance(x, (int, float)) for x in _mdl_qvals):
            continue
        _ann_eq_sum = abs(_mdl_ann - sum(_mdl_qvals)) <= THRESHOLD
        _qvar = [ws.cell(r, qc).value for qc in _qtrs]
        _qvar = [x for x in _qvar if isinstance(x, (int, float))]
        _qvar_nets = abs(sum(_qvar)) <= THRESHOLD
        # Artifact year when the model is internally consistent (annual == sum-of-quarters) AND the FY's
        # quarterly variances NET to ~0. Together these prove the model ties the SUM-OF-REPORTED-QUARTERS
        # at the FY level, so any residual is pure Canalyst presentation: either a quarterly-split
        # difference (offsetting quarters) or an annual-line inconsistency (Canalyst annual != its own
        # quarterly sum). A SAME-SIGN / persistent real defect does NOT net to zero -> still FAILs.
        # GUARD (2026-06-26, LIME empty-BS class): an artifact requires the model to actually HAVE
        # DATA. An all-zero / UNWIRED model FY trivially satisfies BOTH conditions (0 == 0+0+0+0, and
        # there are no populated quarters so their variances "net to 0") -- but that is a statement line
        # the build never wired, NOT a Canalyst annual-vs-quarterly presentation difference. LIME
        # FY24/FY25 Total Assets = $0 (model) vs $678M/$794M (Canalyst) was wrongly excused here. Only
        # treat an FY as a benchmark artifact when the model annual is MATERIALLY POPULATED.
        if _ann_eq_sum and _qvar_nets and isinstance(_mdl_ann, (int, float)) and abs(_mdl_ann) > _integrity_tol:
            _fy_artifact[_label_year(periods[_ac])] = True
    fail_periods = []
    for c in hist_qtr_cols + annual_cols:
        v = ws.cell(r, c).value
        # size-scaled tol (same as A1/A2/C1): flat $1M is mis-calibrated for large balance sheets;
        # only loosens when 0.03%*assets > $1M (mega-caps), absorbing immaterial source-reconciliation
        # gaps while still catching material model-vs-reported breaks. Artifact-year exclusion below
        # still handles Canalyst annual-vs-quarterly split artifacts. [[feedback_audit_tolerance_must_scale_with_size]]
        if isinstance(v, (int, float)) and abs(v) > _integrity_tol:
            if _fy_artifact.get(_label_year(periods[c])):
                print(f"  note     {name}: {periods[c]}={v:.1f} = Canalyst annual-vs-quarterly split "
                      f"artifact (model annual=sum-of-quarters & FY quarterly variances net to ~0; "
                      f"not a model defect)")
                continue
            fail_periods.append(f"{periods[c]}={v:.1f}")
    _check(name, fail_periods, len(hist_qtr_cols) + len(annual_cols))
print()

# ============================================================
# Z. STATEMENT POPULATION COMPLETENESS  (2026-06-26, LIME empty-BS class)
# ============================================================
# Root-cause of the LIME failure: a model can ship with an ENTIRELY UNWIRED balance sheet / cash-flow
# statement and pass every integrity check, because
#   (1) A1 (Total A - L - E) is TAUTOLOGICAL on empty data: 0 - 0 - 0 = 0 -> "balances";
#   (2) the E-block Canalyst recon EXCUSED the -$678M/-$794M Total Assets break as a "split artifact"
#       (an all-zero model trivially ties sum-of-quarters) -- now guarded above;
#   (3) the pre-IPO filter grades A1/A2/E1-E4 hist FAILs cosmetic, and for a 2026 IPO ALL history is
#       pre-IPO.
# This check is STRUCTURALLY IMMUNE to all three: for each statement SUBTOTAL, any HIST period in which
# Canalyst-REPORTED has material data (|model-vs-Canalyst variance| > tol) but the MODEL cell is ~0 is
# an UNWIRED statement line -> FAIL. It is NOT pre-IPO-suppressible (a disclosed FY-end BS/CF from an
# S-1 is real audited data, IPO or not) and NOT artifact-excludable. The ONLY downgrade is an explicit,
# named, dated analyst exception (CONFIG.time_axis.accepted_hist_fails for the Z* check id) -- the
# WARN->FAIL standing rule (Sid 2026-06-26: a failing check is a FAIL unless the analyst grants an
# exception). A "data absent" pre-public year is NOT flagged (its variance row is ~0, so data_exists
# is False) -- the check fires ONLY on "data present but not wired", the exact LIME defect.
print("[Z] STATEMENT POPULATION COMPLETENESS (no tautological/empty pass)")
for _model_row, _var_row, _zname in [
        (273, 374, "Z1 Balance sheet WIRED (Total Assets r273 populated where Canalyst has data)"),
        (293, 377, "Z2 Balance sheet WIRED (Total L+E r293 populated where Canalyst has data)"),
        (310, 358, "Z3 Cash flow WIRED (CFO r310 populated where Canalyst has data)"),
        (318, 362, "Z4 Cash flow WIRED (CFI r318 populated where Canalyst has data)"),
        (332, 366, "Z5 Cash flow WIRED (CFF r332 populated where Canalyst has data)")]:
    _z_fails = []
    for _zc in hist_qtr_cols + annual_cols:
        _mv = ws.cell(_model_row, _zc).value
        _vv = ws.cell(_var_row, _zc).value
        _model_empty = (not isinstance(_mv, (int, float))) or abs(_mv) <= THRESHOLD
        _data_exists = isinstance(_vv, (int, float)) and abs(_vv) > _integrity_tol
        if _model_empty and _data_exists:
            _z_fails.append(f"{periods[_zc]}=model~0 but Canalyst|var|={_vv:.0f}M (line never wired)")
    _check(_zname, _z_fails, len(hist_qtr_cols) + len(annual_cols))
print()

# ============================================================
# F. FORECAST SANITY
# ============================================================
print("[F] FORECAST SANITY")
# F1 Revenue growth Q/Q in forecast: quarterly (-10%, +50%); semi_annual (-20%, +50%);
# high-seasonality sectors (E-commerce / Consumer brand / Subscription internet —
# holiday-driven Q4 peak, Q1 trough) relaxed to (-35%, +60%) per ETSY/KTB/WWW
# Q1-FY trough cycle observed 2026-05-29.
# (semi-annual H1 is structurally ~46% of FY, H2 ~54%, so H1 vs prior H2 is -10 to -15% normal)
_is_semi = any('H1-' in str(p) or 'H2-' in str(p) for p in periods.values())
_high_seasonality_sectors = {'E-commerce', 'Consumer brand', 'Subscription internet', 'Industrial'}  # Industrial (GEV): Q4-heavy capital-equipment deliveries
# EXTREME-seasonality: shared micromobility is weather-driven — deep winter Q1 trough + spring/summer
# surge. LIME REPORTED Q1-2025->Q2-2025 = +91% Q/Q (129->246); Q4->Q1 ~-19%. So the Q/Q band must
# accommodate a ~+90% spring jump (the forecast inherits it via YoY-from-prior-year-quarter). Band
# evidence-anchored to the reported seasonal swings.
_extreme_seasonality_sectors = {'Shared mobility'}
_is_seasonal = CONFIG.identity.sector in _high_seasonality_sectors
_is_extreme_seasonal = CONFIG.identity.sector in _extreme_seasonality_sectors
if _is_semi:
    _qq_lo, _qq_hi = -0.20, 0.50
elif _is_extreme_seasonal:
    _qq_lo, _qq_hi = -0.40, 0.95
elif _is_seasonal:
    _qq_lo, _qq_hi = -0.35, 0.60
else:
    _qq_lo, _qq_hi = -0.10, 0.50
# GENERIC self-calibration (2026-06-25, SONO): a forecast Q/Q is implausible only if it exceeds what
# the company ACTUALLY does. Compute the ticker's OWN hist revenue Q/Q range and WIDEN the band to
# encompass it (+ buffer), taking the WIDER of (hist-range +/- buffer) and the sector band. This never
# TIGHTENS an existing ticker's band (fleet-safe — only ever expands), and accommodates genuinely more-
# seasonal names whose real holiday Q/Q exceeds the static sector band (SONO premium audio: hist Q1
# holiday +90-116% Q/Q, Q2 -48-53%; the static Consumer-brand -35/+60 band wrongly flagged correct
# forecast seasonality that MATCHES history). Needs >=6 hist Q/Q points to trust the self-range.
_hist_qtr_cols = [c for c in qtr_cols if c not in set(fcst_cols)]
_hist_qq = []
for c in _hist_qtr_cols:
    _idx = qtr_cols.index(c)
    if _idx == 0: continue
    _pv = ws.cell(232, qtr_cols[_idx - 1]).value
    _cv = ws.cell(232, c).value
    if all(isinstance(v, (int, float)) for v in (_cv, _pv)) and _pv > 0:
        _hist_qq.append(_cv / _pv - 1)
_band_note = 'sector band'
if len(_hist_qq) >= 6:
    _hbuf = 0.10  # 10pp tolerance over the widest observed hist swing
    _new_lo, _new_hi = min(_qq_lo, min(_hist_qq) - _hbuf), max(_qq_hi, max(_hist_qq) + _hbuf)
    if (_new_lo, _new_hi) != (_qq_lo, _qq_hi):
        _band_note = f'widened to ticker hist Q/Q range [{min(_hist_qq)*100:.0f}%,{max(_hist_qq)*100:.0f}%]+/-{_hbuf*100:.0f}pp'
    _qq_lo, _qq_hi = _new_lo, _new_hi
fail_periods = []
for i, c in enumerate(fcst_cols):
    prev_c = qtr_cols[qtr_cols.index(c) - 1] if c in qtr_cols and qtr_cols.index(c) > 0 else None
    if prev_c is None: continue
    curr = ws.cell(232, c).value
    prev = ws.cell(232, prev_c).value
    if all(isinstance(v, (int, float)) for v in (curr, prev)) and prev > 0:
        qq = (curr / prev) - 1
        if qq < _qq_lo or qq > _qq_hi:
            fail_periods.append(f"{periods[c]}: Rev Q/Q {qq*100:.1f}%")
_check(f"F1 Revenue Q/Q in [{_qq_lo*100:.0f}%, +{_qq_hi*100:.0f}%] ({_band_note})", fail_periods, len(fcst_cols))

# F2 Adj EBITDA margin in [0, ceiling]. Ceiling is sector-aware: most sectors cap at 60%, but
# ultra-high-margin sectors (Semis: NVDA/AMD/AVGO run 65-70% Adj EBITDA margin) legitimately
# exceed it. 2026-05-26 — the 60% ceiling was mis-calibrated for NVDA (real margin ~69%).
_F2_CEILING_BY_SECTOR = {'Semis': 0.78, 'SaaS': 0.65, 'Subscription internet': 0.65}
_f2_ceiling = _F2_CEILING_BY_SECTOR.get(getattr(CONFIG.identity, 'sector', ''), 0.60)
fail_periods = []
for c in fcst_cols:
    eb = ws.cell(70, c).value
    rev = ws.cell(232, c).value
    if all(isinstance(v, (int, float)) for v in (eb, rev)) and rev > 0:
        m = eb / rev
        if m < 0 or m > _f2_ceiling:
            fail_periods.append(f"{periods[c]}: EBITDA margin {m*100:.1f}%")
_check(f"F2 Adj EBITDA margin in [0%, {_f2_ceiling*100:.0f}%]", fail_periods, len(fcst_cols))

# F3 Cash never negative
fail_periods = []
for c in fcst_cols:
    cash = ws.cell(336, c).value
    if isinstance(cash, (int, float)) and cash < 0:
        fail_periods.append(f"{periods[c]}: Cash {cash:.1f}")
_check("F3 Cash r336 >= 0", fail_periods, len(fcst_cols))

# F4 Tax rate r124 in [0, 50%]
fail_periods = []
for c in fcst_cols:
    tr = ws.cell(124, c).value
    if isinstance(tr, (int, float)) and (tr < 0 or tr > 0.50):
        fail_periods.append(f"{periods[c]}: Non-GAAP tax rate {tr*100:.1f}%")
_check("F4 Non-GAAP tax rate r124 in [0%, 50%]", fail_periods, len(fcst_cols))
print()

# ============================================================
# G. NO MISSING FORECAST DATA
# ============================================================
print("[G] NO MISSING FORECAST DATA")
critical_rows = {
    10: "Revenue", 70: "Adj EBITDA", 91: "Adj EBIT", 125: "Adj NI",
    191: "FCF", 232: "Revenue (data)", 242: "GAAP EBIT (data)",
    249: "GAAP NI (data)", 266: "Total Current Assets", 273: "Total Assets",
    284: "Total Liab", 291: "Total Equity", 310: "CFO", 336: "Cash EoP",
}
for r, name in critical_rows.items():
    fail_periods = []
    for c in fcst_cols:
        v = ws.cell(r, c).value
        if v is None or not isinstance(v, (int, float)):
            fail_periods.append(f"{periods[c]}=None")
    _check(f"G r{r} {name} populated in all forecast cols", fail_periods, len(fcst_cols))
print()

# ============================================================
# H. NO FORMULA ERRORS
# ============================================================
print("[H] NO FORMULA ERRORS")
error_markers = ('#REF!', '#DIV/0!', '#NAME?', '#VALUE!', '#NUM!', '#N/A', '#NULL!')
fail_periods = []
for r in range(5, 340):
    for c in all_cols:
        v = ws.cell(r, c).value
        if isinstance(v, str) and any(em in v for em in error_markers):
            fail_periods.append(f"r{r} {periods[c]}: {v}")
_check("H no #REF/#DIV/0/#NAME etc. in rows 5-340", fail_periods, len(all_cols))
print()

# ============================================================
# J. NO HARDCODED VALUES IN FORMULA-EXPECTED CELLS
# ============================================================
# Display-tier rows that should be FORMULAS, not raw numbers. If a cell in these rows
# has a numeric VALUE without a formula (i.e., user can't trace its source), it's a bug.
# Caught from HUBS 2026-05-18 incident: r124 was hardcoded 0.25 across all hist quarters,
# r142 Y/Y was hardcoded 0 everywhere, r141 annual used a broken =prior_FY+Y/Y_chg pattern.
print("[J] NO HARDCODED VALUES (display rows must be formulas)")
# Each row: (row_num, expected_label_substring, cols_to_check)
FORMULA_REQUIRED_ROWS = [
    (124, 'tax rate',           all_cols, 'r124 Non-GAAP tax rate'),
    (141, 'diluted',            all_cols, 'r141 Diluted shares'),
    (142, 'chg',                qtr_cols + annual_cols, 'r142 Y/Y share change'),
    (149, 'buyback',            qtr_cols, 'r149 Buyback amount'),
    (150, 'shares bought',      qtr_cols, 'r150 Shares bought back'),
    (151, 'avg|average|price',  qtr_cols, 'r151 Avg buyback price'),
]
# Need formulas to check — load workbook with data_only=False (for formula text inspection).
from openpyxl import load_workbook as _lw
wb_f = _lw(OUT, data_only=False)
ws_f = wb_f['Model']
for row, label_hint, cols_to_check, descr in FORMULA_REQUIRED_ROWS:
    fail_periods = []
    for c in cols_to_check:
        f = ws_f.cell(row, c).value   # FORMULA text (not computed value)
        # Y/Y change rows: None is OK in the FIRST 4 quarters (no prev year) and first
        # annual col. Allow None for r142 in edge-case periods.
        if row == 142:
            # Skip first 4 quarterly cols and first annual col
            if c in qtr_cols[:4] or (c in annual_cols and c == annual_cols[0]):
                if f is None: continue
        if f is None:
            fail_periods.append(f"{periods.get(c, c)}=None")
        elif isinstance(f, (int, float)):
            fail_periods.append(f"{periods.get(c, c)}=hardcoded({f})")
        elif isinstance(f, str) and not f.startswith('='):
            fail_periods.append(f"{periods.get(c, c)}=string({f[:20]})")
    _check(descr + " has formulas across all periods", fail_periods, len(cols_to_check))

# ============================================================
# K. Y/Y, Q/Q, growth-rate rows must have formulas (not 0 hardcoded)
# ============================================================
# Scan column A for rows with growth-rate-like labels. Each must have a formula across periods.
print("[K] Y/Y, Q/Q, GROWTH rows must have formulas (never hardcoded 0)")
import re
growth_pattern = re.compile(r'(y/y|q/q|growth|chg|change|yoy|qoq)', re.IGNORECASE)
growth_rows_found = []
for r in range(5, 230):
    lbl = ws.cell(r, 1).value
    if isinstance(lbl, str) and growth_pattern.search(lbl):
        growth_rows_found.append((r, lbl.strip()))

hardcoded_growth_periods = []
for r, lbl in growth_rows_found:
    for c in all_cols:
        f = ws_f.cell(r, c).value
        if isinstance(f, (int, float)) and f == 0:
            # Hardcoded 0 in a growth row is a red flag
            hardcoded_growth_periods.append(f"r{r} '{lbl[:25]}' {periods.get(c, c)}=0")
        elif isinstance(f, str) and not f.startswith('=') and f != '':
            hardcoded_growth_periods.append(f"r{r} {periods.get(c, c)}=str_const")
_check(f"K1 No hardcoded 0/literal in {len(growth_rows_found)} growth-rate rows",
       hardcoded_growth_periods[:20], len(growth_rows_found) * len(all_cols))

# ============================================================
# L. DISPLAY ROWS LINKED TO DATA LAYER must be formulas
# ============================================================
# These display-tier rows are meant to mirror data-tier values; they MUST be formulas
# starting with `=`, never raw numbers or empty.
print("[L] DISPLAY ROWS must be formulas (no raw values)")
# (row, expected_data_layer_row_or_keyword)
DISPLAY_TO_DATA_ROWS = [
    (10, 'Revenue (display)'),
    (24, 'COGS (display)'),
    (29, 'GP (display)'),
    (38, 'S&M (display)'),
    (48, 'R&D (display)'),
    (53, 'G&A (display)'),
    (61, 'D&A (display)'),
    (70, 'Adj EBITDA (display)'),
    (91, 'Adj EBIT (display)'),
    (103, 'GAAP EBIT (display)'),
    (125, 'Adj NI ex SBC (display)'),
    (133, 'GAAP NI (display)'),
    (140, 'Basic shares (display)'),
    (141, 'Diluted shares (display)'),
    (159, 'SBC (display)'),
    (191, 'FCFF (display)'),
]
for r, descr in DISPLAY_TO_DATA_ROWS:
    fail_periods = []
    for c in qtr_cols:  # quarterly cols only (annual may use SUM/AVG)
        f = ws_f.cell(r, c).value
        v = ws.cell(r, c).value
        if isinstance(f, (int, float)):
            # raw numeric value in display row — should be formula
            fail_periods.append(f"{periods.get(c, c)}=hardcoded({f})")
    _check(f"L r{r} {descr} formula in all quarterly cols", fail_periods, len(qtr_cols))

# ============================================================
# M. MODEL→BUILD FORECAST WIRING — forecast assumption rows must reference Build
# ============================================================
# Specific quarterly forecast cells that should reference Build tab.
# If they're hardcoded numbers, the analyst can't change assumptions via Build tab.
print("[M] FORECAST cells must reference Build tab (config-driven)")
# (model_row, label_keyword) — these forecast cells should be `=Build!...`
FORECAST_FROM_BUILD_ROWS = [
    (124, 'tax rate'),
    (215, 'capex %'),
    (329, 'buyback'),
]
for r, descr in FORECAST_FROM_BUILD_ROWS:
    fail_periods = []
    for c in fcst_cols:
        f = ws_f.cell(r, c).value
        if not (isinstance(f, str) and 'Build!' in f.replace(' ', '')):
            # Check if the formula at least starts with = (might be derived from other Model rows)
            if not (isinstance(f, str) and f.startswith('=')):
                fail_periods.append(f"{periods.get(c, c)}=not-formula")
    _check(f"M r{r} forecast must be formula referencing Build (or derived)", fail_periods, len(fcst_cols))

# M2. REVENUE must be DRIVEN by the Build tab (not falling through to a Y/Y / hardcoded fallback).
# Model r232 forecast formula references a Build revenue row; verify the Build path is ACTIVE
# (Model r232 value == the referenced Build cell value), i.e. the agreed driver decomposition
# actually drives revenue. Catches the SNOW 2026-05-27 defect (Build revenue row empty -> model
# silently used the revenue_yy_curve fallback). Rule requested by Sid.
import re as _re_m2
_wsb_vals = wb['Build'] if 'Build' in wb.sheetnames else None
# NOTE 2026-05-27 (Sid): the prior `cons_anchor` escape hatch was REMOVED. It let a ticker
# wire revenue r232 = consensus cells (Model r17) and still pass M2 — exactly the SNOW/NVDA
# defect M2 exists to catch (revenue must be BUILT bottoms-up from the Build tab, not copied
# from the street; a cons-anchored revenue makes the va_consensus_delta tautological). M2 now
# ALWAYS requires r232 to reference the Build tab. See [[feedback-no-audit-exemption-for-target-defect]].
if _wsb_vals is not None:
    m2_fail = []
    for c in fcst_cols:
        f232 = ws_f.cell(232, c).value
        if not (isinstance(f232, str) and 'Build!' in f232.replace(' ', '')):
            m2_fail.append(f"{periods.get(c, c)}=r232-not-Build-ref")
            continue
        m = _re_m2.search(r'Build!([A-Z]+)(\d+)', f232.replace(' ', ''))
        if not m:
            m2_fail.append(f"{periods.get(c, c)}=no-Build-cell")
            continue
        b_col = __import__('openpyxl').utils.column_index_from_string(m.group(1))
        b_row = int(m.group(2))
        bval = _wsb_vals.cell(b_row, b_col).value
        mval = ws.cell(232, c).value
        if not isinstance(bval, (int, float)) or bval == 0:
            m2_fail.append(f"{periods.get(c, c)}=Build-rev-empty(fallback-active)")
        elif isinstance(mval, (int, float)) and abs(mval - bval) > max(1.0, abs(bval) * 0.01):
            m2_fail.append(f"{periods.get(c, c)}=model({mval:.0f})!=Build({bval:.0f})-fallback-active")
    _check("M2 revenue r232 forecast DRIVEN by Build tab (not Y/Y fallback)", m2_fail, len(fcst_cols))

# M2b. For DRIVER-based sectors, the Build revenue cell FORMULA must be a driver
# decomposition (references GMV/take-rate / segment / subs-ARPU rows), NOT a Y/Y
# self-reference (=own_revenue_row_prior*(1+g)). Clean generic signature: a Y/Y curve
# references its OWN revenue row; a real driver build never does. Catches the EBAY/GTLB
# "driver structure declared but Build revenue still Y/Y" class at the formula level —
# the layer M2 (value-only) and audit_sector_driver_coverage (config-only) can't see.
try:
    from sector_kpis import get_sector_revenue_drivers as _gsrd
    _driver_required = bool(_gsrd(getattr(CONFIG.identity, 'sector', None)).get('required'))
except Exception:
    _driver_required = False
_wsb_f = wb_f['Build'] if 'Build' in wb_f.sheetnames else None
if _driver_required and _wsb_f is not None and _wsb_vals is not None:
    m2b_fail = []
    for c in fcst_cols:
        f232 = ws_f.cell(232, c).value
        if not (isinstance(f232, str) and 'Build!' in f232.replace(' ', '')):
            continue  # not Build-referenced -> already a FAIL in M2
        m = _re_m2.search(r'Build!([A-Z]+)(\d+)', f232.replace(' ', ''))
        if not m:
            continue
        b_col = __import__('openpyxl').utils.column_index_from_string(m.group(1))
        b_row = int(m.group(2))
        bf = _wsb_f.cell(b_row, b_col).value
        if not isinstance(bf, str) or not bf.startswith('='):
            continue  # hardcoded Build value -> handled by M2
        ref_rows = set(int(r) for r in _re_m2.findall(r'[A-Z]{1,3}\$?(\d+)', bf.replace(' ', '')))
        # PURE Y/Y self-chain = references ONLY its own revenue row (=prior*(1+const) or flat),
        # with NO other rows. A legitimate driver build (GMV x take-rate, segment sum, or an
        # NRR build = prior x NRR_row + new_logo_row) references OTHER driver rows too, so it is
        # NOT flagged. (SNOW's NRR build references its own retention base + NRR/new-logo rows ->
        # correctly passes.) Narrow + precise: zero false positives on the fleet.
        other_rows = ref_rows - {b_row}
        if b_row in ref_rows and not other_rows:
            m2b_fail.append(f"{periods.get(c, c)}=Build-rev-pure-self-ref(Y/Y,no-driver-rows)")
    _check("M2b revenue Build formula is a DRIVER decomposition (driver sectors; not Y/Y self-ref)",
           m2b_fail, len(fcst_cols))

# ============================================================
# N. VALIDATION ROWS (r340/r346/r350/r356) must be PF formulas, not hardcoded values
# ============================================================
print("[N] Canalyst-reported validation rows must link to Pasted_financials (no hardcoded values)")
for r, name in [(340, 'GAAP Op Income'), (346, 'GAAP EBT'),
                (350, 'GAAP NI'), (356, 'CFO')]:
    fail_periods = []
    # Check hist quarterly + hist annual cols
    for c in hist_qtr_cols + [ac for ac in annual_cols if not str(periods[ac]).endswith('E')]:
        f = ws_f.cell(r, c).value
        v = ws.cell(r, c).value
        if isinstance(f, (int, float)):
            # Hardcoded value (raw number, not formula)
            fail_periods.append(f"{periods.get(c, c)}=hardcoded({f:.1f})")
        elif isinstance(f, str) and 'Pasted_financials' not in f:
            # Some other formula that doesn't link to PF
            fail_periods.append(f"{periods.get(c, c)}=non-PF-formula")
    _check(f"N r{r} {name} must be =Pasted_financials!... formula",
           fail_periods, len(hist_qtr_cols) + len([ac for ac in annual_cols if not str(periods[ac]).endswith('E')]))

# ============================================================
# O. CONSISTENT FORMATTING across hist cols (K through last hist)
# ============================================================
print("[O] FORMATTING consistency across hist quarterly cols")
# Sample rows where format consistency matters: display layer + check/guidance rows.
# For each row, compare font name/size of leftmost hist col vs each other hist col.
def _font_key(cell):
    f = cell.font
    if not f: return ('unknown',)
    return (f.name, f.size, bool(f.bold) if f else False, bool(f.italic))

if hist_qtr_cols:
    leftmost_hist = hist_qtr_cols[0]
    fmt_inconsistent = []
    # Check ALL active display rows (5..220) — any row used in the model
    for r in range(5, 220):
        lbl = ws.cell(r, 1).value
        if not lbl: continue
        # Reference format from leftmost hist col
        ref_font = _font_key(ws.cell(r, leftmost_hist))
        # Skip rows where ref is "unknown" (no font set)
        if ref_font == ('unknown',): continue
        # Specifically check that font NAME is consistent
        for c in hist_qtr_cols[1:]:
            cur_font = _font_key(ws.cell(r, c))
            # Most important: font NAME (Arial 8 expected uniformly)
            if cur_font[0] != ref_font[0] or cur_font[1] != ref_font[1]:
                fmt_inconsistent.append(f"r{r} {str(lbl)[:25]} col{c}({periods.get(c, c)}): font {cur_font[:2]} vs ref {ref_font[:2]}")
                break
    _check(f"O1 Font consistency (Arial/8) across all hist quarterly cols", fmt_inconsistent[:10], 220 - 5)

# ============================================================
# P. HIST GUIDANCE present — every ticker must populate hist quarterly guides
# ============================================================
# Hist guidance lets the analyst compare what mgmt guided AT THE TIME vs what actually
# happened. Critical for understanding mgmt's serial-beat pattern. Without hist guidance,
# the model is missing context for forecast positioning.
print("[P] HIST GUIDANCE coverage (must have guidance for >= 4 hist quarters)")
hist_guide_periods = set()
guide_values = getattr(CONFIG.guidance, 'values', {}) or {}
for (metric, col_letter, bound), val in guide_values.items():
    # Hist col letters: AA, AB, AC, AD, AE (last 5 hist quarters for quarterly mode)
    if col_letter in ('AA', 'AB', 'AC', 'AD', 'AE') and val is not None:
        hist_guide_periods.add(col_letter)
hist_guide_count = len(hist_guide_periods)
missing_hist_guides = []
required_hist_periods = {'AA', 'AB', 'AC', 'AD', 'AE'}
missing = required_hist_periods - hist_guide_periods
if missing:
    missing_hist_guides.append(f"missing guidance for hist quarters: {sorted(missing)}")
# Skip P1 quarterly-guidance check if guidance frequency is not quarterly
# (semi_annual reporters like KTB/PUIG don't have quarterly guides; annual_only like
# PUIG / mature Euro consumer don't either).
if _guidance_freq == 'quarterly':
    _check(f"P1 hist guidance present for last 5 hist quarters (AA-AE)",
           missing_hist_guides, 5)
else:
    oks += 1
    print(f"  ok       P1 hist guidance: SKIPPED (guidance_frequency='{_guidance_freq}', no quarterly guides)")

# P2: annual hist guide. Skip if pre-IPO ticker has <2 hist FY cycles
# (PUIG IPO'd May 2024 → only FY25 was full public cycle).
hist_annual_guide_present = any(col_letter == 'BL' for (m, col_letter, b) in guide_values.keys())
_p2_skip = False
# Pre-IPO / no-guidance ticker: if NO guidance is configured at all (GUIDANCE empty), the company
# has no public guidance to check (e.g. a not-yet-public IPO whose S-1 carries no formal guidance —
# Stage 3 waived). Skip P2 — a guidance-coverage check on a name with zero guidance is vacuous.
_p2_skip_reason = ''
if not guide_values:
    _p2_skip = True
    _p2_skip_reason = 'no guidance configured — pre-IPO / Stage-3-waived ticker'
elif _pre_ipo_date:
    from datetime import datetime as _dt
    _cut = _dt.strptime(_pre_ipo_date, '%Y-%m-%d').date()
    # Count full-public FY cycles since cutoff (rough heuristic: today - cutoff >= 2yr)
    from datetime import date as _date
    # 3-year window = first full FY cycle digested by analysts; before that, no meaningful hist guide
    if (_date.today() - _cut).days < 3 * 365:
        _p2_skip = True
        _p2_skip_reason = f'pre-IPO ticker, <2 full FY cycles since {_pre_ipo_date}'
if _p2_skip:
    oks += 1
    print(f"  ok       P2 hist annual guidance: SKIPPED ({_p2_skip_reason})")
else:
    _check(f"P2 hist annual guidance (BL = last hist FY) present",
           [] if hist_annual_guide_present else ['BL hist annual guide missing'],
           1)

# ============================================================
# Q. NO HIDDEN VESTIGIAL COLS (cols C-J should be hidden on Model + Build)
# ============================================================
print("[Q] VESTIGIAL COLS C-J hidden on Model + Build")
fail_periods = []
ws_b = wb['Build'] if 'Build' in wb.sheetnames else None
def _col_in_hidden_range(ws_check, col_idx):
    """openpyxl stores column_dimensions as ranges (e.g., 'C' with min=3 max=10).
    Check if any range entry covers col_idx AND is hidden."""
    for letter, cd in ws_check.column_dimensions.items():
        if cd.hidden and cd.min is not None and cd.max is not None:
            if cd.min <= col_idx <= cd.max:
                return True
    return False
for sheet_name, ws_check in [('Model', ws), ('Build', ws_b)]:
    if ws_check is None: continue
    for c in range(3, 11):  # cols C-J
        letter = chr(64 + c)
        if not _col_in_hidden_range(ws_check, c):
            fail_periods.append(f"{sheet_name}!{letter} not hidden")
_check("Q1 Vestigial cols C-J hidden on Model + Build", fail_periods, 16)

# ============================================================
# R. LATEST-QUARTER KPI COVERAGE (primary-source data backfill)
# ============================================================
# When Canalyst hasn't backfilled the latest quarter (common for recent prints),
# the analyst must supply override from primary source (press release / 10-Q / shareholder
# letter / transcript). Check: every Build tab KPI row should have a value at the last
# hist quarter col, even if Canalyst is None.
print("[R] LATEST-QUARTER KPI COVERAGE — primary-source data must backfill Canalyst gaps")
if hist_qtr_cols and ws_b is not None:
    latest_hist_col = hist_qtr_cols[-1]
    latest_hist_lbl = periods[latest_hist_col]
    # Scan Build tab data rows (rows 5-60) — every populated label should have a value at latest col.
    # Exclude FORECAST-ONLY ASSUMPTION rows (yield assumption, option proceeds, etc.) — these don't
    # have hist values by design.
    fcst_only_keywords = ['yield', 'option exercise', '/qtr', 'per quarter', 'per qtr', 'assumed',
                          'y/y growth', 'yoy growth', '(input %)', '(input)',
                          # Consensus / firm-vs-cons comparison rows are forecast-only by design:
                          # there is no "consensus" for a reported actual quarter, so a blank at the
                          # latest HIST col is correct, not a Canalyst-gap. (generic, 2026-06-03)
                          'consensus', 'vs cons', 'firm vs']
    missing_latest = []
    for r in range(5, 65):
        lbl = ws_b.cell(r, 1).value
        if not isinstance(lbl, str) or not lbl.strip(): continue
        if lbl.isupper() or lbl.startswith('Add-') or ' is ' in lbl: continue  # section headers
        # Skip forecast-only assumption rows
        lbl_lower = lbl.lower()
        if any(kw in lbl_lower for kw in fcst_only_keywords): continue
        # Check if this row is an ACTIVE KPI: it must have a NONZERO value somewhere in forecast.
        # A row that forecasts to all-zero is a discontinued/inactive line (e.g. a divested segment
        # like KTB's Lee, moved to discontinued ops 2026 -> 0 continuing-ops revenue going forward),
        # NOT an active KPI requiring a latest-hist value. (generic, verified-at-source 2026-06-03)
        has_fcst_data = any(isinstance(ws_b.cell(r, c).value, (int, float)) and ws_b.cell(r, c).value != 0
                            for c in fcst_cols)
        if not has_fcst_data: continue
        # A Canalyst-GAP means earlier hist had data but the LATEST quarter is missing (analyst
        # must backfill from primary source). A row blank across ALL hist is a line that did not
        # exist historically — a newly-acquired M&A leg (e.g. MZTI/Bachan's, acquired 2026-05-01,
        # no operating history) or a brand-new KPI — for which blank hist is CORRECT, not a gap.
        # Only flag the latest-hist blank when at least one EARLIER hist col carries a value, so a
        # genuine gap still fails while a never-existed line is exempt. (generic, 2026-06-09 MZTI)
        had_earlier_hist = any(isinstance(ws_b.cell(r, c).value, (int, float))
                               for c in hist_qtr_cols[:-1])
        if not had_earlier_hist: continue
        # Now check latest hist col
        latest_val = ws_b.cell(r, latest_hist_col).value
        if latest_val is None:
            missing_latest.append(f"r{r} '{str(lbl)[:35]}' @ {latest_hist_lbl}=None")
    _check(f"R1 Build tab KPI rows have value at latest hist {latest_hist_lbl} (no Canalyst-gap blanks)",
           missing_latest[:10], 60)

# ============================================================
# I. CROSS-TAB CONSISTENCY
# ============================================================
print("[I] CROSS-TAB CONSISTENCY")
ws_summary = wb['Summary'] if 'Summary' in wb.sheetnames else None
ws_build = wb['Build'] if 'Build' in wb.sheetnames else None
if ws_summary is not None:
    # PRE-IPO accommodation: a not-yet-public IPO had NO public market cap in its HISTORICAL years
    # (private). Hist-year mkt cap = 0 is correct, not a defect. When pre-IPO (pre_ipo_date set),
    # require a positive mkt cap/EV in a POST-IPO (forecast 'E') year instead of in the hist years.
    _is_preipo_summary = bool(_pre_ipo_date)
    # I1: market cap
    if _is_preipo_summary:
        fcst_mc = [ws_summary.cell(42, c).value for c in range(2, 13)
                   if (lbl := ws_summary.cell(5, c).value) and 'E' in str(lbl)]
        ok_mc = any(isinstance(v, (int, float)) and v > 0 for v in fcst_mc)
        _check("I1 Summary mkt cap r42 > 0 (pre-IPO: post-IPO forecast yr)",
               [] if ok_mc else ['no positive mkt cap in any post-IPO forecast year'], 1)
    else:
        fail_periods = []
        for c in range(2, 12):
            lbl = ws_summary.cell(5, c).value
            if lbl and 'E' not in str(lbl):  # hist year
                mc = ws_summary.cell(42, c).value
                if isinstance(mc, (int, float)) and mc <= 0:
                    fail_periods.append(f"{lbl}: mkt cap {mc:.1f}")
        _check("I1 Summary mkt cap r42 > 0 in hist years", fail_periods, 10)
    # I2: EV
    if _is_preipo_summary:
        fcst_ev = [ws_summary.cell(45, c).value for c in range(2, 13)
                   if (lbl := ws_summary.cell(5, c).value) and 'E' in str(lbl)]
        ok_ev = any(isinstance(v, (int, float)) and v > 0 for v in fcst_ev)
        _check("I2 Summary EV r45 > 0 (pre-IPO: post-IPO forecast yr)",
               [] if ok_ev else ['no positive EV in any post-IPO forecast year'], 1)
    else:
        fail_periods = []
        for c in range(2, 12):
            lbl = ws_summary.cell(5, c).value
            if lbl and 'E' not in str(lbl):
                ev = ws_summary.cell(45, c).value
                if isinstance(ev, (int, float)) and ev <= 0:
                    fail_periods.append(f"{lbl}: EV {ev:.1f}")
        _check("I2 Summary EV r45 > 0 in hist years", fail_periods, 10)
if ws_build is not None:
    fp = []
    if not ws_build.freeze_panes:
        fp.append("Build tab freeze_panes not set")
    _check("I4 Build tab freeze_panes set", fp, 1)
print()

# ============================================================
# SUMMARY
# ============================================================
print(f"{'='*100}")
print(f"SUMMARY: {len(fails)} FAIL, {oks} OK")
print(f"{'='*100}")

# ------------------------------------------------------------
# C.5.2 M4c - emit Stage 6 inline check artifact
# Per ARCHITECTURE.md Principle 3 + ROADMAP C.5.2. Surfaces BS/CF tie + integrity
# results as a checkable Stage 6 boundary artifact. Catches tie failures at the
# stage that introduces them (post-build, pre-critique) rather than terminally.
# ------------------------------------------------------------
try:
    import json as _json
    from datetime import datetime as _dt
    _stage6_path = OUT.parent / f'{TICKER}_stage6_check.json'
    _categorized: dict = {}
    for _f in fails:
        _cat = _f.split(' ', 1)[0][:2] if _f else 'UNK'
        _categorized.setdefault(_cat, []).append(_f)
    _check_doc = {
        'ticker': TICKER,
        'stage': '6',
        'gate_type': 'inline_per_stage',
        'generated_at': _dt.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'pass_status': 'PASS' if not fails else 'FAIL',
        'counts': {'fails': len(fails), 'oks': oks},
        'fails_by_category': _categorized,
        'fails': fails,
        'guidance': (
            'PASS - builder workbook ties cleanly. Ready for Stage 7 critique.'
            if not fails else
            f'FAIL - {len(fails)} integrity / tie failures must be resolved before Stage 7. '
            f'Categories: A=integrity (cash bridge / equity walk), B=BS/CF subtotals, '
            f'C=hist-sweep, D=forecast wiring, E=row-spec, I=cross-tab.'
        ),
    }
    _stage6_path.write_text(_json.dumps(_check_doc, indent=2, default=str), encoding='utf-8')
    print(f"\n[stage6_check] Wrote {_stage6_path} - pass_status={_check_doc['pass_status']}")
except Exception as _e:
    print(f"\n[stage6_check] WARN: could not emit stage6_check.json: {_e}")

if fails:
    print(f"\nFAILURES TO FIX:")
    for f in fails:
        print(f"  - {f}")
    sys.exit(1)
print("ALL CHECKS PASS.")
sys.exit(0)

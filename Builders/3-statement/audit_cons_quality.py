"""audit_cons_quality.py — cons-data integrity gate (2026-06-01, Sid directive: validation gaps).

va_delta compares MODEL vs CONS. If the CONS itself is internally broken, va_delta FAILs are
cons-data errors, NOT model defects — and chasing them as model defects (or worse, rationalizing
them) is wasted/wrong. This gate validates the consensus data BEFORE va_delta is trusted.

Checks:
  1. QUARTERLY<->ANNUAL CONSISTENCY (hard FAIL): for any metric+FY where >=3 quarterly cons cells
     AND the FY-annual cons cell exist, the 4 quarterly must sum to ~the annual (tol 15%). Catches
     the GTLB class: FY2027 quarterly adj_ebit cons 18/28/38/50 (sum 134) vs FY2027 annual 280 —
     the quarterly cons are placeholder/broken; the model (~248, close to the annual) was wrongly
     flagged by va_delta as +139% "over-divergence."
  2. PROVISIONAL cons (WARN): broker_panel_note flags hand-populated / "VA scrape pending" — va_delta
     FAILs against provisional cons are LOW-CONFIDENCE (need a VA refresh before treating as defects).
  3. STALE snapshot (WARN): snapshot_date > 30 days old.
  4. SPARSE coverage (WARN): a metric with <2 forward cons cells (va_delta low-confidence).

Writes {T}_cons_quality_check.json. Usage: python audit_cons_quality.py <TICKER>
"""
from __future__ import annotations
import sys, re, json, importlib
from pathlib import Path
from datetime import datetime, date
from collections import defaultdict

import openpyxl

QTR_ANNUAL_TOL = 0.15      # quarterly sum must be within 15% of the annual
SNAPSHOT_STALE_DAYS = 30

# --- C5/C6 dual-evidence cons-quality flags (2026-06-04, Sid-approved design) ---
# MINIMUM-SCOPE by construction: FCF-only; a flag requires BOTH checks to fire; consumers
# (va_delta) cap downgrades at 1 cell/ticker. Flags recompute from current config each run
# (self-expiring — a VA refresh that fixes the outlier clears the flag automatically).
CONV_FLOOR_BUFFER = 0.03       # C5: cons conversion must be >3pp BELOW the hist floor to fire
DIRECTION_EBITDA_MIN_G = 0.03  # C6: cons EBITDA growth must exceed +3% while cons FCF growth < 0
MIN_HIST_PAIRS = 2             # need >=2 hist actual (fcf, ebitda) pairs or no C5 evidence
# --- C5b/C6b MIRROR (2026-06-04 PM, Sid-approved extension): terminal-year cons cells that are
# implausibly RICH, dual-evidenced purely from cons-internal data (MNDY FY31 class):
GM_REVERSAL_MIN_BPS = 0.015    # C6b: cons GM jumps >150bps in one year...
GM_DECLINE_YEARS_MIN = 2       # ...after >=2 consecutive declining years (the artifact signature)
CONV_JUMP_MIN_PTS = 0.10       # C5b: cons FCF/EBITDA conversion jumps >10pts vs its own prior FY


def evaluate_fcf_quality_flags(cons_fcf_by_fy: dict, cons_ebitda_by_fy: dict,
                               hist_pairs: list) -> list:
    """Pure dual-evidence evaluator (testable). Inputs:
      cons_fcf_by_fy / cons_ebitda_by_fy: {fy_int: cons_value} FORWARD annuals
      hist_pairs: [(fcf_actual, ebitda_actual), ...] VA-actual hist years
    Returns [{'metric','period_fy','evidence':{...},'evidence_summary'}] — a flag ONLY when
    BOTH C5 (conversion < hist floor - buffer) AND C6 (FCF growth <0 while EBITDA growth >+3%,
    same source) fire for the same FY."""
    flags = []
    valid_pairs = [(f, e) for f, e in hist_pairs
                   if isinstance(f, (int, float)) and isinstance(e, (int, float)) and e]
    if len(valid_pairs) < MIN_HIST_PAIRS:
        return flags  # no hist evidence -> no flags (conservative)
    hist_convs = [f / e for f, e in valid_pairs]
    floor = min(hist_convs)
    for fy in sorted(cons_fcf_by_fy):
        fcf = cons_fcf_by_fy.get(fy)
        ebitda = cons_ebitda_by_fy.get(fy)
        if not (isinstance(fcf, (int, float)) and isinstance(ebitda, (int, float)) and ebitda):
            continue
        conv = fcf / ebitda
        c5 = conv < (floor - CONV_FLOOR_BUFFER)
        # C6 needs the prior FY in the same cons set
        c6 = False
        fcf_g = ebitda_g = None
        pf, pe = cons_fcf_by_fy.get(fy - 1), cons_ebitda_by_fy.get(fy - 1)
        if isinstance(pf, (int, float)) and pf and isinstance(pe, (int, float)) and pe:
            fcf_g = fcf / pf - 1
            ebitda_g = ebitda / pe - 1
            c6 = fcf_g < 0 and ebitda_g > DIRECTION_EBITDA_MIN_G
        if c5 and c6:
            summary = (f"cons FY{fy} FCF/EBITDA conversion {conv:.1%} is {floor - conv:+.1%}".replace('+', '')
                       + f" below the hist-actual floor {floor:.1%} (C5) AND cons FCF growth "
                       f"{fcf_g:+.1%} diverges from cons's own EBITDA growth {ebitda_g:+.1%} (C6)")
            flags.append({'metric': 'fcf', 'period_fy': fy,
                          'evidence': {'conv': round(conv, 4), 'hist_floor': round(floor, 4),
                                       'buffer': CONV_FLOOR_BUFFER, 'fcf_growth': round(fcf_g, 4),
                                       'ebitda_growth': round(ebitda_g, 4)},
                          'evidence_summary': summary})
    return flags


def evaluate_fcf_rich_flags(cons_fcf_by_fy: dict, cons_ebitda_by_fy: dict,
                            cons_gm_by_fy: dict) -> list:
    """C5b/C6b MIRROR (2026-06-04 PM, Sid-approved): terminal-year cons cells implausibly RICH.
    Dual evidence, BOTH purely cons-internal (no model inputs — the SNOW litmus holds):
      C6b — cons GM path REVERSES: declines >= GM_DECLINE_YEARS_MIN consecutive years then
            JUMPS > GM_REVERSAL_MIN_BPS in one year at FY_N (the NVDA/MNDY FY31 artifact
            signature; contradicts a monotone-compression trend with no operating driver).
      C5b — cons FCF/EBITDA conversion at the SAME FY_N jumps > CONV_JUMP_MIN_PTS vs its own
            FY_N-1 conversion.
    Inputs: forward annual cons dicts {fy: value}; cons_gm_by_fy = gross_profit/revenue.
    Returns flag dicts in the same shape as evaluate_fcf_quality_flags (metric='fcf')."""
    flags = []
    for fy in sorted(cons_fcf_by_fy):
        fcf, ebitda = cons_fcf_by_fy.get(fy), cons_ebitda_by_fy.get(fy)
        pf, pe = cons_fcf_by_fy.get(fy - 1), cons_ebitda_by_fy.get(fy - 1)
        if not all(isinstance(v, (int, float)) and v for v in (fcf, ebitda, pf, pe)):
            continue
        conv, prev_conv = fcf / ebitda, pf / pe
        c5b = (conv - prev_conv) > CONV_JUMP_MIN_PTS
        # C6b: GM declines for >= N consecutive years immediately before fy, then jumps at fy
        c6b = False
        gm_jump = None
        gm = cons_gm_by_fy.get(fy)
        gm_prev = cons_gm_by_fy.get(fy - 1)
        if isinstance(gm, (int, float)) and isinstance(gm_prev, (int, float)):
            gm_jump = gm - gm_prev
            if gm_jump > GM_REVERSAL_MIN_BPS:
                declines = 0
                y = fy - 1
                while True:
                    a, b = cons_gm_by_fy.get(y), cons_gm_by_fy.get(y - 1)
                    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a < b:
                        declines += 1
                        y -= 1
                    else:
                        break
                c6b = declines >= GM_DECLINE_YEARS_MIN
        if c5b and c6b:
            summary = (f"cons FY{fy} is implausibly RICH: GM path REVERSES +{gm_jump*10000:.0f}bps "
                       f"in one year after a multi-year decline (C6b) AND FCF/EBITDA conversion "
                       f"jumps {prev_conv:.1%} -> {conv:.1%} (+{(conv-prev_conv)*100:.0f}pts, C5b)")
            flags.append({'metric': 'fcf', 'period_fy': fy,
                          'evidence': {'conv': round(conv, 4), 'prev_conv': round(prev_conv, 4),
                                       'gm_jump_bps': round(gm_jump * 10000, 0)},
                          'evidence_summary': summary})
    return flags


def _parse_period(lbl: str):
    """('Q1-2027'|'Q2-2027E'|'FY2027E'|'H1-2026') -> (kind, year). kind in {'Q','FY','H'}."""
    if not lbl:
        return None, None
    m = re.match(r'(Q[1-4]|FY|H[12])-?(\d{4})', str(lbl).strip())
    if not m:
        return None, None
    tag = m.group(1)
    yr = int(m.group(2))
    kind = 'Q' if tag.startswith('Q') else ('H' if tag.startswith('H') else 'FY')
    return kind, yr


def audit(ticker: str) -> int:
    ticker = ticker.upper()
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    cons = cfg.consensus
    vals = cons.values or {}

    fails, warns = [], []
    print(f"\n{'='*88}\nCONS QUALITY AUDIT -- {ticker}  ({len(vals)} cons cells)\n{'='*88}")

    # col -> period label, from the live workbook row 3
    col_label = {}
    out_path = Path(str(cfg.identity.output_path))
    if out_path.exists():
        ws = openpyxl.load_workbook(out_path, data_only=True)['Model']
        from openpyxl.utils import get_column_letter
        for c in range(11, 72):
            lbl = ws.cell(row=3, column=c).value
            if lbl:
                col_label[get_column_letter(c)] = str(lbl)

    # group cons by metric
    by_metric = defaultdict(dict)   # metric -> {col: value}
    for (metric, col), v in vals.items():
        by_metric[metric][col] = v

    # 1. QUARTERLY <-> ANNUAL CONSISTENCY
    for metric, cells in by_metric.items():
        # bucket by FY: quarterly sum + annual value
        qsum = defaultdict(lambda: [0.0, 0])   # year -> [sum, count]
        annual = {}                            # year -> value
        for col, v in cells.items():
            lbl = col_label.get(col)
            kind, yr = _parse_period(lbl)
            if kind == 'Q' and isinstance(v, (int, float)):
                qsum[yr][0] += v
                qsum[yr][1] += 1
            elif kind == 'FY' and isinstance(v, (int, float)):
                annual[yr] = v
        for yr, (s, n) in qsum.items():
            if n >= 3 and yr in annual and annual[yr]:
                if n == 4:
                    # full coverage: strict two-sided check
                    delta = (s - annual[yr]) / abs(annual[yr])
                    bad = abs(delta) > QTR_ANNUAL_TOL
                    shown = s
                else:
                    # 2026-06-04 fix: partial coverage must NOT extrapolate 4/n — that assumes
                    # uniform seasonality and false-positives on seasonal metrics (ETSY FCF: Q1
                    # trough $70.9M actual; 3 fwd qtrs ×4/3 = $840M vs annual $687M "failed"
                    # though 630+70.9 = 700.9 ≈ annual). One-sided bound instead: the available
                    # quarters alone must not EXCEED the annual beyond tolerance.
                    delta = (s - annual[yr]) / abs(annual[yr])
                    bad = delta > QTR_ANNUAL_TOL
                    shown = s
                if bad:
                    fails.append(
                        f"[{metric} FY{yr}] quarterly cons sum ${shown:,.0f}M ({n} qtrs) vs ANNUAL cons "
                        f"${annual[yr]:,.0f}M = {delta:+.0%} (>±{QTR_ANNUAL_TOL:.0%}) -> cons internally "
                        f"INCONSISTENT; va_delta against it is unreliable. Fix the cons (reconcile "
                        f"quarterly to annual / VA-scrape) before treating va_delta FAILs as model defects.")

    # 2. PROVISIONAL cons
    note = (cons.broker_panel_note or '').lower()
    if any(k in note for k in ('hand-populated', 'scrape pending', 'placeholder', 'provisional', 'pending')):
        warns.append(f"cons is PROVISIONAL (broker_panel_note: \"{(cons.broker_panel_note or '')[:80]}\") "
                     f"-> va_delta FAILs are LOW-CONFIDENCE; a VA scrape is needed before treating them as model defects.")

    # 3. STALE snapshot
    try:
        snap = datetime.strptime(cons.snapshot_date, '%Y-%m-%d').date()
        age = (date.today() - snap).days
        if age > SNAPSHOT_STALE_DAYS:
            warns.append(f"cons snapshot {cons.snapshot_date} is {age} days old (>{SNAPSHOT_STALE_DAYS}) -> refresh.")
    except Exception:
        pass

    # 5. C5/C6 dual-evidence FCF cons-quality flags (2026-06-04). Forward annual cons fcf/ebitda
    # by FY + hist actual pairs (cons cells at NON-'E' FY labels = VA actuals).
    cons_fcf_fwd, cons_ebitda_fwd = {}, {}
    hist_fcf, hist_ebitda = {}, {}
    for (metric, col), v in vals.items():
        lbl = col_label.get(col, '')
        kind, yr = _parse_period(lbl)
        if kind != 'FY' or not isinstance(v, (int, float)):
            continue
        is_fwd = str(lbl).strip().endswith('E')
        if metric == 'fcf':
            (cons_fcf_fwd if is_fwd else hist_fcf)[yr] = v
        elif metric == 'adj_ebitda':
            (cons_ebitda_fwd if is_fwd else hist_ebitda)[yr] = v
    # hist EBITDA may live in reported_nongaap anchors instead of cons cells
    for per, metrics in (getattr(cfg, 'reported_nongaap', {}) or {}).items():
        m = re.match(r'FY(\d{4})$', str(per))
        if m and 'adj_ebitda' in metrics:
            hist_ebitda.setdefault(int(m.group(1)), metrics['adj_ebitda'])
    hist_pairs = [(hist_fcf[y], hist_ebitda[y]) for y in sorted(set(hist_fcf) & set(hist_ebitda))]
    flags = evaluate_fcf_quality_flags(cons_fcf_fwd, cons_ebitda_fwd, hist_pairs)
    # C5b/C6b mirror: cons GM path from gross_profit/revenue forward annuals
    cons_gp_fwd, cons_rev_fwd = {}, {}
    for (metric, col), v in vals.items():
        lbl = col_label.get(col, '')
        kind, yr = _parse_period(lbl)
        if kind == 'FY' and isinstance(v, (int, float)) and str(lbl).strip().endswith('E'):
            if metric == 'gross_profit':
                cons_gp_fwd[yr] = v
            elif metric == 'revenue':
                cons_rev_fwd[yr] = v
    cons_gm_fwd = {y: cons_gp_fwd[y] / cons_rev_fwd[y]
                   for y in set(cons_gp_fwd) & set(cons_rev_fwd) if cons_rev_fwd[y]}
    flags += evaluate_fcf_rich_flags(cons_fcf_fwd, cons_ebitda_fwd, cons_gm_fwd)
    quality_notes = getattr(cons, 'quality_notes', {}) or {}
    for fl in flags:
        note_key_hits = [n for k, n in quality_notes.items()
                         if str(fl['period_fy']) in str(k) and 'fcf' in str(k).lower()]
        fl['analyst_note'] = note_key_hits[0] if note_key_hits else None
        warns.append(f"[cons-quality FLAG] (fcf, FY{fl['period_fy']}): {fl['evidence_summary']}"
                     + (f" | ANALYST EVIDENCE: {fl['analyst_note']}" if fl['analyst_note'] else ''))
    if len(flags) > 1:
        warns.append(f"[cons-quality] {len(flags)} cells flagged — consumer downgrade CAP is 1: "
                     f"va_delta will apply NO downgrades. Refresh the VA scrape / escalate to analyst.")

    # 4. SPARSE coverage (forward metrics)
    for metric, cells in by_metric.items():
        fwd = sum(1 for col, v in cells.items()
                  if (_parse_period(col_label.get(col))[0] in ('Q', 'FY', 'H'))
                  and isinstance(v, (int, float))
                  and str(col_label.get(col, '')).endswith('E'))
        if fwd < 2:
            warns.append(f"[{metric}] only {fwd} FORWARD cons cell(s) -> sparse; va_delta low-confidence.")

    for w in warns:
        print(f"  [WARN] {w}")
    for f in fails:
        print(f"  ** FAIL {f}")
    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {len(fails)} FAIL, {len(warns)} WARN -> {pass_status}")

    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    try:
        check = {'ticker': ticker, 'audit': 'audit_cons_quality',
                 'generated_at': datetime.now().isoformat(timespec='seconds'),
                 'pass_status': pass_status, 'any_warn': bool(warns),
                 'counts': {'fail': len(fails), 'warn': len(warns)},
                 'flags': flags,   # C5/C6 dual-evidence cells (va_delta consumes; cap 1)
                 'fails': fails, 'warns': warns,
                 'guidance': ('FAIL — consensus data is internally inconsistent (quarterly vs annual). '
                              'Fix the cons before trusting va_delta.') if fails else 'PASS — cons internally consistent.'}
        (out_path.parent / f"{ticker}_cons_quality_check.json").write_text(json.dumps(check, indent=1), encoding='utf-8')
        print(f"[cons_quality_check] Wrote {ticker}_cons_quality_check.json - {pass_status}")
    except Exception as e:
        print(f"[cons_quality_check] could not write: {e}")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_cons_quality.py <TICKER>")
        sys.exit(2)
    sys.exit(1 if audit(sys.argv[1]) > 0 else 0)

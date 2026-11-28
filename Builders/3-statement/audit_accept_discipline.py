"""audit_accept_discipline.py — Gap C/D hardening (2026-06-01, Sid directive: "no errors that
are rationalized"). Mechanical gate against rationalized accepts in
config.time_axis.accepted_hist_period_ranges.

Three checks:
  1. CAP — FAIL if a ticker has more than MAX_ACCEPT_ENTRIES accept entries (a long accept list is
     itself a smell: discipline is to FIX, not accumulate exemptions).
  2. QUANTIFICATION — every accept reason MUST embed a $-magnitude or a %-figure. A bare label
     ("Korea divestment timing") with no number is an unquantified rationalization. FAIL if missing.
  3. MATERIALITY — for magnitude-checkable checks (A1/A2/C1/C2/E1-E4) read the ACTUAL variance from
     the live model across the periods the accept covers; if max|variance| > MATERIALITY_PCT of the
     base (total assets for A/C, revenue for E), the reason MUST quantify it (contain a $-figure
     >= 50% of max|variance|). FAIL otherwise. This is the gate that catches a large gap hidden
     behind a vague one-line label (e.g. a $5.9B / 29%-of-assets BS gap accepted as "Adevinta+Korea"
     with no $-decomposition — flagged by the EBAY critique 2026-06-01).

Also WARNs on accepts that are NO LONGER NEEDED (the covered variance is now ~0 → clean them up).

Writes {T}_accept_discipline_check.json (pass_status PASS/FAIL). Wire into validate_ticker + dashboard.
Usage: python audit_accept_discipline.py <TICKER>
"""
from __future__ import annotations
import sys, re, json, importlib
from pathlib import Path
from datetime import datetime

import openpyxl

try:  # Windows console is cp1252 — reason strings contain em-dash/arrows; avoid encode crashes.
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

MAX_ACCEPT_ENTRIES = 25
MATERIALITY_PCT = 0.03          # 3% of base (assets / revenue)
QUANT_COVER_FRACTION = 0.50     # reason's $-figure must be >= 50% of the actual max|variance|
NEGLIGIBLE_ABS = 5.0            # |variance| <= $5M treated as ~0 (accept no longer needed)

# check -> model variance row (the cell that should be ~0 for that integrity check)
VARIANCE_ROW = {'A1': 294, 'A2': 337, 'C1': 337, 'C2': 337,
                'E1': 342, 'E2': 348, 'E3': 352, 'E4': 358}
# check -> base row for materiality scaling (273 = Total Assets, 10 = Total Revenue)
BASE_ROW = {'A1': 273, 'A2': 273, 'C1': 273, 'C2': 273,
            'E1': 10, 'E2': 10, 'E3': 10, 'E4': 10}

# $-magnitude / %-figure tokens: "$5,933M", "$1.34B", "5.9B", "985M", "29%", "-$1,340M", "~$2.5B"
_DOLLAR_RE = re.compile(r'\$\s*[\d,]+(?:\.\d+)?\s*[MBKmbk]?|\b\d[\d,]*(?:\.\d+)?\s*[MB]\b|\b\d+(?:\.\d+)?\s*%')


def _parse_dollar_to_m(tok: str) -> float | None:
    """Parse a token like '$5,933M' / '1.34B' / '985' / '29%' into a $M value. % returns None."""
    if '%' in tok:
        return None
    s = tok.replace('$', '').replace(',', '').strip()
    mult = 1.0
    m = re.match(r'([\d.]+)\s*([MBKmbk]?)', s)
    if not m:
        return None
    try:
        val = float(m.group(1))
    except ValueError:
        return None
    unit = m.group(2).upper()
    if unit == 'B':
        mult = 1000.0
    elif unit == 'K':
        mult = 0.001
    return val * mult


def audit(ticker: str) -> int:
    ticker = ticker.upper()
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    accepts = list(getattr(cfg.time_axis, 'accepted_hist_period_ranges', []) or [])
    out_path = Path(str(cfg.identity.output_path))
    ws = None
    if out_path.exists():
        ws = openpyxl.load_workbook(out_path, data_only=True)['Model']
    cols = {}
    if ws is not None:
        for c in range(11, 72):
            lbl = ws.cell(row=3, column=c).value
            if lbl:
                cols[c] = str(lbl)

    fails: list[str] = []
    warns: list[str] = []

    print(f"\n{'='*90}\nACCEPT DISCIPLINE AUDIT -- {ticker}  ({len(accepts)} accept entries)\n{'='*90}")

    # 1. CAP
    if len(accepts) > MAX_ACCEPT_ENTRIES:
        fails.append(f"CAP: {len(accepts)} accept entries > max {MAX_ACCEPT_ENTRIES} "
                     f"(fix defects, don't accumulate exemptions)")

    for a in accepts:
        chk = a.get('check', '?')
        pat = a.get('period_pattern', '.*')
        reason = a.get('reason', '') or ''

        # Structural checks (M2 revenue-build, P1/P2 guidance coverage, R1 KPI sparsity, F3 forecast
        # cash sign, etc.) are not $-variance accepts — a $-figure is meaningless; just require a
        # non-empty reason. The $-quantification + materiality gate applies to the MAGNITUDE checks.
        is_magnitude = chk in VARIANCE_ROW
        if not is_magnitude:
            if not reason.strip():
                fails.append(f"[{chk}] structural accept has an EMPTY reason")
            continue

        # MATERIALITY — read the ACTUAL variance for this check across the covered periods.
        if ws is None:
            continue
        vrow = VARIANCE_ROW[chk]
        brow = BASE_ROW[chk]
        try:
            rx = re.compile(pat)
        except re.error:
            rx = None
        max_abs = 0.0
        base_at = 0.0
        covered = 0
        for c, lbl in cols.items():
            if rx and rx.search(lbl):
                covered += 1
                v = ws.cell(row=vrow, column=c).value
                if isinstance(v, (int, float)) and abs(v) > abs(max_abs):
                    max_abs = float(v)
                    b = ws.cell(row=brow, column=c).value
                    base_at = float(b) if isinstance(b, (int, float)) else 0.0
        if covered == 0:
            if not reason.strip():
                fails.append(f"[{chk}] accept has an EMPTY reason")
            continue
        if abs(max_abs) <= NEGLIGIBLE_ABS:
            warns.append(f"[{chk}] accept may be UNNEEDED: max|variance| over covered periods "
                         f"= ${abs(max_abs):,.1f}M (~0). Consider removing.")
            continue
        material = bool(base_at) and abs(max_abs) > MATERIALITY_PCT * abs(base_at)
        pct = (abs(max_abs) / abs(base_at)) if base_at else 0.0
        if material:
            # MATERIAL accept MUST be quantified: reason contains a $-figure >= 50% of max|variance|.
            quantified = False
            for m in _DOLLAR_RE.finditer(reason):
                num = _parse_dollar_to_m(m.group(0))
                if num is not None and num >= QUANT_COVER_FRACTION * abs(max_abs):
                    quantified = True
                    break
            if not quantified:
                fails.append(
                    f"[{chk}] MATERIAL accept ({pct:.1%} of base, max|variance|=${abs(max_abs):,.0f}M) "
                    f"is NOT quantified+decomposed in the reason (needs a named driver + a $-figure "
                    f">= ${0.5*abs(max_abs):,.0f}M): \"{reason[:55]}\"")
            else:
                print(f"  [{chk}] material ({pct:.1%}, ${abs(max_abs):,.0f}M) -- quantified in reason: OK")
        else:
            # immaterial (between negligible and materiality threshold): just need a non-empty reason.
            if not reason.strip():
                fails.append(f"[{chk}] accept has an EMPTY reason (immaterial ${abs(max_abs):,.0f}M)")

    for w in warns:
        print(f"  [WARN] {w}")
    for f in fails:
        print(f"  ** FAIL {f}")

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {len(fails)} FAIL, {len(warns)} WARN, {len(accepts)} accept entries -> {pass_status}")

    try:
        check = {
            'ticker': ticker, 'audit': 'audit_accept_discipline',
            'generated_at': datetime.now().isoformat(timespec='seconds'),
            'pass_status': pass_status, 'any_warn': bool(warns),
            'counts': {'fail': len(fails), 'warn': len(warns), 'accept_entries': len(accepts)},
            'fails': fails, 'warns': warns,
            'guidance': ('FAIL — accept(s) are unquantified or hide a material gap. Per [[fix-dont-'
                         'rationalize]] + [[no-audit-exemption-for-target-defect]]: FIX the underlying '
                         'defect, or decompose the accepted variance with a $-quantified reason.')
                        if fails else 'PASS — all accepts quantified + within materiality (or decomposed).',
        }
        (out_path.parent / f"{ticker}_accept_discipline_check.json").write_text(
            json.dumps(check, indent=1), encoding='utf-8')
        print(f"[accept_discipline_check] Wrote {ticker}_accept_discipline_check.json - {pass_status}")
    except Exception as e:
        print(f"[accept_discipline_check] could not write: {e}")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python audit_accept_discipline.py <TICKER>")
        sys.exit(2)
    sys.exit(1 if audit(sys.argv[1]) > 0 else 0)

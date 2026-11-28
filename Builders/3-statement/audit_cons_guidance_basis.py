"""audit_cons_guidance_basis.py — catches a CONSENSUS value that is a DIFFERENT BASIS/METRIC
than what the company actually reports & guides (the RBLX 2026-06-10 failure class).

Failure it prevents: the RBLX Adj EBITDA cons was pulled from a single broker's model line
(Morgan Stanley) which carried RBLX's *Covenant* (bookings-basis) Adj EBITDA ~1,583, while RBLX
*guides* the *headline* (revenue-basis) Adj EBITDA $185-325M (mid ~255). The model, cons, hist
anchors and the config guide were ALL on the covenant basis, so every existing cross-check
(va_delta, hist_nongaap, guidance_sanity) agreed *tautologically*. The only thing that breaks a
tautology is the PRIMARY SOURCE. This gate makes the break mechanical:

  For any metric present in BOTH consensus and the (PRIMARY-SOURCED) filed guidance, at the same
  FY column, FAIL if |cons / guide_mid - 1| > RATIO_TOL (default 1.0 = 2x). A 2x+ gap is never a
  normal beat/sandbag — it means cons is a different basis/metric (bookings vs revenue, covenant
  vs headline) than the company reports. cons-Adj-EBITDA 1,583 vs guide-mid 255 = 6.2x -> FAIL.

This ONLY works if `config.guidance.values` is primary-sourced from the filing (8-K / press
release), NOT the aggregator. That requirement is the companion rule (documented in the VA-pull
skill): guidance + hist non-GAAP anchors come from the company filing, never VA.

Usage: python audit_cons_guidance_basis.py <TICKER>
"""
import sys
import importlib
from pathlib import Path

HERE = Path(__file__).resolve().parent

RATIO_TOL = 1.0   # cons within [0.5x, 2x] of guide midpoint; beyond = wrong-basis flag


def run(ticker: str) -> int:
    sys.path.insert(0, str(HERE / 'config_examples'))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    cons = getattr(getattr(cfg, 'consensus', None), 'values', None) or {}
    guide = getattr(getattr(cfg, 'guidance', None), 'values', None) or {}
    if not cons or not guide:
        print(f"[cons_guidance_basis] {ticker}: no cons or no guidance configured -> N/A (skip)")
        return 0

    # guide midpoints: (metric, col) -> mid value
    guide_mid = {}
    for key, gval in guide.items():
        if not (isinstance(key, tuple) and len(key) == 3):
            continue
        metric, col, kind = key
        if kind == 'mid' and isinstance(gval, (int, float)):
            guide_mid[(metric, col)] = float(gval)

    fails, oks = [], []
    for key, cval in cons.items():
        if not (isinstance(key, tuple) and len(key) == 2):
            continue
        metric, col = key
        if not isinstance(cval, (int, float)) or cval == 0:
            continue
        gm = guide_mid.get((metric, col))
        if gm is None or gm == 0:
            continue
        ratio = cval / gm
        if abs(ratio - 1.0) > RATIO_TOL:
            fails.append(
                f"{metric} {col}: cons={cval:.0f} is {ratio:.1f}x the filed guide-mid {gm:.0f} "
                f"-> likely a DIFFERENT BASIS/METRIC (e.g. bookings/covenant vs revenue-basis). "
                f"Verify the cons source (Adj EBITDA: VA NMV/REC headline subtotal, NOT Covenant / "
                f"not a single broker) AND that guidance is primary-sourced from the filing.")
        else:
            oks.append(f"{metric} {col}: cons={cval:.0f} vs guide-mid {gm:.0f} ({ratio:.2f}x) OK")

    for o in oks:
        print(f"  OK: {o}")
    for f in fails:
        print(f"  ** FAIL: {f}")
    print(f"SUMMARY: {len(fails)} FAIL(s), {len(oks)} OK -> {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_cons_guidance_basis.py <TICKER>")
        sys.exit(2)
    sys.exit(run(sys.argv[1]))

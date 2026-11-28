"""
Earnings staleness GATE for the catalyst calendar.

This is a *mechanical gate*, not just a report: it exits non-zero on violations,
and build_calendar.py runs it at startup and refuses to build if it fails. That
makes it impossible to ship a calendar with stale / unverified near-term dates
(the ASAN 2026-05-29 failure: a wrong `approx` date inside the verify window that
was never IR-checked).

Two violation classes:
  1. PAST  — an entry dated before today. A past earnings date in a FORWARD calendar
             is always wrong (the company already reported, or the date drifted).
             build_calendar silently drops past rows, so without this gate the error
             is invisible. -> roll the entry forward or remove it.
  2. DUE_APPROX — a `status="approx"` entry landing within --within days (default 14).
             Per the /catalyst_calendar Step 3 rule these MUST be IR-verified before
             the build. To clear: WebFetch the company's IR page, then either set
             status="confirmed" (date holds) or correct/roll the date.

Overrides (deliberate, loud): env CATALYST_ALLOW_STALE=1 downgrades PAST to a warning;
env CATALYST_ACK_APPROX=1 downgrades DUE_APPROX to a warning. Use only when you have
genuinely just verified and accept the state.

CLI:  python check_earnings_staleness.py [--within N] [--today YYYY-MM-DD]
      exit 0 = clean, exit 2 = gate failed.
"""
from __future__ import annotations
import argparse
import os
import sys
from datetime import date, datetime, timedelta

from earnings import EARNINGS


def _parse(d: str):
    try:
        return datetime.strptime(d, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def categorize(today: date, within: int):
    """Return (past, due_approx, bad_date) lists of EARNINGS entries."""
    horizon = today + timedelta(days=within)
    past, due_approx, bad_date = [], [], []
    for ev in EARNINGS:
        d = _parse(ev.get("date", ""))
        if d is None:
            bad_date.append(ev)
            continue
        if d < today:
            past.append((ev, d))
        elif ev.get("status") == "approx" and today <= d <= horizon:
            due_approx.append((ev, d))
    return past, due_approx, bad_date


def run_gate(today: date | None = None, within: int = 14,
             allow_stale: bool = False, ack_approx: bool = False):
    """Importable gate. Returns (ok: bool, lines: list[str])."""
    today = today or date.today()
    past, due_approx, bad_date = categorize(today, within)
    lines: list[str] = []
    lines.append(f"[earnings staleness gate] today={today.isoformat()} within={within}d "
                 f"| {len(EARNINGS)} entries")

    hard_fail = False

    if bad_date:
        hard_fail = True
        lines.append(f"  FAIL: {len(bad_date)} entry(ies) with unparseable date:")
        for ev in bad_date:
            lines.append(f"    - {ev.get('ticker')} date={ev.get('date')!r}")

    if past:
        tag = "WARN" if allow_stale else "FAIL"
        if not allow_stale:
            hard_fail = True
        lines.append(f"  {tag}: {len(past)} PAST-dated entry(ies) (already reported / drifted "
                     f"-> roll forward or remove):")
        for ev, d in sorted(past, key=lambda x: x[1]):
            lines.append(f"    - {ev['ticker']} {ev['date']} ({ev.get('focal_quarter','')}) "
                         f"status={ev.get('status')}")

    if due_approx:
        tag = "WARN" if ack_approx else "FAIL"
        if not ack_approx:
            hard_fail = True
        lines.append(f"  {tag}: {len(due_approx)} APPROX entry(ies) within {within}d "
                     f"-> IR-verify, then set status=confirmed or correct the date:")
        for ev, d in sorted(due_approx, key=lambda x: x[1]):
            lines.append(f"    - {ev['ticker']} {ev['date']} ({ev.get('focal_quarter','')})")

    if not (past or due_approx or bad_date):
        lines.append("  PASS: no past-dated entries, no approx entries inside the verify window.")
    elif not hard_fail:
        lines.append("  PASS (with overrides): violations present but downgraded by env flags.")

    return (not hard_fail), lines


def main() -> int:
    ap = argparse.ArgumentParser(description="Earnings staleness gate for the catalyst calendar.")
    ap.add_argument("--within", type=int, default=14,
                    help="Days ahead within which approx entries must be IR-verified (default 14).")
    ap.add_argument("--today", type=str, default=None, help="Override today (YYYY-MM-DD).")
    args = ap.parse_args()
    today = _parse(args.today) if args.today else date.today()
    ok, lines = run_gate(
        today=today, within=args.within,
        allow_stale=os.environ.get("CATALYST_ALLOW_STALE") == "1",
        ack_approx=os.environ.get("CATALYST_ACK_APPROX") == "1",
    )
    for ln in lines:
        print(ln)
    print("RESULT:", "PASS" if ok else "FAIL (gate blocks build)")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())

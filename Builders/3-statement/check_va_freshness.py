"""check_va_freshness.py — Phase H: VA consensus freshness gate (event-relative, not session-relative).

Source: Sid directive 2026-05-29 ("Be the machine" / verify-at-source) — the rule must NOT force a
wasteful VA re-pull every session. Consensus moves when an EVENT moves analyst models, not when a new
session starts. So freshness = timestamp-AND-event-relative.

FRESHNESS RULE (locked, ROADMAP Phase H):
  A stored VA pull for a ticker is STALE -> must re-pull iff ANY of:
    1. No pull on record .......................................... MISSING   (exit 2)
    2. An INVALIDATING EVENT after pulled_at (earnings print, formal
       guidance change/pre-announce, M&A, analyst day) ............ STALE_EVENT (exit 1)
    3. now - pulled_at > 30 days (AGE_BACKSTOP, drift safety net) .. STALE_AGE  (exit 1)
  Else .......................................................... FRESH      (exit 0)
  Early-post-print: a pull done <24h AFTER a print is "settling" -> EARLY_POSTPRINT (advisory);
    once 24h elapse it must be refreshed (becomes STALE_EVENT).

LOCKED DEFAULTS: AGE_BACKSTOP = 30 days; post-print settle window = 24h;
  invalidating events = {earnings print, guidance change/pre-announce, M&A, analyst day}.

EVENT SOURCE (MVP): the earnings-print event is read from the ticker config's
  `TimeAxis.last_reported_print_date` (the most-recent reported print). Non-earnings invalidating
  events (guidance/M&A/analyst-day) are NOT auto-tracked here yet — carry them in the manifest's
  optional `invalidating_event_after` field (ISO date) per ticker until the shared events ledger
  (ROADMAP Phase H piece 2) consolidates the catalyst-calendar print dates + a reported-prints
  ledger into one source read by BOTH the catalyst calendar AND this checker.

MANIFEST: Builders/3-statement/va_pull_manifest.json — cross-session, the durable timestamp source.
  Schema: { "<TICKER>": {
      "pulled_at": "YYYY-MM-DD",            # date the VA grid was pulled (required)
      "va_snapshot_date": "YYYY-MM-DD",     # the snapshot date stamped in the tracker/config
      "last_reported_at_pull": "<period>",  # e.g. "H2 FY25" — the last reported period AS OF the pull
      "invalidating_event_after": null,     # optional ISO date of a non-earnings event (guidance/M&A/AD)
      "metrics": [...], "periods": [...]     # optional: what the pull covered
  }, ... }

USAGE:
  python check_va_freshness.py <TICKER>              # one ticker, prints status + exit code
  python check_va_freshness.py --all                # all tickers in the manifest
  python check_va_freshness.py <TICKER> --accept-stale   # exit 0 even if stale (logged), for --accept-stale gating
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from datetime import datetime, timedelta, date
from pathlib import Path

REPO = Path(__file__).resolve().parent
MANIFEST_PATH = REPO / "va_pull_manifest.json"
LEDGER_PATH = REPO / "earnings_events.json"
CONFIG_DIR = REPO / "config_examples"

AGE_BACKSTOP_DAYS = 30
SETTLE_HOURS = 24
# ledger event statuses that INVALIDATE a prior pull (an "approx" forward date is advisory only)
LEDGER_INVALIDATING_STATUSES = {"reported", "confirmed", "manual"}


def _parse_date(s):
    """Parse a YYYY-MM-DD (or ISO datetime) string to a date; None on failure/empty."""
    if not s:
        return None
    s = str(s).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:len(fmt) + 2], fmt).date() if "T" in fmt or " " in fmt else datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    # last resort: first 10 chars as YYYY-MM-DD
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        return {}
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def load_events_ledger() -> dict:
    """Phase H piece 2: the shared earnings-events ledger (earnings_events.json)."""
    if not LEDGER_PATH.exists():
        return {}
    try:
        return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _ledger_invalidating_events(ticker: str, today: date, ledger: dict) -> list:
    """OCCURRED (date <= today) invalidating events for the ticker from the shared ledger.
    Returns [(event_date, "type (status, ledger)"), ...]. A status-'approx' (or any future) event is
    excluded — never force a re-pull on an unverified / not-yet-occurred date."""
    rec = (ledger or {}).get(ticker.upper())
    if not rec:
        return []
    out = []
    for e in rec.get("events", []):
        d = _parse_date(e.get("date"))
        if d is None or d > today:
            continue
        if e.get("status") not in LEDGER_INVALIDATING_STATUSES:
            continue
        out.append((d, f"{e.get('type', 'event')} ({e.get('status')}, ledger)"))
    return out


def _config_print_date(ticker: str):
    """Read TimeAxis.last_reported_print_date from the ticker config. Returns (date|None, period|None)."""
    sys.path.insert(0, str(CONFIG_DIR))
    try:
        cfg = importlib.import_module(f"{ticker.lower()}_config").CONFIG
    except Exception:
        return None, None
    ta = getattr(cfg, "time_axis", None)
    pd = getattr(ta, "last_reported_print_date", None) if ta else None
    period = getattr(ta, "last_reported_period", None) if ta else None
    return _parse_date(pd), period


def assess(ticker: str, manifest: dict, today: date | None = None,
           print_date_override=None, period_override=None, ledger=None) -> dict:
    today = today or datetime.now().date()
    rec = manifest.get(ticker.upper())
    if not rec or not rec.get("pulled_at"):
        return {"ticker": ticker.upper(), "status": "MISSING", "exit": 2,
                "detail": "no VA pull on record in va_pull_manifest.json — pull required."}

    pulled = _parse_date(rec.get("pulled_at"))
    if pulled is None:
        return {"ticker": ticker.upper(), "status": "MISSING", "exit": 2,
                "detail": f"pulled_at '{rec.get('pulled_at')}' not parseable."}

    age_days = (today - pulled).days
    # event source: config last_reported_print_date, unless a test override is supplied
    if print_date_override is not None or period_override is not None:
        print_date, cfg_period = _parse_date(print_date_override), period_override
    else:
        print_date, cfg_period = _config_print_date(ticker)
    # a manual non-earnings invalidating event (guidance/M&A/AD) — back-compat manifest field
    manual_event = _parse_date(rec.get("invalidating_event_after"))

    notes = [f"pulled {pulled} ({age_days}d ago)"]
    if cfg_period:
        notes.append(f"last_reported={cfg_period}")
    if print_date:
        notes.append(f"print_date={print_date}")

    # (2) INVALIDATING EVENTS — unify three sources; an event that has OCCURRED (<= today) and is
    #     AFTER the pull makes the pull stale. Sources: the manifest manual field, the config
    #     last-reported print, and the shared earnings-events ledger (Phase H piece 2 — multi-event,
    #     auto-invalidate, so guidance/M&A/analyst-day + confirmed prints no longer need a manual field).
    candidates = []  # (event_date, label)
    if manual_event and pulled < manual_event <= today:
        candidates.append((manual_event, "manifest invalidating_event_after"))
    if print_date and pulled < print_date <= today:
        candidates.append((print_date, f"earnings print ({cfg_period})"))
    candidates += [(d, lbl) for (d, lbl) in _ledger_invalidating_events(ticker, today, ledger) if d > pulled]
    if candidates:
        ev_date, ev_label = max(candidates, key=lambda c: c[0])
        return {"ticker": ticker.upper(), "status": "STALE_EVENT", "exit": 1,
                "detail": f"invalidating event {ev_date} [{ev_label}] is after the pull {pulled} — consensus has moved. Re-pull. [{'; '.join(notes)}]"}

    # early-post-print: pull made within 24h AFTER (same-day as) the print
    if print_date and pulled >= print_date:
        hours_after = (pulled - print_date).days * 24  # date-granularity; same-day => 0
        if hours_after < SETTLE_HOURS and (today - print_date).days >= 1:
            # the pull was same-day as the print and >=1 day has elapsed since the print -> brokers
            # have now updated; the early pull should be refreshed.
            return {"ticker": ticker.upper(), "status": "STALE_EVENT", "exit": 1,
                    "detail": f"pull {pulled} was same-day as the print {print_date} (EARLY_POSTPRINT) and the 24h settle window has elapsed — refresh to capture broker updates. [{'; '.join(notes)}]"}
        if hours_after < SETTLE_HOURS and today == print_date:
            return {"ticker": ticker.upper(), "status": "EARLY_POSTPRINT", "exit": 0,
                    "detail": f"pull {pulled} is <24h after the print {print_date} — consensus still settling (advisory); refresh once 24h elapse. [{'; '.join(notes)}]"}

    # (3) age backstop
    if age_days > AGE_BACKSTOP_DAYS:
        return {"ticker": ticker.upper(), "status": "STALE_AGE", "exit": 1,
                "detail": f"pull is {age_days}d old (> {AGE_BACKSTOP_DAYS}d AGE_BACKSTOP) — drift backstop; re-pull. [{'; '.join(notes)}]"}

    return {"ticker": ticker.upper(), "status": "FRESH", "exit": 0,
            "detail": f"FRESH — no invalidating event since the pull and within {AGE_BACKSTOP_DAYS}d. Reuse cached cons (no wasteful re-pull). [{'; '.join(notes)}]"}


def record_pull(ticker: str, pulled_at: str | None = None, va_snapshot_date: str | None = None,
                last_reported: str | None = None, metrics=None, periods=None,
                manifest_path: Path = MANIFEST_PATH) -> dict:
    """Stamp/refresh a ticker's VA pull in va_pull_manifest.json (Phase H loop-closure).

    The VA-pull PRODUCERS (stage4_va_post_process, earnings_grid) call this so the freshness
    ledger stays current AUTOMATICALLY rather than being hand-maintained — the gap that let the
    manifest silently go stale. Preserves every other ticker AND this ticker's existing optional
    fields (e.g. invalidating_event_after). `pulled_at` defaults to today; pass the scrape
    snapshot_date when the pull date differs. Returns the updated per-ticker record.
    """
    today = datetime.now().date().isoformat()
    pulled_at = pulled_at or today
    data: dict = {}
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    rec = dict(data.get(ticker.upper(), {}))   # preserve existing optional fields
    rec["pulled_at"] = pulled_at
    if va_snapshot_date:
        rec["va_snapshot_date"] = va_snapshot_date
    if last_reported:
        rec["last_reported_at_pull"] = last_reported
    if metrics is not None:
        rec["metrics"] = sorted({str(m) for m in metrics})
    if periods is not None:
        rec["periods"] = sorted({str(p) for p in periods})
    data[ticker.upper()] = rec
    manifest_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return rec


def _selftest() -> int:
    """Synthetic cases (fixed today=2026-06-24) locking each status. 0 = all pass."""
    today = date(2026, 6, 24)
    M = lambda **kw: {"T": {"pulled_at": kw.get("pulled_at")}}  # one-ticker manifest
    LG = lambda *evs: {"T": {"events": list(evs)}}  # one-ticker ledger
    cases = [
        # (label, manifest, print_date_override, period, expected_status, ledger)
        ("FRESH (19d, print before pull)",        M(pulled_at="2026-06-05"), "2026-02-26", "H2 FY25", "FRESH", None),
        ("STALE_AGE (41d, no event)",             M(pulled_at="2026-05-14"), "2026-02-26", "H2 FY25", "STALE_AGE", None),
        ("STALE_EVENT (print after pull)",        M(pulled_at="2026-05-01"), "2026-05-12", "Q1 FY26", "STALE_EVENT", None),
        ("FRESH (no print_date known, recent)",   M(pulled_at="2026-06-10"), None,         None,      "FRESH", None),
        ("MISSING (no pulled_at)",                {"T": {}},                 "2026-02-26", "H2 FY25", "MISSING", None),
        ("MISSING (no record)",                   {},                        "2026-02-26", "H2 FY25", "MISSING", None),
        ("STALE_EVENT (manual event after pull)", {"T": {"pulled_at": "2026-06-05", "invalidating_event_after": "2026-06-15"}}, "2026-02-26", "H2 FY25", "STALE_EVENT", None),
        ("EARLY_POSTPRINT (pulled same-day as print, today=print day)",
                                                  M(pulled_at="2026-06-24"), "2026-06-24", "Q2 FY26", "EARLY_POSTPRINT", None),
        # --- Phase H piece 2: ledger-driven cases ---
        ("STALE_EVENT (ledger confirmed print occurred after pull)",
                                                  M(pulled_at="2026-06-01"), None, None, "STALE_EVENT",
                                                  LG({"date": "2026-06-17", "type": "earnings_print", "status": "confirmed"})),
        ("FRESH (ledger confirmed print is FUTURE — not yet occurred)",
                                                  M(pulled_at="2026-06-20"), None, None, "FRESH",
                                                  LG({"date": "2026-07-30", "type": "earnings_print", "status": "confirmed"})),
        ("FRESH (ledger approx future = advisory, never invalidates)",
                                                  M(pulled_at="2026-06-20"), None, None, "FRESH",
                                                  LG({"date": "2026-08-05", "type": "earnings_print", "status": "approx"})),
        ("STALE_EVENT (ledger guidance_change after pull)",
                                                  M(pulled_at="2026-06-01"), None, None, "STALE_EVENT",
                                                  LG({"date": "2026-06-10", "type": "guidance_change", "status": "manual"})),
    ]
    ok = True
    for label, man, pd, per, exp, lg in cases:
        r = assess("T", man, today=today, print_date_override=pd, period_override=per, ledger=lg)
        good = r["status"] == exp
        ok = ok and good
        print(f"  {'PASS' if good else 'FAIL'}: {label} -> {r['status']} (expected {exp})")

    # record_pull round-trip (temp manifest — never touches the real file): write then read back,
    # and confirm a pre-existing optional field (invalidating_event_after) survives the update.
    import tempfile
    tmp = Path(tempfile.gettempdir()) / "_va_manifest_selftest.json"
    try:
        tmp.write_text(json.dumps({"_doc": "x", "T": {"pulled_at": "2026-01-01",
                       "invalidating_event_after": "2026-03-01"}}), encoding="utf-8")
        record_pull("t", pulled_at="2026-06-20", va_snapshot_date="2026-06-20",
                    last_reported="Q1 FY26", metrics=["revenue", "adj_ni"],
                    periods=["Q2 FY26"], manifest_path=tmp)
        back = json.loads(tmp.read_text(encoding="utf-8"))
        rp_ok = (back["T"]["pulled_at"] == "2026-06-20"
                 and back["T"]["last_reported_at_pull"] == "Q1 FY26"
                 and back["T"]["invalidating_event_after"] == "2026-03-01"  # preserved
                 and back["T"]["metrics"] == ["adj_ni", "revenue"]
                 and back.get("_doc") == "x")  # comment key preserved
        ok = ok and rp_ok
        print(f"  {'PASS' if rp_ok else 'FAIL'}: record_pull round-trip (stamp + preserve existing fields)")
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass

    print("SELFTEST:", "ALL PASS" if ok else "FAILURES PRESENT")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("ticker", nargs="?", type=str)
    ap.add_argument("--all", action="store_true", help="assess every ticker in the manifest")
    ap.add_argument("--accept-stale", action="store_true", help="exit 0 even if stale (logged)")
    ap.add_argument("--selftest", action="store_true", help="run synthetic-case regression test")
    ap.add_argument("--record", action="store_true",
                    help="STAMP a fresh pull for <TICKER> into va_pull_manifest.json (producers call this)")
    ap.add_argument("--pulled-at", help="--record: pull date YYYY-MM-DD (default today)")
    ap.add_argument("--snapshot", help="--record: va_snapshot_date stamped in the tracker/config")
    ap.add_argument("--last-reported", help="--record: last reported period as of the pull (e.g. 'Q1 FY26')")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    if args.record:
        if not args.ticker:
            ap.error("--record requires a TICKER")
        rec = record_pull(args.ticker, pulled_at=args.pulled_at, va_snapshot_date=args.snapshot,
                          last_reported=args.last_reported)
        print(f"[record] {args.ticker.upper()} stamped in va_pull_manifest.json: {rec}")
        return 0

    manifest = load_manifest()
    ledger = load_events_ledger()
    if args.all:
        tickers = sorted(k for k in manifest.keys() if not k.startswith("_"))
        if not tickers:
            print("va_pull_manifest.json is empty — nothing to assess.")
            return 0
    elif args.ticker:
        tickers = [args.ticker.upper()]
    else:
        ap.error("provide a TICKER or --all")

    worst = 0
    for t in tickers:
        r = assess(t, manifest, ledger=ledger)
        icon = {"FRESH": "[OK]", "EARLY_POSTPRINT": "[..]", "STALE_EVENT": "[!!]",
                "STALE_AGE": "[!!]", "MISSING": "[??]"}.get(r["status"], "[?]")
        print(f"{icon} {r['ticker']:6} {r['status']:14} {r['detail']}")
        worst = max(worst, r["exit"])

    if args.accept_stale and worst == 1:
        print("\n--accept-stale: proceeding despite STALE (logged).")
        return 0
    return worst


if __name__ == "__main__":
    sys.exit(main())

"""build_earnings_events_ledger.py — Phase H piece 2: the SINGLE shared earnings-events ledger.

Consolidates, into ONE JSON (`earnings_events.json`), every *invalidating event* per ticker —
earnings prints (reported + forward-calendar), and manual non-earnings events (guidance change /
pre-announce / M&A / analyst day). Read by `check_va_freshness.py` (VA-staleness gate) and intended
to be the one source of truth the catalyst calendar also reads ("when did X report / when does X
report"), so there are not two diverging date lists.

The ledger is GENERATED from verifiable in-repo sources (no hand-typed dates):
  1. Each `config_examples/<t>_config.py` -> `TimeAxis.last_reported_print_date` (+ period)
     => a REPORTED earnings_print event (status "reported"). Regex-parsed (no import side effects).
  2. The latest `catalyst-calendar/<date>/earnings.py` `EARNINGS` list => forward earnings_print
     events, carrying their own status ("confirmed" / "approx").
  3. `va_pull_manifest.json` per-ticker `invalidating_event_after` => a manual non-earnings event
     (status "manual"); migrated here so the ledger is the one place such events live going forward.

INVALIDATION SEMANTICS (consumed by check_va_freshness):
  - Only events that have ACTUALLY OCCURRED (date <= today) and are status in {reported, confirmed,
    manual} invalidate a VA pull dated before them. A status "approx" future date is ADVISORY only
    (best-guess week; must be IR-verified ~2wks ahead — never force a re-pull on an unverified date).

USAGE:
  python build_earnings_events_ledger.py            # regenerate earnings_events.json from sources
  python build_earnings_events_ledger.py --print    # also print a per-ticker summary
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
CONFIG_DIR = REPO / "config_examples"
MANIFEST_PATH = REPO / "va_pull_manifest.json"
LEDGER_PATH = REPO / "earnings_events.json"
CATALYST_ROOT = REPO.parent.parent / "catalyst-calendar"

INVALIDATING_STATUSES = {"reported", "confirmed", "manual"}  # "approx" is advisory only

_DATE_RE = re.compile(r"""last_reported_print_date\s*=\s*['"]([0-9]{4}-[0-9]{2}-[0-9]{2})['"]""")
_PERIOD_RE = re.compile(r"""last_reported_period\s*=\s*['"]([^'"]+)['"]""")


def _from_configs() -> dict:
    """Regex-parse each config for last_reported_print_date (+ period). No import (no side effects)."""
    out = {}
    if not CONFIG_DIR.exists():
        return out
    for f in sorted(CONFIG_DIR.glob("*_config.py")):
        ticker = f.stem.replace("_config", "").upper()
        src = f.read_text(encoding="utf-8", errors="ignore")
        m = _DATE_RE.search(src)
        if not m:
            continue
        period = (_PERIOD_RE.search(src).group(1) if _PERIOD_RE.search(src) else None)
        out.setdefault(ticker, []).append({
            "date": m.group(1), "type": "earnings_print", "period": period,
            "status": "reported", "source": "config", "note": "last reported print (config TimeAxis)"})
    return out


def _from_catalyst() -> dict:
    """Import the newest catalyst-calendar/<date>/earnings.py EARNINGS list (forward calendar)."""
    out = {}
    if not CATALYST_ROOT.exists():
        return out
    cands = sorted(CATALYST_ROOT.glob("*/earnings.py"))
    if not cands:
        return out
    newest = cands[-1]
    try:
        spec = importlib.util.spec_from_file_location("_catalyst_earnings", newest)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        rows = getattr(mod, "EARNINGS", [])
    except Exception as e:
        print(f"[warn] could not load catalyst earnings ({newest}): {e}", file=sys.stderr)
        return out
    for r in rows:
        t = str(r.get("ticker", "")).upper()
        d = r.get("date")
        if not t or not d:
            continue
        out.setdefault(t, []).append({
            "date": d, "type": "earnings_print", "period": r.get("focal_quarter"),
            "status": r.get("status", "approx"), "source": f"catalyst:{newest.parent.name}",
            "note": (r.get("focus") or "")[:120]})
    return out


def _from_manifest() -> dict:
    """Migrate manual invalidating_event_after fields into the ledger as manual events."""
    out = {}
    if not MANIFEST_PATH.exists():
        return out
    try:
        man = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception:
        return out
    for t, rec in man.items():
        if t.startswith("_") or not isinstance(rec, dict):
            continue
        ev = rec.get("invalidating_event_after")
        if ev:
            out.setdefault(t.upper(), []).append({
                "date": str(ev)[:10], "type": rec.get("invalidating_event_type", "guidance_change"),
                "period": None, "status": "manual", "source": "manifest",
                "note": "migrated from va_pull_manifest.invalidating_event_after"})
    return out


def build() -> dict:
    merged: dict = {}
    for part in (_from_configs(), _from_catalyst(), _from_manifest()):
        for t, events in part.items():
            merged.setdefault(t, []).extend(events)
    # dedup by (date, type), keep the most authoritative status, sort by date
    rank = {"reported": 3, "confirmed": 2, "manual": 2, "approx": 1}
    for t, events in merged.items():
        by_key: dict = {}
        for e in events:
            k = (e["date"], e["type"])
            if k not in by_key or rank.get(e["status"], 0) > rank.get(by_key[k]["status"], 0):
                by_key[k] = e
        merged[t] = sorted(by_key.values(), key=lambda e: e["date"])
    ledger = {
        "_meta": {
            "description": "Shared earnings-events ledger (Phase H piece 2). Single source of truth for "
                           "invalidating events per ticker. An OCCURRED event (date <= today) with status in "
                           f"{sorted(INVALIDATING_STATUSES)} that post-dates a VA pull invalidates that pull. "
                           "'approx' future dates are advisory only. Regenerate: build_earnings_events_ledger.py.",
            "event_types": ["earnings_print", "guidance_change", "preannounce", "m_and_a", "analyst_day"],
            "invalidating_statuses": sorted(INVALIDATING_STATUSES),
            "sources": ["config_examples/*_config.py:last_reported_print_date",
                        "catalyst-calendar/<latest>/earnings.py:EARNINGS", "va_pull_manifest.json"],
        }
    }
    ledger.update({t: {"events": merged[t]} for t in sorted(merged)})
    return ledger


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--print", action="store_true", dest="show")
    args = ap.parse_args()
    ledger = build()
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
    n_tickers = sum(1 for k in ledger if not k.startswith("_"))
    n_events = sum(len(v["events"]) for k, v in ledger.items() if not k.startswith("_"))
    print(f"Wrote {LEDGER_PATH.name}: {n_tickers} tickers, {n_events} events.")
    if args.show:
        for t, v in ledger.items():
            if t.startswith("_"):
                continue
            print(f"  {t:6} " + " | ".join(f"{e['date']}:{e['type']}({e['status']})" for e in v["events"]))


if __name__ == "__main__":
    main()

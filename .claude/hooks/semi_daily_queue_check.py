"""SessionStart hook: surface the Semis daily-learning queue state into context.

Root cause of two delivery stalls (2026-05-25, 2026-05-27..06-04): the queue
lived only in daily-learning/INDEX.md, which nothing forced into context at
moment-of-action. This hook parses INDEX.md's state-tracking lines and prints
the undelivered state on every session start (stdout -> session context).

Fails LOUD on parse failure (prints a warning) rather than silently passing —
per feedback_verify_probe_before_trusting_negative.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

INDEX = Path(__file__).resolve().parents[2] / "Semis-Agent" / "daily-learning" / "INDEX.md"


def weekdays_between(start: dt.date, end: dt.date) -> int:
    """Count weekdays in (start, end] — how many weekday deliveries are owed."""
    n, d = 0, start
    while d < end:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def analyze(text: str, today: dt.date) -> str | None:
    m = re.search(r"\*\*Last delivered:\*\*\s*Day\s*(\d+)\s*/\s*(\d{4}-\d{2}-\d{2})", text)
    if not m:
        return ("[semi-daily hook] WARNING: could not parse '**Last delivered:** Day N / "
                "YYYY-MM-DD' from daily-learning/INDEX.md — fix the state line.")
    last_day, last_date = int(m.group(1)), dt.date.fromisoformat(m.group(2))

    nxt = re.search(r"\*\*Next in queue:\*\*\s*(.+)", text)
    next_desc = nxt.group(1).strip() if nxt else "(no 'Next in queue' line found)"

    if today.weekday() >= 5:
        return None  # weekend — nothing owed
    owed = weekdays_between(last_date, today)
    if owed <= 0:
        return None  # already delivered today
    behind = "" if owed == 1 else f" ({owed} weekdays behind — deliver ONE card today, per catch-up rule)"
    return (f"[semi-daily] Day {last_day + 1} is due today{behind}. "
            f"Next in queue: {next_desc} "
            f"Write the card if missing, build HTML (scripts/build_card_html.py), open via Start-Process, "
            f"update INDEX.md state. See Semis-Agent/daily-learning/INDEX.md.")


def main() -> int:
    try:
        text = INDEX.read_text(encoding="utf-8")
    except OSError as e:
        print(f"[semi-daily hook] WARNING: cannot read {INDEX}: {e}")
        return 0
    msg = analyze(text, dt.date.today())
    if msg:
        print(msg)
    return 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        base = "**Last delivered:** Day 5 / 2026-06-05\n- **Next in queue:** Day 6 / #06 End-market mix — Mon 2026-06-08"
        cases = [
            # (today, expect_message_contains | None)
            (dt.date(2026, 6, 5), None),                      # delivered today
            (dt.date(2026, 6, 6), None),                      # Saturday
            (dt.date(2026, 6, 7), None),                      # Sunday
            (dt.date(2026, 6, 8), "Day 6 is due today"),      # Monday — due, not behind
            (dt.date(2026, 6, 10), "3 weekdays behind"),      # Wed: Mon+Tue+Wed owed = 3
        ]
        bad = analyze("no state line here", dt.date(2026, 6, 8))
        assert bad and "WARNING" in bad, "parse-failure must warn loudly"
        for today, expect in cases:
            got = analyze(base, today)
            if expect is None:
                assert got is None, f"{today}: expected None, got {got!r}"
            else:
                assert got and expect in got, f"{today}: expected {expect!r} in {got!r}"
        print("self-test: 6/6 pass")
        sys.exit(0)
    sys.exit(main())

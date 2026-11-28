#!/usr/bin/env python3
"""Synthetic self-test for continuous_work_gate.analyze() -- the permission-to-continue Stop gate.

BLOCK = forbidden permission-to-continue / pause-at-milestone asks (incl. the real 2026-06-03 message).
PASS  = genuine concrete content questions + plain status (no continuation-ask) -> legitimate stop.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from continuous_work_gate import analyze

# (text, should_block)
CASES = [
    # --- MUST BLOCK (permission-to-continue / pause-at-self-defined-milestone) ---
    ("Want me to keep executing — start the first full re-validation (NVDA: load VA cons -> va_delta -> "
     "critique -> evidence), or pause here given it's a clean milestone?", True),
    ("This is a natural stopping point. Should I continue with the next ticker?", True),
    ("Want me to keep going or should I pause here?", True),
    ("Done with WWW. Do you want me to continue to RBLX or stop?", True),
    ("Let me know if you'd like me to keep working on the validation phase.", True),
    ("I've reached a clean checkpoint. Shall I proceed to the next item?", True),
    ("That's a good stopping point — want me to carry on or pause for now?", True),
    ("Ready to move on to the next ticker?", True),

    # --- MUST NOT BLOCK (genuine content decisions + plain status / progress) ---
    ("Should I use an 18x or 24x exit multiple for the terminal value?", False),
    ("Which revenue driver do you want for RBLX — DAU x ABPDAU, or bookings x recognition?", False),
    ("NVDA's cons cells are empty (35 MISSING); running the VA scrape now to populate them.", False),
    ("KTB integrity is now 0 FAIL. Moving to WWW.", False),  # status, no ask -> continue freely
    ("Fixed the held-for-sale mapping; rebuilding and re-auditing.", False),
    ("SNOW is a maintained model — confirming you still do NOT want it rebuilt before I touch it?", False),  # content/safety Q, not a continuation-ask
    ("", False),
]


def run():
    failures = []
    for text, want_block in CASES:
        got = analyze(text)['block']
        if got != want_block:
            failures.append(f"  text={text[:70]!r}... want_block={want_block} got={got}")
    if failures:
        print("FAIL: continuous_work_gate self-test:\n" + "\n".join(failures))
        return 1
    print(f"ALL CONTINUOUS-WORK-GATE SELF-TESTS PASS ({len(CASES)} cases incl. the real 2026-06-03 message)")
    return 0


if __name__ == '__main__':
    raise SystemExit(run())

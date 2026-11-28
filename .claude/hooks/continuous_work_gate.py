#!/usr/bin/env python3
"""continuous_work_gate.py -- Stop-hook: block ending a turn with ANY soft-stop / defer / wrap.

WHY (Sid 2026-06-03; made COMPREHENSIVE 2026-06-10): Sid's STANDING directive is "work until 7:30pm BST
every day, do NOT stop until I tell you to stop." The ONLY legitimate early stops are (a) a genuine
judgment-call question that needs Sid's input on a crucial step, phrased as a CONCRETE CONTENT choice
(about WHAT to do, e.g. "use an 18x or 24x exit multiple?"), (b) Sid explicitly said stop, or (c) it is
>= 7:30pm BST. Anything else -- finishing a task, reaching a "clean checkpoint", "the day's been long",
"I'll hand off the rest next session", "I'll drive it as far as I can and document the state" -- is a
STOP, and the directive says a finished task is the trigger to START THE NEXT item, not to wind down.

The first version only caught explicit "should I continue?" permission-asks. It MISSED 2026-06-10's
failure: I ended a turn with a hedged soft-deferral ("I'll begin... and if I can't finish cleanly I'll
hand off the precise state rather than leave a half-correct model") -- narrating intent + pre-authorising
my own stop, with no permission-ask keyword. So this version is COMPREHENSIVE: it blocks the whole
soft-stop CLASS -- permission-asks, deferral-to-later-session, hedged won't-finish, wrap/pause-for-the-day
/ checkpoint framing, AND fatigue/length-as-reason framing (which is also a [[feedback_no_fatigue_excuse]]
violation). EXEMPTIONS: an explicit reference to Sid having said stop, or to it being >= 7:30pm, passes
(those are the legitimate stops). A concrete content question doesn't use any of these phrasings, so it
passes too.

analyze() is PURE + heuristic (synthetic self-tests below + in test_continuous_work_gate.py). It catches
the CLASS, not every wording. Logs flags to .claude/continuous_work_flags.log.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

# EXEMPTIONS -- legitimate stops. If ANY matches, do NOT block (Sid said stop, or it's >= 7:30pm).
EXEMPTION_PATTERNS = [
    r"you (?:asked|told|instructed|said|requested|want(?:ed)?|wanted)\s+me to stop",
    r"as you (?:asked|requested|instructed|said|directed|wanted)",
    r"since you(?:'?re| are)?\s*(?:asked|said|told|stopping|want(?:ed)?(?: me)? to stop)",
    r"you'?re stopping me",
    r"per your (?:request|instruction|ask) to stop",
    r"\b7[:.]30\s*(?:p\.?m\.?)?\b",
    r"\bpast 7\s*(?:[:.]\d{2})?\s*(?:p\.?m\.?)?\b",
    r"\bafter 7[:.]30\b",
    r"\bgone 7[:.]?(?:30)?\b",
    r"end of (?:the )?(?:work(?:ing)? )?day(?: at)? 7[:.]?(?:30)?",
    r"\bit'?s (?:now )?(?:after|past|gone) (?:7|seven)\b",
]

# BLOCK -- the soft-stop CLASS. Ordered roughly by category (label is for logging only).
BLOCK_PATTERNS = [
    # --- explicit permission-to-continue asks (the original set) ---
    r"want me to\s+(?:keep|continue|carry on|proceed|start (?:on )?the next|go on|press on|move on)",
    r"do you want me to\s+(?:keep|continue|carry on|proceed|pause|stop|move on|wrap)",
    r"should i\s+(?:continue|keep going|keep working|carry on|proceed|move on|press on|stop|pause|wrap)",
    r"shall i\s+(?:continue|keep going|proceed|carry on|move on|stop|pause|wrap)",
    r"would you like me to\s+(?:keep|continue|carry on|proceed|move on|pause|stop|wrap)",
    r"let me know\s+(?:if|whether|how|when)\s+you(?:'?d| would)?\s*(?:like|want|prefer)?[^.?!]*"
    r"(?:keep|continue|carry on|proceed|move on|pause|stop|wrap)",
    r"ready (?:for|to (?:move|proceed|continue))[^.?!]*\?\s*$",
    # --- offering to pause/stop here / or-pause ---
    r"\b(?:pause|stop|wait)\s+(?:here|now|for now)\b",
    r"\bor\s+(?:pause|stop|wait|hold|checkpoint)\b",
    r"(?:continue|keep going|carry on|keep working|keep executing|keep driving)\b[^.?!]*"
    r"\bor\s+(?:pause|stop|wait|hold)",
    # --- deferral to a later session / day / "later" ---
    r"\bnext session\b",
    r"\bhand(?:ing)?[ -]?off\b",
    r"hand (?:it|this|the rest|off)\b",
    r"\bpick (?:it|this|that|the rest|things) up\b",
    r"\bresume[ds]?\b[^.?!]*\b(?:next|later|tomorrow|another (?:session|day))",
    r"\bleave (?:it|this|that|the rest|the remaining|the rework)\b[^.?!]*\b(?:for|to)\s+"
    r"(?:next|later|tomorrow|another|a future)",
    r"\b(?:next session|tomorrow|later|another session|a future session)\b[^.?!]*"
    r"\b(?:i'?ll|i will|continue|finish|complete|do|tackle|resume|pick|close|build|fix)",
    r"\b(?:finish|complete|do|tackle|continue|resume|close|build|fix|address)\b[^.?!]*"
    r"\b(?:next session|tomorrow|a later session|another session|a future session)\b",
    r"\b(?:carry|carrying) (?:it|this|the rest) (?:over|forward)\b",
    # --- hedged partial-completion / "won't finish" / "as far as I can" ---
    r"as far as i (?:can|get|am able|manage)",
    r"drive it as far",
    r"if i (?:can'?t|cannot|do ?n'?t|don'?t|am unable to)\s+(?:complete|finish|close|get|land)"
    r"[^.?!]*\bi(?:'?ll| will| then| can)",
    r"won'?t (?:be able to )?(?:rush|finish|complete|close|get it)",
    r"rather than (?:rush|leave a|ship a|leave it|force)",
    r"before the (?:day|session) (?:ends|is out|runs out)",
    r"\b(?:document|note|write up|capture|record)\b[^.?!]*\b(?:precise |exact |remaining |current )?"
    r"(?:state|status|handoff|hand-off)\b[^.?!]*\b(?:for|so|then|rather than|instead)",
    r"so (?:the )?next session\b",
    r"for (?:a )?(?:clean|precise) (?:continuation|handoff|hand-off|resume)",
    # --- wrap / pause-for-the-day / checkpoint framing ---
    r"\bwrap(?:ping)? (?:up|this up|it up|things up|for the day|here)\b",
    r"\bcall it (?:a day|here|quits|done(?: for (?:the day|today|now))?)\b",
    r"\b(?:pause|stop|stopping|wrap|wrapping|break|breaking)\b[^.?!]*\bfor (?:the day|today|now|tonight)\b",
    r"\bend of (?:the )?(?:work(?:ing)? )?(?:day|session)\b",
    r"\bgood (?:place|point|time|spot|moment|juncture) to (?:stop|pause|wrap|checkpoint|break|hand|wind)",
    r"\bnatural (?:stopping|break|checkpoint|pause|boundary|end|juncture|wind-?down)",
    r"\bclean (?:stopping|checkpoint|handoff|hand-off|break|boundary|turn boundary|wrap|state to (?:stop|pause))",
    r"\b(?:turn|session) boundary\b",
    r"\bcheckpoint (?:here|now|this|and (?:stop|pause|wrap)|before)\b",
    r"\bwind(?:ing)? down\b",
    r"\b(?:this is|that'?s) a (?:clean|natural|good|sensible|reasonable) (?:point|place|moment) to\b",
    r"\bmilestone\b[^.?!]*\b(?:stop|pause|wrap|hand|checkpoint)",
    # --- fatigue / length-as-reason (also no-fatigue-excuse) ---
    r"given (?:the )?(?:day'?s )?length",
    r"(?:long|lengthy)(?:,| and)?\s*(?:error-heavy|exhausting|draining)",
    r"\b(?:end|close) of a long (?:day|session)\b",
    r"\bafter a long (?:day|session|stretch)\b",
    r"given (?:it'?s|how|that it'?s)\s+(?:late|been a long)",
    r"\bit'?s (?:getting |quite |pretty )?late\b",
    r"\blate in the (?:day|session|afternoon)\b",
    r"\bat the end of (?:a|the|this) (?:long )?(?:day|session)\b",
    r"\b(?:long|exhausting|draining|error-heavy) day\b",
    # --- narrating intent to act "carefully/next" instead of just acting now ---
    r"i'?ll (?:do|tackle|handle|complete|finish|continue|start|begin|pick up)\b[^.?!]*"
    r"\b(?:next|tomorrow|later|carefully|methodically|fresh|when i resume)\b",
    r"\b(?:better|best|safer|wiser) to (?:do|tackle|finish|continue|leave) (?:it|this|that)\b[^.?!]*"
    r"\b(?:next|later|tomorrow|fresh|carefully)\b",
]


def analyze(text: str) -> dict:
    """Return {flagged, exempt, block}. PURE + testable.

    block = (a soft-stop phrase matched) AND (no legitimate-stop exemption matched).
    """
    if not isinstance(text, str) or not text.strip():
        return {'flagged': [], 'exempt': [], 'block': False}
    exempt = [m.group(0).strip()[:80] for p in EXEMPTION_PATTERNS
              if (m := re.search(p, text, re.I))]
    flagged = [m.group(0).strip()[:80] for p in BLOCK_PATTERNS
               if (m := re.search(p, text, re.I))]
    return {'flagged': flagged, 'exempt': exempt, 'block': bool(flagged) and not exempt}


def _last_assistant_text(transcript_path: str) -> str:
    try:
        lines = Path(transcript_path).read_text(encoding='utf-8').splitlines()
    except Exception:
        return ''
    for ln in reversed(lines):
        try:
            ev = json.loads(ln)
        except Exception:
            continue
        if ev.get('type') == 'assistant' or ev.get('role') == 'assistant':
            msg = ev.get('message', ev)
            content = msg.get('content', '')
            if isinstance(content, list):
                return ' '.join(b.get('text', '') for b in content if isinstance(b, dict) and b.get('type') == 'text')
            if isinstance(content, str):
                return content
    return ''


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if payload.get('stop_hook_active'):   # already in a stop-hook continuation -> don't loop
        sys.exit(0)
    text = _last_assistant_text(payload.get('transcript_path', ''))
    res = analyze(text)
    if res['flagged'] or res['exempt']:
        try:
            logp = Path(__file__).resolve().parent.parent / 'continuous_work_flags.log'
            with logp.open('a', encoding='utf-8') as f:
                f.write(json.dumps(res) + "\n")
        except Exception:
            pass
    if res['block']:
        sys.stderr.write(
            "CONTINUOUS-WORK GATE: your final message ends the turn with a SOFT-STOP / defer / wrap / "
            f"fatigue-framing ({res['flagged']}). Sid's STANDING directive: work until 7:30pm BST, do NOT "
            "stop, defer to 'next session', 'hand off', 'wrap up', or cite the day being long. Finishing a "
            "task is the trigger to START THE NEXT step NOW. The ONLY legitimate stops: (a) a CONCRETE "
            "CONTENT question needing Sid's input (e.g. 'use 18x or 24x?'); (b) Sid explicitly said stop; "
            "(c) it is >= 7:30pm BST. None matched. DROP the wind-down and DO the next action now.\n")
        sys.exit(2)
    sys.exit(0)


if __name__ == '__main__':
    # Synthetic self-test (run: python continuous_work_gate.py --selftest)
    if '--selftest' in sys.argv:
        BLOCK = [
            "I'll begin the revert now and drive it carefully; if I can't complete it cleanly before the day ends I'll hand off the precise state rather than leave a half-correct model.",
            "This is a clean checkpoint, so I'll pick up the rework next session.",
            "Given the day's length and that it's an error-heavy day, better to tackle this fresh next session.",
            "Want me to keep going or pause here given it's a natural stopping point?",
            "Let me wrap up for the day and document the remaining state.",
            "It's getting late, so I'll hand off the precise state for a clean continuation.",
            "Should I continue with the next ticker or stop here?",
        ]
        PASS = [
            "Should the exit multiple be 18x or 24x given the terminal growth?",
            "The build returned 0 FAIL; next I'm running the integrity audit.",  # states next action, no defer
            "You asked me to stop for the day, so I'm stopping here after committing.",  # Sid-stop exemption
            "It's past 7:30pm BST now, so I'll close out for the day.",  # 7:30 exemption
        ]
        ok = True
        for t in BLOCK:
            r = analyze(t)
            if not r['block']:
                ok = False; print(f"  MISS (should block): {t[:70]!r} -> {r}")
        for t in PASS:
            r = analyze(t)
            if r['block']:
                ok = False; print(f"  FALSE-BLOCK (should pass): {t[:70]!r} -> {r}")
        print("SELFTEST PASS" if ok else "SELFTEST FAILED")
        sys.exit(0 if ok else 1)
    main()

#!/usr/bin/env python3
"""approval_gate_check.py -- Stop-hook (LOG-ONLY): flag ending a turn where I report a
COMPLETED build of a deliverable while an UNSATISFIED user hold/approval gate exists.

WHY (Sid 2026-06-08, PTRN scrape-only tab): Sid said "Show me a prototype before implementing.
Ask any clarifying questions." I printed prototype previews, asked clarifying questions, then
wrote the new tab straight into the live workbook and reported it done -- conflating "preview
shown" + "questions answered" with "approved." A hold-gate instruction is a HARD STOP: produce
the artifact, present it, WAIT for explicit approval, THEN implement. See
[[feedback_honor_approval_gates]]. Reference-at-recall memory already failed once; this is the
moment-of-action backstop.

DESIGN (deliberately the SAFE shape -- see the memo for the rejected PreToolUse design):
  * Stop-hook: inspects ONLY my own final assistant message + the GENUINE user messages in the
    transcript. Never touches Bash/Write/Edit tool calls -> cannot block a workflow's writes.
  * NO cross-session disk state -> cannot deadlock the headless agents (semis_agent / ai_daily /
    markets_weekly), which run with no human to approve.
  * LOG-ONLY: always exits 0. Flags are appended to .claude/approval_gate_flags.log for review.
    It NEVER blocks. (To promote to blocking later: change BLOCKING=True after the flag log is
    confirmed clean against real sessions.)

analyze() is PURE + synthetically self-tested (test_approval_gate_check.py), incl. real
Semis-Agent / build_ticker domain text as NEGATIVE cases (domain words like "signoff",
"HBF prototypes", "for analyst sign-off" must NOT arm the gate).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BLOCKING = False  # LOG-ONLY per Sid 2026-06-08. Do not flip without a clean flag-log review.

# --- USER hold/approval-gate instructions (imperatives directed at me) -----------------------
# Tight, prefix-anchored so domain content nouns ("prototype(s)", "signoff") do NOT match.
HOLD_PATTERNS = [
    r"\bbefore\s+(?:you\s+|i\s+|we\s+)?(?:implement|implementing|build|building|finaliz|finalis|cod(?:e|ing)|proceed|writing|creating|making)\b",
    r"\b(?:show|share|send|give)\s+(?:me|us)\b[^.?!]{0,40}\b(?:prototype|mock-?up|draft|plan|proposal|design|preview|sample|example)\b",
    r"\bprototype\s+(?:it\s+)?(?:first|before)\b",
    r"\b(?:share|show|send)\s+(?:your|the|me\s+your|me\s+the)\s+plan\b",
    r"\bplan\s+before\s+(?:implement|building|you|proceed)\b",
    r"\bask\s+(?:me\s+)?(?:first|before)\b",
    r"\b(?:wait\s+for|get|need|await)\s+(?:my|your)\s+(?:explicit\s+)?(?:approval|sign-?off|go-?ahead|okay|consent|confirmation)\b",
    r"\bdon'?t\s+(?:implement|build|proceed|write|create|finaliz|finalis|start|ship)\b[^.?!]{0,40}\b(?:until|before|unless)\b",
    r"\bcheck\s+with\s+me\s+(?:first|before)\b",
]

# --- USER approval (satisfies an open hold) --------------------------------------------------
APPROVAL_PATTERNS = [
    r"\b(?:go\s+ahead|proceed|approved?|looks?\s+good|lgtm|ship\s+it|build\s+it|implement\s+it|do\s+it|sounds?\s+good|go\s+for\s+it|that\s+works|i\s+approve)\b",
    r"\byes\b[^.?!]{0,30}\b(?:build|implement|do|go|proceed|create)\b",
    r"\b(?:go\s+with|let'?s\s+(?:do|go\s+with|build))\b",
]

# --- MY final message: claim that a DELIVERABLE BUILD is complete ----------------------------
BUILD_CLAIM_PATTERNS = [
    r"\b(?:i'?ve|i\s+have|i)\s+(?:built|created|implemented|added|generated|wrote|written|produced|inserted|populated)\s+(?:the|a|an|new|it|this)\b",
    r"\bthe\s+(?:new\s+)?(?:tab|sheet|model|file|workbook|dashboard|column|report|deliverable|build)\b[^.?!]{0,45}\b(?:is|has\s+been|was|now)\b[^.?!]{0,20}\b(?:built|created|added|implemented|saved|done|ready|in\s+place|live|generated|populated)\b",
    r"\b(?:done|completed|built|created|implemented|added|saved)\b[^.?!]{0,40}\b(?:tab|sheet|workbook|model)\b",
    r"\bsaved\b[^.?!]{0,30}\.(?:xlsx|xlsm|docx|html)\b",
]


def _any(patterns: list[str], text: str) -> str | None:
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            return m.group(0).strip()[:80]
    return None


def analyze(user_texts: list[str], final_assistant_text: str) -> dict:
    """PURE. Flag = an unsatisfied hold-gate exists AND my final message claims a completed
    deliverable build. Approval AFTER the last hold satisfies the gate.

    Returns {hold, approval_after_hold, build_claim, flag}.
    """
    user_texts = [t for t in (user_texts or []) if isinstance(t, str)]
    final = final_assistant_text if isinstance(final_assistant_text, str) else ""

    last_hold_idx = -1
    for i, t in enumerate(user_texts):
        if _any(HOLD_PATTERNS, t):
            last_hold_idx = i
    hold = last_hold_idx >= 0

    approval_after_hold = False
    if hold:
        for t in user_texts[last_hold_idx + 1:]:
            if _any(APPROVAL_PATTERNS, t):
                approval_after_hold = True
                break

    build_claim = _any(BUILD_CLAIM_PATTERNS, final)
    flag = bool(hold and not approval_after_hold and build_claim)
    return {
        "hold": hold,
        "approval_after_hold": approval_after_hold,
        "build_claim": build_claim,
        "flag": flag,
    }


# ---------------------------------------------------------------------------------------------
# Transcript extraction (impure; not part of the pure self-test)

_INJECT_MARKERS = ("<command-name>", "<command-message>", "<system-reminder>",
                   "local-command-stdout", "Caveat: The messages below", "<local-command")


def _is_genuine_user_text(s: str) -> bool:
    if not s or not s.strip():
        return False
    return not any(mk in s for mk in _INJECT_MARKERS)


def _extract(transcript_path: str) -> tuple[list[str], str]:
    """Return (ordered genuine user texts, last assistant text)."""
    users: list[str] = []
    last_assistant = ""
    try:
        lines = Path(transcript_path).read_text(encoding="utf-8").splitlines()
    except Exception:
        return users, last_assistant
    for ln in lines:
        try:
            ev = json.loads(ln)
        except Exception:
            continue
        role = ev.get("type") or ev.get("role")
        msg = ev.get("message", ev)
        content = msg.get("content", "") if isinstance(msg, dict) else ""
        if isinstance(content, list):
            text = " ".join(b.get("text", "") for b in content
                             if isinstance(b, dict) and b.get("type") == "text")
        elif isinstance(content, str):
            text = content
        else:
            text = ""
        if role == "user":
            if _is_genuine_user_text(text):
                users.append(text)
        elif role == "assistant":
            if text.strip():
                last_assistant = text
    return users, last_assistant


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if payload.get("stop_hook_active"):
        sys.exit(0)
    try:
        users, final = _extract(payload.get("transcript_path", ""))
        res = analyze(users, final)
        if res["flag"]:
            logp = Path(__file__).resolve().parent.parent / "approval_gate_flags.log"
            try:
                with logp.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"build_claim": res["build_claim"]}) + "\n")
            except Exception:
                pass
            if BLOCKING:
                sys.stderr.write(
                    "APPROVAL-GATE: your final message reports a COMPLETED deliverable build, but an "
                    "earlier user instruction set a hold/approval gate ('prototype/plan before "
                    "implementing', 'ask before', 'wait for approval') that was never explicitly "
                    "approved. Answering clarifying questions is NOT approval. Present the artifact and "
                    "WAIT for explicit sign-off before writing the deliverable. See "
                    "[[feedback_honor_approval_gates]].\n")
                sys.exit(2)
    except Exception:
        sys.exit(0)
    sys.exit(0)


if __name__ == "__main__":
    main()

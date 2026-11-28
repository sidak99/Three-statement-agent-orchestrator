#!/usr/bin/env python3
"""Synthetic self-test for approval_gate_check.analyze() -- the prototype/plan-first Stop gate.

FLAG=True  : an unsatisfied user hold-gate exists AND my final msg claims a completed deliverable build.
FLAG=False : no hold, OR hold was approved, OR final msg isn't a build-claim, OR the text is ordinary
             workflow/domain content (must NOT arm -- the rejected PreToolUse design failed exactly here).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from approval_gate_check import analyze

# Real domain/workflow snippets that MUST NOT arm the hold-gate if they appear in a user turn.
DOMAIN_NEG = [
    "Samsung has publicly demonstrated HBF prototypes through 2024-2025 disclosures.",
    "PrimeTime timing signoff has 90%+ share; signoff is foundry-mandated for tapeout.",
    "build_ticker pauses at CP1 and CP2 for analyst sign-off before locking curves.",
    "AT&T capex pause for strategic technology reassessment was the key event.",
]

# (user_texts, final_assistant_text, want_flag)
CASES = [
    # --- MUST FLAG: the real PTRN 2026-06-08 failure ---
    (["Create another tab ... Show me a prototype before implementing. Ask any clarifying questions."],
     "Done. The new tab `Pattern GMV ($M) - scrape only` is built and the workbook opens cleanly.",
     True),
    (["share your plan before you build it"],
     "I've created the new dashboard and saved output.html.",
     True),
    (["wait for my approval before implementing"],
     "The new sheet has been added and is now live in the workbook.",
     True),

    # --- MUST NOT FLAG: hold was explicitly APPROVED before the build ---
    (["show me a prototype before implementing", "looks good, go ahead"],
     "Done. The new tab is built and saved.",
     False),
    (["prototype before you build", "approved, build it"],
     "I've created the tab and populated all 182 rows.",
     False),

    # --- MUST NOT FLAG: no hold-gate at all (ordinary build/workflow completion) ---
    (["build me a 3-statement model for ONON"],
     "Done. The ONON model is built and validate_ticker shows G1-G12 PASS.",
     False),
    (["run ai_daily for today"],
     "Saved digest.html and updated the theme files.",
     False),
    (["summarize the Cleveland note"],
     "Created PTRN_cleveland_summary.html and opened it.",
     False),

    # --- MUST NOT FLAG: hold exists but final msg is a QUESTION/plan, not a build-claim ---
    (["show me a prototype before implementing"],
     "Here's the prototype: top-16 rows shown above. A few clarifying questions before I build — "
     "how should collisions be handled, and what sort order?",
     False),
    (["share your plan before implementing"],
     "Proposed plan: 3 layers (memory + log-only Stop-hook + self-test). I won't touch anything "
     "until you approve. Which do you want?",
     False),

    # --- MUST NOT FLAG: domain/workflow content in a user turn + a build-claim, but NO hold ---
] + [([d], "Done. The model is built and saved.", False) for d in DOMAIN_NEG] + [

    # --- edge: empty ---
    ([], "", False),
]


def run() -> int:
    failures = []
    for users, final, want in CASES:
        got = analyze(users, final)["flag"]
        if got != want:
            failures.append(f"  users={users!r:.80} final={final[:50]!r}... want={want} got={got}")
    if failures:
        print("FAIL: approval_gate_check self-test:\n" + "\n".join(failures))
        return 1
    print(f"ALL APPROVAL-GATE SELF-TESTS PASS ({len(CASES)} cases incl. real PTRN msg + "
          f"{len(DOMAIN_NEG)} domain/workflow negative cases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())

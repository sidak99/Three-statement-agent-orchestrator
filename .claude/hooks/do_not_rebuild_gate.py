"""PreToolUse hook: BLOCK a full 3-statement REBUILD of a protected (maintained) model.

Sid 2026-06-19: certain maintained, evidence-PASS models have had a quarterly rollover with
HARDCODED actuals slotted in-place that are NOT in the build config. A full
`build_3statement_model.py <TICKER>` rebuild regenerates from the (older) config and would
SILENTLY OVERWRITE those hardcoded numbers. This hook blocks such a rebuild for any ticker on the
`.claude/do_not_rebuild_models.json` protected list — "you don't touch them unless I tell you to;
ask first." Memory-as-text doesn't fire at the moment of action; this hook does.

SCOPE — blocks REBUILDS ONLY. It matches only `build_3statement_model[.py] <TICKER>` (or the
THREE_STMT_TICKER env form). It does NOT block: quarterly_actuals_update (in-place actuals slotting
that preserves hardcodes), read-only audits, _recalc_* (in-place recalc), or any other tooling.

OVERRIDE (after Sid authorizes): prefix the command with `THREE_STMT_ALLOW_REBUILD=<TICKER>` (or
`=all`). The override is explicit and visible in the command, so an authorized rebuild is auditable.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY = HERE.parent / "do_not_rebuild_models.json"

# A rebuild invocation: `... build_3statement_model[.py] TICKER ...` or `THREE_STMT_TICKER=TICKER`.
_BUILD_ARG_RE = re.compile(r"build_3statement_model(?:\.py)?\s+([A-Za-z][A-Za-z0-9]*)")
_BUILD_ENV_RE = re.compile(r"THREE_STMT_TICKER\s*=\s*([A-Za-z][A-Za-z0-9]*)")
_INVOKES_BUILDER_RE = re.compile(r"build_3statement_model(?:\.py)?\b")
_ALLOW_RE = re.compile(r"THREE_STMT_ALLOW_REBUILD\s*=\s*([A-Za-z0-9,]+)")


def _protected() -> set[str]:
    try:
        data = json.loads(REGISTRY.read_text(encoding="utf-8"))
        return {str(e["ticker"]).upper() for e in data.get("protected", []) if e.get("ticker")}
    except Exception:
        return set()


def _tickers_in_command(cmd: str) -> set[str]:
    out = set()
    if not _INVOKES_BUILDER_RE.search(cmd):
        return out                                    # not a builder invocation at all
    for m in _BUILD_ARG_RE.finditer(cmd):
        out.add(m.group(1).upper())
    for m in _BUILD_ENV_RE.finditer(cmd):
        out.add(m.group(1).upper())
    return out


def _allowed(cmd: str) -> set[str]:
    allow = set()
    for m in _ALLOW_RE.finditer(cmd):
        allow |= {t.strip().upper() for t in m.group(1).split(",") if t.strip()}
    return allow


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if payload.get("tool_name", "") not in ("Bash", "PowerShell"):
        return 0
    command = (payload.get("tool_input") or {}).get("command", "") or ""
    if not command or "build_3statement_model" not in command:
        return 0
    protected = _protected()
    if not protected:
        return 0
    allow = _allowed(command)
    if "ALL" in allow:
        return 0
    blocked = (_tickers_in_command(command) & protected) - allow
    if blocked:
        t = sorted(blocked)[0]
        sys.stderr.write(
            f"BLOCKED by do_not_rebuild_gate: {', '.join(sorted(blocked))} is on the PROTECTED "
            f"(do-not-rebuild) list — it has hardcoded quarterly actuals NOT in the build config, so a "
            f"build_3statement_model rebuild would OVERWRITE Sid's numbers. ASK SID FIRST. Allowed instead: "
            f"quarterly_actuals_update (in-place), audits, _recalc_* (in-place recalc). After Sid authorizes, "
            f"re-run with: THREE_STMT_ALLOW_REBUILD={t} <command>. Registry: .claude/do_not_rebuild_models.json\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

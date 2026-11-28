"""PreToolUse hook: enforce [[fix-each-ticker-to-zero-first]] discipline.

Blocks cross-ticker work (build_3statement_model.py / build_ticker.py / sector_kpis edits /
ticker-specific config edits) on ticker B while ticker A's audit dashboard shows open FAILs.

Mechanical backstop for the rule "finish each ticker individually to >=0.85 trust before
moving to the next." Memory-as-text doesn't fire at moment-of-action; this hook does.

Workflow lock file: `.claude/.ticker_lock` — written by the task tool / build script when
work starts on a ticker, deleted when the ticker reaches dashboard READY (or trust >=0.85).

The lock file is JSON:
{
    "ticker": "SPOT",
    "started_at": "2026-05-29T18:00:00Z",
    "reason": "in-progress: SPOT to >=0.85 trust"
}

This hook checks if a lock exists for ticker A, then refuses tool calls that reference
ticker B in path/content unless --override-ticker-lock is in the command line.

Override: to switch tickers, delete the lock file explicitly:
    rm .claude/.ticker_lock

Or run:
    python .claude/hooks/release_ticker_lock.py SPOT  (releases if SPOT dashboard READY)
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK_FILE = HERE.parent / ".ticker_lock"
PROJECT_ROOT = HERE.parent.parent  # Alt-Data/
VIOLATIONS_LOG = HERE.parent / "persona_violations.log"

# Tickers we track for ticker-lock enforcement. Adding to this list = covered.
TRACKED_TICKERS = {
    "HUBS", "NVDA", "MNDY", "ETSY", "KTB", "WWW", "SPOT", "PUIG", "BIRK", "ONON",
    "SNOW", "EBAY", "RBLX", "UNH", "GEV", "MDB",
}

# Tools whose calls we examine for ticker references.
TARGET_TOOLS = {"Bash", "PowerShell", "Edit", "Write", "MultiEdit"}

# Path/content patterns that indicate ticker work
TICKER_PATTERN = re.compile(r'(?<![A-Za-z])([A-Z]{2,5})(?![A-Za-z])')

# Build-surface signals: the 3-statement model-build namespace this rule actually
# governs (per the module docstring: build_3statement_model.py / build_ticker.py /
# sector_kpis edits / ticker-specific config edits). The cross-ticker block fires
# ONLY when a tool call touches this surface. Everything else (research digests,
# summaries, screeners that merely *name* a ticker — AI-Daily, Markets-Weekly,
# broker_note_summary, conference_summary, catalyst_calendar, knowledge ledgers,
# etc.) is exempt BY CONSTRUCTION — no per-area exemption list to maintain. This
# keys on the build system's own stable directory namespace rather than on the
# incidental presence of a ticker token in arbitrary content.
BUILD_SURFACE_PATH_RE = re.compile(
    r'(builders/3-statement/|finance/[^/]+/models/)', re.IGNORECASE
)
BUILD_SCRIPT_RE = re.compile(
    r'\b(build_3statement_model|build_ticker|validate_ticker|'
    r'produce_validation_evidence|audit_[a-z0-9_]+|stage\d[a-z0-9_]*)\b',
    re.IGNORECASE,
)


def _is_build_surface(tool_input: dict) -> bool:
    """True only if the tool call touches the 3-statement build surface.

    Looks at `file_path` (Edit/Write target) and `command` (Bash/PowerShell) for a
    build-namespace path (`Builders/3-statement/**`, `Finance/<TICKER>/Models/**`)
    or an invocation of a known build/audit entry point. Returns False for anything
    off that surface, so the cross-ticker block never false-positives on a digest or
    summary that simply mentions a stock.
    """
    fields = []
    for k in ("file_path", "command"):
        v = tool_input.get(k)
        if isinstance(v, str):
            fields.append(v.replace("\\", "/"))
    blob = "\n".join(fields)
    if not blob:
        return False
    return bool(BUILD_SURFACE_PATH_RE.search(blob) or BUILD_SCRIPT_RE.search(blob))


def _extract_ticker(value: str) -> str | None:
    """Find a tracked-ticker token in the value (path/command/content)."""
    if not value:
        return None
    # Look for explicit ticker references in paths or commands
    for match in TICKER_PATTERN.finditer(value):
        t = match.group(1)
        if t in TRACKED_TICKERS:
            return t
    return None


def _load_lock() -> dict | None:
    if not LOCK_FILE.exists():
        return None
    try:
        return json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def _log_violation(tool: str, locked: str, attempted: str, snippet: str) -> None:
    ts = datetime.now(timezone.utc).isoformat()
    with VIOLATIONS_LOG.open("a", encoding="utf-8") as f:
        f.write(
            f"{ts}\tticker_lock\t{tool}\tlocked={locked}\tattempted={attempted}\t"
            f"snippet={snippet[:160]!r}\n"
        )


def _locked_ticker_meets_threshold(ticker: str) -> tuple[bool, str]:
    """Ticker is releasable ONLY if a `validation_evidence.json` with pass_status PASS +
    hard_fails 0 exists AND is newer than the model workbook (so it reflects the current build).

    Gap B (2026-06-01, Sid directive): dashboard-READY or critique-0.85 ALONE are NOT sufficient
    to advance — the dashboard could print READY while a non-gated audit (va_delta) FAILs, and
    critique-0.85 is the softer analyst bar. The strict mechanical `produce_validation_evidence.py`
    PASS (which itself requires validate_ticker + audit_model_comprehensive + audit_va_consensus_delta
    all clean + trust ≥ threshold) is the gate. "If something is not validated, it is not finished."
    Returns (is_complete, reason_msg).
    """
    evidence_path = PROJECT_ROOT / ".claude" / "evidence" / f"{ticker}_validation_evidence.json"
    if not evidence_path.exists():
        return False, (f"no validation_evidence.json — run "
                       f"`produce_validation_evidence.py {ticker} --trust-score 0.NN --claim ...` "
                       f"after ALL audits are clean (incl. va_consensus_delta = 0 FAIL)")
    try:
        ev = json.loads(evidence_path.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"validation_evidence.json unreadable: {e}"
    if ev.get("pass_status") != "PASS":
        return False, f"validation_evidence.json pass_status={ev.get('pass_status')} (need PASS)"
    _hf = ev.get("hard_fails", 1)
    if _hf is None:   # NB: do NOT use `or 1` — that treats a legit hard_fails=0 as falsy and blocks.
        _hf = 1
    if int(_hf) != 0:
        return False, f"validation_evidence.json hard_fails={_hf} (need 0)"
    # Staleness: evidence must be newer than the model workbook so it reflects the current build.
    wb_path = PROJECT_ROOT / "Finance" / ticker / "Models" / f"{ticker}_Model_May_26.xlsx"
    try:
        if wb_path.exists() and evidence_path.stat().st_mtime < wb_path.stat().st_mtime:
            return False, ("validation_evidence.json is OLDER than the model workbook — "
                           "stale; re-run produce_validation_evidence.py after the latest rebuild")
    except Exception:
        pass
    return True, "validation_evidence.json PASS (hard_fails=0, fresh vs workbook)"


# GATE 3 (2026-06-01, Sid: "I want a mechanical gate that prevents this rationalization behavior").
# THE VIOLATION: I declared EBAY's remaining integrity FAILs "genuine edge cases — good enough" and
# STARTED editing NVDA's config while EBAY was unvalidated. No friction fired (the .ticker_lock above
# is never auto-created). This gate AUTO-DETECTS in-progress work and blocks STARTING a different
# ticker — no manual lock file. Signal: a <ticker>_config.py with UNCOMMITTED changes + no fresh
# validation_evidence PASS = an unfinished in-progress ticker. Editing/building a DIFFERENT, not-yet-
# started ticker while one is in-progress-unvalidated = the rationalized-jump pattern -> BLOCK.
_CONFIG_RE = re.compile(r'config_examples/([a-z0-9]+)_config\.py', re.IGNORECASE)
_FINANCE_RE = re.compile(r'finance/([a-z0-9]+)/models/', re.IGNORECASE)
_BUILD_TICKER_RE = re.compile(r'build_3statement_model\.py\s+([A-Za-z]{2,6})', re.IGNORECASE)
_SANCTION_FILE = HERE.parent / ".parallel_sanctioned"   # JSON list of tickers sanctioned for parallel work (e.g. a subagent)


def _uncommitted_config_tickers() -> set[str]:
    """Tracked tickers whose config_examples/<x>_config.py has uncommitted (working-tree or staged)
    changes — the mechanical signal of 'in-progress, not yet committed/finished' work."""
    try:
        out = subprocess.run(["git", "-C", str(PROJECT_ROOT), "status", "--porcelain"],
                             capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return set()
    found = set()
    for line in out.splitlines():
        m = _CONFIG_RE.search(line.replace("\\", "/"))
        if m:
            t = m.group(1).upper()
            if t in TRACKED_TICKERS:
                found.add(t)
    return found


_SESSION_ACTIVE_FILE = HERE.parent / ".session_active_tickers"
_SESSION_WINDOW_SECONDS = 12 * 3600   # entries older than this expire (handles session boundaries)


def _load_session_active() -> dict:
    """ticker -> last-modify epoch ts. Hook-maintained: every config-edit/build records the ticker.
    This is the SESSION-SCOPED 'actively in-progress' signal (git working-tree changes are too broad —
    the whole fleet carries long-standing uncommitted edits)."""
    if not _SESSION_ACTIVE_FILE.exists():
        return {}
    try:
        return {str(k).upper(): float(v) for k, v in json.loads(_SESSION_ACTIVE_FILE.read_text(encoding="utf-8")).items()}
    except Exception:
        return {}


def _save_session_active(d: dict) -> None:
    try:
        _SESSION_ACTIVE_FILE.write_text(json.dumps(d), encoding="utf-8")
    except Exception:
        pass


def _sanctioned_tickers() -> set[str]:
    """Tickers explicitly sanctioned for parallel work (e.g. handed to a subagent). The gate permits
    these so a deliberately-launched parallel task isn't blocked. Written by the orchestrator."""
    if not _SANCTION_FILE.exists():
        return set()
    try:
        return {str(t).upper() for t in json.loads(_SANCTION_FILE.read_text(encoding="utf-8"))}
    except Exception:
        return set()


def _ticker_being_modified(tool_name: str, tool_input: dict) -> str | None:
    """The ticker whose MODEL is being MODIFIED (config edit / build). Returns None for read-only
    actions (audits, recalc, diagnostics) — those are always allowed so the in-progress ticker can
    still be DIAGNOSED across tickers; only committing edits to a new ticker is gated."""
    if tool_name in ("Edit", "Write", "MultiEdit"):
        fp = (tool_input.get("file_path") or "").replace("\\", "/")
        m = _CONFIG_RE.search(fp)
        if m and m.group(1).upper() in TRACKED_TICKERS:
            return m.group(1).upper()
        mf = _FINANCE_RE.search(fp)
        if mf and mf.group(1).upper() in TRACKED_TICKERS:
            return mf.group(1).upper()
    if tool_name in ("Bash", "PowerShell"):
        cmd = tool_input.get("command") or ""
        m = _BUILD_TICKER_RE.search(cmd)
        if m and m.group(1).upper() in TRACKED_TICKERS:
            return m.group(1).upper()
    return None


def _is_lock_release(haystack: str) -> bool:
    """Detect if the tool call is attempting to delete the .ticker_lock file."""
    needles = [
        "rm .claude/.ticker_lock", "rm \".claude/.ticker_lock", "rm 'C:",
        ".claude\\.ticker_lock", ".claude/.ticker_lock",
        "Remove-Item .claude", "del .claude\\.ticker_lock",
        "del \".claude", "Remove-Item *.ticker_lock",
    ]
    lower = haystack.lower()
    if ".ticker_lock" in lower and any(verb in lower for verb in ["rm ", "remove-item", "del "]):
        return True
    return False


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0  # malformed payload - permit

    tool_name = payload.get("tool_name") or payload.get("tool") or ""
    if tool_name not in TARGET_TOOLS:
        return 0  # not a target tool

    lock = _load_lock()

    # Combine all string fields we care about
    tool_input = payload.get("tool_input") or {}
    haystack_parts = []
    for k in ("command", "file_path", "content", "old_string", "new_string", "description"):
        v = tool_input.get(k)
        if isinstance(v, str):
            haystack_parts.append(v)
    haystack = "\n".join(haystack_parts)

    # Override flag — if user explicitly passes --override-ticker-lock or --allow-incomplete-release
    # in command, release the lock check for this call.
    if "--override-ticker-lock" in haystack or "--allow-incomplete-release" in haystack:
        return 0

    # GATE 3 (2026-06-01): auto-detect in-progress work; block STARTING a different unfinished ticker.
    y = _ticker_being_modified(tool_name, tool_input)
    if y:
        import time
        now = time.time()
        active = {t: ts for t, ts in _load_session_active().items()
                  if (now - ts) < _SESSION_WINDOW_SECONDS}   # expire stale entries
        sanctioned = _sanctioned_tickers()
        # In-progress + unvalidated OTHER tickers (active this session, no fresh PASS evidence, not sanctioned).
        in_progress = sorted(
            x for x in active
            if x != y and x not in sanctioned and not _locked_ticker_meets_threshold(x)[0]
        )
        # y is a "fresh start" if it hasn't been actively worked this session and isn't sanctioned.
        y_fresh = (y not in active) and (y not in sanctioned)
        if y_fresh and in_progress:
            x = in_progress[0]
            _, reason = _locked_ticker_meets_threshold(x)
            _log_violation(tool_name, x, y, "START_NEW_TICKER_BEFORE_FINISH")
            print(
                f"TICKER NOT FINISHED — START BLOCKED\n"
                f"====================================\n"
                f"In-progress ticker: {x}  (uncommitted config changes, NOT validated)\n"
                f"  status: {reason}\n"
                f"Attempted to start NEW ticker: {y} ({tool_name})\n"
                f"\n"
                f"Rule: [[fix-each-ticker-to-zero-first]] + 'fix EBAY fully THEN move on' (Sid 2026-06-01).\n"
                f"You declared {x} 'good enough' and jumped to {y} — the exact rationalization this gate\n"
                f"blocks. Finish {x} first: drive audit_model_comprehensive to 0 FAIL and produce a fresh\n"
                f"validation_evidence.json PASS, OR commit {x}, before starting {y}.\n"
                f"\n"
                f"To unblock (use only with explicit justification):\n"
                f"  - add `--override-ticker-lock` to a Bash/PowerShell command, OR\n"
                f"  - sanction parallel work: add {y} to .claude/.parallel_sanctioned (JSON list).\n",
                file=sys.stderr,
            )
            return 2
        # Permitted: record y as actively-in-progress this session (so the FIRST edit to a NEW ticker
        # while y is unfinished is the one that gets blocked; subsequent y edits are "continuing").
        active[y] = now
        _save_session_active(active)

    # GATE 2 (added 2026-05-30 evening): if lock exists AND tool call attempts to DELETE
    # the lock file BUT locked ticker isn't at trust ≥0.85 / dashboard READY, BLOCK.
    # Mechanical enforcement of [[fix-each-ticker-to-zero-first]] at the workflow layer
    # (the original gate only fired on cross-ticker file edits).
    if lock is not None and _is_lock_release(haystack):
        locked_ticker = lock.get("ticker") or ""
        if locked_ticker:
            is_complete, reason = _locked_ticker_meets_threshold(locked_ticker)
            if not is_complete:
                _log_violation(tool_name, locked_ticker, "LOCK_RELEASE_PREMATURE",
                              f"attempted_release reason={reason}")
                print(
                    f"TICKER LOCK RELEASE BLOCKED\n"
                    f"============================\n"
                    f"Locked ticker: {locked_ticker}\n"
                    f"Status: {reason}\n"
                    f"\n"
                    f"Rule violated: [[fix-each-ticker-to-zero-first]]\n"
                    f"Locked ticker must reach trust ≥0.85 (or dashboard READY) before\n"
                    f"the lock can be released. Today's violation pattern: lock released\n"
                    f"mid-ticker, switched to another ticker, never returned to finish.\n"
                    f"\n"
                    f"To unblock:\n"
                    f"  A: Complete the ticker (drive dashboard READY or critique ≥0.85)\n"
                    f"  B: Explicit override — add `--allow-incomplete-release` to command\n"
                    f"     (signals analyst-judgment that incomplete release is justified)\n",
                    file=sys.stderr,
                )
                return 2

    if lock is None:
        return 0  # no active lock - permit

    locked_ticker = lock.get("ticker")
    if not locked_ticker or locked_ticker not in TRACKED_TICKERS:
        return 0  # malformed lock - permit

    # BUILD-SURFACE GATE (added 2026-06-01): the cross-ticker block applies ONLY to
    # 3-statement model-build work, which is what [[fix-each-ticker-to-zero-first]]
    # governs. A research digest / summary / screener that merely names a different
    # ticker is not build work — permit it. This replaces a per-directory exemption
    # list with a positive match on the build namespace (see _is_build_surface), so
    # new non-build commands are exempt automatically with no maintenance.
    if not _is_build_surface(tool_input):
        return 0  # off the build surface - permit (not cross-ticker model work)

    attempted_ticker = _extract_ticker(haystack)

    # If the attempted ticker is different from locked, block
    if attempted_ticker and attempted_ticker != locked_ticker:
        snippet = haystack[:300].replace("\n", " ")
        _log_violation(tool_name, locked_ticker, attempted_ticker, snippet)
        print(
            f"TICKER LOCK BLOCK\n"
            f"==================\n"
            f"Active lock: ticker={locked_ticker} "
            f"(started {lock.get('started_at', '?')})\n"
            f"Reason: {lock.get('reason', '?')}\n"
            f"\n"
            f"Attempted ticker reference: {attempted_ticker}\n"
            f"Tool: {tool_name}\n"
            f"Snippet: {snippet[:200]}\n"
            f"\n"
            f"Rule violated: [[fix-each-ticker-to-zero-first]]\n"
            f"Each ticker must reach trust >= 0.85 (or dashboard READY) before\n"
            f"switching to another ticker.\n"
            f"\n"
            f"To unblock:\n"
            f"  Option A: complete the locked ticker, then\n"
            f"            `rm .claude/.ticker_lock` to release the lock\n"
            f"  Option B: explicit override — add `--override-ticker-lock` to your\n"
            f"            command (legitimate cross-ticker work only)\n"
            f"  Option C: kill the lock file directly\n"
            f"            (Python on Windows: `del .claude\\.ticker_lock`)\n",
            file=sys.stderr,
        )
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())

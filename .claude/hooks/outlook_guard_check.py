"""PreToolUse hook: refuse Bash/PowerShell commands that touch Outlook COM
outside the guarded path.

Allows:
  - Anything that doesn't mention win32com / Outlook.Application
  - Inline commands that import ``lib.outlook_guard``
  - Commands that run a .py file which either:
      * imports from ``lib.outlook_guard``, OR
      * is explicitly listed in ``.claude/outlook_allowed_scripts.txt``

Rejects with exit code 2 (Claude sees the rejection text):
  - Inline ``python -c`` / ``pwsh -c`` / ``bash -c`` snippets that mention
    win32com or Outlook.Application without importing the guard.
  - ``python <path>.py`` where the file imports win32com directly and is
    neither on the allowlist nor importing the guard.

The hook reads the PreToolUse JSON payload on stdin (per Claude Code hook
spec) and exits 0 to permit / 2 to block.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
ALLOWLIST_FILE = HERE.parent / "outlook_allowed_scripts.txt"

OUTLOOK_TOKENS_RE = re.compile(r"win32com\.client|Outlook\.Application", re.IGNORECASE)
GUARD_IMPORT_RE   = re.compile(r"(?:from|import)\s+lib(?:\.|\\\.|/)?outlook_guard"
                               r"|outlook_guard\.safe_send"
                               r"|outlook_guard\.safe_iter_folder", re.IGNORECASE)
PY_FILE_RE = re.compile(r"""(?P<path>[A-Za-z]:[\\/][^\s'"]+\.py|[^\s'"]+\.py)""")


def load_allowlist() -> set[str]:
    if not ALLOWLIST_FILE.exists():
        return set()
    out: set[str] = set()
    for line in ALLOWLIST_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        out.add(_norm(line))
    return out


def _norm(p: str) -> str:
    return p.replace("\\", "/").lower()


def _rel_to_repo(p: Path) -> str:
    try:
        return _norm(str(p.resolve().relative_to(REPO_ROOT)))
    except (ValueError, OSError):
        return _norm(str(p))


def check_inline(command: str) -> str | None:
    """Block inline command bodies that mention Outlook COM directly."""
    if not OUTLOOK_TOKENS_RE.search(command):
        return None
    if GUARD_IMPORT_RE.search(command):
        return None
    return ("Outlook COM (win32com.client / Outlook.Application) cannot be "
            "used inline. Route through lib.outlook_guard.safe_send() / "
            "safe_iter_folder() in a registered script instead.")


def check_referenced_files(command: str, allowlist: set[str]) -> str | None:
    """Block scripts that import win32com without using the guard and aren't
    on the explicit allowlist."""
    for m in PY_FILE_RE.finditer(command):
        raw = m.group("path").strip('"\'')
        p = Path(raw)
        if not p.is_absolute():
            p = REPO_ROOT / p
        if not p.exists():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if not OUTLOOK_TOKENS_RE.search(text):
            continue
        if GUARD_IMPORT_RE.search(text):
            continue
        rel = _rel_to_repo(p)
        if rel in allowlist:
            continue
        return (
            f"Script {rel} imports win32com / Outlook.Application but does "
            f"not route through lib.outlook_guard, and is not on the "
            f".claude/outlook_allowed_scripts.txt allowlist. Either migrate "
            f"it to use safe_send() / safe_iter_folder(), or (if it truly "
            f"needs raw COM access) add the path to the allowlist file."
        )
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    tool = payload.get("tool_name", "")
    if tool not in ("Bash", "PowerShell"):
        return 0
    command = (payload.get("tool_input") or {}).get("command", "") or ""
    if not command:
        return 0
    allowlist = load_allowlist()
    err = check_inline(command) or check_referenced_files(command, allowlist)
    if err:
        sys.stderr.write(f"BLOCKED by outlook_guard hook: {err}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

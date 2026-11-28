"""find_recovery_copies.py -- EXHAUSTIVELY enumerate every recovery source for a file.

Built 2026-06-03 after I told Sid a wiped SNOW workbook was unrecoverable having checked only
a few sources shallowly -- when the build pipeline's own daily archive + a _rebuild_backups
snapshot + OneDrive all had it. A negative ("unrecoverable") must come from an EXHAUSTIVE search,
not a shallow one. This script mechanizes the enumeration so recovery never depends on me recalling
where copies live.

Usage:
    python find_recovery_copies.py "C:\\...\\SNOW_Model_May_26.xlsx"
    python find_recovery_copies.py SNOW            # shorthand: resolves the ticker's output_path

Prints, for the file's basename, EVERY copy found across:
  1. The same directory (e.g. ~$ lock, .bak)
  2. <dir>/archive/**            (build_ticker daily archive)
  3. <dir>/_rebuild_backups/**   (build_3statement_model pre-rebuild snapshot)
  4. A recursive walk of the whole project tree (catches copies anywhere)
  5. The OneDrive mirror(s) under %OneDrive% / %OneDriveCommercial%
  6. git history (if the file is tracked)
Each hit shows mtime + size so you can pick the right version. Exit 0 always (diagnostic).
"""
from __future__ import annotations
import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime


def _resolve_target(arg: str) -> Path:
    p = Path(arg)
    if p.suffix or os.sep in arg or '/' in arg:
        return p
    # treat as a ticker -> read its config output_path
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here / 'config_examples'))
    import importlib
    try:
        cfg = importlib.import_module(f'{arg.lower()}_config').CONFIG
        return Path(str(cfg.identity.output_path))
    except Exception:
        return p


def _fmt(p: Path) -> str:
    try:
        st = p.stat()
        return f"{datetime.fromtimestamp(st.st_mtime):%Y-%m-%d %H:%M:%S}  {st.st_size:>10,}B  {p}"
    except OSError as e:
        return f"(stat failed: {e})  {p}"


def _project_root(start: Path) -> Path:
    cur = start
    for _ in range(8):
        if (cur / '.git').exists():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return start


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)
    target = _resolve_target(sys.argv[1])
    base = target.name
    print("=" * 78)
    print(f"RECOVERY-COPY SEARCH for: {base}")
    print(f"  (live path: {target}  {'EXISTS' if target.exists() else 'MISSING'})")
    print("=" * 78)

    seen: set[str] = set()
    hits: list[tuple[str, Path]] = []

    def add(src: str, p: Path):
        rp = str(p.resolve())
        if rp in seen or not p.is_file():
            return
        seen.add(rp)
        hits.append((src, p))

    d = target.parent
    # 1. same dir
    if d.is_dir():
        for f in d.glob(f"*{Path(base).stem}*"):
            add("same-dir", f)
    # 2-3. archive + _rebuild_backups
    for sub in ('archive', '_rebuild_backups'):
        sd = d / sub
        if sd.is_dir():
            for f in sd.rglob(f"*{Path(base).stem}*"):
                add(f"{sub}/", f)
    # 4. recursive project walk
    root = _project_root(d)
    stem = Path(base).stem
    for f in root.rglob(f"*{stem}*"):
        if f.is_file() and f.suffix.lower() in ('.xlsx', '.xlsm', '.xls', '.csv', '.json', '.md'):
            add("project-tree", f)
    # 5. OneDrive mirrors
    for env in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
        od = os.environ.get(env)
        if od and Path(od).is_dir():
            try:
                for f in Path(od).rglob(base):
                    add(f"OneDrive[{env}]", f)
            except (OSError, PermissionError):
                pass

    if hits:
        print(f"\nFound {len(hits)} copy/copies (newest first):\n")
        for src, p in sorted(hits, key=lambda x: x[1].stat().st_mtime if x[1].exists() else 0, reverse=True):
            print(f"  [{src:>16}] {_fmt(p)}")
    else:
        print("\n  No on-disk copies found by name.")

    # 6. git history
    print("\n--- git history ---")
    try:
        r = subprocess.run(['git', 'log', '--oneline', '-5', '--', str(target)],
                           cwd=str(root), capture_output=True, text=True, timeout=20)
        ig = subprocess.run(['git', 'check-ignore', str(target)],
                            cwd=str(root), capture_output=True, text=True, timeout=20)
        if ig.stdout.strip():
            print(f"  gitignored (no version history): {ig.stdout.strip()}")
        elif r.stdout.strip():
            print("  tracked -- restore with: git checkout <commit> -- <path>")
            print("  " + r.stdout.strip().replace("\n", "\n  "))
        else:
            print("  not tracked, not ignored (untracked working file).")
    except Exception as e:
        print(f"  (git check failed: {e})")

    print("\n" + "=" * 78)
    print("Pick the newest copy that PREDATES the destructive change; verify its contents before restoring.")
    print("=" * 78)


if __name__ == '__main__':
    main()

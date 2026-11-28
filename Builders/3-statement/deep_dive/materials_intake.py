"""Stage 0a -- analyst materials intake.

At the START of /build_ticker, prompt the analyst to share any proprietary research
(broker reports, expert calls, channel checks, internal memos) by dropping files at
the standard location. These materials get cited throughout the deep dive report.

Standard path: Alt-Data/Finance/<TICKER>/Research/Source_Materials/

Subdirectories (optional, for organization):
  - broker_reports/  (sell-side initiation, update, downgrade notes)
  - expert_calls/    (GLG, Tegus, AlphaSights, GuidePoint transcripts)
  - channel_checks/  (industry primary research)
  - internal_memos/  (your own thesis docs, IR call notes)

Accepted formats: .pdf, .docx, .xlsx, .txt, .md
"""
from __future__ import annotations
from pathlib import Path
from typing import NamedTuple
import os


class Material(NamedTuple):
    """A single source material found in Source_Materials/."""
    path: Path
    category: str         # 'broker_report' / 'expert_call' / 'channel_check' / 'internal_memo' / 'other'
    filename: str
    size_kb: int
    extension: str        # '.pdf' / '.docx' / '.xlsx' / '.txt' / '.md'

    @property
    def label(self) -> str:
        """Short human-readable label for citation."""
        # Strip extension, replace underscores with spaces
        stem = self.path.stem.replace('_', ' ')
        return f"{self.category}: {stem}"


def discover_materials(ticker: str, base_dir: Path | None = None) -> list[Material]:
    """Scan Source_Materials/ folder for analyst-provided research.

    Returns empty list if folder doesn't exist or no materials found.
    Categorizes by subfolder name; files in top-level get category='other'.
    """
    if base_dir is None:
        base_dir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker.upper()}\Research\Source_Materials')

    if not base_dir.exists():
        return []

    CATEGORY_FOLDERS = {
        'broker_reports': 'broker_report',
        'expert_calls': 'expert_call',
        'channel_checks': 'channel_check',
        'internal_memos': 'internal_memo',
    }
    ACCEPTED_EXT = {'.pdf', '.docx', '.xlsx', '.txt', '.md'}
    materials = []

    for entry in base_dir.rglob('*'):
        if not entry.is_file(): continue
        if entry.suffix.lower() not in ACCEPTED_EXT: continue
        # Filter out the README + meta files
        if entry.name.lower() in ('readme.md', 'readme.txt', '.gitignore'): continue
        # Determine category from parent folder
        parent = entry.parent.name.lower()
        category = CATEGORY_FOLDERS.get(parent, 'other')
        materials.append(Material(
            path=entry,
            category=category,
            filename=entry.name,
            size_kb=entry.stat().st_size // 1024,
            extension=entry.suffix.lower(),
        ))
    return materials


def materials_summary(materials: list[Material]) -> str:
    """One-line summary for logging."""
    if not materials:
        return 'No analyst materials found.'
    by_cat: dict[str, int] = {}
    for m in materials:
        by_cat[m.category] = by_cat.get(m.category, 0) + 1
    parts = [f"{n} {cat}" for cat, n in sorted(by_cat.items())]
    return f"Found {len(materials)} materials: {', '.join(parts)}"


def ensure_intake_folder(ticker: str) -> Path:
    """Create the Source_Materials folder + a README if it doesn't exist.

    Returns the folder path. Called at the start of /build_ticker so the analyst has a
    well-known place to drop files BEFORE we generate the deep dive.
    """
    base = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker.upper()}\Research\Source_Materials')
    base.mkdir(parents=True, exist_ok=True)
    for subdir in ['broker_reports', 'expert_calls', 'channel_checks', 'internal_memos']:
        (base / subdir).mkdir(exist_ok=True)
    readme = base / 'README.md'
    if not readme.exists():
        readme.write_text(
            f"# Analyst Source Materials for {ticker.upper()}\n\n"
            "Drop proprietary research files here before triggering /build_ticker.\n"
            "Claude reads these files to inform the Deep Dive Report.\n\n"
            "## Subfolders (use the appropriate one)\n"
            "- `broker_reports/` -- sell-side notes (initiation, updates, downgrades)\n"
            "- `expert_calls/`   -- GLG / Tegus / AlphaSights / GuidePoint transcripts\n"
            "- `channel_checks/` -- industry primary research\n"
            "- `internal_memos/` -- your thesis docs, IR call notes\n\n"
            "## Accepted formats\n"
            ".pdf, .docx, .xlsx, .txt, .md\n\n"
            "## When in doubt\n"
            "Put in the top-level Source_Materials/ folder (category='other').\n"
            "Files anywhere under Source_Materials/ get picked up automatically.\n",
            encoding='utf-8'
        )
    return base


if __name__ == '__main__':
    # Quick CLI test
    import sys
    ticker = sys.argv[1].upper() if len(sys.argv) > 1 else 'ETSY'
    folder = ensure_intake_folder(ticker)
    materials = discover_materials(ticker)
    print(f"Intake folder: {folder}")
    print(materials_summary(materials))
    for m in materials:
        print(f"  - [{m.category}] {m.filename} ({m.size_kb}KB)")

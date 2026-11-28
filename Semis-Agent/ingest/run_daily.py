"""
L2 daily ingest orchestrator — Semis Agent

Phase 0a: stub version. Creates the daily/YYYY-MM-DD/ folder structure and
writes a stub _ingest_log.md describing what would be pulled when sources
are wired in Phase 1.

Usage: python run_daily.py [--date YYYY-MM-DD]
"""

from pathlib import Path
from datetime import date
import argparse
import json


REPO_ROOT = Path(__file__).resolve().parent.parent
UNIVERSE_DIR = REPO_ROOT / "universe"
INNOVATIONS_DIR = REPO_ROOT / "innovations"
DAILY_DIR = REPO_ROOT / "daily"

# Phase 0a tickers (10) — Phase 0b adds 10 more
PHASE_0A_TICKERS = ["NVDA", "AMD", "AVGO", "MRVL", "CBRS", "TSM", "ASML", "MU", "CRDO", "ALAB"]
PHASE_0B_TICKERS = ["INTC", "GFS", "AMAT", "LRCX", "KLAC", "TER", "TXN", "ADI", "ON", "3661.TT"]

# Phase 0a innovations (5)
PHASE_0A_INNOVATIONS = [
    "cpo", "hbf", "prefill-decode-disagg", "hybrid-bonding", "custom-asic-consolidation",
]

# Source registry — each entry will eventually map to a source pull function
SOURCES = {
    "ai_daily_pipe": {
        "tier": 1,
        "status": "ready-to-wire",
        "cadence": "daily",
        "depends_on": "AI-Daily L1 archive at Alt-Data/AI-Daily/",
        "expected_volume": "~5-15 semi-tagged items/day during active periods",
    },
    "sec_edgar_filings": {
        "tier": 1,
        "status": "ready-to-wire",
        "cadence": "real-time",
        "depends_on": "SEC EDGAR API (free, public)",
        "expected_volume": "~3-8 filings/day across 20 tickers (more on earnings days)",
    },
    "va_consensus_pull": {
        "tier": 1,
        "status": "ready-to-wire",
        "cadence": "weekly",
        "depends_on": "VA session cookies (same infra as 3-stmt orchestrator Stage 3)",
        "expected_volume": "20 ticker LT consensus snapshots; deltas vs prior week",
    },
    "semianalysis": {
        "tier": 1,
        "status": "pending-credentials",
        "cadence": "as-published",
        "depends_on": "Paid subscription",
        "expected_volume": "~2-4 posts/week relevant to universe",
    },
    "tsmc_asml_transcripts": {
        "tier": 1,
        "status": "ready-to-wire",
        "cadence": "quarterly",
        "depends_on": "Tegus or IR feeds",
        "expected_volume": "Quarterly + ad-hoc industry color from these two anchor names",
    },
    "wsts_semi_billings": {
        "tier": 2,
        "status": "ready-to-wire",
        "cadence": "monthly",
        "depends_on": "wsts.org + semi.org (free)",
        "expected_volume": "Monthly macro semi data points",
    },
    "insider_form4": {
        "tier": 2,
        "status": "ready-to-wire",
        "cadence": "real-time",
        "depends_on": "SEC EDGAR Form 4 (free)",
        "expected_volume": "Cluster-detected events (not raw filings)",
    },
    "trade_press_taiwan": {
        "tier": 2,
        "status": "pending-source-strategy",
        "cadence": "daily",
        "depends_on": "DigiTimes (paid) + free Taiwan trade press monitoring",
        "expected_volume": "Sourcing-decision leak signals for ASIC partners",
    },
}


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=date.today().isoformat(),
                        help="Date for ingest folder (default: today)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print what would be done without writing")
    return parser.parse_args()


def ensure_daily_dirs(target_date: str) -> Path:
    """Create daily/YYYY-MM-DD/ subdirectories per pipeline structure."""
    base = DAILY_DIR / target_date
    subdirs = ["ai_daily_pipe", "transcripts", "filings", "research", "industry", "insider"]
    base.mkdir(parents=True, exist_ok=True)
    for sub in subdirs:
        (base / sub).mkdir(exist_ok=True)
    return base


def write_ingest_log(base: Path, target_date: str):
    """Stub log describing planned ingest state for this date."""
    log_path = base / "_ingest_log.md"
    universe_files = sorted([p.name for p in UNIVERSE_DIR.glob("*.md") if not p.name.startswith("_")])
    innovation_files = sorted([p.name for p in INNOVATIONS_DIR.glob("*.md") if not p.name.startswith("_")])

    lines = [
        f"# L2 Ingest Log — {target_date}",
        "",
        "**Status:** Phase 0a stub. Source integrations come Phase 1.",
        "",
        "## Universe context loaded",
        "",
        f"- L1 ticker pages available: {len(universe_files)}",
    ]
    for f in universe_files:
        lines.append(f"  - {f}")
    lines.append("")
    lines.append(f"- L1.5 innovation pages available: {len(innovation_files)}")
    for f in innovation_files:
        lines.append(f"  - {f}")
    lines.append("")
    lines.append("## Sources registered (Phase 1 integration target)")
    lines.append("")
    lines.append("| Source | Tier | Status | Cadence | Depends on |")
    lines.append("|---|---|---|---|---|")
    for name, meta in SOURCES.items():
        lines.append(
            f"| {name} | T{meta['tier']} | {meta['status']} | {meta['cadence']} | {meta['depends_on']} |"
        )
    lines.append("")
    lines.append("## What this stub does")
    lines.append("")
    lines.append("- Creates `daily/" + target_date + "/` directory tree")
    lines.append("- Documents source registry + integration status")
    lines.append("- Validates L1/L1.5 file presence for cross-reference (L3 scanner dependency)")
    lines.append("- **Does NOT pull data yet** — Phase 1 wires real source integrations")
    lines.append("")
    lines.append("## Next Phase 1 wiring priorities")
    lines.append("")
    lines.append("1. AI-Daily pipe (just forward semi-tagged items; lowest-effort highest-value)")
    lines.append("2. SEC EDGAR filings (free, public, structured)")
    lines.append("3. VA LT consensus weekly pull (reuse 3-stmt orchestrator Stage 3 infra)")
    log_path.write_text("\n".join(lines), encoding="utf-8")


def write_synthesis_stub(base: Path, target_date: str):
    """Stub for the cross-source structured summary that L3 scanner consumes."""
    synthesis_path = base / "_synthesis.md"
    synthesis_path.write_text(
        f"# Synthesis — {target_date}\n\n"
        "**Status:** Stub. Generated by L3 scanner once sources are wired.\n\n"
        "## Expected output structure (Phase 1)\n\n"
        "- Per-ticker structural signals captured today\n"
        "- Per-innovation milestone/disclosure events\n"
        "- Cross-ticker pair-trade implications\n"
        "- Conviction-score candidates for L4 idea generation\n",
        encoding="utf-8",
    )


def main():
    args = parse_args()
    target_date = args.date

    print(f"Semis Agent — L2 daily ingest stub for {target_date}")
    print(f"Repo root: {REPO_ROOT}")

    if args.dry_run:
        print("DRY RUN — no files written")
        print(f"Would create: {DAILY_DIR / target_date}/")
        print(f"Sources registered: {len(SOURCES)}")
        return

    base = ensure_daily_dirs(target_date)
    write_ingest_log(base, target_date)
    write_synthesis_stub(base, target_date)

    print(f"Wrote: {base}/")
    print(f"  - _ingest_log.md")
    print(f"  - _synthesis.md (stub)")
    print(f"  - {len(['ai_daily_pipe', 'transcripts', 'filings', 'research', 'industry', 'insider'])} source subdirs")
    print()
    print(f"Phase 0a complete. Wire real sources in Phase 1 per priorities in {base}/_ingest_log.md")


if __name__ == "__main__":
    main()

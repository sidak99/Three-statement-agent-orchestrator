"""Paths shared by the model-agent entry points."""
from pathlib import Path

BUILDER_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BUILDER_DIR.parent.parent
FINANCE_DIR = PROJECT_ROOT / 'Finance'
EVIDENCE_DIR = PROJECT_ROOT / '.claude' / 'evidence'


def models_dir(ticker: str) -> Path:
    return FINANCE_DIR / ticker.upper() / 'Models'

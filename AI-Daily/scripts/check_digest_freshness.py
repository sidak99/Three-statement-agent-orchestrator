"""
Mechanical freshness gate for the AI-Daily digest.

A digest is FRESH iff ALL hold:
  1. archive/<date>/digest.json exists and is valid JSON, and digest.html exists (>5 KB).
  2. digest.json["date"] == <date>  (the digest is FOR the requested day, not a copy).
  3. Its item-title set is materially DIFFERENT from the most recent prior digest
     (Jaccard overlap < DUP_THRESHOLD) — catches "identical to yesterday".

This is the gate that makes a silent generation failure impossible to mistake for a
success. Both run_ai_daily.ps1 (post-generation) and open_today_digest.ps1 (pre-open)
call it. It NEVER repairs anything — it only reports a verdict via exit code + a one-line
reason on stdout.

Exit codes:
  0  FRESH
  3  MISSING      (no digest.json, or no/empty digest.html)
  4  WRONG_DATE   (digest.json date != requested date)
  5  DUPLICATE    (item set ~identical to the prior day's digest)
  6  BAD_JSON     (digest.json unreadable)

Usage:
    python scripts/check_digest_freshness.py --date 2026-06-02
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "archive"
MIN_HTML_BYTES = 5 * 1024
DUP_THRESHOLD = 0.80  # >=80% title overlap with prior day => DUPLICATE

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _norm_title(t: str) -> str:
    """Normalize an item title for set comparison: lowercase, strip non-alnum runs."""
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def _title_set(digest: dict) -> set[str]:
    titles = []
    for it in digest.get("items", []) or []:
        nt = _norm_title(it.get("title", ""))
        if nt:
            titles.append(nt)
    return set(titles)


def _prior_digest_dir(date: str) -> Path | None:
    """Most recent archive/<YYYY-MM-DD>/ strictly before `date` that has a digest.json."""
    if not ARCHIVE.is_dir():
        return None
    candidates = sorted(
        (d for d in ARCHIVE.iterdir()
         if d.is_dir() and DATE_RE.match(d.name) and d.name < date
         and (d / "digest.json").exists()),
        key=lambda p: p.name,
    )
    return candidates[-1] if candidates else None


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    args = ap.parse_args()
    date = args.date

    ddir = ARCHIVE / date
    json_path = ddir / "digest.json"
    html_path = ddir / "digest.html"

    if not json_path.exists():
        print(f"MISSING: {json_path} does not exist")
        return 3
    if not html_path.exists() or html_path.stat().st_size < MIN_HTML_BYTES:
        sz = html_path.stat().st_size if html_path.exists() else 0
        print(f"MISSING: {html_path} absent or too small ({sz} bytes < {MIN_HTML_BYTES})")
        return 3

    try:
        digest = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"BAD_JSON: {json_path}: {e}")
        return 6

    if digest.get("date") != date:
        print(f"WRONG_DATE: digest.json date={digest.get('date')!r} != requested {date!r}")
        return 4

    today_titles = _title_set(digest)
    if not today_titles:
        print("MISSING: digest.json has no items")
        return 3

    prior = _prior_digest_dir(date)
    if prior is not None:
        try:
            pj = json.loads((prior / "digest.json").read_text(encoding="utf-8"))
            overlap = _jaccard(today_titles, _title_set(pj))
            if overlap >= DUP_THRESHOLD:
                print(f"DUPLICATE: item set {overlap:.0%} identical to {prior.name} "
                      f"(>= {DUP_THRESHOLD:.0%}) — looks like yesterday's digest")
                return 5
            print(f"FRESH: {len(today_titles)} items, {overlap:.0%} overlap with {prior.name}")
            return 0
        except Exception as e:  # noqa: BLE001
            # prior unreadable — don't fail today's gate on that; today is still valid
            print(f"FRESH: {len(today_titles)} items (prior {prior.name} unreadable: {e})")
            return 0

    print(f"FRESH: {len(today_titles)} items (no prior digest to compare)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

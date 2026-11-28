"""
Mechanical entity-attribution gate for the AI-Daily digest.

WHY THIS EXISTS (2026-06-15): the 6/15 digest shipped "UK PM Mark Carney" — Carney
is Canada's Prime Minister. The story (US export-control directive on Anthropic) was
verified at source, but the *attribution metadata* on a peripheral quote — the office /
country attached to a correctly-named person — was copied from an aggregator (Stocktwits)
and never source-checked, then propagated through raw note -> card -> JSON -> HTML ->
theme log. This gate catches that CLASS of error: a named person attached to a
jurisdiction or role that contradicts a known-good registry.

It is the attribution-layer sibling of check_digest_freshness.py: it reports a verdict
via exit code and a one-line reason; it NEVER edits the digest. Discovery is mechanical;
the *fix* (re-verify at a primary/Tier-1 source, then correct the text) stays with the
agent / human.

WHAT IT CHECKS, against scripts/entity_registry.json:
  * HARD FAIL (exit 7) — JURISDICTION CONTRADICTION on a KNOWN person: the text asserts a
    jurisdiction ("UK PM Carney") that disagrees with the registry ("Carney -> canada").
    This is the verified-wrong case and the one that blocks.
  * REVIEW (exit 0, printed) — surfaced for the agent to confirm at source, but NOT blocking
    (blocking every unknown name would red-out every digest and the gate would get ignored):
      - ROLE mismatch on a known person ("CEO Trump" when registry role=president);
      - UNKNOWN actor: a "<Title> <Name>" attribution whose name isn't in the registry
        (the gate can't adjudicate it -> it must be primary/Tier-1 sourced by the routine);
      - STALE registry entry (as_of older than stale_days) -> re-verify the registry itself.

Exit codes:
  0  OK                       (no jurisdiction contradictions; REVIEW items, if any, printed)
  3  MISSING                  (no/empty digest.json)
  6  BAD_JSON                 (digest.json unreadable)
  7  ATTRIBUTION_MISMATCH     (>=1 jurisdiction contradiction on a known actor) -- BLOCK
  8  BAD_REGISTRY             (entity_registry.json missing/unreadable)

Usage:
    python scripts/check_entity_attributions.py --date 2026-06-15
    python scripts/check_entity_attributions.py --text "UK PM Mark Carney said ..."   # ad-hoc
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "archive"
REGISTRY_PATH = Path(__file__).resolve().parent / "entity_registry.json"

# Title tokens that introduce a person-attribution. Longest-first so "Prime Minister"
# wins over "Minister", "Vice President" over "President", etc.
TITLES = [
    "Prime Minister", "Vice President", "Foreign Secretary", "Defense Secretary",
    "Defence Secretary", "Treasury Secretary", "Commerce Secretary", "Commission President",
    "President", "Chancellor", "Secretary", "Senator", "Governor",
    "Chairman", "Chairwoman", "Chair", "CEO", "CFO", "CTO", "COO", "CIO", "Minister", "PM", "VP",
]
# NB: "Premier" deliberately omitted — in an AI/enterprise corpus it collides with
# "Premier partnership"/"Premier tier" far more than it names a head of government.
_TITLE_ALT = "|".join(re.escape(t) for t in sorted(TITLES, key=len, reverse=True))

# Optional jurisdiction/nationality qualifier appearing immediately before the title.
_QUAL_ALT = (
    r"U\.?K\.?|U\.?S\.?(?:A\.?)?|EU|European|American|British|Britain|Canadian|Canada|"
    r"French|France|German|Germany|Chinese|China|Indian|India|Japanese|Japan|Korean|Korea|"
    r"Israeli|Israel|Italian|Italy|Spanish|Spain|Dutch|Saudi|Emirati|UAE"
)

# A proper name: 1-3 capitalised tokens, allowing lowercase nobiliary particles (von/der/de/van/al).
_NAME = r"[A-Z][\w.'’-]+(?:\s+(?:von|der|de|van|al|bin|el)\s+)?(?:\s+[A-Z][\w.'’-]+){0,2}"

ATTR_RE = re.compile(
    rf"(?:(?P<qual>{_QUAL_ALT})\s+)?(?P<title>{_TITLE_ALT})\s+(?P<name>{_NAME})"
)

# Map every qualifier spelling to a canonical jurisdiction code (matches registry codes).
JURISDICTION_CANON = {
    "uk": "uk", "u.k.": "uk", "u.k": "uk", "british": "uk", "britain": "uk",
    "us": "us", "u.s.": "us", "u.s": "us", "usa": "us", "u.s.a.": "us", "american": "us",
    "eu": "eu", "european": "eu",
    "canada": "canada", "canadian": "canada",
    "france": "france", "french": "france",
    "germany": "germany", "german": "germany",
    "china": "china", "chinese": "china",
    "india": "india", "indian": "india",
    "japan": "japan", "japanese": "japan",
    "korea": "korea", "korean": "korea",
    "israel": "israel", "israeli": "israel",
    "italy": "italy", "italian": "italy",
    "spain": "spain", "spanish": "spain",
    "uae": "uae", "emirati": "uae", "saudi": "saudi", "dutch": "netherlands",
}

# Words that look like names but are orgs/common nouns -> not a person attribution. Trims noise.
_NOT_PERSON = {
    "department", "departments", "commission", "council", "parliament", "congress",
    "administration", "office", "act", "summit", "today", "always", "first",
    "partner", "partners", "partnership", "claude", "tier", "premier", "global",
}


def _canon_jur(token: str) -> str | None:
    return JURISDICTION_CANON.get((token or "").lower().strip())


def _load_registry() -> dict | None:
    try:
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _digest_text_blocks(digest: dict) -> list[str]:
    """Every free-text field where an attribution could appear."""
    blocks: list[str] = []
    for it in digest.get("items", []) or []:
        for k in ("title", "name", "key_claim", "movers", "why_this_matters", "read_through"):
            v = it.get(k)
            if isinstance(v, str):
                blocks.append(v)
    for t in digest.get("themes_today", []) or []:
        for k in ("name", "rationale", "summary"):
            v = t.get(k)
            if isinstance(v, str):
                blocks.append(v)
    for q in digest.get("open_questions", []) or []:
        if isinstance(q, str):
            blocks.append(q)
    return blocks


def _match_person(name: str, registry: dict) -> dict | None:
    nl = " " + name.lower().strip() + " "
    for p in registry.get("people", []):
        for sn in p.get("surnames", []):
            if (" " + sn + " ") in nl or nl.strip().endswith(" " + sn) or nl.strip() == sn:
                return p
            # substring match for multi-word surnames (e.g. "von der leyen")
            if sn in name.lower():
                return p
    return None


def _stale(as_of: str, stale_days: int, today: _dt.date) -> bool:
    try:
        d = _dt.date.fromisoformat(as_of)
    except Exception:  # noqa: BLE001
        return True
    return (today - d).days > stale_days


def scan_text(text: str, registry: dict, today: _dt.date):
    """Return (mismatches, reviews) for one text blob."""
    mismatches: list[str] = []
    reviews: list[str] = []
    stale_days = int(registry.get("stale_days", 120))

    for m in ATTR_RE.finditer(text):
        qual = m.group("qual")
        title = m.group("title")
        name = (m.group("name") or "").strip()
        last = name.split()[-1].lower() if name else ""
        if not name or last in _NOT_PERSON:
            continue

        person = _match_person(name, registry)
        ctx = m.group(0).strip()

        if person is None:
            # Unknown actor with a title attribution -> must be source-verified by the routine.
            reviews.append(f"UNKNOWN actor: \"{ctx}\" — name not in registry; verify office/role at a primary/Tier-1 source.")
            continue

        # Known person: stale-registry warning.
        if _stale(person.get("as_of", ""), stale_days, today):
            reviews.append(f"STALE registry entry for {person['name']} (as_of {person.get('as_of')!r} > {stale_days}d) — re-verify at source.")

        # Jurisdiction contradiction (HARD FAIL).
        if qual:
            cq = _canon_jur(qual)
            reg_jur = {j.lower() for j in person.get("jurisdiction", [])}
            if cq and reg_jur and cq not in reg_jur:
                mismatches.append(
                    f"JURISDICTION CONTRADICTION: \"{ctx}\" attributes {person['name']} to "
                    f"'{qual}' (->{cq}), but registry says {sorted(reg_jur)} "
                    f"[{person.get('source','')}]."
                )
                continue

        # Role mismatch (REVIEW only — titles legitimately vary).
        reg_roles = {r.lower() for r in person.get("role", [])}
        if reg_roles and title.lower() not in reg_roles:
            reviews.append(
                f"ROLE check: \"{ctx}\" calls {person['name']} '{title}', registry role={sorted(reg_roles)} — confirm."
            )

    return mismatches, reviews


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--text", help="ad-hoc string to scan instead of a digest")
    args = ap.parse_args()

    registry = _load_registry()
    if registry is None:
        print(f"BAD_REGISTRY: {REGISTRY_PATH} missing or unreadable")
        return 8
    today = _dt.date.today()

    if args.text is not None:
        blocks = [args.text]
    else:
        if not args.date:
            print("MISSING: provide --date YYYY-MM-DD or --text")
            return 3
        json_path = ARCHIVE / args.date / "digest.json"
        if not json_path.exists():
            print(f"MISSING: {json_path} does not exist")
            return 3
        try:
            digest = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"BAD_JSON: {json_path}: {e}")
            return 6
        blocks = _digest_text_blocks(digest)

    all_mis: list[str] = []
    all_rev: list[str] = []
    for b in blocks:
        mis, rev = scan_text(b, registry, today)
        all_mis.extend(mis)
        all_rev.extend(rev)

    # de-dup, preserve order
    all_mis = list(dict.fromkeys(all_mis))
    all_rev = list(dict.fromkeys(all_rev))

    if all_mis:
        print(f"ATTRIBUTION_MISMATCH: {len(all_mis)} contradiction(s) vs registry — BLOCK:")
        for s in all_mis:
            print(f"  - {s}")
        if all_rev:
            print(f"  ({len(all_rev)} additional REVIEW item(s) below)")
            for s in all_rev:
                print(f"  ~ {s}")
        return 7

    if all_rev:
        print(f"OK ({len(all_rev)} REVIEW item(s) — confirm at source before finalizing, not blocking):")
        for s in all_rev:
            print(f"  ~ {s}")
        return 0

    print("OK: no attribution contradictions or review items.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

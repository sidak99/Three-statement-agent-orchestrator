"""migrate_methodology_stubs.py — generate <TICKER>_methodology.md for all existing tickers
that don't have one yet. Pre-fills archetype data for tickers we've already reviewed.

Run once after building audit_archetype_compliance.py. Idempotent (skips existing files
unless --force).

Usage:
    python migrate_methodology_stubs.py            # scaffold all missing
    python migrate_methodology_stubs.py --force    # overwrite existing stubs
    python migrate_methodology_stubs.py KTB ETSY   # only specific tickers
"""
from __future__ import annotations
import sys
from pathlib import Path
from datetime import datetime


BUILDER = Path(__file__).resolve().parent
FINANCE_DIR = BUILDER.parent.parent / 'Finance'
CONFIG_DIR = BUILDER / 'config_examples'
TEMPLATE_PATH = BUILDER / 'templates' / 'methodology_template.md'


# Pre-filled archetype data for tickers we've reviewed (today 2026-05-19).
# Tickers not in this dict get a generic "PENDING — archetype review required" stub.
KNOWN_ARCHETYPES = {
    'KTB': {
        'archetype': 'conservative_reiterater',
        'review_date': '2026-05-19',
        'rationale': (
            "KTB's FY24 cycle: initial guide → final actual beat by +40bps revenue (top of "
            "range), +80bps Adj GM, +400bps Adj EPS, with 4-of-4 quarters raised. Project "
            "Jeanius supply-chain savings explicitly EXCLUDED from initial FY24 outlook = "
            "deliberate margin sandbag. FY25 in-flight has uncharacteristic $50M unhedged "
            "tariff carve-out (~$0.65 EPS risk) that offsets historic sandbag premium. Helly "
            "Hansen acquired Q2-2025 ($1.3B) complicates comparability. Lee divestiture mid-2026."
        ),
        'track_record_fy24': (
            "| Initial (Feb-28-24) | n/a | $2.57-2.63B rev / Adj OI $372-382M / Adj EPS $4.65-4.75 |\n"
            "| Q1 raise (May-24)   | n/a | rev unchanged / OI $377-387M / EPS $4.70-4.80 |\n"
            "| Q2 raise (Aug-24)   | n/a | rev unchanged / OI \"high end\" / EPS ~$4.80 |\n"
            "| Q3 raise (Nov-24)   | n/a | rev ~$2.60B / OI ~$385M / EPS ~$4.83 |\n"
            "| **FY24 actual**     | Feb-25 | $2.61B / $381M / **$4.89** |\n"
            "| **Beat vs initial** | | **+40bps rev / +80bps GM / +400bps EPS** |"
        ),
        'base_case_pos': (
            "Per conservative-reiterater archetype: Base sits at TOP of guide range (+40bps rev) "
            "with +400bps EPS premium, less ~$0.65 EPS tariff haircut → net Base ~at guide midpoint."
        ),
    },
    'ETSY': {
        'archetype': 'mixed',
        'review_date': '2026-05-19',
        'rationale': (
            "Mixed archetype because ETSY's beat pattern differs by axis: SERIAL MARGIN BEATER "
            "(9-of-9 quarterly Adj EBITDA margin beats over last 2+ years, avg +80bps over guide "
            "mid, never missed) but MIXED on GMS (4 beats / 3 in-line / 2 misses, the 2 misses "
            "during 2024 consumer-discretionary downcycle). Q1-26 GMS beat +1.2% above guide "
            "high end = inflection back to growth confirmed. Q2-26 re-guide conservative again "
            "(+0.8% sequential vs typical Q1→Q2 step-up). Reverb divested 2024 / Depop closing Q2-26."
        ),
        'track_record_fy24': (
            "ETSY does NOT give hard FY rev/GMS guide — only quarterly-next numeric guides + "
            "FY EBITDA margin band (FY26 only). Track record is quarterly:\n"
            "| Quarter | Guide GMS / mgn | Actual GMS / mgn | Beat |\n"
            "|---|---|---|---|\n"
            "| Q1-24 | mid-single decline / ~25% | $3.01B (-3.7%) / 26.0% | mgn +100bps |\n"
            "| Q2-24 | low-single decline / ~26% | $2.92B (-2.1%) / 27.7% | mgn +170bps |\n"
            "| Q1-25 | similar to Q4 / 25-26% | $2.79B (-6.5%) / 26.3% | mgn +30bps |\n"
            "| Q2-25 | similar to Q1 / ~25% | $2.7B (-2.6%) / 25.1% | mgn ~in-line |\n"
            "| Q3-25 | $2.6-2.7B / ~25% | $2.72B (+0.9%) / 25.4% | GMS +high end, mgn +40bps |\n"
            "| Q4-25 | $3.50-3.65B / ~24% | $3.59B (+2.4%) / 25.2% | mgn +120bps |\n"
            "| Q1-26 | $2.38-2.43B / 28-30% | $2.46B (+5.5%) / 29.3% | GMS above high, mgn mid |"
        ),
        'base_case_pos': (
            "Mixed archetype per-axis: MARGIN side serial-beater → Base ABOVE guide midpoint "
            "(EBITDA mgn at 29.5-30% — high end of 28-30% guide). GMS side mixed → Base "
            "at cons (cons already prices the Q1 inflection)."
        ),
    },
    'ONON': {
        'archetype': 'serial_beat_raiser',
        'review_date': '2026-05-19',
        'rationale': (
            "SERIAL BEAT-AND-RAISER, ACCELERATING. FY24 cycle: initial guide → final beat by "
            "+320bps CC growth / +60bps GM / +45bps Adj EBITDA, 1 raise. FY25 cycle: +860bps CC "
            "growth / +230bps GM / +180bps Adj EBITDA, 4-of-4 quarters raised. Q1-26 already "
            "running 21.0% Adj EBITDA margin (+100bps above FY26 updated guide mid). Pattern "
            "is accelerating, not stable."
        ),
        'track_record_fy24': (
            "**FY25 cycle (most recent):**\n"
            "| Initial (Mar-04-25) | ≥27% CC / GM ~60.5% / EBITDA n/a |\n"
            "| Q1-25 raise (May-13)| ≥28% / GM 60.0-60.5% / EBITDA 16.5-17.5% (introduced) |\n"
            "| Q2-25 raise (Aug-12)| ≥31% / GM 60.5-61.0% / EBITDA 17.0-17.5% |\n"
            "| Q3-25 raise (Nov-12)| ≥34% / GM ~62.5% / EBITDA >18.0% |\n"
            "| **FY25 actual**     | **35.6% CC / GM 62.8% / Adj EBITDA 18.8%** |\n"
            "| **Beat vs initial** | **+860bps CC / +230bps GM** |\n\n"
            "**FY24 cycle:** Initial ≥30% / GM ~60% / EBITDA 16.0-16.5% → Actual 33.2% / 60.6% / 16.7% "
            "→ Beat **+320bps CC / +60bps GM / +45bps EBITDA**.\n\n"
            "**2-yr avg beat vs initial:** Rev CC growth **+590bps**, GM **+145bps**, "
            "Adj EBITDA **+45bps** (FY24 only baseline; FY25 introduced post-initial)."
        ),
        'base_case_pos': (
            "Per serial-beat-raiser archetype: Base ABOVE current updated guide. "
            "FY26 mgmt guide Adj EBITDA 19.5-20.0% → Base 20.5-21.0% "
            "(between updated-guide high and Q1-26 21.0% run-rate). VA delta WARNs for "
            "Base being above cons are EXPECTED per archetype, not defects."
        ),
    },
}


def discover_tickers() -> list[str]:
    """Find all <ticker>_config.py files in config_examples/."""
    tickers = []
    for f in CONFIG_DIR.glob('*_config.py'):
        ticker = f.stem.replace('_config', '').upper()
        if ticker:
            tickers.append(ticker)
    return sorted(tickers)


def render_stub(ticker: str) -> str:
    """Render a methodology.md stub. Uses KNOWN_ARCHETYPES if available, else generic."""
    now = datetime.now().strftime('%Y-%m-%d')
    known = KNOWN_ARCHETYPES.get(ticker)
    if known:
        archetype = known['archetype']
        review_date = known['review_date']
        rationale = known['rationale']
        track_record = known['track_record_fy24']
        base_case = known['base_case_pos']
        pending_note = ''
    else:
        archetype = 'TBD'
        review_date = now
        rationale = (
            "**PENDING — archetype review required.** Pull last 4-5 quarterly prints' FY guide "
            "vs final actual per [[feedback-guidance-track-record]]. Until reviewed, this "
            "ticker should NOT be claimed validated."
        )
        track_record = "**PENDING** — pull from IR press releases / SEC filings."
        base_case = "**PENDING** — derive after track record review."
        pending_note = (
            "\n\n> ⚠️ **MIGRATION STUB** — generated by `migrate_methodology_stubs.py`. "
            "Fill in real content before claiming this ticker validated. "
            "`audit_archetype_compliance.py` will FAIL until completed.\n"
        )

    return f"""# {ticker} Methodology Brief
{pending_note}
**Last reviewed**: {review_date}
**Author**: Claude / Sid
**Workbook**: `Finance/{ticker}/Models/{ticker}_Model_May_26.xlsx`

ARCHETYPE: {archetype}
ARCHETYPE-REVIEWED: {review_date}

This file is gated by `audit_archetype_compliance.py`. Every section below MUST be
present, non-empty, and contain real content. Compliance gate fails otherwise.

---

## Archetype

Classification: **{archetype}**

{rationale}

---

## Track record table

{track_record}

---

## Base case justification

{base_case}

Per [[feedback-track-record-before-tune]]: Base = (guide or cons) + half-the-avg-beat,
applied separately to revenue and margin dimensions.

| Line | Guide (mid) | Cons | My Base | Position rationale |
|---|---|---|---|---|
| Revenue | TBD | TBD | TBD | TBD |
| Gross margin | TBD | TBD | TBD | TBD |
| Adj EBITDA margin | TBD | TBD | TBD | TBD |
| Adj EPS | TBD | TBD | TBD | TBD |
| Adj FCF | TBD | TBD | TBD | TBD |

---

## WARN grading

Run `python run_all_audits.py {ticker}` to capture latest WARN list. Grade every
WARN below. Format:
```
- [cosmetic|minor|material|disqualifying] WARN text
  FIX: <what to do>          (required if material/disqualifying)
  RATIONALE: <why leaving>   (alternative if not fixing)
```

Normalize $-amount variance WARNs against revenue. A `$2.6B cumulative |variance|`
WARN on $2.8B-revenue company is **disqualifying**, not informational.

### audit_model_build_wiring.py
- (paste WARNs and grade each here)

### audit_va_consensus_delta.py
- (paste WARNs and grade each here)

### audit_kpi_coverage.py / audit_segment_tie.py / audit_dcf_scenarios.py / audit_summary.py / assumption_sanity_check_generic.py
- (per-script blocks)

---

## Visual inspection

**Sign-off date**: TBD
**Tabs reviewed**: TBD
**Findings**: TBD

Per [[feedback-visual-inspection-audit-gap]]: open the workbook, scan Summary /
Model / Build / DCF / Scenarios / Comps for blank forecast cells, check variance
rows tie to zero, verify number formats.

- Summary tab: pending
- Model tab: pending
- Build tab: pending
- DCF tab: pending
- Scenarios tab: pending
- Comps tab (if applicable): pending

---

## Open items / known limitations

(Optional. Anything deferred with explicit rationale.)
"""


def main():
    args = sys.argv[1:]
    force = '--force' in args
    args = [a for a in args if a != '--force']

    if args:
        tickers = [a.upper() for a in args]
    else:
        tickers = discover_tickers()

    created = []
    skipped = []
    for ticker in tickers:
        out_dir = FINANCE_DIR / ticker / 'Models'
        out_path = out_dir / f'{ticker}_methodology.md'
        if not out_dir.exists():
            print(f"  [skip] {ticker}: Models/ dir not found at {out_dir}")
            skipped.append(ticker)
            continue
        if out_path.exists() and not force:
            print(f"  [skip] {ticker}: methodology.md already exists (use --force to overwrite)")
            skipped.append(ticker)
            continue
        out_path.write_text(render_stub(ticker), encoding='utf-8')
        kind = 'pre-filled' if ticker in KNOWN_ARCHETYPES else 'stub'
        print(f"  [ok]   {ticker}: wrote {out_path.name} ({kind})")
        created.append(ticker)

    print(f"\nSummary: {len(created)} created, {len(skipped)} skipped")
    if created:
        print(f"  Created: {', '.join(created)}")
        print(f"\nNext steps:")
        print(f"  1. Fill in 'TBD' content in stubs (PENDING tickers especially)")
        print(f"  2. Run `python run_all_audits.py <TICKER>` to capture latest WARNs")
        print(f"  3. Grade each WARN in the methodology file")
        print(f"  4. Verify compliance: `python audit_archetype_compliance.py <TICKER>`")


if __name__ == '__main__':
    main()

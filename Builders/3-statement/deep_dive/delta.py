"""Quarterly delta report generator.

After the initial deep dive, each subsequent /build_ticker on the same ticker produces
a SHORT delta report (~2 pages) covering WHAT CHANGED since last report:
- New mgmt guidance + transcript color
- KPI trend changes (delta from prior quarter)
- Scenario adjustments (Bull/Base/Bear thesis updates)
- New competitive dynamics
- New risks surfaced

Analyst only reads the delta after initial ramp; prior reports stay archived.

Output: Alt-Data/Finance/<TICKER>/Research/<YYYY-MM-DD>_<TICKER>_Delta.docx
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
from docx import Document
from docx.shared import Pt

from . import sections as sec


def _find_prior_reports(ticker: str) -> list[Path]:
    """Find all prior Deep Dive + Delta reports, sorted oldest first."""
    research_dir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker.upper()}\Research')
    if not research_dir.exists():
        return []
    reports = list(research_dir.glob('*_DeepDive.docx')) + list(research_dir.glob('*_Delta.docx'))
    return sorted(reports, key=lambda p: p.name)


def _template_delta_data(ticker: str) -> dict:
    """Template delta with TODO placeholders."""
    today = datetime.now().strftime('%Y-%m-%d')
    return {
        'header': {
            'ticker': ticker,
            'date': today,
            'quarter': '[TODO: Q?-?]',
            'prior_report': '[TODO: prior report filename]',
        },
        'key_changes': [
            '[TODO: Change 1 -- most important takeaway from this print]',
            '[TODO: Change 2]',
        ],
        'guidance_delta': {
            'commentary': '[TODO: how mgmt guidance changed vs prior print]',
            'rev_delta': '[TODO: prior $X.XX -> new $X.XX]',
            'margin_delta': '[TODO: prior X.X% -> new X.X%]',
        },
        'kpi_trends': [
            {'kpi': '[TODO: KPI 1]', 'prior': '[TODO]', 'current': '[TODO]', 'commentary': '[TODO]'},
        ],
        'scenario_updates': {
            'bull': '[TODO: Bull thesis update or "unchanged"]',
            'base': '[TODO: Base thesis update or "unchanged"]',
            'bear': '[TODO: Bear thesis update or "unchanged"]',
        },
        'new_risks_or_catalysts': [
            '[TODO: New risk surfaced or catalyst removed]',
        ],
        'stock_reaction': {
            'one_day': '[TODO: ±X%]',
            'five_day': '[TODO: ±X%]',
            'driver': '[TODO: what drove the move]',
        },
        'open_questions': [
            '[TODO: New open question]',
        ],
    }


def generate_delta(ticker: str, delta_data: dict | None = None,
                  output_path: Path | None = None) -> Path:
    """Generate quarterly delta .docx.

    Auto-detects prior reports and links them at the top.
    """
    ticker = ticker.upper()
    today = datetime.now().strftime('%Y-%m-%d')

    if output_path is None:
        research_dir = Path(rf'C:\Users\SidSingh\Alt-Data\Finance\{ticker}\Research')
        research_dir.mkdir(parents=True, exist_ok=True)
        output_path = research_dir / f'{today}_{ticker}_Delta.docx'

    if delta_data is None:
        delta_data = _template_delta_data(ticker)

    prior_reports = _find_prior_reports(ticker)
    doc = Document()

    # Title
    title = doc.add_paragraph()
    run = title.add_run(f'{ticker} -- Delta Report ({delta_data["header"].get("quarter", "?")})')
    run.font.name = 'Calibri'
    run.font.size = Pt(20)
    run.font.bold = True
    run.font.color.rgb = sec.HEADER_COLOR

    sec.add_body(doc, f'Date: {today}')

    if prior_reports:
        sec.add_section_header(doc, 'Prior reports', level=2)
        for p in prior_reports[-5:]:  # last 5
            sec.add_body(doc, f"- {p.name}")

    doc.add_paragraph()

    # Key changes (top of report)
    sec.add_section_header(doc, 'Key changes this print')
    for change in delta_data.get('key_changes', []):
        sec.add_bullet(doc, change)

    # Stock reaction
    sec.add_section_header(doc, 'Stock reaction')
    sr = delta_data.get('stock_reaction', {})
    sec.add_body(doc, f"1-day: {sr.get('one_day', '?')}; 5-day: {sr.get('five_day', '?')}")
    sec.add_body(doc, f"Driver: {sr.get('driver', '?')}", bold=True)

    # Guidance delta
    sec.add_section_header(doc, 'Guidance changes')
    gd = delta_data.get('guidance_delta', {})
    sec.add_body(doc, gd.get('commentary', ''))
    sec.add_body(doc, f"Revenue: {gd.get('rev_delta', '?')}")
    sec.add_body(doc, f"Margin: {gd.get('margin_delta', '?')}")

    # KPI trends
    sec.add_section_header(doc, 'KPI trend updates')
    for kt in delta_data.get('kpi_trends', []):
        sec.add_body(doc,
                     f"{kt.get('kpi', '?')}: {kt.get('prior', '?')} -> {kt.get('current', '?')} "
                     f"-- {kt.get('commentary', '?')}")

    # Scenario updates
    sec.add_section_header(doc, 'Scenario updates')
    su = delta_data.get('scenario_updates', {})
    for case in ['bull', 'base', 'bear']:
        v = su.get(case, '')
        if v:
            sec.add_body(doc, f"{case.title()}: {v}")

    # New risks
    sec.add_section_header(doc, 'New risks / catalyst changes')
    for r in delta_data.get('new_risks_or_catalysts', []):
        sec.add_bullet(doc, r)

    # Open questions
    sec.add_section_header(doc, 'Open questions')
    for q in delta_data.get('open_questions', []):
        sec.add_bullet(doc, q)

    doc.save(str(output_path))
    return output_path


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m deep_dive.delta <TICKER>")
        sys.exit(1)
    ticker = sys.argv[1].upper()
    out = generate_delta(ticker)
    print(f"Generated delta template at: {out}")

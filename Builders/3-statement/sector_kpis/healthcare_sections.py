"""Healthcare sector Build tab section builders. Stubs for v1; specific builders
(membership_section, pmpm_section, mlr_section) implemented when first UNH ticker built."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from .saas_sections import (
    kpi_display_section,
    cost_pcts_section,
    bs_days_section,
    capital_alloc_section,
    fcf_margin_section,
)


def membership_section(sctx, label: str, segments: list[dict]) -> dict:
    """Render member count by segment (Commercial / MA / Medicaid / Individual).
    Stub for v1 — delegates to kpi_display."""
    items = [{'label': s['name'] + ' members (M)', 'canalyst_row': s['canalyst_row'], 'format': '#,##0.0'}
             for s in segments]
    return kpi_display_section(sctx, label=label, items=items)


def pmpm_section(sctx, label: str = 'PMPM ECONOMICS',
                  canalyst_row_pmpm_rev: int = 0, canalyst_row_pmpm_cost: int = 0,
                  **kwargs) -> dict:
    """Render PMPM revenue + medical cost rows. Stub for v1."""
    items = []
    if canalyst_row_pmpm_rev:
        items.append({'label': 'PMPM revenue ($)', 'canalyst_row': canalyst_row_pmpm_rev, 'format': '"$"#,##0'})
    if canalyst_row_pmpm_cost:
        items.append({'label': 'PMPM medical cost ($)', 'canalyst_row': canalyst_row_pmpm_cost, 'format': '"$"#,##0'})
    return kpi_display_section(sctx, label=label, items=items)


def mlr_section(sctx, label: str = 'MEDICAL LOSS RATIO + OPERATING MARGIN',
                 canalyst_row_mlr: int = 0, **kwargs) -> dict:
    """Render MLR + SG&A ratio + operating margin rows. Stub for v1."""
    items = []
    if canalyst_row_mlr:
        items.append({'label': 'Medical Loss Ratio (MLR) %', 'canalyst_row': canalyst_row_mlr, 'format': '0.0%'})
    return kpi_display_section(sctx, label=label, items=items)


SECTION_REGISTRY = {
    'membership_section': membership_section,
    'pmpm_section': pmpm_section,
    'mlr_section': mlr_section,
    'kpi_display_section': kpi_display_section,
    'cost_pcts_section': cost_pcts_section,
    'bs_days_section': bs_days_section,
    'capital_alloc_section': capital_alloc_section,
    'fcf_margin_section': fcf_margin_section,
}

"""Industrial sector Build tab section builders. Stubs delegate to generic SaaS
section builders for v1; sector-specific builders (backlog_section, segment_split_section)
will be implemented when first industrial ticker (GE) is built end-to-end."""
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


def backlog_section(sctx, label: str = 'BACKLOG + BOOK-TO-BILL',
                     canalyst_row_orders: int = 0, canalyst_row_backlog: int = 0,
                     **kwargs) -> dict:
    """Render orders + backlog + book-to-bill + quarters-of-cover rows.

    Stub for v1 — delegates to kpi_display. Will be fleshed out when GE ticker built."""
    items = []
    if canalyst_row_orders:
        items.append({'label': 'Orders ($M)', 'canalyst_row': canalyst_row_orders, 'format': '#,##0'})
    if canalyst_row_backlog:
        items.append({'label': 'Backlog ($M)', 'canalyst_row': canalyst_row_backlog, 'format': '#,##0'})
    return kpi_display_section(sctx, label=label, items=items)


def segment_split_section(sctx, label: str, segments: list[dict]) -> dict:
    """Render per-segment revenue + margin rows.

    For industrials, segments are forecast independently (Aerospace vs Defense vs
    Renewables). Stub delegates to kpi_display."""
    items = [{'label': s['name'] + ' revenue ($M)', 'canalyst_row': s['canalyst_row'], 'format': '#,##0'}
             for s in segments]
    return kpi_display_section(sctx, label=label, items=items)


SECTION_REGISTRY = {
    'backlog_section': backlog_section,
    'segment_split_section': segment_split_section,
    'kpi_display_section': kpi_display_section,
    'cost_pcts_section': cost_pcts_section,
    'bs_days_section': bs_days_section,
    'capital_alloc_section': capital_alloc_section,
    'fcf_margin_section': fcf_margin_section,
}

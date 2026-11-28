"""Semis sector Build tab section builders.

Mirrors saas_sections.py SECTION_REGISTRY pattern. Each section function:
  - Reads its kwargs from BuildSection.builder_params
  - Writes to ws_build starting at sctx['current_row']
  - Returns dict with 'last_row' + 'anchor_rows'

For v1 (no semis ticker validated yet), most sections delegate to the GENERIC
kpi_display_section / cost_pcts_section / bs_days_section / capital_alloc_section /
fcf_margin_section from saas_sections.SECTION_REGISTRY. Semis-specific section
builders (segment_revenue_section, inventory_cycle_section) are stubbed below;
will be implemented when the first semis ticker (NVDA) is built end-to-end.
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Reuse the generic builders from saas_sections — they're sector-agnostic
from .saas_sections import (
    kpi_display_section,
    cost_pcts_section,
    bs_days_section,
    capital_alloc_section,
    fcf_margin_section,
)


def segment_revenue_section(sctx, label: str, segments: list[dict]) -> dict:
    """Build the segment-revenue split section for a semis ticker.

    Each `segments` entry: {
        'name': 'Datacenter',
        'canalyst_row': <int>,
        'yy_curve': dict[PeriodName, float] OR (start_yy, end_yy) tuple,
        'anchor_name': 'datacenter_rev',
    }

    For semis, segments are forecasted INDEPENDENTLY by Y/Y growth — the AI cycle
    drives Datacenter at very different growth rates than Gaming or Auto. Per
    [[feedback-sector-specific-kpi-build]].

    Stub for v1: delegates to kpi_display_section for the historical display.
    Forecasting logic (per-segment Y/Y curve application) will be implemented when
    NVDA or AMD ticker is built end-to-end.
    """
    return kpi_display_section(sctx, label=label, items=[
        {'label': s['name'] + ' revenue ($M)', 'canalyst_row': s['canalyst_row'], 'format': '#,##0'}
        for s in segments
    ])


def inventory_cycle_section(sctx, label: str = 'INVENTORY CYCLE INDICATORS',
                              canalyst_row_inventory: int = 0,
                              canalyst_row_cogs: int = 0,
                              **kwargs) -> dict:
    """Build the inventory-days + cycle-position section.

    Inventory days = inventory × 91 / quarterly COGS. RISING days = peak nearing.
    Drawdown phase = falling days. Critical cycle indicator for semis.

    Stub for v1.
    """
    return kpi_display_section(sctx, label=label, items=[
        {'label': 'Inventory days (= inv × 91 / COGS)', 'canalyst_row': canalyst_row_inventory, 'format': '0'},
    ])


SECTION_REGISTRY = {
    'segment_revenue_section': segment_revenue_section,
    'inventory_cycle_section': inventory_cycle_section,
    # Sector-agnostic builders reused from saas_sections
    'kpi_display_section': kpi_display_section,
    'cost_pcts_section': cost_pcts_section,
    'bs_days_section': bs_days_section,
    'capital_alloc_section': capital_alloc_section,
    'fcf_margin_section': fcf_margin_section,
}

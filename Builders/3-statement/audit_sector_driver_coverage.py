"""audit_sector_driver_coverage.py — REQUIREMENT-DRIVEN revenue-driver coverage gate.

Generic, sector-registry-driven (NO `if ticker ==`). For a ticker whose sector requires
a bottoms-up revenue build (per sector_kpis.SECTOR_REVENUE_DRIVERS), assert the config
DECLARES at least one of the sector's accepted driver structures (e.g. E-commerce ⇒
ecommerce_kpis; Semis ⇒ platform_segments; SaaS ⇒ sector_inputs cohort curves). If none
is populated, revenue falls through to a bare Y/Y curve — the EBAY-class defect — and this
FAILs.

This replaces the ticker-keyed `audit_kpi_coverage.TICKER_REQUIRED` dict with a sector-
driven requirement so a NEW ticker in a sector inherits the requirement automatically and
cannot escape by being absent from a hand-maintained list.

Usage: python audit_sector_driver_coverage.py <TICKER>
Prints `SUMMARY: N FAIL(s)` so validate_ticker's runner parses it; exits N>0 → 1.
"""
import sys
import importlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sector_kpis import get_sector_revenue_drivers


def _resolve(obj, path):
    """Resolve a possibly-dotted attr path (e.g. 'build.sector_inputs') off the config."""
    cur = obj
    for part in path.split('.'):
        cur = getattr(cur, part, None)
        if cur is None:
            return None
    return cur


def _is_populated(val) -> bool:
    """True if a config driver attr carries a real declaration."""
    if val is None:
        return False
    if isinstance(val, (list, tuple, dict, set, str)):
        return len(val) > 0
    # dataclass instance (e.g. EcommerceKPIConfig) — populated if any field is non-None
    if hasattr(val, '__dataclass_fields__'):
        return any(getattr(val, f, None) not in (None, [], {}, 0) for f in val.__dataclass_fields__)
    return True


def audit(ticker: str) -> int:
    config_path = Path(__file__).resolve().parent / 'config_examples'
    sys.path.insert(0, str(config_path))
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    sector = getattr(cfg.identity, 'sector', None)

    print(f"\n{'='*88}\nSECTOR REVENUE-DRIVER COVERAGE -- {ticker}  (sector={sector!r})\n{'='*88}")

    spec = get_sector_revenue_drivers(sector)
    fails = []
    if not spec.get('required'):
        print(f"  [N/A] sector {sector!r} does not mandate a bottoms-up driver build.")
        print(f"\nSUMMARY: 0 FAIL(s) (driver build not required for this sector)")
        return 0

    attrs = spec['config_attrs_any']
    drivers = ', '.join(spec['driver_names'])
    populated = [a for a in attrs if _is_populated(_resolve(cfg, a))]

    for a in attrs:
        mark = 'OK' if a in populated else '--'
        print(f"  [{mark}] config.{a}: {'populated' if a in populated else 'empty/None'}")

    if not populated:
        fails.append(
            f"REVENUE NOT DRIVER-BUILT: sector {sector!r} requires a bottoms-up driver build "
            f"(drivers: {drivers}); config declares NONE of {attrs} -> revenue falls through to a "
            f"Y/Y curve. Populate one of {attrs} and wire Build revenue from it. (EBAY-class defect.)"
        )
    else:
        print(f"  -> revenue driver structure present via: {', '.join(populated)} (drivers: {drivers})")

    print(f"\nSUMMARY: {len(fails)} FAIL(s)")
    for f in fails:
        print(f"  ** FAIL: {f}")
    return len(fails)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("usage: python audit_sector_driver_coverage.py <TICKER>")
        sys.exit(2)
    sys.exit(1 if audit(sys.argv[1].upper()) > 0 else 0)

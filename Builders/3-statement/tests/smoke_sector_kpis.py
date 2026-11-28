"""Smoke test: every sector module loads, exposes the expected interface, and
the TickerConfig dataclass + dependencies all instantiate cleanly."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sector_kpis import get_sector_defaults, SECTOR_MODULES
from ticker_config import (
    TickerConfig, Identity, TimeAxis, BuildTabPlan, BuildSection, BuildAssumptions,
    DCFAssumptions, ScenarioCase, EVMultipleTarget, Scenarios,
    ConsensusData, GuidanceData, CompsConfig,
)

print(f"Sector modules registered: {list(SECTOR_MODULES.keys())}\n")

sector_failures = []
for sector in SECTOR_MODULES:
    try:
        bundle = get_sector_defaults(sector)
        print(f"{sector}: OK")
        print(f"  - {len(bundle['kpis'])} default KPIs")
        for k in bundle['kpis'][:3]:
            print(f"    * {k.key:25s} {k.label}")
        if len(bundle['kpis']) > 3:
            print(f"    * ... and {len(bundle['kpis'])-3} more")
        print(f"  - {len(bundle['suggested_sections'])} suggested Build sections")
        print(f"  - typical guidance metrics: {bundle['typical_guidance']}")
        print(f"  - peers ({len(bundle['suggested_peers'])}): {bundle['suggested_peers']}")
        print()
    except Exception as e:
        sector_failures.append(sector)
        print(f"{sector}: FAIL  {e}\n")

# Smoke-test TickerConfig validation
print("=" * 50)
print("TickerConfig validation tests")
print("=" * 50)

# Empty config — should fail with multiple errors
cfg = TickerConfig(identity=Identity(ticker='TEST', company_name='Test Co', sector='SaaS'))
errs = cfg.validate()
print(f"\nEmpty TickerConfig: {len(errs)} errors (expected: multiple)")
for e in errs: print(f"  - {e}")

# Fully populated config — should validate cleanly
cfg2 = TickerConfig(
    identity=Identity(
        ticker='TEST', company_name='Test Co', sector='SaaS',
        is_fx_reporter=False, canalyst_path=Path(__file__),
    ),
    time_axis=TimeAxis(reporting_frequency='quarterly', last_reported_period='Q1 FY26'),
    build_plan=BuildTabPlan(sections=[
        BuildSection(label='Test section', kpi_keys=['k1'], rationale='test'),
    ]),
    dcf=DCFAssumptions(risk_free_rate=0.045, equity_risk_premium=0.042, beta=1.0),
    scenarios=Scenarios(
        bull=ScenarioCase(name='Bull', description='bull case'),
        base=ScenarioCase(name='Base', description='base case'),
        bear=ScenarioCase(name='Bear', description='bear case'),
    ),
    comps=CompsConfig(enabled=False),
)
errs2 = cfg2.validate()
print(f"\nFully populated TickerConfig: {len(errs2)} errors (expected: 0)")
for e in errs2: print(f"  - {e}")

# Comps-enabled without peers — should fail
cfg3 = TickerConfig(
    identity=Identity(
        ticker='TEST', company_name='Test Co', sector='SaaS',
        canalyst_path=Path(__file__),
    ),
    time_axis=TimeAxis(last_reported_period='Q1 FY26'),
    build_plan=BuildTabPlan(sections=[BuildSection(label='S', kpi_keys=['k'])]),
    dcf=DCFAssumptions(risk_free_rate=0.045, equity_risk_premium=0.042, beta=1.0),
    scenarios=Scenarios(
        bull=ScenarioCase(name='Bull', description=''),
        base=ScenarioCase(name='Base', description=''),
        bear=ScenarioCase(name='Bear', description=''),
    ),
    comps=CompsConfig(enabled=True, peers=[]),
)
errs3 = cfg3.validate()
print(f"\nComps-enabled-without-peers: {len(errs3)} errors (expected: 1)")
for e in errs3: print(f"  - {e}")

passed = not sector_failures and bool(errs) and not errs2 and len(errs3) == 1
print("\nSmoke test passed." if passed else "Smoke test FAILED.")
sys.exit(0 if passed else 1)

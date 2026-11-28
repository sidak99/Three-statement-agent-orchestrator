# 3-Statement Model Builder

Generic builder for Canalyst-anchored 3-statement models (Summary / Model / Build / DCF / Scenarios / Pasted_financials) for any company ticker.

Driven by a per-ticker `TickerConfig` (see `ticker_config.py`). The orchestrator agent at `Alt-Data\skills\3statement_orchestrator_agent.md` fills in the config interactively, then calls `build_3statement_model.build(config)`.

## Layout

```
Alt-Data\Builders\3-statement\
├── README.md                          ← this file
├── ticker_config.py                   ← dataclass schema for per-ticker config
├── build_3statement_model.py          ← generic builder (refactor of build_mndy_model.py — TODO)
├── audit_errors.py                    ← CLI audit: 0 errors across all tabs
├── audit_formatting.py                ← CLI audit: 0 format / color issues on Model tab
├── sector_kpis\
│   ├── __init__.py                    ← sector dispatch
│   ├── saas.py                        ← SaaS KPIs (MNDY canonical example)
│   ├── ecommerce.py                   ← E-commerce stub
│   └── consumer_brand.py              ← Consumer brand stub
├── templates\
│   └── 3statement_template.xlsx       ← clean (data-stripped) template — TODO
├── config_examples\
│   └── mndy_config.py                 ← MNDY example (TODO; first regression test target)
└── tests\
    └── (regression tests — TODO)
```

## Skill files referenced by this builder

| Skill | Location |
|---|---|
| `3statement_orchestrator_agent.md` | `Alt-Data\skills\` |
| `VA_Consensus_Gathering_skill.md` | `Alt-Data\skills\` |
| `MNDY-3-statement-model-skill.md` | `Alt-Data\Finance\MNDY\Models\` (to be moved to `Alt-Data\skills\3-statement-model-skill.md` after final generalization) |
| `MNDY-3-statement-model-audit-skill.md` | `Alt-Data\Finance\MNDY\Models\` (to be moved) |
| `mndy-model-design-conventions.md` | `Alt-Data\Finance\MNDY\Models\` (to be moved) |
| `earnings-grid-va-instructions.md` | `Alt-Data\Earnings-grid\` (login flow + Playwright recovery) |

## How to run (eventually)

```powershell
# 1. Orchestrator agent: invoke from Claude with /build3stmt <TICKER>
#    → agent fills in config interactively, two analyst checkpoints

# 2. Standalone (once config is built):
python -c "from ticker_config import TickerConfig; from build_3statement_model import build; from config_examples.mndy_config import CONFIG; build(CONFIG)"

# 3. Audits:
python audit_errors.py "C:\Users\SidSingh\Alt-Data\Finance\MNDY\Models\MNDY_Model_May_26.xlsx"
python audit_formatting.py "C:\Users\SidSingh\Alt-Data\Finance\MNDY\Models\MNDY_Model_May_26.xlsx"
```

## Status

13 design decisions locked 2026-05-14 — see `Alt-Data\skills\3statement_orchestrator_agent.md`.

| Step | Status |
|---|---|
| 1. Folder skeleton | ✅ |
| 2. Audit scripts (generic w/ CLI arg) | ✅ |
| 3. Clean template xlsx | ⏳ TODO — strip MNDY values from current built workbook |
| 4. `TickerConfig` dataclass schema (with decisions 1, 4, 7, 8, 13 baked in) | ✅ |
| 5. Generic `build_3statement_model.py` | ⏳ TODO — refactor of 3,400-line MNDY script |
| 6. Orchestrator agent spec (9 stages incl. Comps + refresh mode) | ✅ |
| 7. Sector KPI suggestion modules (SaaS / E-commerce / Consumer brand) | ✅ |
| 8. MNDY regression test (build MNDY through the new pipeline; diff vs current xlsx) | ⏳ TODO — requires step 5 |
| 9. Comps tab builder (per comps-analysis SKILL.md) | ⏳ TODO — requires step 5 |

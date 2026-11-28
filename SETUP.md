# Integrate a model-building agent

## Local setup

Run from the repository root in a checkout with Python 3.13. For full Excel validation, use Windows with desktop Excel installed.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -X utf8 Builders/3-statement/run_self_tests.py
~~~

Use the same interpreter for each stage. Run the [synthetic example](README.md#run-the-synthetic-example) first to see the files an agent passes between stages.

## Inputs and outputs

| Input | What the adapter supplies |
| --- | --- |
| Historical workbook | An XLSX with a `Model` tab in the historical input layout used by the builder. Column A contains labels, row 4 contains period-end dates, and row 5 contains period labels such as `Q4-2025`. Match the statement sections and units to the builder's [input parser](Builders/3-statement/stage1b_value_match.py). |
| Reported financials | A `reported.json` with `period`, an optional `source`, and `IS`, `BS`, and `CF` objects keyed by reported line label. Values are numeric in millions. See the file created by the demo. |
| Guidance and consensus | The release text and a consensus snapshot from data sources you can use. Use the [guidance helper](Builders/3-statement/stage3_guidance.py) and either the [consensus CSV importer](skills/consensus_csv.md) or the [Visible Alpha JSON importer](Builders/3-statement/stage4_va_scrape_skill.md). |
| Model template | A compatible XLSX with `Model`, `Summary`, and `Pasted_financials` tabs. The engine expects its row and column conventions. Use the demo to inspect the mechanics and the [builder](Builders/3-statement/build_3statement_model.py) to identify the expected financial row layout. |
| Reviewed config | A Python module named `Builders/3-statement/config_examples/<ticker>_config.py` exporting `CONFIG`, a [TickerConfig](Builders/3-statement/ticker_config.py). Set absolute paths for the inputs, template, and output workbook. Use `Finance/<TICKER>/Models/` for the output and stage checks with the default workflow. |

Use a separate run directory per concurrent build. Keep historical inputs, licensed data, and credentials local. The generated draft is a Python module intended for inspection and editing before it is used by the builder.

## Command sequence

Replace `ACME` and the example paths with your local ticker and input files. An agent can invoke these commands using subprocess argument lists and inspect each exit status and its files.

~~~powershell
python -X utf8 Builders/3-statement/build_ticker_orchestrator.py ACME --canalyst-path .\inputs\historical.xlsx --reported .\inputs\reported.json
python -X utf8 Builders/3-statement/stage2_build_tab_design.py ACME
~~~

1. Review `<ticker>_draft_config.py`, the Stage 1b trace, and the Stage 2 plan. Record analyst approval of row mappings, sector, and KPIs at CP1.
2. Run the guidance helper and import your dated consensus snapshot from CSV or Visible Alpha JSON. Review the Stage 4 coverage check and carry the generated `CONSENSUS` into the config. Build the forecast curves with `stage5_forecast_curves.py`. Record analyst approval of the revenue and margin forecasts, valuation assumptions, and scenarios at CP2.
3. Save the reviewed config under `config_examples/`, then build and audit it. Use the stage check files as gates and inspect any warning or failed check before advancing.

~~~powershell
python -X utf8 Builders/3-statement/build_ticker.py ACME --no-open --strict
python -X utf8 Builders/3-statement/validate_ticker.py ACME --skip-rebuild
~~~

For final validation, the independent critique must be saved as `Builders/3-statement/critiques/ACME_<YYYY-MM-DD>.md` with a trust score of at least 0.85. The validation script checks its freshness, coverage, and factual claims. Once those checks pass, call `produce_validation_evidence.py` with the recorded critique score, observed hard-fail count, a concise claim, and `--skip-rebuild`. The agent should report success only when the evidence command exits zero and its JSON reports `PASS`.

~~~powershell
python -X utf8 Builders/3-statement/produce_validation_evidence.py ACME --trust-score 0.87 --hard-fails 0 --claim "ACME model validated" --skip-rebuild
~~~

The values in this example are illustrative. Inspect `.claude/evidence/ACME_validation_evidence.json` for the actual audit results and validity window.

## Cross-check a model with alternative data

Supply a model metric, its fiscal periods and reviewed baselines, and a dated series from your own Snowflake view or CSV. The [alternative-data guide](skills/alt_data_analysis_skill.md) shows how to run the synthetic example, prepare inputs, preview the Snowflake query, and read the JSON result.

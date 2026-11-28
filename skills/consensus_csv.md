# Import consensus from CSV

Use a dated consensus export from a data provider, a broker, or an internal research feed. On the reviewed ticker draft, set the historical workbook path and check the fiscal time axis first. Stage 4 uses those inputs to map estimates to the same columns the workbook builder uses.

## Format the file

Save a UTF-8 CSV with one estimate per metric and period. The standard metrics are `revenue`, `gross_profit`, `adj_ebit`, `adj_ebitda`, `adj_ni`, `eps`, and `fcf`. Prefix sector KPIs with `kpi:` and use the KPI name from the model config.

~~~csv
metric,period,value
revenue,Q2 FY26,113
adj_ebit,Q2 FY26,20.34
eps,Q2 FY26,0.43
kpi:units,Q2 FY26,10.8
revenue,FY26,460
~~~

This excerpt shows the format. The [complete synthetic file](../examples/consensus/demo_consensus.csv) contains the coverage used by the demo. Use fiscal labels such as `Q2 FY26`, `H1 FY26`, or `FY26`. Four-digit fiscal years also work. Use plain numbers in the workbook’s reporting currency and units, typically millions for financial totals and currency per share for EPS. Match the model’s definitions for adjusted EBIT, net income, and FCF before importing. The importer rejects duplicate metric-period pairs, nonnumeric values, and periods outside the active model layout.

## Run Stage 4

From the repository root, substitute your ticker, CSV, draft config, provider name, and the actual date of the estimates.

~~~powershell
python -X utf8 Builders/3-statement/stage4_consensus_csv.py ACME --csv .\inputs\consensus.csv --config .\Finance\ACME\Models\acme_draft_config.py --source "Research estimates export" --snapshot-date 2026-11-01
~~~

When extracting guidance in Stage 3, pass the same `--config` to `stage3_guidance.py` so guidance and estimates use the same fiscal columns.

Review `<TICKER>_stage4_check.json` and resolve any missing coverage. The importer also writes a `ConsensusData` snippet for the reviewed config and a normalized JSON snapshot for the audit. Keep both with the model output. Assign the generated `CONSENSUS` object to the final config's `consensus` field, then run the Stage 5 forecast helper and the usual model build and audits. The workbook records the provider and snapshot date. Reimport the CSV when the source estimates or fiscal layout change.

If the source genuinely publishes less coverage, use `--coverage-through FY28` for its last covered fiscal year, `--annual-only-reason "Provider publishes annual figures only"` for an annual-only source, or repeat `--not-tracked "metric=reason"` for metrics the provider does not publish. Estimates missing within declared coverage still fail the coverage check. Revenue is required.

The existing Visible Alpha workflow uses the [JSON scrape importer](../Builders/3-statement/stage4_va_scrape_skill.md). Claude Code users can choose either source through `/build_ticker`.

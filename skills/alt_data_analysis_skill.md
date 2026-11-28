# Alternative-data cross-check

Use this workflow to compare a dataset with one line of a three-statement model. An agent can run it from Claude Code or call the same Python CLI from another runtime.

## Run the example

From the repository root with Python 3.13, run this command to print a JSON report using invented retail spending observations.

~~~sh
python Builders/3-statement/alt_data_crosscheck.py --config examples/alt-data/retail_config.json --csv examples/alt-data/retail_observations.csv --as-of 2026-07-15
~~~

The example compares Q2 panel growth of 20% with base-case revenue growth of 8%, a 12 percentage point gap. It marks the open Q3 as incomplete and excludes observations dated July 15 or later.

## Prepare your own dataset

1. Choose one model metric and one panel signal. Write down which businesses, geographies, channels, and customers each series covers. Prepare an additive series, such as spend or unit counts. Apply any fixed-cohort filter, currency conversion, or vendor-lag adjustment in your view or CSV export. Save one CSV row per date with `date,value` headers.
2. Copy the [example config](../examples/alt-data/retail_config.json). Name the model metric, signal, and their units. Enter the exact fiscal dates from the model. Each period runs from inclusive `start` to exclusive `end`. Set `prior_period` to the comparable earlier period label and `minimum_observations` to the number of dated values expected for that period. For a monthly series in a regular quarter, use three.
3. Enter `reported_actual` and `base_case` from the model where available. The forecast growth comparison uses the prior period’s reported actual as its denominator. Choose the first observation date to exclude with `--as-of`, matching when the underlying data snapshot was known.

For a 53-week year or a change in panel coverage, choose a comparable window upstream or flag it in the analysis. The report checks observation counts and fiscal dates. The dataset owner determines whether the panel and its scope represent the model metric.

## Query Snowflake

Create a view for the chosen series with a DATE column and an additive numeric value column. Put its fully qualified name and the two column names in the config under `snowflake`. The CLI uses conventional unquoted Snowflake identifiers and sums source rows by date.

Install the optional connector and configure a named [Snowflake connection profile](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-connect#connecting-using-the-connections-toml-file) outside the repository. Use a role with read access to the view. Keep credentials in the connection setup for your account.

~~~sh
python -m pip install -r requirements-snowflake.txt
python Builders/3-statement/alt_data_crosscheck.py --config my_config.json --as-of 2026-07-15 --show-query
python Builders/3-statement/alt_data_crosscheck.py --config my_config.json --as-of 2026-07-15 --snowflake-connection research --output crosscheck.json
~~~

Review the SQL, view, and date bounds before running it. An agent using the Claude command gets analyst approval at this point. A saved Snowflake report includes the query ID. A CSV run uses the same comparison logic and needs only Python.

## Read the report

- `coverage`, `observations`, and `minimum_observations` show whether each fiscal period has enough observations. Open periods or periods with insufficient observations suppress signal growth. Growth also requires a comparable prior period and a positive prior total.
- `signal_growth_pct`, `reported_growth_pct`, and `base_case_growth_pct` show changes relative to the corresponding prior-period figures. `signal_vs_base_case_pp` and `signal_vs_reported_pp` show gaps in percentage points. A JSON `null` means the comparison could not be computed.
- Use material gaps to prompt a review of the model and source coverage. Keep the report with the research notes and cite the source, as-of date, and coverage when summarizing it. The CLI reads the supplied baselines and writes a separate JSON report.

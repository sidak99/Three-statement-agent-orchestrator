---
description: Cross-check one model metric against your own Snowflake view or CSV.
argument-hint: "<ticker or model metric>"
---

Run an alternative-data cross-check for `$ARGUMENTS` using [the workflow](../../skills/alt_data_analysis_skill.md). Agree on the target metric, panel scope, fiscal dates, coverage threshold, and as-of date with the analyst. Use the reviewed model's reported actuals and base-case forecast.

For Snowflake, show the SQL and parameters with `--show-query` and get analyst approval before running it against the named connection. For CSV, use the normalized local file. Run the CLI and summarize the growth gap, the source and dates, coverage, and limitations. Preserve the workbook and approved base case when reporting the result.

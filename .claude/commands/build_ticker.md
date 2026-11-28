---
description: Build a three-statement Excel model with analyst approval and validation.
argument-hint: "<ticker>"
---

Build a three-statement model for `$ARGUMENTS`. Read [SETUP.md](../../SETUP.md) for the input and output contracts, then follow the stage sequence in [the model-building playbook](../../skills/build_ticker_skill.md). Resolve paths from the project root.

Confirm the available historical workbook, reported financials, guidance, and compatible model template. For consensus, use the analyst’s [dated CSV export](../../skills/consensus_csv.md) or their [Visible Alpha JSON scrape](../../Builders/3-statement/stage4_va_scrape_skill.md). Use the supplied Python commands to draft the config and write stage evidence. Request analyst approval of the row maps and KPI plan at CP1, then request approval of forecasts, DCF, and scenarios at CP2.

Run the build and validation against the reviewed config. Report success after the final evidence producer writes a current `PASS` artifact. Report missing inputs or failed gates when they prevent progress.

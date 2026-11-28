# Three-statement agent orchestrator

Build an agent that turns company financials and reviewed assumptions into a linked Excel income statement, balance sheet, cash flow statement, DCF, and bull/base/bear scenarios. Use the Python commands from any agent runtime or start with the included Claude Code command.

## Run the synthetic example

Install Python 3.13, then run these commands from the repository root. The demo needs no Excel installation, network data, or vendor credentials.

~~~sh
python -m pip install "openpyxl>=3.1,<4"
python -X utf8 Builders/3-statement/demo_model_agent.py --out-dir demo-output
python -X utf8 Builders/3-statement/run_self_tests.py
~~~

The demo writes the historical input, reported numbers, row-map trace, CSV consensus import, generated config, model template, and `demo-output/DEMO_Model_May_26.xlsx`. It checks that the workbook contains the expected tabs and that historical and forecast revenue link to the source and Build tabs. Its invented inputs and minimal template are for exercising the builder. Full financial validation uses the workflow below.

## Build your own agent

- Follow the [agent integration guide](SETUP.md) for the CLI contract, input formats, analyst checkpoints, and final evidence.
- Use the [consensus CSV guide](skills/consensus_csv.md) to bring estimates from your own source.
- Use the [architecture guide](ARCHITECTURE.md) to see how the stages, sector modules, and workbook checks fit together.
- For Claude Code, run `/build_ticker <TICKER>` after preparing your inputs. The same Python entry points work with other agent runtimes.

Use the [alternative-data workflow](skills/alt_data_analysis_skill.md) to cross-check individual forecast lines against your own Snowflake view or local CSV. The included example runs without Snowflake.

The public repository contains source and synthetic examples. Supply your own historical data, consensus inputs, and a compatible workbook template. Full validation requires Windows and desktop Excel for the COM-based checks. The [MIT license](LICENSE) applies to the repository source and synthetic example.

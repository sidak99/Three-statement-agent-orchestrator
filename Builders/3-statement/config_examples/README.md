# Ticker configurations

Save each reviewed ticker as `<ticker>_config.py` with a module-level `CONFIG` built from [TickerConfig](../ticker_config.py). The Stage 1 orchestrator drafts identity, fiscal periods, and row maps. The model agent fills the Build plan, guidance, consensus, forecasts, DCF and scenarios during the analyst-reviewed stages.

The [synthetic demo](../demo_model_agent.py) writes a standalone example config into its output directory. See the [integration guide](../../../SETUP.md) for the production command sequence.

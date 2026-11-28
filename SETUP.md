# Setup — recreating this tooling in a new environment

## 1. Prerequisites
- **Windows + Microsoft Excel** (required — the model audits drive Excel via COM / `win32com`).
- **Python 3.13**.
- **Claude Code** (the CLI) to run the slash commands + hooks.

## 2. Install
```
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Credentials & data feeds (NOT shipped — provision your own)
This export contains **no credentials**. Copy `.env.example` → `.env` and fill in the new
environment's values:
- **Snowflake** — new account id, user, role, warehouse, database, schema. Generate your
  own RSA key-pair for key-pair auth; register the public key in the new Snowflake once.
  (The old firm's account id was replaced with `YOUR_SNOWFLAKE_ACCOUNT` throughout.)
- **Canalyst / Visible Alpha** — re-point the connectors to the new firm's own
  subscriptions. The builder ships the code that *pulls/pastes* these feeds, not the data.

## 4. Paths
Files reference the original repo layout (`C:\Users\SidSingh\...` and the `Alt-Data`
working tree). Update absolute paths to your new location — chiefly:
- `CLAUDE.md` (project instructions + memory `@`-includes),
- `.claude/settings.json` (hook paths, allowlists),
- any skill that hardcodes a path.
The `memory/*.md` files are personal notes and reference the old paths cosmetically; adjust
as you go rather than up front.

## 5. Watchlist / universe
The firm watchlist was **not** carried. Point the tooling at your own universe.

## 6. Smoke test
Once a data feed is wired, build one ticker end-to-end:
```
# via Claude Code:
/build_ticker <TICKER>
# or directly:
python Builders/3-statement/build_3statement_model.py <TICKER>
python Builders/3-statement/validate_ticker.py <TICKER>
```

## 7. Note on the models
`Finance/<TICKER>/` holds the 1,248 workbooks already built across 77 tickers, with their
embedded Canalyst/Visible Alpha data. They open standalone in Excel. To *re-run* the
builder/audits against them in the new environment you still need the feeds wired (§3).

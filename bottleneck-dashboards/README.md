# Bottleneck Dashboards — Local

Two parallel supply-chain bottleneck hunters served by the same local Flask bridge.

| App | URL | Source | Build |
|---|---|---|---|
| Semi | http://localhost:5000/semi/ | `src/main.jsx` + `src/app.jsx` | `npm run build` |
| Wet Lab | http://localhost:5000/wetlab/ | `src/wetlab.jsx` | `npm run build:wetlab` |

`http://localhost:5000/` 302-redirects to `/semi/`.

## First-time setup

1. Install Node.js (one-time): https://nodejs.org
2. From this directory, run:
   - Windows: `build.bat`
   - Mac/Linux: `bash build.sh`

Both apps are built in one pass.

## Daily use

1. Start the server: `python yf_bridge.py`
2. Open one of:
   - http://localhost:5000/semi/
   - http://localhost:5000/wetlab/
3. Click "Refresh live" on any company (or the batch button in the header) to pull current price + multiples from yfinance.

Refreshed prices persist between sessions via `localStorage` — semi stores under `liveData`, wet lab stores under `wetlabLiveData`. Each app has its own "Clear cache" button.

## Wet Lab priced-in ratings

Each public name carries two priced-in ratings alongside the supply-tightness columns:

- **Thesis priced-in (`pt`)** — is the broad AI-bio narrative reflected in the multiple/sentiment?
- **Reagent priced-in (`pr`)** — is the specific reagent/synthesis bottleneck mechanism recognised as a picks-and-shovels story?

Values: 🟢 Alpha · 🟡 Partial · 🔴 Priced in · ⚪ N/A (for demand-side / unrelated names). Ratings are an analyst snapshot — edit `src/wetlab.jsx` to override and rebuild.

## After making changes

| Changed | Rebuild with |
|---|---|
| `src/main.jsx` or `src/app.jsx` (semi) | `npm run build` |
| `src/wetlab.jsx` (wet lab) | `npm run build:wetlab` |
| Both | `build.bat` / `bash build.sh` |

Then refresh the browser — Python doesn't need to restart unless you changed `yf_bridge.py`.

## Layout

```
bottleneck-dashboards/
├── yf_bridge.py            # Flask: /, /semi/, /wetlab/, /quote/<ticker>, /health
├── package.json            # build + build:wetlab scripts
├── build.bat / build.sh
├── src/
│   ├── main.jsx, app.jsx   # semi
│   └── wetlab.jsx          # wet lab
├── static/
│   ├── index.html          # semi entry
│   ├── bundle.js           # semi bundle
│   └── wetlab/
│       ├── index.html      # wet lab entry
│       └── bundle.js       # wet lab bundle
└── docs/
    ├── semi/               # original artifact source + spec
    └── wetlab/             # original artifact source + spec
```

## Maintenance & interpretation learnings (added 2026-06-22)

Learnings from the 2026-06-22 full refresh + deep-dive run. Apply these every time the dashboard is updated or read for ideas.

### 1. A "priced-in vs alpha" rating is only as good as its price freshness
The `pc`/`pa`/`pp` ratings and the `th` thesis text are point-in-time analyst judgments. If the hardcoded baselines (`p`, `mc`, `rt`) are stale, the ratings silently lie. On 2026-06-22 every name still tagged **alpha (G / "not in the multiple")** had in fact already multi-bagged (Towa +101%, Sumitomo Bakelite +103%, MGC +158%, Infineon +150%, Lasertec +257% over 1yr) — the "hidden / un-priced" framing was written pre-melt-up and was stale.
- **Refresh baselines before trusting the ratings.** Run the live pull (or hit "Refresh live" / batch) at the start of any idea session; don't read alpha ratings off stale prices. Towa's baseline was ¥8,200 (pre a 3:1 split) vs ¥3,540 live — an ~2.3× error.
- **Re-rated check:** treat any ticker rated alpha whose **1-yr return (`rt[2]`) > ~50%** as **"re-rated — re-examine the thesis"**; it is almost certainly no longer "un-priced." The forward edge is in the alpha names that have **not** yet multi-bagged.
- A screen that has *worked* is no longer alpha — see `../../Semis-Agent/skills/semis-agent-method.md` §8.

### 2. Dashboard ticker ≠ Yahoo symbol — keep an explicit override map + a delisting flag
`yf_bridge.to_yahoo()` silently fails on several names, returning a stale baseline instead of erroring. Confirmed working overrides (apply these in `to_yahoo` or a per-ticker `ySym` field):
| Dashboard `t` | Correct Yahoo symbol | Note |
|---|---|---|
| `SMIC` | `0981.HK` | no suffix in dashboard |
| `BESI` | `BESI.AS` | Amsterdam |
| `ASMI` | `ASM.AS` | ASM International (not `ASMI`) |
| `6488.TW` | `6488.TWO` | GlobalWafers trades on TPEx (`.TWO`, not `.TW`) |
| `5274.TW` | `5274.TWO` | Aspeed — TPEx |
| `AFM.TO` | `AFM.V` | Alphamin — TSX-V |
- **TPEx (Taipei Exchange) names need `.TWO`, not `.TW`.** TSX-Venture needs `.V`.
- **Distinguish delisted from stale.** Genuinely delisted as of 2026-06-22: `HAYN` (acquired by Acerinox), `6967.JP` Shinko (JIC take-private). Flag these as delisted in the data, don't keep showing a stale price as if live. A resolver that can't price a ticker should surface it **loudly**, not fall through to the old baseline.

### 3. For any deep dive off this dashboard, pin headline financials to IR — never aggregators
Aggregators reported Towa "¥640bn revenue" (≈11× wrong); the IR filing gave ¥56bn. Foreign small/mid-cap absolute figures (revenue, EPS) from aggregators are unreliable — confirm against the company's own IR results PDF before publishing. Mechanic: when `WebFetch` returns a raw/binary PDF it can't parse, it still saves the file locally — **`Read` the saved PDF** to extract the financials.

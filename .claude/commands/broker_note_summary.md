---
description: Summarize one or more sell-side broker notes into per-ticker HTML + a combined daily digest HTML
---

The user wants one or more sell-side broker notes summarized. Each note becomes a standalone HTML file under the covered ticker's Finance folder, and the day's notes also feed a combined digest HTML.

## Inputs

If the user passed URL(s) inline (`/broker-note-summary <url1> <url2> ...`), use them. Otherwise ask:

> "Paste the broker-note URL(s) — one per line, blank line to finish. If a URL is paywalled or doesn't return a PDF, I'll ask you to download the PDF manually to today's Sell-side folder."

## Steps (per URL)

### 1. Try URL fetch

```powershell
python C:\Users\SidSingh\alt-data\Broker-notes\make_broker_summary.py download "<url>"
```

Parse the printed JSON.

- If `status == "OK"`: note `pdf_path`, `txt_path`, `suggested_date`, `n_pages`. Proceed to step 3.
- If `status == "FALLBACK_NEEDED"`: the URL is blocked (auth wall, login page, non-PDF response). Go to step 2.

### 2. Fallback — request manual PDF drop

Tell the analyst, citing the exact path from the JSON's `drop_dir`:

> "URL didn't work — typical for paywalled broker portals. Please download the PDF and drop it at:
> `Broker-notes/Sell-side/<YYYY-MM-DD>/<broker>_<ticker>.pdf`
> (e.g. `morgan-stanley_ETSY.pdf`). Reply when done."

After analyst confirms, run:

```powershell
python C:\Users\SidSingh\alt-data\Broker-notes\make_broker_summary.py ingest "<absolute pdf path>"
```

Parse the JSON the same way. Then proceed to step 3.

### 3. Read the extracted text

Read `txt_path` with the Read tool. Extract:

- **`ticker`** — primary ticker. Broker notes are usually single-ticker; if multi-ticker, ask the user which is primary or run the command once per ticker.
- **`broker`** — kebab-case slug (`morgan-stanley`, `goldman-sachs`, `bofa`, `jpm`, `keybanc`, `arete`, `bernstein`...). Used in folder names.
- **`broker_display`** — display name (`Morgan Stanley`, `Goldman Sachs`).
- **`date`** — `YYYY-MM-DD`. Use `suggested_date` if set; otherwise read it off page 1.
- **`title`** — note title as it appears on page 1.
- **`analyst`** — primary analyst (or `First Last / First Last` for co-authors).
- **`rating`** — `{current, prior?, change}`. `change` is `upgrade` | `downgrade` | `reiterate`. Omit `prior` if reiterate or first-coverage.
- **`pt`** — `{current, prior?, currency}`. `currency` defaults to `USD`. Omit `prior` if reiterate or first-coverage.
- **`estimates`** — 3-8 rows of `{period, metric, broker, cons, delta_pct?}`. Prioritize next Q + current FY for the headline metrics (Revenue, EBITDA, EPS, plus any sector-specific KPI the note emphasizes — GMV for ETSY, RPO for SaaS, etc.). If consensus isn't in the note, leave `cons` as `null`.
- **`thesis_bullets`** — 3-5 substantive bullets capturing the analyst's main argument. Synthesize, do not paraphrase-pad. Each bullet = one investment-relevant claim.
- **`data_points`** — proprietary survey numbers, channel checks, datapoints called out in the note. Include the actual numbers, not generic claims. Skip the section if the note is pure thesis without proprietary data.

### 4. Write the summary JSON

Write to `C:\Users\SidSingh\alt-data\Broker-notes\Sell-side\<YYYY-MM-DD>\<broker>_<TICKER>_summary.json`:

```json
{
  "url": "<from step 1, or null if ingest>",
  "pdf_path": "<pdf_path from step 1 or 2>",
  "ticker": "ETSY",
  "broker": "morgan-stanley",
  "broker_display": "Morgan Stanley",
  "date": "2026-05-22",
  "title": "...",
  "analyst": "Brian Nowak",
  "rating": {"current": "Overweight", "prior": "Equal-weight", "change": "upgrade"},
  "pt": {"current": 85.00, "prior": 75.00, "currency": "USD"},
  "estimates": [
    {"period": "Q2-26", "metric": "Revenue ($M)", "broker": 690.0, "cons": 685.0},
    {"period": "Q2-26", "metric": "EBITDA ($M)", "broker": 185.0, "cons": 178.0},
    {"period": "FY26",  "metric": "Revenue ($M)", "broker": 2810.0, "cons": 2790.0}
  ],
  "thesis_bullets": [
    "GMS reaccelerating off easier comps + post-app-redesign engagement gains; argues consensus FY26 GMS too low.",
    "Take rate expansion path 6.9% -> 7.2% over 18 months as Offsite Ads adoption hits 45%.",
    "EBITDA margin guide of 27% conservative vs. cost-discipline track record."
  ],
  "data_points": [
    "Proprietary buyer survey n=2,400: app DAU +14% Y/Y vs. web +3%.",
    "Offsite Ads adoption tracking to 38% in latest channel check vs. 31% last quarter."
  ]
}
```

### 5. Render

```powershell
python C:\Users\SidSingh\alt-data\Broker-notes\make_broker_summary.py render "<path to summary.json>"
```

This writes:
- `Finance/<TICKER>/<broker-slug>/<TICKER>_<DATE>_<broker-slug>.html` (per-note)
- A copy of the PDF alongside as `<TICKER>_<DATE>_<broker-slug>.pdf`
- `Broker-notes/_summaries/<DATE>/digest.html` (recomputed; existing notes preserved via `_index.json`)

Both files open in the default browser automatically.

### 6. Report

Tell the user the path(s) written. For multi-note batches, confirm the digest now shows all N notes.

## Multi-note handling

If the user pastes multiple URLs (or hands you a folder of PDFs), repeat steps 1-5 for each note. Each note ends up in its own ticker's folder and the digest accumulates them all under the same `<DATE>/` folder. Do them sequentially — the digest reads `_index.json` and appends.

## Anti-patterns

- ❌ Paraphrasing thesis as filler. Each thesis bullet must carry an investment-relevant claim with a number or specific lever.
- ❌ Leaving `cons` blank when the note clearly contains a vs.-cons table. Extract it.
- ❌ Hardcoding `change: "upgrade"` when the note is a reiterate. The `rating` and `pt` blocks must reflect the actual call.
- ❌ Using today's date when the PDF clearly shows a different publication date.
- ❌ Running `download` repeatedly on the same paywalled URL — once it returns `FALLBACK_NEEDED`, ask for the PDF drop instead.
- ❌ Inventing a `broker_display` not in the PDF. Read it off page 1 / disclosure footer.

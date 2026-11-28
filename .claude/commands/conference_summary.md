---
description: Summarize a folder of sell-side fireside-chat transcripts (one conference window, multiple tickers) into a single filterable HTML dashboard with key takeaways + verbatim Q&A snippets
---

The user has dropped a set of conference fireside-chat / Q&A transcripts (PDFs) into one folder — typically a single conference *window* that may span several brokers' events (e.g. Bernstein SDC + TD Cowen TMT + Jefferies). One PDF per ticker. The deliverable is a single standalone `dashboard.html` in that folder, in the same format as `Broker-notes/JPM_TMT_2026_Moffett/dashboard.html` and `Conferences/2026/Bernstein_cowen_tmt/dashboard.html`.

This is a **conference** (fireside-chat / management-Q&A) summary. For single sell-side *research notes* (rating/PT/estimates), use `/broker_note_summary` instead.

## Inputs

The conference folder. If the user passed it inline (`/conference_summary <folder>`), use it. Otherwise ask:

> "Which conference folder? (e.g. `Conferences/2026/<NAME>`). I expect one PDF per ticker, named `TICKER - ...pdf`."

Generator script: `C:\Users\SidSingh\alt-data\Conferences\build_conference_dashboard.py` (two subcommands: `extract`, `render`).

## Steps

### 1. Extract every PDF to text

```powershell
python C:\Users\SidSingh\alt-data\Conferences\build_conference_dashboard.py extract "<folder>"
```

Writes `<folder>/_extracted/<TICKER>.txt` for each PDF and prints JSON `[{ticker, pdf, pages, chars, head}]`. The `head` (first 12 lines) usually carries the **conference name, date, and participants** — use it to identify which conference each ticker belongs to (the folder name is unreliable; a single folder often mixes 2-3 conferences).

### 2. Read EVERY transcript in full — no shortcuts, no subagents

Read each `<folder>/_extracted/<TICKER>.txt` with the Read tool, start to finish. Do the synthesis yourself, sequentially — per [[feedback-no-unauthorized-shortcuts]] and the persona, sequential-with-verification beats parallel subagents (which have schema/quality variance). For each ticker extract:

- **`ticker`**, **`company`** (full legal name).
- **`conference`** / **`conferenceLabel`** — read the conference name off the transcript header, not the folder name. Assign a short `conference` key (e.g. `bernstein`, `cowen`, `jefferies`, `jpm`, `moffett`) shared by all tickers from the same event.
- **`date`** — `YYYY-MM-DD` from the header.
- **`participants`** — `"Name (Title); Analyst Name (Broker, analyst)"`. If the transcript labels speakers generically ("Speaker 1", "Unidentified speaker"), recover names from the intro paragraph and **flag any uncertainty in the methodology footer** — never silently guess (per [[feedback-always-truthful]]).
- **`tone`** — one of `Bullish | Confident | Constructive | Neutral | Cautious | Bearish`. Calibrated read of register/hedging. Tag near-term softness honestly even if the multi-year framing is upbeat (e.g. PYPL = Cautious for a guide-down quarter under a constructive turnaround).
- **`themes`** — 5-8 short phrases (the chips shown under the ticker).
- **`takeaways`** — 5 substantive, stock-moving bullets (demand color, monetization model, margin/guidance framing, customer wins, capital allocation). Synthesize; each bullet carries a specific claim with a number or named lever. No filler.
- **`snippets`** — 4-6 VERBATIM Q&A pairs, each `{topic, q, a, aSpeaker}`. Copy the actual words. **Remove only PDF extraction spacing artifacts** ("b usiness" → "business", de-ligature "ﬁ"→"fi") — do NOT paraphrase or clean up grammar; keep speaker filler. `aSpeaker` = who answered.
- **`numbers`** — 5-9 hard figures called out (ARR, growth %, margins, backlog, guidance, headcount, etc.) with their actual values.

### 3. Write the payload JSON

Write `<folder>/payload.json`:

```json
{
  "title": "Conference Notes Dashboard — May 27, 2026",
  "subtitle": "Bernstein 42nd Strategic Decisions + TD Cowen 54th TMT + Jefferies Software, Internet & AI",
  "built": "2026-05-27",
  "conferences": [
    {"key": "bernstein", "label": "Bernstein SDC",            "color": "#0050a0", "bg": "#e3f0ff"},
    {"key": "cowen",     "label": "TD Cowen TMT",             "color": "#5a2a9a", "bg": "#ede0ff"},
    {"key": "jefferies", "label": "Jefferies SW/Internet/AI", "color": "#a06000", "bg": "#fff4e0"}
  ],
  "methodology": [
    "<p><b>Source materials:</b> N transcripts in <code>...</code>; pypdf. Spans conferences: ...</p>",
    "<p><b>Extraction pipeline:</b> Each transcript read directly; snippets verbatim w/ spacing artifacts removed ...</p>",
    "<p><b>Tone tags:</b> qualitative read; calibrate before sizing. ...</p>",
    "<p><b>Speaker / attribution caveats:</b> any garbled-name or header inconsistency flags ...</p>",
    "<p><b>Caveats:</b> tape-side intel; spot-check $/% vs source PDF; forward statements are mgmt's own ...</p>"
  ],
  "data": [ { "ticker": "ETSY", "company": "Etsy, Inc.", "conference": "bernstein", "conferenceLabel": "Bernstein SDC", "date": "2026-05-27", "participants": "Lanny Baker (CFO); Nikhil Devnani (Bernstein, analyst)", "tone": "Constructive", "themes": ["..."], "takeaways": ["..."], "snippets": [{"topic":"...","q":"...","a":"...","aSpeaker":"..."}], "numbers": ["..."] } ]
}
```

Notes:
- One `conferences[]` entry per distinct event; each `data[].conference` must match a `key`. `color`/`bg` are the badge text/background (reuse the palette above; pick fresh hues for new brokers).
- `methodology` paragraphs are raw HTML `<p>...</p>` strings, written into the footer verbatim. Always include source/pipeline/tone/caveat paragraphs, plus an attribution-caveats paragraph whenever a speaker name or header was uncertain.
- Snippet/takeaway/number text goes in as plain strings — the renderer JSON-escapes everything, so embedded quotes are safe (do **not** hand-escape).

### 4. Render

```powershell
python C:\Users\SidSingh\alt-data\Conferences\build_conference_dashboard.py render "<folder>" "<folder>\payload.json"
```

The script validates the payload (every `conference` key exists, every `tone` is known, no empty sections) and writes `<folder>/dashboard.html`. It prints `{status:"OK", out, tickers, conferences:{...}}`. If it prints `error`, fix the payload and re-run.

### 5. Verify, then report

- Confirm the printed ticker count + per-conference split match what you extracted.
- Open the file to eyeball it: `Start-Process "<folder>\dashboard.html"`.
- Tell the user the path, the ticker/conference breakdown, and surface any attribution caveats you flagged (garbled names, header inconsistencies, post-cutoff facts taken at face value per [[feedback-knowledge-cutoff-vs-current-news]]).

## Anti-patterns

- ❌ Skimming transcripts or farming them to parallel subagents. Read every one yourself, fully.
- ❌ Paraphrasing a "verbatim" snippet. Verbatim means verbatim — only spacing/ligature artifacts get cleaned.
- ❌ Inventing a speaker name when the transcript says "Speaker 2". Recover it from context or flag it as uncertain in the footer.
- ❌ Trusting the folder name for the conference identity. Read each transcript's header; one folder commonly mixes several brokers' events.
- ❌ Tone-washing. If the near-term guide is soft, tag Cautious and say so in the takeaways even if the long-term story is upbeat.
- ❌ Hand-building the HTML or hand-escaping quotes. Always go through the `render` subcommand so escaping + the template stay correct.

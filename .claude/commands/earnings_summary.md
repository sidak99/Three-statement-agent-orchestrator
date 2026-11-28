---
description: Build a standalone HTML earnings-recap dashboard for the latest quarter, matching the WMT/INTU template. Auto-fetches PR/shareholder letter/presentation from IR site; analyst supplies transcript only if not online.
---

The user wants an interactive HTML earnings recap for a given ticker's latest reported quarter, identical in look-and-feel to:
- `Finance/WMT/1Q27/WMT_Q1_FY27_Earnings_Dashboard.html`
- `Finance/INTU/3Q26/INTU_Q3_FY26_Earnings_Dashboard.html`

**Source-acquisition model:** I fetch press release + shareholder letter + presentation from the company IR site / SEC EDGAR myself. I only ask the analyst (Sid) to drop the **transcript** when it's not publicly available (transcripts are usually behind AlphaSense / FactSet / Bloomberg paywalls).

## Steps

### 1. Parse args + resolve quarter folder

If the user passed a ticker inline (`/earnings_summary CRM` or `/earnings_summary CRM 1Q27`), use it. Otherwise ask:

> "Which ticker? (and optionally fiscal quarter folder like `1Q27` — I'll auto-detect the latest if you omit it.)"

Resolve the working directory:

```
ROOT = C:\Users\SidSingh\alt-data\Finance\<TICKER>\
```

If a quarter folder was passed, use `ROOT\<QQQQ>\`. Otherwise list `ROOT` with Glob (`Finance/<TICKER>/*/`), pick the most recently modified subfolder matching `[1-4]Q\d{2}`. If none, ask the user (and offer to create one once the print date is known).

### 2. Discover the IR / Investors page + latest earnings event

For the ticker, find the company's IR site (typically `investor.<company>.com` or `ir.<company>.com` or `<company>.com/investors`). Use WebSearch if unsure (`"<ticker> investor relations Q<n> FY<yy> press release"` or `"<company> investor relations latest earnings"`).

Cross-check the latest earnings event date against SEC EDGAR — companies file an **8-K** within 4 business days of every earnings release, and Exhibit 99.1 of that 8-K is almost always the press release verbatim:

- EDGAR full-text search: `https://efts.sec.gov/LATEST/search-index?q=%22<TICKER>%22&forms=8-K&dateRange=custom&startdt=<YYYY-MM-DD>&enddt=<YYYY-MM-DD>`
- Or browse: `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=<TICKER>&type=8-K&dateb=&owner=include&count=10`

Confirm the print date + fiscal-quarter label before downloading.

### 3. Fetch the three public source documents

For each of these, use WebFetch with a clear extraction prompt ("extract the full text of this press release / shareholder letter / earnings presentation, preserving all tables and numerical data"). Save raw output to `Finance/<TICKER>/<QQQQ>/`:

| Bucket | Where to find | Save as |
|---|---|---|
| **Press release** | SEC EDGAR 8-K Exhibit 99.1 (most reliable); else IR site press-release page | `press_release.txt` (+ original `.htm` / `.pdf` if downloadable) |
| **Shareholder letter** | IR site (only some companies — ETSY, RBLX, NFLX, ROKU, ABNB, U, SHOP, AMZN-style firms publish one). PDF or HTML. | `shareholder_letter.pdf` + `shareholder_letter.txt` |
| **Presentation / earnings deck** | IR site events page or "Quarterly Results" page. PDF, usually 10–30 pages. | `presentation.pdf` + `presentation.txt` |

**If a doc doesn't exist for this ticker** (e.g., most B2B SaaS firms don't publish a shareholder letter; some don't publish a deck either): note "not published by issuer" in the footer caveat. Don't fabricate.

**Use the Bash tool with `curl -L -o <filename> '<url>'`** to download PDFs directly, then convert with the pypdf snippet in step 4. For HTML pages, save the raw HTML and ALSO have WebFetch summarize/extract.

### 4. Convert any PDFs to text

For each source PDF saved, if a `.txt` companion doesn't already exist, extract text with `pypdf`:

```bash
python -c "from pypdf import PdfReader; import sys; r=PdfReader(sys.argv[1]); open(sys.argv[2],'w',encoding='utf-8').write('\n'.join(f'--- PAGE {i+1} ---\n' + (p.extract_text() or '') for i,p in enumerate(r.pages)))" "<pdf>" "<txt>"
```

(Or `pdfplumber` if `pypdf` produces garbled output.)

### 5. Transcript — check folder first, ping the analyst only if absent

Check the quarter folder for a transcript file (`transcript.txt`, `transcript.pdf`, `*transcript*`, `* - T_E_document_*` AlphaSense T&E dumps). If found, use it. If absent:

> "Transcript not in `Finance/<TICKER>/<QQQQ>/`. Transcripts are usually behind AlphaSense / FactSet / Bloomberg. Please download the Q<n> FY<yy> earnings call transcript and drop it in `Finance/<TICKER>/<QQQQ>/` (any filename containing 'transcript' or 'T_E_document' works). Or, if you'd rather I proceed without a transcript, say so and I'll build a press-release-only recap with that caveat in the footer."

If the user opts to proceed without a transcript, build but mark every card with "(no transcript — quotes/colour from PR + deck only)" in the footer caveats. **Quotes section is omitted** when no transcript is present (no fabricating quotes from PR text).

### 6. Read all source text + draft the dashboard

Read each `.txt`. Pull out:

- **Company name** + **fiscal quarter** label (e.g., "Q1 FY27", "3Q26") + **reported date** + **quarter-end date** + **call timing** (pre-market / after-close)
- **Headline financials** — revenue, segment splits, GP, GM, op inc, adj op inc, net income, GAAP EPS, adj EPS, FCF, capex, buybacks, dividend (verbatim from PR)
- **Y/Y growth rates** for each of the above
- **Guidance** — Q+1 and FY ranges, whether raised/lowered/reiterated, prior values for comparison (cross-check prior guide against prior-quarter 8-K if needed)
- **Segment / KPI commentary** — sector-specific drivers (comp, transactions, ARPU, ARR, take rate, NRR, units, etc.)
- **Strategic / thematic threads** — what mgmt spent the most prepared-remarks time on
- **Q&A highlights** — analyst pushbacks, mgmt color not in PR, forward setups (transcript only)
- **Stock reaction** if known (pre-market / after-hours move, T-1 close — WebSearch if needed)
- **Caveats** — speaker attribution issues, transcript anonymization, basis changes, one-offs to flag

### 7. Build the card data structure

The dashboard is a JavaScript array of card objects with these fields:

```js
{
  topic: "ALL-CAPS SECTION TITLE — One-Line Hook",
  subtopic: "Subtitle / metric / period",
  tone: "Bullish" | "Confident" | "Mixed" | "Cautious" | "Neutral" | "Bearish",
  tags: ["print", "segment-x", "guide", "ai", "capret", "watch", ...],
  takeaways: [
    "<b>Bolded lead claim.</b> 2–3 sentence synthesis with embedded numbers and at least one direct mgmt quote fragment with attribution.",
    // 4–6 takeaways per card; bold the key number/phrase in each
  ],
  table: {                              // optional
    headers: ["Metric", "Q1 FY27", "Q1 FY26", "Y/Y"],
    rows: [["Revenue", "$X.XB", "$Y.YB", "+Z%"], ...]
  },
  numbers: [                            // optional
    "Metric: <b>value</b>",
    ...
  ],
  quotes: [                             // 2–4 verbatim quotes per card (TRANSCRIPT ONLY — omit if no transcript)
    {
      topic: "Topic of the quote",
      speaker: "Name, Title (prepared remarks | Q&A — analyst name/firm)",
      text: "Verbatim transcript text with <b>bolded</b> key phrases."
    }
  ]
}
```

**Audience first.** Sid reads this dashboard to make a BUY / HOLD / TRIM decision on the name. Every card has to earn its slot by changing her conviction one way or the other. If a card just restates what's in the press release without a "so what" for the thesis, cut it.

### Hard cap: 8 cards max. Aim for 6–8.

Don't split related themes across multiple cards. A SaaS print with AI/agent product news, Sana/copilot strategy, and AI-driven monetization is ONE card ("AI inflection"), not three. Segment cards should only get their own slot if the segment has a unique thesis-relevant story this quarter; otherwise combine into a single "segment color" card or fold into "the print."

### Required cards (in this order)

1. **THE PRINT** — headline beat/miss vs consensus + tape reaction + EPS quality. Front-load whether the thesis got better or worse. (tag: `print`)
2. **What changed for the thesis (positive)** — the 1–2 most important new data points that matter for the bull case (e.g., AI ARR disclosure, RPO acceleration, margin re-rating, new product cycle). Combine related items. (1–3 cards depending on how rich the print is.)
3. **GUIDANCE & FORWARD SETUP** — raise/reiterate/lower, AND the read-through to the next 1–2 fiscal years if non-obvious (e.g., bookings ramp that lands in FY28 revenue). (tag: `guide`)
4. **BEAR-CASE PUSHBACKS** — explicitly list what shorts / skeptics will point at: top-line softness, one-off tailwinds (Q4 slippage, FX, easy comps), seat compression, leadership-transition risk, sustainability questions, mgmt-attributed metrics that aren't GAAP-audited. **This card is required even on a clean print** — there's always a bear angle, and ignoring it leaves Sid blind to the next short report. (tag: `bear`)
5. **CAPITAL ALLOCATION** — only if there's a material new development (auth raise, dividend change, M&A, dilution event, big buyback acceleration). If it's status-quo, fold one line into THE PRINT and skip the dedicated card. (tag: `capret`)
6. **WHAT TO WATCH NEXT** — 4–8 forward signals that move the stock between now and the next print. Be specific: dates, KPIs, thresholds. (tag: `watch`)

### Cards to consider (only if material)

- **Segment / KPI deep-dive** — if a single segment is the whole story this quarter (e.g., AWS at AMZN, Cloud at GOOGL, eCom at WMT)
- **Macro / FX / Tariffs** — if exogenous factors are a material guidance variable
- **Product / Adjacency expansion** — if a major TAM-expanding announcement (e.g., Sana for ITSM as ServiceNow attack)

### Cards to AVOID

- ❌ A separate "margin" card if margin is the headline and already covered in THE PRINT + GUIDANCE
- ❌ A separate card for each AI sub-product, each segment, each geo
- ❌ A "balance sheet" card unless leverage / debt is thesis-relevant
- ❌ A "customer wins" card — fold notable wins into THE PRINT or a segment card
- ❌ A "leadership" card unless there's an actual CEO/CFO change or material strategic pivot

### Prose discipline (every card)

- **Lead with the "so what" for the thesis.** First sentence of each takeaway should answer "why does Sid care?", not "what did mgmt say?"
- **Cut everything that isn't thesis-moving.** A Q1 sub-rev print of $X with growth Y is in the table — don't restate in prose unless the print itself is the story.
- **One quote per takeaway maximum.** Embed quote fragments inline with `<b>...</b>` inside the takeaway prose rather than stacking 4 quotes per card. Reserve the `quotes` section for 2–3 truly load-bearing exec lines.

Mirror the prose style of `Finance/WMT/1Q27/WMT_Q1_FY27_Earnings_Dashboard.html` — sharp lead bold, embedded numbers, direct quotes with attribution.

### 8. Write the HTML file

Use the exact HTML/CSS structure from `Finance/WMT/1Q27/WMT_Q1_FY27_Earnings_Dashboard.html` as the template:

- `<head>` — full CSS block (copy unchanged; ~80 lines)
- `<header>` — replace title/sub/`.stats` with this quarter's figures (5–7 highlight stats, color via `pos`/`neg` classes)
- `<div class="controls">` — `<select id="filter-tag">` whose options match emitted `tags`; text search input; `.count` span
- `<div class="grid" id="grid"></div>` — JS-populated
- `<footer>` — methodology: **Primary source** (PR), **Shareholder letter** (if any), **Presentation** (if any), **Transcript source**, **Cross-check status**, **Tags**, **Stock reaction**, **Caveats**, **Build**
- `<script>` — `const DATA = [ ... ]`, plus `tagLabels` and `tagBadgeClass` maps, plus unchanged `render()` + event listeners

Save to:

```
Finance\<TICKER>\<QQQQ>\<TICKER>_Q<n>_FY<yy>_Earnings_Dashboard.html
```

### 9. Open in browser

```powershell
Start-Process "Finance\<TICKER>\<QQQQ>\<TICKER>_Q<n>_FY<yy>_Earnings_Dashboard.html"
```

### 10. Report

Tell Sid:
- Path to the HTML
- Source files fetched (URL + local path) and any that were missing
- Whether the transcript was used (and which file)
- Card count + filter tags emitted
- Any cross-check FAILs (PR vs presentation vs transcript discrepancies — flag as caveats)

## Hard rules (cross-ref `feedback_always_truthful.md`)

- ❌ **No placeholder numbers.** Every dollar figure and growth rate must trace to the press release / deck / shareholder letter verbatim. If a number is transcript-only and not in the PR/deck, tag it "(transcript only)".
- ❌ **No paraphrased quotes.** `quotes[].text` is VERBATIM from the transcript. Use `<b>…</b>` to bold key phrases — do not rewrite.
- ❌ **No fabricated speaker attributions.** Mark anonymized Q&A speakers `[likely]` or `[mgmt]` and disclose in the footer caveat.
- ❌ **No guide raise/lower claim without verifying prior guide.** Pull prior 8-K if needed. If you can't verify, mark "Reiterated" and note in the table.
- ❌ **No fabricating quotes from PR text** when transcript is absent. Omit the `quotes` block entirely on those cards.
- ❌ **No skipping the source-fetch step.** Even if a press_release.txt already exists in the folder, verify it's the right quarter by checking the date in the file header against the IR/EDGAR record.

## Anti-patterns

- ❌ Building a dashboard with `[TBD]` or `~$X` placeholders. Verbatim numbers only.
- ❌ Hallucinating Q&A interactions. Read the transcript.
- ❌ Using today's date as the reported date. Pull it from the 8-K filing date or the transcript header.
- ❌ Skipping the methodology footer.
- ❌ Inventing fiscal-quarter labels. WMT fiscal Q1 (Feb–Apr) ≠ INTU fiscal Q3 (Feb–Apr) even though both end April 30.
- ❌ Stopping the build because the shareholder letter isn't on the IR site. Most B2B firms don't publish one — that's expected; just note in the footer.

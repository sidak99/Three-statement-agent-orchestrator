---
description: Build a Cleveland Research summary HTML from a Cleveland portal/SingletrackCMS URL (no Outlook required)
---

The user wants a Cleveland Research note summarized into a standalone HTML page saved under each covered ticker's Finance folder. Outlook is no longer available for scanning, so the URL is supplied directly.

## Steps

### 1. Get the URL(s)

If the user passed a URL inline with the command (`/cleveland_summary <url>`), use it. Otherwise ask:

> "Paste the Cleveland note URL(s) — one per line, blank line to finish. I'll accept Proofpoint-wrapped links, `portal.clevelandresearch.com/file/...` URLs, or `research.cleveland-research.com/SingletrackCMS...` URLs."

### 2. Download each PDF + extract text

For each URL, run:

```bash
python C:\Users\SidSingh\alt-data\Broker-notes\Cleveland\make_cleveland_summary.py download "<url>"
```

Parse the printed JSON. Note the `pdf_path`, `txt_path`, `suggested_date`, and `n_pages`.

### 3. Read the extracted text and draft the summary

Read `txt_path` with the Read tool. Determine:

- **Tickers covered** — most notes are single-ticker; joint notes like NVDA/AMD Graphics save under BOTH `Finance/NVDA/cleveland/` AND `Finance/AMD/cleveland/`. Confirm with the user if ambiguous (e.g. Graphics could be NVDA, AMD, or both).
- **Publication date** — use `suggested_date`; if `null`, inspect the first page of the text yourself or ask the user. Format: `YYYY-MM-DD`.
- **Report title** — full title as it appears on page 1.
- **Doc type** — pick from: `Mid-Quarter Channel Check`, `End-of-Quarter Channel Check`, `Standalone Channel Commentary`, `Earnings Recap` (see `Broker-notes/Cleveland/skills/cleveland-note-workflow.md` taxonomy). Use the actual file/title cues.
- **Analyst names** — listed in the byline near the top.
- **`n_anecdotes`** — count of partner conversations referenced. Cleveland often numbers them.
- **`scope`** — brief description of partner panel, e.g. `"Server ODMs/OEMs, DRAM sellers, datacenter operators, component suppliers, PC OEMs"`.
- **`sentiment`** — one paragraph (~80-160 words) capturing the analyst's overall conclusion. Bold the lead claim + 1-3 secondary key conclusions with `<b>...</b>`.
- **`takeaways`** — 5-7 numbered. For each:
  - `header`: one-sentence title (no period). Action-oriented, includes a number or specific qualifier where possible.
  - `view`: 2-3 sentence analyst synthesis. State the implication, not a paraphrase of the snippets.
  - `snippets`: 2-4 **verbatim** quotes, each prefixed with the partner type and (when the PDF numbers anecdotes) the anecdote number — `(Server ODM #1) ...`, `(Tax Peer #3) ...`, `(Footwear Vendor) ...`.

**Hard rules from `Broker-notes/Cleveland/skills/cleveland-note-email-format.md`:**

- Snippets MUST be verbatim from the PDF — never paraphrase.
- Tag every snippet with the partner type from the PDF.
- One ticker per file (multi-ticker notes get duplicated per ticker, never merged).
- Use plain text in the JSON; the renderer handles HTML escaping. `<b>...</b>` inside `sentiment` and `view` is allowed and will be passed through verbatim.

### 4. Write the summary JSON

Write to `C:\Users\SidSingh\alt-data\Broker-notes\Cleveland\_inbox\<pdf-sha-prefix>_summary.json`:

```json
{
  "url": "<unwrapped report URL from step 2>",
  "pdf_path": "<pdf_path from step 2>",
  "tickers": ["<TICKER>", "..."],
  "date": "YYYY-MM-DD",
  "title": "...",
  "doc_type": "Channel Commentary | Mid-Quarter Channel Check | End-of-Quarter Channel Check | Standalone Channel Commentary | Earnings Recap",
  "analysts": "First Last / First Last",
  "n_anecdotes": 0,
  "scope": "Brief panel description",
  "sentiment": "<b>Lead claim.</b> Supporting context with selective <b>bolding</b>.",
  "takeaways": [
    {
      "header": "One-sentence takeaway title",
      "view": "Analyst synthesis 2-3 sentences.",
      "snippets": [
        "(Partner Type #N) Verbatim quote from PDF...",
        "(Partner Type #M) Verbatim quote from PDF..."
      ]
    }
  ]
}
```

### 5. Render the HTML and open in browser

```bash
python C:\Users\SidSingh\alt-data\Broker-notes\Cleveland\make_cleveland_summary.py render "<path to summary.json>"
```

This writes `Finance/<TICKER>/cleveland/<TICKER>_<DATE>.html` and copies the PDF alongside as `<TICKER>_<DATE>.pdf` for each ticker in `summary["tickers"]`, then opens each HTML in the default browser.

### 6. Report

Tell the user the path(s) written and which ticker folder(s) got the file. For multi-ticker notes, confirm both copies were created.

## Multi-URL handling

If the user pastes multiple URLs (compilation-style "Links to today's research"), repeat steps 2-5 for each URL independently. Each note ends up in its own ticker's folder — no shared compilation page.

## Anti-patterns

- ❌ Paraphrasing snippets. Verbatim only.
- ❌ Saving Graphics-style joint notes under only NVDA or only AMD. Save under both.
- ❌ Using today's date when the PDF clearly shows a different publication date.
- ❌ Skipping snippet source-tags. Every snippet starts with `(Partner Type ...)`.
- ❌ Touching the legacy Outlook scripts (`scan_compilation_email.py`, `extract_links.py`, `compose_compilation_email_v2.py`) — they stay as historical reference but should not be re-invoked.

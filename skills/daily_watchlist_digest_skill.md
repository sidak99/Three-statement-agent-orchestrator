# Daily Watchlist Digest — Skill

How the Daily Watchlist Digest works, what's been hardened, and how to send
a one-off corrected re-issue.

Pipeline lives in `Broker-notes/Daily-email/`. The watchlist xlsx
(`Finance/Watchlist/Watchlist_tickers.xlsx`) is the source of truth for
which tickers get tracked — never silently expand it.

---

## File map

| File | Purpose |
|------|---------|
| `config.py` | Watchlist loader, ticker matchers, folder rules, rating-change patterns, alt-data noise/trend/dashboard regexes, subject ticker extraction regexes + blocklist |
| `scan_inbox.py` | Outlook COM walk → `scan.json` with one entry per matched email. Adds `primary_tickers` for alt-data items based on subject prefix |
| `build_digest.py` | Renders `scan.json` → `digest.html`. Alt-data section uses `primary_tickers` when set (single chip, merged snippets) and supports `inline_exhibits` for embedded images |
| `run_daily.py` / `run_daily.bat` | Scheduled-task entry point (scan + send) |
| `pull_target_emails.py` | One-off: dump full body / HTML / attachments for specific subjects to `_target_emails/<safe_subject>/` |
| `send_with_exhibits.py` | One-off override: rebuild today's digest with inline Exhibit 1 images for flagged reports, then send |

---

## Hardening already applied (May 2026)

### 1. Primary ticker from subject, not body

**Problem:** "DECK - FY4Q26 Preview" and "BBWI - F1Q26 Preview" were tagged
AMZN in the digest. Cause: the scanner extracts all watchlist tickers from
subject+body and post-filters to those near a data signal. DECK's body talks
about HOKA/UGG (brands), so DECK fails the filter; AMZN survives because of
"Amazon storefront" / channel comp mentions.

**Fix:**
- `SUBJECT_LEADING_TICKERS_RE` + `SUBJECT_TICKER_BLOCKLIST` in `config.py`
  extract `"DECK"` from `"DECK - FY4Q26 Preview"` and reject English-word
  collisions (DATA, FY, USD, AWS, VA, etc.).
- `extract_subject_primary_tickers()` in `scan_inbox.py` returns those
  primaries; stored as `primary_tickers` on each alt-data scan match.
- `_ad_hoc_matcher_for()` builds a regex matcher on the fly for primary
  tickers that aren't in the watchlist xlsx (BBWI, LULU, ULTA, …) so their
  body content gets snippet-extracted properly.
- In `render_alt_data()`, when `primary_tickers` is set, render ONLY those
  chips and merge snippets across all snippet keys (so AMZN-tagged comp
  commentary flows under BBWI/DECK), deduped.

### 2. Strip dashboard-access / portal-link junk from summaries

**Problem:** Consumer Footwear Tracker summary started with "Dashboards are
updated with data through 5/2: NKE , DECK , ONON , ADS , CROX , US brands
sell-through ." — empty-anchor link debris.

**Fix:**
- `ALT_DATA_DASHBOARD_LINE_RE` in `config.py` matches "Dashboards are
  updated…", "Dashboard Access", "The X Dashboard may be accessed here",
  "Click here to…".
- `clean_body_for_trends()` in `scan_inbox.py` drops matching lines BEFORE
  URL-stripping so the regex sees the original sentence context.
- `_is_junk_snippet()` + `_strip_junk_in_snippet()` in `build_digest.py`
  add a defensive second pass: drop snippets that lead with
  `Exhibit N` / `Source:` / contain ≥3 "Exhibit" mentions; strip
  `"may be found here"` / `"can be accessed here"` while preserving the
  surrounding KPI text.

### 3. Leading-fragment trim

**Problem:** Snippets like `"ations still point to downside risk…"` survived
the extractor because window-based extraction cuts mid-word.

**Fix:** In `_clean_snippet_for_display()`, if the snippet starts with a
lowercase letter, advance to the first `"* "` bullet OR first sentence
boundary within 80 chars.

### 4. Alt Data vs. Misc — two-section split for alt-data emails

**Problem:** Even after primary-ticker fixes, the Alternative Data section
showed multi-brand trackers and non-watchlist company reports (Pop Mart,
Consumer Generative AI, Beauty / Electronics / US Brands trackers, BBWI
Preview). The user only wants the Alt Data section to surface reports that
are clearly about a watchlist ticker; everything else goes to a new "Misc"
section below it.

**Rule (in `scan_inbox.classify_alt_data_section`):**

| Condition | Section |
|-----------|---------|
| `primary_tickers` (subject-extracted) contains a ticker IN the watchlist | **primary** (Alt Data) |
| `primary_tickers` is an ALIAS for a watchlist ticker (GOOGL → GOOG) | **primary** |
| Body has 2+ per-ticker bullets for watchlist tickers (`* NKE:`, `* AWS - ...`, `* Google Cloud - ...`) | **primary** |
| Anything else | **misc** |

Implementation:

- `count_ticker_bullets(body, watchlist)` in `scan_inbox.py` looks for
  `^*\s+TICKER[:\-]` or `^*\s+ALIAS[:\-]` lines (multiline) and returns the
  set of watchlist tickers that have at least one bullet.
- Platform aliases added to `ALIAS_OVERRIDES` so cloud reports qualify:
  `AMZN += [AWS, Amazon Web Services]`, `MSFT += [Azure]`,
  `GOOG += [Google Cloud, GCP]`. The blocklist still prevents these from
  being extracted as standalone primary subject tokens.
- New field `alt_data_section` on each alt-data scan match: `"primary"` /
  `"misc"` / `""` (for non-alt-data).
- `build_digest.render_alt_data` filters to `section == "primary"`; new
  `render_misc` renders `section == "misc"` items compactly (subject +
  outlook link + 1-2 ticker chips, no merged snippets, no inline exhibits).

**Examples (May 2026):**

| Subject | Section | Why |
|---------|---------|-----|
| DECK - FY4Q26 Preview | primary | Primary ticker DECK on watchlist |
| GOOGL - Weekly Dashboard | primary | GOOGL is GOOG alias |
| Consumer Footwear Tracker | primary | Body has `* NKE:`, `* DECK:`, `* ONON:` bullets |
| Cloud (AWS, Azure, GCP) - Apr-26 Update | primary | Body has `* AWS -`, `* Azure -`, `* Google Cloud -` bullets (platform aliases) |
| BBWI - F1Q26 Preview | misc | Primary BBWI not on watchlist |
| Pop Mart - Apr-26 ... | misc | Non-watchlist company, AMZN/SE are channel mentions only |
| Consumer Generative AI – Apr-26 Update | misc | Broad topic, GOOG only as product feature |
| Consumer - Beauty / Electronics / Pricing Index / US Brands Sell-Through | misc | Multi-brand dashboards, no clear per-ticker bullets |

### 5. Per-ticker summaries in the investor template

**User format (May 2026):**

> **&lt;TICKER&gt;** &lt;current quarter&gt; Y/Y (or Q/Q) growth trending at **X%**, an
> **acceleration / deceleration of Y pp vs. last quarter**, and **ahead of
> / below / in-line with Visible Alpha consensus at Z%**. **Comps get
> easier / harder for the remainder of the quarter.**

**Implementation:**

- `scan_inbox.extract_pm_summary(body)` pulls the YipitData PM SUMMARY /
  KEY TAKEAWAYS / HIGHLIGHTS section (skipping leading whitespace; ending
  at next underscore separator / all-caps header / 3 blank lines).
- `send_with_exhibits.CUSTOM_SUMMARIES_BY_SUBJECT` — subject substring →
  list of `{"ticker": "...", "text": "..."}` dicts. Hand-curated per item.
- `attach_custom_summaries(matches)` injects `custom_summary` into the scan
  match before rendering.
- `build_digest.render_alt_data` prefers `custom_summary` (one styled
  per-ticker row per dict) over `pm_summary` (which falls back to bulleted
  list of PM SUMMARY bullets) over the original snippet-window render.
- **Dashboard-update short-circuit** — if `DASHBOARD_UPDATE_SUBJECT_RE`
  matches the subject ("Dashboard Updated thru …", "Weekly Dashboard"),
  render just the "Dashboard update" label, no body content.

### 6. Broker Rating Changes section — actual changes only

**Rule:** Section title is `"Broker Rating Changes"`. It surfaces ONLY
genuine rating actions: upgrade / downgrade / initiation / resumes/drops
coverage / PT raise / PT cut / inline rating change verbs. Pure
reiterations (e.g. "BUY, $125 PT" with no upgrade) are NOT changes — they
were dropped from `RATING_CHANGE_PATTERNS`. The bare `to Buy` verb anchor
was tightened to explicit rating-action verbs (`now`, `changed to`,
`moves to`, `raised to`, `cut to`, `downgraded to`, `upgraded to`,
`reiterated at`, `maintained at`) so news headlines like "US clears 10
Chinese firms to buy NVDA chips" don't false-positive.

Sell-side recap items (subjects matching `BROKER_RECAP_SUBJECT_RE`) are
deliberately not rendered in this section. If the user wants a recap list
later, add a new renderer.

### 7. News section — subject-only ticker tagging

**Rule:** News items get their ticker tag from the SUBJECT only. Body-only
matches (e.g., "Amazon" in a StreetAccount sector footer) are read-through
false tags and would drown the section. If the subject has no watchlist
ticker, the email is dropped.

Implemented in `scan_inbox.py`:
- `subj_hits = {t : matcher.search(subject)}` — recompute from scratch on
  news items; restrict `hits = subj_hits` if non-empty, else drop.
- Pre-filters added before this step:
  - `NEWS_CLASSIFIED_NOISE_RE` — Facebook group / neighborhood / yard sale
    / "Buy & Sell items" / "Highland Lakes" / "Palm Harbor" / nextdoor /
    open house / for sale. The user is an equities investor — these are
    pure noise.
  - `NEWS_AGGREGATE_NOISE_RE` — "Broker reports —", "AM/PM Summary",
    "morning/daily/weekly/midday read/note/brief/summary/wrap". These
    aggregator emails carry huge ticker lists and duplicate the Broker
    section anyway.

### 8. Inline Exhibit 1 for flagged reports

**Problem:** The digest didn't carry the visual that backs the numbers (DTC
trends vs VA consensus chart).

**Fix:** `send_with_exhibits.py` downloads each report's Exhibit 1 from
`reports.yipitdata.com/report_assets/images/…` (publicly accessible, no
auth), then attaches each PNG twice via Outlook COM:
- Once hidden with `PR_ATTACH_CONTENT_ID` (`…0x3712001E`) set to the cid →
  `<img src="cid:…">` renders inline.
- Once visible (normal attachment) so the recipient can save the PNG.

Caption→URL mapping is precise: scan the saved `body.txt` for
`Exhibit N. <caption>\n<URL>` pairs.

---

## Re-sending a corrected digest

```powershell
cd C:\Users\SidSingh\alt-data\Broker-notes\Daily-email
# 1. (Optional) fetch full bodies + HTML for flagged subjects
python pull_target_emails.py
# 2. Refresh scan.json with latest classification logic
python scan_inbox.py --hours 36
# 3. Build the digest with inline exhibits and send
python send_with_exhibits.py
```

Edit `EXHIBITS_BY_SUBJECT` in `send_with_exhibits.py` to add new
subject → exhibit-URL mappings for one-off rebuilds. Primary-tickered
alt-data emails fall back to auto-detect (first `report_assets/images/…`
URL in the saved HTML body) when no explicit mapping exists.

---

## Subject ticker extraction — gotchas

- The regex requires the leading run to be ALL CAPS 2-5 letters separated
  by `- : | / & ,` before a separator. Bodies / titles that lead with brand
  names (`"Consumer Footwear Tracker - …"`, `"Pop Mart - Apr-26 …"`) won't
  match — that's intentional, those reports are inherently multi-ticker.
- `SUBJECT_TICKER_BLOCKLIST` is the safety net for English-word / unit-name
  / acronym collisions. Add to it when a new false positive shows up.
- Adding a missing ticker to the watchlist requires editing the xlsx; this
  skill never auto-grows the watchlist. Use ad-hoc matchers for one-off
  primaries instead.

---

## Cross-references

- Broker version of the primary-ticker rule:
  `Broker-notes/Broker-reports-daily/SKILL.md` (subject-only ticker tagging
  for broker rating-change / sell-side recap emails).
- Memory pointers:
  `feedback_altdata_primary_ticker.md`, `feedback_digest_kpi_focus.md`,
  `reference_daily_watchlist_digest.md`.

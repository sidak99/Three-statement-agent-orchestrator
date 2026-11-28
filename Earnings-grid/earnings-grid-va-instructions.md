# Earnings Grid — workflow & conventions

## Computer-use tool flow (Visible Alpha)

0. **Always check login state first.** Navigate to `https://insights.visiblealpha.com/home` and inspect the resulting page URL:
   - If the URL contains `/login` or `/verify` → run the login flow below.
   - If the URL is `/home` (or any in-app path) → already signed in; skip to step 6.

   Do not assume a session from earlier in the conversation is still active. VA times out and silently redirects to login, which can otherwise be mistaken for a missing-data result.
1. On `/login`, read credentials from `Alt-Data/Login/Login_info.xlsx` (Visible Alpha row).
2. Submit the email + password. VA will redirect to `/verify` and email a 2FA code.
3. **Fetch the 2FA code automatically** by running the helper, but FIRST capture a timestamp **just before** you click Sign In so the helper can reject any stale code from a previous attempt that's still within the lookback window:

   ```python
   # In the Python/Playwright flow:
   from datetime import datetime
   click_ts = datetime.now().isoformat()      # capture LOCAL time at click moment
   # ... click Sign In, then VA emails a fresh code ...
   ```

   Then call the helper with `--since <click_ts>`:
   ```
   python Alt-Data/Earnings-grid/va_login_helper.py --since 2026-05-12T14:45:00 --wait 120
   ```
   The helper polls Outlook and only accepts emails received **strictly after** `click_ts` — guaranteeing it's the fresh code, not a leftover from a previous login attempt.

   **Do NOT rely on `--max-age` alone** (the default 300s window can match an old VA email from minutes earlier; this is what caused the "wrong code" issue on 2026-05-12). If you must skip `--since`, prefer `--since now` over a max-age fallback.

   Requirements:
   - Classic Outlook (desktop) is open and signed in (the new "One Outlook" app is not supported — it has no COM surface).
   - `pywin32` is installed (`pip install pywin32`).
   - User's Outlook is on **London/GMT** time; the `--since` arg auto-converts local→UTC, but be aware when checking timestamps manually.
4. Paste the printed code into the verification field and submit.
5. Confirm the post-login URL is no longer `/login` or `/verify` before proceeding.

   **If VA shows `/account-locked` after the 2FA submit**, the account has tripped fraud detection (commonly from a fresh browser context + immediate 2FA). Do not retry — the lockout only deepens. Contact VA support, and in the meantime proceed with the most recent cached snapshot (leave any newly-needed lines as `n/a` with a note).
6. Once signed in, use the **search bar at the top of the home page** to find the company. Type the ticker (e.g. `HUBS`, `MDB`, `ONON`), then click the result. Do NOT construct `/mex/<TICKER>_US/SCH/KV` URLs directly — the URL pattern is not reliable across all listings (Swiss/foreign issuers and dual listings use different internal identifiers), and a direct hit often returns a blank or wrong page. From the company page, click "Key Values" under "Summary" in the left sidebar.
7. For the focal fiscal year, click the `+`/expand icon on the FY column header to reveal the quarterly E columns (Q1, Q2, Q3, Q4 consensus). The page renders four broker-consensus quarter columns plus the FY column.
8. **Always read BOTH VA panes — Key Values AND EBITDA. Don't stop after KV.**
   - **Key Values** (left sidebar → Summary → Key Values, URL `/mex/<TICKER>/SCH/KV`): top-line consensus for revenue, gross profit, IFRS / non-GAAP operating income, EPS, FCF.
   - **EBITDA** (left sidebar → **Company Data (CD)** → **EBITDA**, URL pattern `/mex/<TICKER>/NMV/EBITDA` — note the `NMV` not `SCH`): the row labelled **`EBITDA - Operating`** is the company's Adj EBITDA consensus. Read both Q-ahead and FY rows.
     - For ONON the analogue is the **Reconciliation** tab — click into the Adj EBITDA line to surface period cons.
     - The Company Data submenu in the sidebar is collapsed by default; click its title (`Company Data (CD)`) to expand.
     - **Always grab Adj EBITDA + Adj EBITDA margin from this tab** — it is not on Key Values for any of EBAY / ETSY / W / ONON.
9. Fill the consensus into the earnings grid Excel file at:
   ```
   Alt-Data/Finance/<TICKER>/<current-quarter>/<TICKER>_<current-quarter>_earnings_tracker.xlsx
   ```

---

## Playwright recovery — when VA navigation hangs (REQUIRED)

If `browser_navigate` to a VA URL times out, `browser_snapshot` returns nothing useful, or the page is clearly the wrong one — **do NOT retry the same call**. The cost of a retry is another 60s timeout and lost context; the cost of diagnosing first is one cheap `browser_evaluate`.

**Step-by-step recovery:**

1. **Run `browser_evaluate` first** to see actual browser state:
   ```js
   browser_evaluate(() => ({ url: location.href, title: document.title }))
   ```
   This is non-blocking and returns immediately even when nav hangs. Always do this before any retry.

2. **Check the host.** The canonical VA host is **`insights.visiblealpha.com`** — NOT `app.visiblealpha.com`. If your typed URL used `app.` and the redirected URL is on `insights.`, your URL builder is stale for the rest of the session. Substitute the host and retry.

3. **Check the path.** If the URL is `/login` or `/verify`, the session expired — run the login flow (steps 1–5 above). Don't try to scrape unauthenticated pages.

4. **If `/mex/<TICKER>/<SCHEDULE>` keeps failing on the right host**, fall back to search-bar navigation: go to `/home`, focus `#search-input`, type the ticker, click the `<Company> Inc.` result, then use the sidebar links (Key Values, EBITDA, KPI). This is the universal escape hatch and works for foreign/dual listings where `/mex/<TICKER>/...` is unreliable.

5. **Re-read VA memories at the first failure**, not just at session start:
   - `feedback_va_search_not_url.md`
   - `feedback_va_login_check_first.md`
   - `feedback_va_login_since_anchor.md`
   - `feedback_playwright_va_recovery.md`

**Reference incident — 2026-05-13 (EBAY Q2 26 build):** I navigated to `app.visiblealpha.com/home`, the page redirected to `insights.visiblealpha.com/`, but I then retried `app.visiblealpha.com/mex/EBAY/SCH/KV` and it hung for 60s. The fix was switching the URL builder to `insights.visiblealpha.com/...` after observing the redirect. Lesson: when a redirect changes the host, update your URL builder immediately — do not type the old host again.

**Hard rule:** Retrying a failing Playwright call without changing inputs is never the right move. Diagnose state with `browser_evaluate`, change the URL or strategy, then retry.

---

## Reading the VA data grid — DOM extraction beats screenshots (REQUIRED)

The VA "Model Explorer" grid is virtualized, horizontally scrolled, and its column
widths/positions change on every expand/collapse. Screenshot-and-eyeball is slow and
error-prone across ~20 columns × many rows. **The reliable method is DOM extraction
anchored on a known row.** (Worked out on the ESTC Q4 FY26 build, 2026-05-27 — after
several wasted screenshot-scroll round-trips.)

**Method:**

1. **Pull one schedule's row labels first** to confirm exact label text:
   ```js
   browser_evaluate(() => [...document.querySelectorAll('*')]
     .filter(e => e.children.length===0 && e.innerText && e.innerText.trim().length>3 && e.innerText.trim().length<55)
     .map(e => ({t:e.innerText.trim(), x:Math.round(e.getBoundingClientRect().left)}))
     .filter(o => o.x < 260)            // frozen label pane only
     .map(o => o.t))
   ```

2. **Extract target rows with an anchor row.** Read `Total revenue` (or any row whose
   values you already know from KV) alongside the rows you need. Match each cell to its
   period by the anchor's known values — NOT by guessing column years:
   ```js
   browser_evaluate(() => {
     const leaves=[...document.querySelectorAll('*')].filter(e=>e.children.length===0 && e.innerText && e.innerText.trim());
     const rowTop=(label)=>{for(const e of leaves){const t=e.innerText.trim();const r=e.getBoundingClientRect();if(r.left<250 && t.toLowerCase()===label) return r.top;}return null;};
     const cells=leaves.filter(e=>{const t=e.innerText.trim().replace(/,/g,'');const r=e.getBoundingClientRect();return r.left>250 && /^-?\d+(\.\d+)?$/.test(t);}).map(e=>{const r=e.getBoundingClientRect();return {v:e.innerText.trim(),x:Math.round(r.left),top:Math.round(r.top)};});
     const read=(label)=>{const top=rowTop(label);return top==null?null:cells.filter(c=>Math.abs(c.top-top)<8).sort((a,b)=>a.x-b.x).map(c=>`${c.x}:${c.v}`);};
     return {anchor:read('total revenue'), target:read('gross profit/(loss) - operating')};
   })
   ```
   Then map columns by x-position: the anchor cell whose value == known FY26 total
   revenue identifies the FY26 column's x; the target cell at the same x is FY26.

**Gotchas (all observed on ESTC):**

- **The FY-expand icon `#fy<YYYY>` TOGGLES.** Clicking it on an already-expanded year
  COLLAPSES it. State is per-schedule and unpredictable across navigations. After
  clicking, verify by reading whether the quarter columns (e.g. `Qe-AprE`) are present;
  if the year shows only its annual total, click once more to expand.
- **Expanding/collapsing AUTO-SCROLLS the grid** (often to the far right) and **changes
  the scroll pane's `clientWidth`** — so a hard-coded `scrollLeft` from before the
  expand no longer lands where you expect. Don't pixel-scroll-then-screenshot; re-read
  positions from the DOM each time.
- **`%`-formatted cells** (margins, NRR) render like `"14.5 %"` — a `^\d+(\.\d+)?$`
  numeric regex misses them. Strip `%` and whitespace before matching, or read raw text.
- **`left>470` is too aggressive a filter** — the scrolling data pane can start near
  x≈250 (the frozen label pane is ~240px). Use `left>250` so you don't drop the
  leftmost visible columns.
- **First "Consensus"-tagged quarter scanning left = the focal (first unreported)
  quarter.** Reported quarters tag "VA Actuals"; that transition marks your focal Q.
- **One enormous-innerText leaf can blow the token budget** — always cap label reads at
  `length < 55` (or similar) to avoid returning a whole container's text.

---

## Margin & formatting conventions (REQUIRED)

These conventions apply to every tracker — HUBS, MDB, MNDY, ONON, and any new ticker.

### 1. Margin cells are FORMULAS when derived from $ components

When the company reports/guides the $ numerator and denominator, the margin cell
is an Excel formula referencing the GP/Revenue or AdjEBITDA/Revenue cells in the
**same column** — NOT a pre-computed value. (The exception is a **directly-guided
margin %** — e.g. SNOW NG op-margin guide — which is hardcoded; see section 7 for
the value-first/formula-fallback rule that covers both shapes.) Build the derived
case like:

```python
MARGIN_FORMULA_SRC = {
    "Gross margin (%)":           ("Gross profit",    "Net sales"),  # or "Revenue"
    "Adjusted EBITDA margin (%)": ("Adjusted EBITDA", "Net sales"),
}

def margin_formula(col_key, src_key):
    if src_key not in MARGIN_FORMULA_SRC:
        return None
    num_src, den_src = MARGIN_FORMULA_SRC[src_key]
    cl = col_letter(col_key)
    num = f"{cl}{METRIC_ROW[num_src]}"
    den = f"{cl}{METRIC_ROW[den_src]}"
    return f'=IF(AND(ISNUMBER({num}),ISNUMBER({den}),{den}<>0),{num}/{den},"")'
```

Reasons:
- Updating an input (e.g. a press-release correction) refreshes the margin automatically.
- The formula documents the metric definition inside the workbook.
- No silent rounding drift between hand-computed margins and the actuals.

### 2. Percentages stored as fractions, formatted with `0.0%`

Store `0.642`, not `64.2`. Use number format `'0.0%'` so Excel renders `64.2%`. Do **not** store `64.2` with format `'0.0"%"'` — that's a display hack that breaks any downstream cell math, including pp-diff arithmetic.

This applies to guide values too: encode "at least 64.5%" as `0.645`, not `64.5`.

### 3. pp differences = `(a − b) × 100`

Because margins are stored as fractions, the raw `a − b` is also a fraction. Multiply by 100 inside the formula so the cell stores pp:

```python
def diff_formula(num_cell, den_cell, *, is_pp):
    if is_pp:
        return (f'=IF(AND(ISNUMBER({num_cell}),ISNUMBER({den_cell})),'
                f'({num_cell}-{den_cell})*100,"")')
    return (f'=IF(AND(ISNUMBER({num_cell}),ISNUMBER({den_cell}),{den_cell}<>0),'
            f'({num_cell}-{den_cell})/{den_cell},"")')
```

Number format for pp diffs: `'+0.0" pp";-0.0" pp";0.0" pp"'` → displays `+2.7 pp`.

### 4. Dollar / per-share diffs = `(a − b) / b`

Stay as fractional % change; format `'+0.0%;-0.0%;0.0%'`.

### 5. Absolute-$ profitability rows (REQUIRED)

Every tracker's Profitability section must include **absolute-dollar rows for
gross profit AND adjusted operating income**, not only their margin rows. Adj
EBITDA was already an absolute-$ row; this rule extends the same treatment to
the other two profitability lines.

Required Profitability rows in `METRICS`:

```python
("Gross profit",                    "$M",  "Gross profit"),
("Gross margin",                    "%",   "Gross margin (%)"),
("Adjusted operating income",       "$M",  "Adjusted operating income"),
("Adjusted operating margin",       "%",   "Adjusted operating margin (%)"),
("Adjusted EBITDA",                 "$M",  "Adjusted EBITDA"),
("Adjusted EBITDA margin",          "%",   "Adjusted EBITDA margin (%)"),
("Adjusted diluted EPS",            "$",   "Adjusted diluted EPS"),
```

And wire `MARGIN_FORMULA_SRC` so each margin row is a same-column formula:

```python
MARGIN_FORMULA_SRC = {
    "Gross margin (%)":              ("Gross profit",            "Net sales"),
    "Adjusted operating margin (%)": ("Adjusted operating income","Net sales"),
    "Adjusted EBITDA margin (%)":    ("Adjusted EBITDA",          "Net sales"),
}
```

**Why:** Margins alone hide the dollar miss/beat magnitude and make cross-quarter
or cross-company comparison harder. The absolute $ is what brokers quote, what
guide ranges anchor against, and what makes operating-leverage (margin × revenue)
intelligible. The margin row stays as a formula so it auto-updates with the
absolute.

**Source for absolute-$ consensus — use `/mex/<TICKER>/NMV/IS` (Income statement, Company Data → Income statement):**

NMV/IS has all three absolute-$ profitability lines in one page, so you can pull
them in a single scrape rather than juggling KV + REC + EBITDA tabs:

- `Gross profit/(loss) - Operating` — adj gross profit
- `Operating profit/(loss) - Operating` — adj operating income
- `EBITDA - Operating` — adj EBITDA
- `Revenue - Operating` — adj revenue (denominator if it differs from Total revenue)
- `Cost of goods sold - Operating`, `Selling Expenses - Operating`, `D&A`, etc. — auxiliary lines

Expand the focal FY column (`#fy<YYYY>`) before reading so Qe-MarE…Qe-DecE and
the FY total all appear in one shot.

**Fallback hierarchy** (in case NMV/IS is sparse for a particular ticker):
1. **NMV/IS** — primary, most complete absolute-$ source.
2. **SCH/KV (Key Values)** — has Operating profit and EBITDA "- Operating"
   rows for most names, but NOT gross profit.
3. **NMV/REC (Reconciliation)** — only useful for select tickers (SaaS names
   often use it for non-GAAP product GM, etc.); WWW's REC tab is empty.
4. If a value is genuinely absent from all three, leave the cons cell `None`
   rather than back-deriving from margin × revenue.

**Reference incident — 2026-05-14 (WWW Q1 26):** Initial pull was from SCH/KV
only, which has Adj op income + Adj EBITDA but NOT Gross profit. NMV/REC was
empty for WWW. Switched to NMV/IS, which had all three absolute lines plus
COGS / SG&A breakouts — single-page pull replaced the multi-tab guess.

**When the company guides margin only (no $ figure):** leave the absolute
guide cells as `n/a`. Do not back-derive guide absolutes from margin × revenue —
record only what the company explicitly guided. The margin row carries the
guidance; the absolute row is empty in guide columns, populated in actual /
consensus columns.

**Reference incident — 2026-05-14 (WWW Q1 26 tracker):** initial build had
only Adj EBITDA as absolute-$ and rendered Gross margin / Adj op margin as
percent-only. User flagged that gross profit and adj op income absolutes must
also be shown. Rule above is the durable fix.

---

### 6. Number formats + formula builders — import the shared module, never re-derive

**Do not copy a number-format block into each `build_tracker.py`.** Every tracker
that re-derived its own formats is how MDB Q1 FY27 silently regressed. Import the
canonical helpers from `Earnings-grid/tracker_format.py`:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Earnings-grid"))
from tracker_format import (
    number_format_for,   # units token -> Excel format (value or diff)
    margin_formula,      # =num/den same-column margin (fraction)
    diff_formula,        # (a-b)*100 for pp; (a-b)/b for % change
    prep_input_cell,     # pre-format a bogey / TBD cell with the row's value format
)

val_nf  = number_format_for(units, is_diff=False)   # bogey / guide / cons / actual / TBD
diff_nf = number_format_for(units, is_diff=True)     # diff columns
```

**Canonical number formats (TRUE Excel Accounting — gutter-aligned, parens for
negatives, `-` for zero). No `$` on `$M` magnitude columns; `$` on per-share.**

| Units token | Value format | Renders | Diff format |
|---|---|---|---|
| `$M` (default / any $-magnitude) | `_(* #,##0.0_);_(* (#,##0.0);_(* "-"??_);_(@_)` | `1,234.5` / `(1,234.5)` | `+0.0%;-0.0%;0.0%` |
| `$` (per share, USD) | `_($* #,##0.00_);_($* (#,##0.00);_($* "-"??_);_(@_)` | `$1.32` | `+0.0%;-0.0%;0.0%` |
| `#` (counts) | `_(* #,##0_);_(* (#,##0);_(* "-"??_);_(@_)` | `66,822` | `+0.0%;-0.0%;0.0%` |
| `%` (margins) | `0.0%` — **fraction**, never x100 | `16.4%` | `+0.0" pp";-0.0" pp";0.0" pp"` |

For **FX reporters** (per-share not in USD, e.g. ONON in CHF) pass
`per_share_symbol=""` to `number_format_for` so the per-share column is
symbol-less (the currency is conveyed by the Units column).

**Two rules `tracker_format` enforces and `tracker_check.check_format_consistency`
gates mechanically:**

1. **ONE value format per metric row, applied uniformly** to every value column —
   bogey, all guide L/M/H, consensus, actual, AND every TBD placeholder. Mixed
   formats in a row (`$#,##0.00` on cons but `General` on the guide) is the
   MDB EPS defect.
2. **Pre-format every input cell.** Bogey and TBD cells are written with
   `prep_input_cell(cell, val_nf)` so a number typed in later renders in the
   row's format instead of falling back to `General`. Skipping this on the TBD
   guide/actual cells is exactly why MDB's hand-filled Q2/FY guide rendered
   without the `$` / accounting alignment.

### 7. Margin guidance — hardcoded vs derived (VALUE-FIRST), + guide-shape nuances

A tracker must handle the fact that companies express the SAME margin metric in
different ways. Use `margin_cell_content(value, col_letter, num_row, den_row)`
from `tracker_format.py` — it resolves each margin cell **value-first, then
formula-fallback**:

| Case | What the company does | How to encode | Cell becomes |
|---|---|---|---|
| **Derived** | Guides/reports the $ numerator + denominator (MDB: op income $ + revenue $) | margin dict entry = `None`; pass `num_row`/`den_row` | `=num/den` formula (fraction) |
| **Hardcoded** | Guides/reports the margin % DIRECTLY (SNOW NG op-margin 9.0%; product GM) | put the fraction in the margin dict (`0.090`) | hardcoded fraction |
| **n/a** | Neither a margin % nor its $ components | `None`, no num/den rows | `n/a` |

**Value-first rule:** a directly-stated margin ALWAYS wins over a derived one,
even when the $ rows are present — rounding / non-GAAP-definition differences make
the company's stated figure the truth (Sid 2026-05-28). So if a guide dict
supplies a margin fraction, hardcode it; only derive when it's `None`.

**Per-column, not per-row.** It is normal for a margin row to be HARDCODED in the
guide columns (company guided the %) but a FORMULA in the consensus/actual columns
(VA + the company report the $ income and revenue). SNOW does exactly this —
`Q1_INITIAL_GUIDE` carries `{"low":0.090,"high":0.090}` while the consensus/actuals
dicts carry `None` (→ formula). Drive each cell through `margin_cell_content`
independently.

**Nuance A — "at least X" floor guide (ONON gross margin ≥64.5%, "at least"
revenue):** encode `low = high = X`. Then `Mid = (low+high)/2 = X`, and the diff
vs consensus reads "how far above the floor consensus sits." Works for margins
(store the fraction, e.g. `0.645`) and for absolute-$ floors alike.

**Nuance B — margin-only guide rows (a margin % is guided but the $ income is
NOT):** the $ income row shows `n/a` in its guide columns, while the margin row is
hardcoded from the guide dict. `margin_cell_content` handles this automatically —
the hardcoded `value` is used and the absent $ rows are ignored.

**Nuance C — FX reporters (ONON in CHF, and any EUR/GBP/JPY/dual-listed name):**
two things. (1) Pass `per_share_symbol=""` to `number_format_for` so the per-share
column is symbol-less (the currency is carried by the Units column). (2) Net-sales
guidance has TWO parts — the c/c growth rate AND the spot-implied reported
absolute — and the absolute moves every print even when c/c is "reiterated". See
*Common misses → FX-reporter guidance* and the ONON ticker note.

### 8. Migrating an existing / post-print tracker onto the standard

Two paths, depending on whether the workbook has hand-edits:

- **A fresh build** (pre-print, no hand-edits) → just rebuild with `build_tracker.py`
  on the shared helpers.
- **A workbook that already holds data / hand-edits** — especially a *post-print*
  file with reported actuals and bespoke analyst formulas (SNOW's inverted margin
  model: guide-column op income `=revenue×guided-margin`; `net-new = count−prior`;
  `cRPO = 50%×RPO`) → **do NOT rebuild** (it would mis-transcribe or flatten the
  modeling). Instead run the in-place reformatter, which preserves every value,
  formula, and fill and only swaps number formats onto the canonical standard:

  ```
  python Earnings-grid/reformat_tracker.py Finance/<TICKER>/<Q>/<...>.xlsx
  # FX reporter (per-share not USD):
  python Earnings-grid/reformat_tracker.py <...>.xlsx --per-share-symbol ""
  ```

  Then migrate that ticker's `build_tracker.py` to import the shared helpers so the
  *generator* is consistent too — but guard it: a pre-print generator must refuse
  to overwrite a live post-print workbook (see SNOW's `SNOW_FORCE_REBUILD` guard).
  The build_tracker stays the pre-print skeleton; the reformatter handles the live
  post-print copy. (Done for SNOW Q1 FY27, 2026-05-29.)

---

## Tracker template

The HubSpot Q1 2026 tracker (`Alt-Data/Finance/HUBS/1Q26/`) is the canonical SaaS template; the ONON Q1 2026 tracker (`Alt-Data/Finance/ONON/1Q26/`) is the canonical example of the margin-formula / pp-diff conventions above (and of a non-USD reporter).

Each tracker contains:
- A `build_tracker.py` that defines metrics, periods (focal quarter / next / subsequent / FY), and writes the xlsx. Input dicts (`VA_CONSENSUS`, `<Q>_ACTUALS`, `FY_INITIAL_GUIDE`, `FY_UPDATED_GUIDE`) sit at the top so updates touch one section.
- A `verify.py` that re-reads the xlsx and prints a terminal-friendly summary. Build the `(period, sub_label) → col` map off rows 3 & 4 of the header — a `cell_at(label)` without period scoping will silently match the first occurrence (e.g. "Consensus" in Q2 instead of FY) and report wrong numbers.

To create a tracker for a new company, copy the structure and adapt:
- The metric list (`METRICS` in `build_tracker.py`) to match what the company reports / guides.
- `VA_CONSENSUS` with values from the company's VA Key Values + Reconciliation pages.
- `FY_INITIAL_GUIDE` / `FY_UPDATED_GUIDE` from the latest press release.
- Period labels (`Q1 FY27`, etc.) for non-calendar fiscal years.

---

## Ticker-specific notes

### ONON (On Holding AG)

- Reports in **CHF** under IFRS. EPS in CHF per share. Do not convert.
- **No quarterly guidance** — only annual. Q1/Q2/Q3 "Guide" columns are `n/a`.
- "At least X" guidance (net sales, gross margin) is encoded as `low = high = X` so the diff vs consensus reads "how far above the floor consensus sits".
- Adjusted EBITDA / Adj EBITDA margin consensus must come from VA **Reconciliation** tab (Company Data → click into the Adj EBITDA line). VA's Key Values page does not carry these for ONON.
- **FX-reporter net sales guidance has two parts.** The Outlook section gives both: (a) constant-currency growth rate (e.g. "at least 23% c/c"), and (b) a spot-rate-implied reported CHF amount (e.g. "at current spot rates, this implies reported net sales of at least CHF 3.51 billion"). Part (b) updates each print as FX moves even when (a) is reiterated. Encode (b) as the absolute floor in `FY_UPDATED_GUIDE["Net sales"]`. See *Common misses → FX-reporter guidance* below.

### General

- Always check the IR website *first* for the most recent press release. That sets the focal quarter and the initial guide (see `feedback_check_ir_first.md`).
- Be persistent extracting from SEC filings — try EDGAR HTML, pypdf, supplementals (see `feedback_persist_on_filings.md`).

---

## Pulling pre-print consensus from VA — the right way

Always source quarterly pre-print consensus from VA, never from headline Zacks / FactSet figures cited in news. The Zacks "Consensus Estimate" surfaced in news previews is often materially different from VA's broker-aggregated number (e.g. for SE Q1 2026: Zacks $0.96 EPS / $6.95B rev vs VA $0.62 EPS / $6.59B rev — a ~50% difference on EPS).

### Step 1: get quarterly granularity

On the company's Key Values page (`/mex/<TICKER>/SCH/KV`):

1. The default view sometimes shows FY-only columns (FYe-Dec23, FYe-Dec24, …) — especially for non-US-primary listings like Sea Ltd (`SE_SG`), ONON (`ONON_CH`), Wayfair (`W_US`). **Always check whether the focal FY has quarterly columns before reading values — never assume the default view is sufficient.**
2. To drill into quarterlies for the focal FY, **click the `+` (expand) icon on the FYe header**. It's the small `datagrid_row_collapse.png` icon at the top-left of the FY column. After expanding, you'll see `Qe-MarE`, `Qe-JunE`, `Qe-SepE`, `Qe-DecE` + `FYe-DecXXE`.
3. **The expand icon has a stable id `#fy<YYYY>`** (e.g., `#fy2026`). Click it programmatically via:
   ```js
   document.querySelector('#fy2026').click()
   ```
4. **Apply the FY expansion BEFORE reading values** so a single table-scrape returns both Q-ahead and FY cons in the same shot. Repeat for every schedule visited (KV, EBITDA, etc.) — the expansion is per-schedule, not global.

### Step 2: check whether VA has overwritten the focal Q column

Look at the column-header tag for the focal quarter:

- **"Consensus"** — VA has NOT yet overwritten; numbers in that column ARE pre-print consensus. Use them directly.
- **"VA Actuals"** — VA's data team has hard-overwritten the column with reported numbers. You can no longer see pre-print consensus from this view. Use Custom Consensus (Step 3).

### Step 3: Custom Consensus workaround (when Q column is "VA Actuals")

Use this when the company reported **more than ~1 day ago** so VA has refreshed the focal Q column to "VA Actuals":

1. Click the "VA Consensus" dropdown button (top-right of the data grid, class `btn-secondary-header-custom-consensus`).
2. Tick **Custom Consensus** in the side panel.
3. Click **Edit** next to it.
4. In the modal, set **Custom Calendar Date** to `report_date - 1` (the day before the print).
5. Click **Save**.

The data grid will now show consensus as of that snapshot date — i.e. the genuine pre-print numbers from before any broker revisions or VA's actuals refresh.

**When to use Custom Consensus** (rule of thumb):

| Time since print | Focal Q column tag | Approach |
|---|---|---|
| 0 – ~24h | "Consensus" | Use default VA Key Values — already pre-print |
| > 1 day | "VA Actuals" (overwritten) | Custom Consensus with date = report_date − 1 |
| Weeks+ | "VA Actuals" + brokers have fully revised | Custom Consensus is essential |

### Step 4: capture both quarter AND FY in one snapshot

The `Qe-MarE` and `FYe-Dec26E` columns are populated in the same expanded view. Read both at the same time — quarterly cons goes into the `q1_cons` row of the tracker, FY cons into the `fy_cons` row.

### Hard rule: NEVER leave a metric as `n/a` if VA has it on another tab

If a metric you need is not on Key Values, **you must check the other VA tabs before declaring the tracker done**. Leaving the cell as `n/a` is only acceptable after you have verified every relevant schedule and the value genuinely does not exist anywhere in VA's data set for that ticker.

The decision tree for any missing-on-KV metric:

1. **Adj EBITDA / Adj EBITDA margin** → `/mex/<TICKER>/NMV/EBITDA` (row `EBITDA - Operating`). Always.
2. **Non-GAAP product gross margin** (or any NG margin / NG cost line) → `/mex/<TICKER>/NMV/REC` (Reconciliation). The Reconciliation page renders labels in one HTML table and values in a parallel sibling table — they share row indices. Find the matching `*-Operating` row (the NG cost line after adjustments), then derive the margin: `1 - (NG cost / corresponding revenue)`. Encode the result as a fraction in the data dict; document the math in a code comment.
3. **Segment / brand / channel revenue cons** → `/mex/<TICKER>/NMV/SG` (Segment) or `/mex/<TICKER>/SCH/RVGeo` etc.
4. **Billings consensus** → `/mex/<TICKER>/NMV/BL`.
5. **Revenue line items (recurring vs services, product vs subscription)** → `/mex/<TICKER>/NMV/RV` or `/mex/<TICKER>/NMV/IS`.
6. **KPI / Operating metrics** (NRR, customer counts, ARR, GMV, units) → `/mex/<TICKER>/SCH/KPIs` first, then `/mex/<TICKER>/STD/OP`.
7. **Adj Operating Income standalone** (when only Adj EBITDA and Adj Net Income are on KV) → Reconciliation.
8. **Segment-level Adj EBITDA** (Shopee/Garena/Monee for SE, product splits, etc.) → Reconciliation or per-broker models (SAR/* schedules).

When the value must be **derived** (e.g., NG product GM from NG Product COR and Product revenue), do the math at extraction time and store the derived value in the dict. Document the formula in a code comment so future-you can re-derive after a re-pull:

```python
# NG product GM derived from VA Reconciliation (/mex/SNOW_US/NMV/REC):
# 1 - ("Total cost of revenue - Product - Operating" / Product revenue)
# = 1 - 314.4 / 1267.7 = 75.2%
"Non-GAAP product gross margin": 0.752,
```

Genuine `None` / `n/a` is only acceptable when:
- The metric is conceptually unavailable (e.g., Active customers consensus for a B2B name where VA tracks no customer count) AND
- You have checked at least KV + the relevant NMV/* / STD/* / SCH/* schedules AND
- The whole tracker row is fine being empty across all periods (the row stays for placeholder reasons only).

**Reference incident — 2026-05-12 (SNOW Q1 FY27 tracker):** I initially left Non-GAAP product gross margin as `None` and noted "check Reconciliation" in a comment. The check helper passed (the column had other numeric cells) but the metric row was empty across all three period columns. Fix required parsing the Reconciliation page's paired-tables structure and deriving the margin from NG Product COR / Product revenue. The rule above is the durable fix.

### Custom Consensus state — persists across schedules within a ticker

Once Custom Consensus is applied on one schedule (e.g., KV), it **persists** when you navigate to other schedules for the same ticker (e.g., EBITDA, KPI). You do NOT need to re-apply per schedule — but DO re-apply when switching to a different ticker. The dropdown will show "Custom Consensus" as the selected radio when active.

### Common miss — post-print Q-of-print column shows "VA Actuals" even with Custom Consensus

When a company has already reported, the `Qe-Mar26` (or current-quarter) column on Key Values is **permanently overridden with `VA Actuals`** — meaning the actual reported value, not the broker median that existed before the print. Custom Consensus does NOT restore the pre-print broker median for this column (verified for EBAY, ETSY 2026-04-29; W 2026-04-30 prints). The Q-ahead and FY columns DO update correctly. To capture the pre-print broker median for the actual quarter, you'd need Surprise Analysis or per-broker history — not available from Key Values alone.

**Implication for trackers:** for post-print analysis, accept that Q1_PRE_CONSENSUS values pulled from public sources (Zacks/news) are the best-available approximation; VA reliably restores Q-ahead and FY cons but not the print-quarter cons after reporting.

### Reference incident — Sea Limited Q1 2026

- Reported 2026-05-12 pre-market. I initially used Zacks-cited $6.95B revenue / $0.96 EPS as Q1 cons, which made the print look like a -30% EPS miss.
- After expanding VA's FY26E to quarterlies (`+` icon on FY header), the Qe-MarE column was still tagged "Consensus" (only hours post-print, VA hadn't refreshed yet). True VA pre-print cons: revenue $6.59B / EPS $0.62 / Adj EBITDA $0.894B.
- Versus VA cons, Q1 was actually a broad **beat**: revenue +7.6%, Adj EBITDA +15.7%, EPS +8.1%, Garena bookings +22.8%.
- Lesson: always go to VA's actual quarterly column. Zacks-as-headline can be off by 50%+ on EPS.

---

## FY guide labeling — Initial vs Updated (REQUIRED)

The semantics of `FY_INITIAL_GUIDE` and `FY_UPDATED_GUIDE` depend on whether the tracker is **pre-print** (focal quarter hasn't reported yet) or **post-print** (focal quarter has already reported). Mixing these up makes the `UG Mid − IG Mid` diff column meaningless.

**Rule:**
- **`FY_INITIAL_GUIDE` = the FY guide as it stood IMMEDIATELY BEFORE the focal quarter's earnings release.**
- **`FY_UPDATED_GUIDE` = the FY guide as issued AT (or after) the focal quarter's earnings release.**

What this means in practice:

| Tracker type | Focal quarter | FY Init Guide source | FY Updated Guide source |
|---|---|---|---|
| **Pre-print** | Quarter hasn't reported yet (e.g., NOW Q2 26 built on 2026-05-13) | The MOST RECENT prior-quarter press release. For NOW Q2 26: the Q1 26 release (Apr 22, 2026) which raised FY revenue to $15.7-15.8B. **Not** the year-initial Q4 release. | Empty / TBD — populates from the focal quarter's release. |
| **Post-print** | Quarter has reported (e.g., EBAY Q1 26 built on 2026-05-12) | The year-initial guide from the prior fiscal year's Q4 release. For EBAY Q1 26: the Q4 25 release (Feb 19, 2026). | The just-issued guide from the focal quarter's release. |

**Why this matters:** the `UG Mid − IG Mid` diff column should always answer "how did **this print** move the FY guide?" If a pre-print tracker puts the year-initial Q4 guide in `Init` and the most recent quarterly raise in `Updated`, the diff column shows a stale historical delta instead of the live pre-print baseline → post-print move.

**Year-initial reference value:** if you want to keep the year-initial Q4 release values as historical context (e.g., NOW: $15.53-15.57B → raised to $15.7-15.8B at Q1 → expected to be raised again at Q2), put them in a code comment + a Notes-section bullet, not in a workbook column. The tracker is forward-looking; only the two relevant baselines (pre-focal and post-focal) belong in `Init` / `Updated`.

**Reference incident — 2026-05-13 (NOW Q2 26 tracker):** Initial build had FY_INITIAL_GUIDE = Q4 25 values ($15.53-15.57B) and FY_UPDATED_GUIDE = Q1 26 raised values ($15.7-15.8B). User flagged that for a pre-print Q2 tracker, the Q1 26 raised guide IS the in-market baseline going into Q2 — so it should be in `Init`, and `Updated` should be TBD. Rule above is the durable fix.

---

## Building a pre-print tracker alongside the prior quarter (DEFAULT)

**This is the default pattern for every pre-print tracker going forward.** The prior quarter's tracker (which contains the now-known actuals + the focal quarter's initial guide) stays frozen as a historical reference sheet, and the new pre-print sheet is added alongside it in a single workbook.

Canonical example: `Finance/EBAY/2Q26/build_tracker.py` (built 2026-05-13).

### Why a multi-sheet workbook

- The prior quarter's print is the source of the focal quarter's `Init Guide` values — keeping it in the same file means a single click in Excel lets you cross-check the guide against the underlying release.
- The Q-ahead consensus from the prior tracker is what you'll diff against the focal print's actuals two months later — having both in one file makes the comparison trivial.
- A frozen prior-quarter sheet protects the historical record. Editing `Finance/<TICKER>/<prior-Q>/` to update consensus risks rewriting history; building the new sheet alongside leaves the old file alone.

### Build pattern

```python
import shutil
from pathlib import Path
import openpyxl

HERE = Path(__file__).parent
SRC_XLSX = HERE.parent / "<prior-Q>" / "<TICKER>_<prior-Q>_earnings_tracker.xlsx"
OUT      = HERE / "<TICKER>_<focal-Q>_earnings_tracker.xlsx"

# Work on a copy so the prior-quarter file is never touched.
shutil.copyfile(SRC_XLSX, OUT)
wb = openpyxl.load_workbook(OUT)

# Freeze the existing sheet as historical reference.
old_ws = wb.active
old_ws.title = "<prior-Q> (reported)"   # e.g. "Q1 2026 (reported)"

# Create the new pre-print sheet AT INDEX 0 (so it opens first in Excel),
# and mark it active so tracker_check.py — which reads wb.active — targets it.
ws = wb.create_sheet("<focal-Q> Tracker", index=0)
wb.active = 0
```

The rest of the build — `COLS`, `METRICS`, `put_value_or_formula`, etc. — proceeds against `ws` exactly as in a single-sheet tracker.

### Critical: set `wb.active = 0`

`openpyxl.load_workbook(OUT)` preserves the source workbook's `active_sheet_index`. After `create_sheet(..., index=0)`, the *positions* shift but the active-sheet pointer doesn't auto-follow — `wb.active` still returns the OLD sheet (now at index 1). `tracker_check.py` reads `wb.active`, so without the explicit `wb.active = 0` it will validate the frozen prior-quarter sheet (which trivially passes) instead of the new pre-print sheet (which is what you actually want checked). **Always set `wb.active = 0` immediately after creating the new sheet at index 0.**

### Column layout for the focal quarter

Pre-print trackers should always include the following column families for the focal quarter (Q*N*), with cells that are TBD until the print rendered via `tbd_label=True`:

- **`Bogey`** — leftmost column under each period block in the tracker (see **Bogey columns** below).
- `Init Guide Low / Mid / High` — populated from the prior-quarter release (per the FY-guide-labeling convention).
- `Pre-report Consensus` — populated from VA Custom Consensus snapshot.
- `Actual` — TBD until the print.
- `Act − Cons`, `Act − Guide Mid` — formula columns; will resolve once Actual is filled.

And for the next quarter (Q*N+1*):
- **`Bogey`** — leftmost column.
- `Guide Low / Mid / High` — TBD until the focal print issues the next quarter's guide.
- `Consensus` — populated from VA Custom Consensus.
- `Guide Mid − Cons` — formula column.

### Bogey columns (REQUIRED, every tracker)

**Rule:** for every period block the tracker covers, prepend a `Bogey` sub-column at the leftmost position. The periods themselves vary by tracker (pre-print Q1 → Q1/Q2/FY; pre-print Q3 → Q3/Q4/FY; post-Q1 → Q2/Q3/FY; etc.) — match the bogey set to whatever periods you actually include in `COLS`. Don't hard-code Q1/Q2/FY.

The cell is left blank but pre-styled so the analyst can type a number directly — no number-format gymnastics required. The analyst may also attach an Excel cell-comment for rationale.

```python
BOGEY_FILL = PatternFill("solid", fgColor="FFF2CC")   # pale yellow = "fill me in"

def write_bogey(row_idx, col_key, *, nf):
    """Empty analyst-input cell — formatted so a typed number renders correctly."""
    cell = ws.cell(row=row_idx, column=COL_KEY[col_key])
    cell.alignment = Alignment(horizontal="right", vertical="center")
    cell.border = BORDER
    cell.fill = BOGEY_FILL
    cell.number_format = nf
    return cell
```

Add a `Bogey` row to `COLS` as the first sub-column under each period block the tracker uses. Example for a pre-Q1 tracker (periods: Q1, Q2, FY):

```python
COLS = [
    ("",       "Metric", "metric", "label"),
    ("",       "Units",  "units",  "label"),

    ("Q1 FY27", "Bogey",          "q1_bogey",  "bogey"),
    ("Q1 FY27", "Init Guide Low", "q1_g_low",  "guide"),
    # ... rest of Q1 columns ...

    ("Q2 FY27", "Bogey",          "q2_bogey",  "bogey"),
    ("Q2 FY27", "Guide Low",      "q2_g_low",  "guide"),
    # ... rest of Q2 columns ...

    ("FY 2027", "Bogey",          "fy_bogey",  "bogey"),
    # ... rest of FY columns ...
]
```

For a post-Q1 tracker the periods would be Q2 / Q3 / FY → bogey columns are `q2_bogey / q3_bogey / fy_bogey`. The pattern is uniform: one bogey at the leftmost position of each period block.

In the per-metric loop, write a bogey for each period using the metric's value number-format (`val_nf` — already computed for the metric's units):

```python
for bogey_key in BOGEY_COLS:   # e.g. ["q1_bogey", "q2_bogey", "fy_bogey"]
    write_bogey(row, bogey_key, nf=val_nf)
```

**Why this matters.** Pre-print, the analyst's own forecast is the single most important number in the tracker — it's what `Actual − Bogey` will be measured against on print day. Without a pre-built column, the analyst has to insert one manually (and risks breaking the period-merge headers). Bogey-first also puts the in-house view to the LEFT of street consensus, so the eye sees the analyst's number first and the comparison is "what did the print do vs. my call?", not "vs. the street".

**Integrity check.** "Bogey" is intentionally NOT in `DATA_SUB_HEADERS` in `tracker_check.py`, so empty bogey columns do not fail the integrity check and no `allow_empty` whitelist entry is needed.

### Tickers that don't issue FY guidance — drop the FY guide columns

For names that guide quarter-ahead only (eBay is the canonical example), the FY portion of `COLS` should be **only** `("FY 2026", "Consensus", "fy_cons", "data")`. Do **not** include `Init Guide` / `Updated Guide` / `UG Mid − IG Mid` for the FY period — they have no source and would render as `n/a` rows.

For all other tickers (HUBS, MDB, MNDY, NOW, SNOW, etc.), keep the standard FY columns: `Init Guide Low/Mid/High`, `Updated Guide Low/Mid/High`, `UG Mid − IG Mid`, `Consensus`, `UG Mid − Cons`.

### Wiring `tracker_check.py` for pre-print sheets

The helper signature is:

```python
check_no_empty_data_columns(
    xlsx_path,
    *,
    period_header_row=3,
    sub_header_row=4,
    data_start_row=5,
    metric_col=1,
    print_report=True,
    allow_empty=None,   # set[tuple[str, str]] — (period, sub_header) pairs
) -> list[tuple[str, str]]
```

`allow_empty` takes **`(period, sub_header)` tuples**, NOT bare sub-header strings. Pre-print trackers always need to whitelist:

```python
from tracker_check import check_no_empty_data_columns

# Pre-print whitelist — every column whose data isn't available until the print.
allow_empty = {
    ("<focal-Q>",  "Actual"),     # focal Q actual — TBD until print
    ("<next-Q>",   "Guide Low"),  # next-Q guide is issued AT focal-Q print
    ("<next-Q>",   "Guide Mid"),
    ("<next-Q>",   "Guide High"),
    # For trackers that DO track FY Updated Guide:
    # ("FY 20XX", "Updated Guide Low"),
    # ("FY 20XX", "Updated Guide Mid"),
    # ("FY 20XX", "Updated Guide High"),
}
problems = check_no_empty_data_columns(OUT, allow_empty=allow_empty, print_report=False)
if problems:
    raise SystemExit(
        f"\nTracker integrity check FAILED — empty data columns:\n  "
        + "\n  ".join(f"{p} / {s}" for p, s in problems)
    )
print("Integrity check passed.")
```

Diff columns (`Act − Cons`, `Guide Mid − Cons`, etc.) are not in `DATA_SUB_HEADERS` and don't need whitelisting — the helper skips them automatically.

### Reference incident — 2026-05-13 (EBAY Q2 26 build)

Initial build failed because:
1. I passed `allow_empty_cols={...}` and `sheet_name=...` — neither parameter exists. The correct kwarg is `allow_empty={(period, sub), ...}`.
2. I created the new sheet at `index=0` but didn't set `wb.active = 0`, so the integrity check would have validated the wrong sheet.

Both are documented above so the next pre-print build hits the pattern in one shot.

---

## Build-time sanity check — `tracker_check.py`

**Every `build_tracker.py` MUST call `check_no_empty_data_columns` after writing the workbook.** This is a hard gate that catches the most common silent bug: VA values get parked in code comments instead of being wired into a data dict, so the workbook column is declared in `COLS` but every cell renders as `n/a`.

The check lives at `Earnings-grid/tracker_check.py`. Standard wiring at the foot of any `build_tracker.py`:

```python
wb.save(OUT)
print(f"Wrote {OUT} ({OUT.stat().st_size:,} bytes)")

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Earnings-grid"))
from tracker_check import check_no_empty_data_columns, check_format_consistency
problems = check_no_empty_data_columns(OUT, print_report=False)
if problems:
    raise SystemExit(
        f"\nTracker integrity check FAILED — empty data columns:\n  "
        + "\n  ".join(f"{p} / {s}" for p, s in problems)
        + "\nDid you capture VA values in a comment but forget to add them to a dict?"
    )
fmt_problems = check_format_consistency(OUT, print_report=False)
if fmt_problems:
    raise SystemExit(
        "\nFormat-consistency check FAILED:\n  " + "\n  ".join(fmt_problems)
        + "\nUse number_format_for / prep_input_cell from tracker_format for every "
          "value column (see section 6)."
    )
print("Integrity + format checks passed.")
```

(`parents[3]` resolves to repo root from `Finance/<TICKER>/<Q>/build_tracker.py`. Adjust if the tracker is at a different depth.)

How the check works:
- Walks row 4 (sub-headers) and counts numeric cells per column.
- Flags any column whose sub-header is in `{Consensus, Pre-report Consensus, Actual, Init Guide Mid, Updated Guide Mid, Guide Low/Mid/High, ...}` and has zero numeric values across all metric rows.
- Formula-driven diff columns (`Act − Cons`, `Guide Mid − Cons`, …) are exempt.

To run standalone on any existing tracker:
```
python Earnings-grid/tracker_check.py Finance/<TICKER>/<Q>/<TICKER>_<Q>_earnings_tracker.xlsx
```

If a column is **intentionally** empty (e.g., guidance not yet issued), pass an `allow_empty={("Q2 2026", "Guide Mid"), ...}` whitelist into the helper.

### Hard rule for VA data extraction

Whenever you read a value off a VA pane (Key Values, EBITDA, KPI, etc.), it **must be written into a Python dict** that flows into `put_value_or_formula`. **Do not park VA numbers in code comments.** The progression for any new metric:

1. Identify which `(period, sub_header)` column the value belongs to in `COLS`.
2. Pick (or create) the dict that feeds that column: `Q1_PRE_CONSENSUS`, `Q1_ACTUALS`, `Q2_VA_CONSENSUS`, `Q2_GUIDE`, `VA_CONSENSUS_FY`, `FY_INITIAL_GUIDE`, `FY_UPDATED_GUIDE`.
3. Put the value in that dict, keyed on the metric's `src_key`.
4. Verify a `put_value_or_formula("<col>", <dict>.get(src_key) ...)` writer exists for that column — if not, add it.
5. Re-run `build_tracker.py`; the integrity check will fail loudly if you missed a wiring step.

**Reference incident — 2026-05-12 (EBAY/ETSY/W Q1 trackers):** I captured Q2 26 VA consensus values for all three tickers and dropped them into comments at the top of the file. The workbook's Q2 cons column kept rendering `n/a` because the writer was hardcoded `put_value_or_formula("q2_cons", "n/a")` and there was no `Q2_VA_CONSENSUS` dict. Fix required adding the dict, wiring the writer, and (for W) adding the Q2 period column to `COLS` entirely. This check would have caught it at build time.

---

## Common misses (post-mortems)

### Formatting drift / per-tracker format blocks (MDB Q1 FY27, 2026-05-28)

**What happened:** Despite the command saying "copy SNOW/MDB," MDB's
`build_tracker.py` was built off the *older* HUBS-era inline format block instead
of SNOW/CRM's compliant one, and regressed on four fronts Sid flagged:

1. **"percentages as not %"** — op-margin stored as a x100 number (`16.35`) with
   the `0.0"%"` display hack instead of a fraction (`0.1635`) + `0.0%`. The
   hand-patched xlsx then left a stray `15.81` in the margin Init-Guide-Low cell
   while the rest of the row was real `=num/den` fractions — internally
   inconsistent.
2. **pp-diff wrong** — with margins stored x100, the diff was straight `a-b`
   (no `*100`), the opposite of the convention; it only "worked" by compensating
   for defect #1.
3. **"EPS is $ but guide/cons don't match"** — TBD guide/actual cells were
   written with no number format, so once hand-filled they rendered `General` /
   `0.00` (no `$`) while cons/actual kept the `$` format.
4. **not accounting / inconsistent across columns** — plain `#,##0.0;(#,##0.0)`
   instead of true accounting, applied unevenly across bogey / guide / cons /
   actual.

**Root cause:** 17 trackers each copy-pasted their own format block, so any one
could (and did) drift back to a stale pattern. Reference rules in this doc didn't
fire at build time.

**Durable fix (2026-05-28):**
- `Earnings-grid/tracker_format.py` is now the **single source of formatting +
  formula truth** — accounting formats, `number_format_for`, `margin_formula`,
  `diff_formula`, `prep_input_cell`. Every `build_tracker.py` imports from it; no
  inline format blocks (see section 6).
- `tracker_check.check_format_consistency` is a **mechanical gate** run alongside
  the empty-column check. It fails the build on: a value cell's format deviating
  from the row's expected format (`[fmt]`), a margin stored x100 or using the
  `0.0"%"` hack (`[pct]`), a margin diff missing `*100` (`[ppdiff]`), or a
  non-margin diff using `*100` (`[chgdiff]`).
- Decisions locked with Sid: TRUE Excel Accounting; no `$` on `$M` columns; `$`
  on per-share; margins as fractions `0.0%`; one format per row applied to every
  value column including pre-formatted bogey/TBD cells.

### FX-reporter guidance: extract BOTH the c/c rate AND the spot-implied absolute

**What happened (ONON Q1 2026, 2026-05-12):** I encoded `FY_UPDATED_GUIDE["Net sales"] = 3,440` (unchanged from the initial Q4 2025 guide) on the basis that the c/c growth language "at least 23%" was reiterated. But the press release also said *"at current spot rates, this implies reported net sales of at least CHF 3.51 billion"* — a `+2.0%` lift over the Q4 release's CHF 3,440M implied floor, driven entirely by FX moves between March and May. I missed the second sentence, the implied Adj EBITDA range was therefore wrong by `+7.5%`, and the FY guide diff vs consensus understated the print.

**Root cause:**
1. **Anchoring on the qualitative metric.** "23% c/c growth — reiterated" felt like a complete answer; I stopped reading.
2. **Incomplete extraction.** My WebFetch prompt asked for "net sales growth" and the model returned the percentage. The second sentence ("at current spot rates, this implies reported net sales of at least CHF X") is the part that matters for the workbook (which stores absolute CHF).
3. **Missing mental model.** For FX-reporters, *constant-currency* guidance and *reported-currency* guidance are two separate floors. The c/c floor is invariant to FX; the reported floor moves every quarter with spot rates. Reiterating the c/c rate ≠ leaving the reported floor unchanged.

**Rule going forward — every print, for every FX-reporter (ONON in CHF, and any European / UK / Japanese / dual-listed name):**

1. In the press-release Outlook section, search for ALL of the following phrases (any one means there's a spot-translated figure to extract):
   - `"at current spot rates"`
   - `"this implies reported"`
   - `"as reported"` (when paired with a numeric floor)
   - `"translates to"` / `"translated at"`
   - `"based on FX rates as of"`

2. Always pull TWO numbers for net sales guidance:
   - **c/c growth rate** (qualitative, usually reiterated).
   - **Spot-implied reported floor** (absolute, in the reporting currency, updated every print).

   Encode the spot-implied absolute in `FY_UPDATED_GUIDE["Net sales"]`. Note the c/c rate in a comment.

3. **"Reiterated" applied to c/c growth ≠ "unchanged" reported floor.** Re-extract the absolute number from every print, even when the headline language says guidance is reiterated.

4. **Re-derive any implied figures off the new absolute.** For ONON, implied Adj EBITDA = margin × net sales floor — if net sales floor moves, this moves too. Don't carry forward the prior implied range.

5. **Add to the WebFetch / extraction prompt:** "Quote the Outlook section VERBATIM. I specifically need any sentence containing 'spot rates', 'implies reported', or an absolute CHF / EUR / GBP figure for FY net sales." Generic prompts like "what's the FY guidance" routinely return the percentage and drop the absolute.

**Reference incident:** ONON Q1 2026 print, 2026-05-12. Initial Q4 2025 floor: CHF 3,440M. Q1 2026 updated floor: CHF 3,510M. C/c growth ≥23% reiterated. See `Finance/ONON/1Q26/build_tracker.py` `FY_UPDATED_GUIDE` for the corrected encoding.

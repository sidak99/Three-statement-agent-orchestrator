# Visualization Design Skill — standard for every HTML deliverable

**Canonical, cross-deliverable design standard for all standalone HTML deliverables that contain charts and/or tables.** This is the single source of truth — `CLAUDE.md` §Visualizations and the per-deliverable skills (alt-data, earnings_summary, broker_note_summary, conference_summary, cleveland_summary, catalyst weekly preview, and any ad-hoc dashboard) reference this file rather than re-deriving rules. When a rule here conflicts with a per-deliverable note, this file wins; per-deliverable docs may only ADD domain-specific examples, never weaken these.

Reference implementations built to this standard: `us-brands/UTZ/output/UTZ_altdata_dashboard.html`, `us-brands/MZTI/output/MZTI_altdata_dashboard.html`.

---

## 1. Mechanics (non-negotiable)

- **Self-contained.** Standalone HTML + Chart.js. Inline the vendored `chart.min.js` (`us-brands/US-brands-screener/vendor/chart.min.js`, Chart.js v4) directly into a `<script>` block so the file works offline / when downloaded / under a strict CSP (Artifacts). Only fall back to the `cdn.jsdelivr.net/npm/chart.js@4` CDN when the file is guaranteed to be opened with network and no CSP. No React/JSX/build step.
- **Generate chart data programmatically.** A builder (`build_*_dashboard.py` / `build_*_data.py`) reads a results JSON and writes the inline `const D = {…}` block; never hand-edit large inline JSON, so chart and table can't drift. Keep the analysis (`analyze.py`) and the rendering (`build_*.py`) separate; results JSON must be fully regenerable from the analysis code (no orphaned fields).
- **Methodology footer mandatory** (per `CLAUDE.md`): (1) data source & panel, (2) sample definition / filters, (3) key metrics & calculations, (4) controls & thresholds, (5) caveats. Must cover every reported metric.
- **Two-gate verification before shipping:**
  1. `python tools/audit_html_viz.py <file.html>` → resolve every CHECK-1 flag (Chart.js config gotchas), review CHECK-2 (chart↔table numeric tie-out).
  2. **Visual render check** (Playwright headless): all `<canvas>` drawn (`width>0`), zero console/page errors, and the rendered charts match the tables + the layout/section order is correct. A node/audit pass proves the JS *parses*, not that it *renders correctly* — always eyeball it.

---

## 1b. Prototype before building (new charts / new exhibits) — show, then build

**When a request ADDS new chart(s) to an existing deliverable, or builds a new dashboard with non-trivial chart design, produce a standalone PROTOTYPE first, present it, and WAIT for explicit approval before integrating into the live deliverable.** A request phrased "show me a prototype/mock-up before building" is a hard hold-gate (per `feedback_honor_approval_gates`); but make prototype-first the *default* for new exhibits even when not explicitly asked, because chart form (stacked vs grouped, units vs $, absolute vs normalized, line vs bar, what's on each axis) is cheap to change in a small prototype and expensive to rework once wired into a 200KB+ builder + analysis pipeline.

**What a prototype is:**
- A small **standalone HTML** file (`<deliverable>_proto_*.html`) containing only the new chart(s), built to this design standard (inline vendored Chart.js, neutral titles, per-chart notes, methodology footer, partial-point flagging).
- Built from **real data**, not mock numbers — the analyst must see the actual shapes to judge whether the chart tells the story. Compute the real series in a throwaway `compute_proto.py`; you do not yet need to wire it into the production `analyze.py`/`build_*.py`.
- Clearly **banner-labelled as a prototype for sign-off**, stating it is not yet in the live deliverable and naming where it will land on approval.

**What "build" then means (only after approval):** wire the series into the production `analyze.py` (regenerable into `results.json`) + `build_*.py`, integrate into the live deliverable's section order, run the two-gate verification (§1 / §6), and re-critique if material.

**Clarify inputs first, separately from approval.** Resolve design-determining ambiguities (e.g. "volumes" = units or $; "by channel" = retailer or in-store/e-commerce) via a clarifying question BEFORE drawing the prototype — answered clarifying questions are NOT approval of the resulting prototype (per `feedback_honor_approval_gates`: input-resolution ≠ output sign-off).

---

## 2. Layout — side-by-side vs single (the decision rule)

**Default to a full-width single chart.** Put two charts side-by-side (2-column grid) ONLY when BOTH hold:
- **(a) Complementary, read-together** — a metric + its decomposition, a trend + a cross-sectional snapshot of the same metric, or the two halves of one scale-driven split (see §3 magnitude rule); AND
- **(b) Legible at half width** — ≤ ~4 series, a short axis (≤ ~12 ticks), and NOT a stacked bar.

**Always full-width** (never half a row): a dense chart (≥ ~12 time periods, stacked bars, or > 4 series), or the section's single primary exhibit.

- **Never pair two unrelated charts just to fill a row** — whitespace beats a forced pairing.
- **Scale-split siblings** (produced by the one-magnitude-scale rule, §3): place side-by-side if both are legible at half width, else stack them full-width. Choose by legibility, not visual symmetry — it is fine for a section to have two charts side-by-side and a third full-width below (e.g. larger-brands + smaller-brands paired, the order-of-magnitude-larger series full-width beneath).
- **Responsive:** the 2-column grid MUST collapse to 1-column on narrow viewports — `@media(max-width:760px){.grid{grid-template-columns:1fr}}`. Viewport width is unknown; wide tables/charts scroll inside an `overflow-x:auto` container; the page body never scrolls horizontally.

Worked application (UTZ dashboard): bridge-chart + verdict-panel (complementary) → side-by-side; share-trend + category-structure (trend + cross-section) → side-by-side; coverage + retailer-mix (two EDA diagnostics) → side-by-side; larger-brands + smaller-brands → side-by-side, Boulder Canyon (5× scale) full-width below; brand-contribution (18 periods × 7 stacked series + total line) → full-width.

---

## 3. Chart construction & readability

- **One magnitude scale per chart.** Series differing by more than ~5× crush the smaller one. Split into separate auto-scaled charts (per §2), or use a *true secondary axis* only when the two series are genuinely a paired left/right read.
- **Chart-type selection:**
  - *Time series* → line (shared time axis). Prefer a **two-line time series over a scatter** for "X vs Y over time" — a scatter hides the time dimension; reserve a scatter for when the correlation cloud itself is the point, and pair it with the time-series.
  - *Cross-section / ranked categories* → bar (horizontal bar when labels are long / many categories).
  - *Decomposition-to-a-total* → stacked bar **with a visible net-total line drawn on top** (`type:'line', showLine:true, borderWidth:≥2, order:0` so it layers above the bars; never a bare marker — markers disappear against bar tops).
- **Label + caption state the exact basis plotted** (e.g. Walmart-only vs all-channel; owned vs owned+licensed) and any R²/coverage shown must match that basis. When the basis changes, update BOTH the dataset label and the caption — a stale basis label is a truthfulness defect.
- **Flag partial-period points.** Render an in-progress period as a distinct *hollow / dashed* last point (not a normal solid point), label it explicitly (e.g. "Q2-26 TD"), and EXCLUDE it from complete-period trend lines / slope stats so it never reads as a full period. Compute it on a like-for-like basis (same calendar window both years), never a naïve partial-over-full-prior ratio.
  - **On a LINE chart the line must CONTINUE to the partial point — never render it as a detached floating marker** (Sid 2026-06-25). A separate `showLine:false` point dataset sitting off the end of the line reads as an unrelated dot and breaks the time continuity the reader is tracking. Instead keep the partial value as the series' final connected data point and flag it *in place*: dash the final segment (Chart.js `segment.borderDash: ctx => ctx.p1DataIndex===lastIdx ? [5,4] : base`) and make the final marker hollow (white `pointBackgroundColor` + coloured `pointBorderColor`, larger `pointRadius`) via per-point arrays. The result is one continuous line whose last leg is visibly provisional — partial-flagged AND continuous. (Stacked-bar partial periods stay a styled final bar, e.g. lighter fill, since bars have no connecting line.)
- **Always carry the current quarter-to-date (QTD) point when viable** (Sid 2026-06-30, general rule). Every period-over-period exhibit should include the in-progress period as a like-for-like **QTD** stat — computed on the *same day-of-quarter window* in each comparison period (never partial-over-full) — flagged partial per the rule above. The latest read is usually the one the reader most wants; omitting it strands the chart one period stale. Where a metric's QTD value is reliable but a *sub-decomposition* of it is partial-window-biased (e.g. a same-vs-new split needs presence in both short windows), show the reliable QTD total/headline and **caption the biased sub-part as an upper/lower bound**, pointing to the last full period for the level.
- **Size the chart to the detail that matters — a few old outliers must not crush the recent signal.** When early/anomalous periods (e.g. a COVID spike, a one-off) make the y-axis range so wide that recent-period changes are visually flattened, the chart is failing its job. Fixes, in order of preference: (a) **increase chart height** (taller canvas — e.g. 380–420px for a ~25-period series — so the same range spans more pixels and small recent moves are legible); (b) add a **focused companion view** zoomed to the recent/post-anomaly window; or (c) **start the window after the anomaly** when the old periods aren't the point. Never ship a time-series whose recent quarters are an unreadable flat band under a tall axis dominated by old spikes. (Sid 2026-06-30.)

---

## 4. Titling & tone (institutional research-exhibit voice)

A professional reader should scan it without wading through editorializing.

- **Descriptive, neutral titles.** A chart title states *what is plotted* — metric + breakdown + (period) — NOT the conclusion. "Salad dressing: dollar share by brand", not "Private label surging". The **finding goes in the sub-caption**, one factual sentence + its key statistic.
- **Title for a non-technical reader, ALWAYS** (Sid 2026-06-25). The chart/section title must be intelligible to someone with no knowledge of the data pipeline or the panel's internal taxonomy — use plain business language, never internal jargon. Specifically: spell out or replace data-model terms — say "all chips sold at Walmart" / "chip sales", not the panel leaf name ("Snack Foods – Chips" / "chips leaf"); say "sales" or "dollar sales", not "GMV"; say "share of …", not "÷ denominator". Keep the precise technical basis (leaf name, GMV definition, denominator construction) in the **methodology footer and the sub-caption**, where a technical reader can find it — but the *title* a PM scans must read in everyday terms. This is the title-level specialization of the "spell terms out on first use" rule below.
- **Each chart's caption/note lives directly beneath its OWN chart (inside its card) — never a single section-level note grouped below all the charts.** When a section stacks charts vertically (a side-by-side row with another chart below it, or several full-width charts), a grouped end-of-section note strands each chart's explanation below later charts — the reader sees a chart, then has to scroll past other charts to find its note. Put one muted note under each chart: side-by-side charts each get their note under their own half; stacked charts each get their note immediately below. (Sid 2026-06-22, after the UTZ §4 note sat below all three of its charts.)
- **Never capitalize for emphasis**; no ALL-CAPS, emoji, or exclamation marks. Sentence case for titles.
- **Neutral, factual tone** — avoid "surging / cooled / soft / resilience / crucial / definitively". State magnitude, sign, R², β, t-stat and let the numbers carry it.
- **Spell terms out** on first use in prose: "private label" (not "PL"), "year-over-year", "trailing-twelve-month". Terse abbreviations only inside dense tables.
- **State confidence plainly** ("significant after autocorrelation adjustment", "low statistical confidence"), not colored HIGH/LOW chips.
- **Bold sparingly** — to label a section or the single number a reader scans for, never for drama.
- **Headline box = "Summary"** — findings with their confidence, in plain prose.

---

## 5. Color & legend

- **One entity = one color, everywhere in the deliverable.** The subject ticker/brand gets a fixed accent (e.g. its brand color); competitors / private label get neutral greys/blues; reuse the same hue for the same entity across every chart so the reader learns it once.
- **Encode finding-direction outside the chart** — bull/bear/neutral via the left-border color of summary findings, not via chart-series color.
- **Keep the legend clean** — small `boxWidth`; partial-point overlays and connector artifacts must not add legend entries; hide datasets that exist only for styling.

---

## 6. Pre-ship checklist

- [ ] `audit_html_viz.py` CHECK-1 clean; CHECK-2 tie-out reviewed
- [ ] Playwright render: every canvas drawn, 0 console errors, charts match tables, section order correct
- [ ] Each chart: one magnitude scale; neutral title; caption states exact basis + the finding
- [ ] Each chart's note sits directly beneath its own chart (inside its card) — no section-level note grouped below multiple charts
- [ ] Layout follows §2 — full-width default; every side-by-side pair is complementary AND half-width-legible; grid collapses on mobile
- [ ] Decomposition charts have a visible net-total line (drawn on top)
- [ ] Partial-period points flagged (hollow/dashed + label) and excluded from complete-period stats
- [ ] Current QTD point carried when viable (like-for-like same-day-of-quarter window); any partial-window-biased sub-decomposition captioned as a bound
- [ ] Chart tall enough that recent-period changes are legible (old outliers don't crush the recent signal); taller / zoomed / trimmed window when the y-axis range is wide
- [ ] Same entity = same color across all charts
- [ ] Methodology footer covers every reported metric
- [ ] Data regenerable from the analysis script (no orphaned/hand-edited values)

---

## Cross-references

- `CLAUDE.md` §Visualizations — mechanics + the `audit_html_viz` gate (points here for the full standard)
- `skills/alt_data_analysis_skill.md` Stage 9 — alt-data-specific application of this standard
- `tools/audit_html_viz.py` — the CHECK-1/CHECK-2 mechanical gate

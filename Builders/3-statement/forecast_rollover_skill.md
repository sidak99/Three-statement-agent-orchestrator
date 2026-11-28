# Forecast Rollover Skill — 3-Statement Orchestrator

**Purpose:** After a covered ticker reports Q4 (closing out an FY), the forecast window has shrunk by 1 full year. Extend the forecast horizon by adding 4 new forecast quarters (Q1-Q4 of FY+6) + 1 new FY annual col, restoring the constant 24-Q / 6-FY forecast window across ALL tabs.

**Trigger:** Q4 print AND completion of `quarterly_actuals_update_skill.md` (incl. FY annual hand-input at fy_annual_col).

**Frequency:** Once per fiscal year, after the Q4 print.

**Why not every quarter?** Per Sid 2026-05-28: forecast cadence stays FY-aligned (whole years), not sliding. The forecast window shrinks 24→23→22→21 across Q1/Q2/Q3 of an FY, then snaps back to 24 at Q4 via rollover. Less rollover churn, cleaner FY-aligned forecast horizon.

---

## Concept

Before rollover (after Q4 FY<YY> print):
- Hist quarterly: K (Q1 FY<YY-5>) → through Q4 FY<YY> (the just-reported quarter)
- Forecast quarterly: next col → through Q4 FY<YY+5> (only 5 forecast FYs remaining; was 6)
- Hist annual: BH (FY<YY-5>) → FY<YY> (newly hist after Q4)
- Forecast annual: FY<YY+1> → through FY<YY+5> (5 cols)

After rollover:
- Hist quarterly: unchanged (K → Q4 FY<YY>)
- Forecast quarterly: extended through **Q4 FY<YY+6>** (24 quarters maintained)
- Hist annual: unchanged
- Forecast annual: extended through **FY<YY+6>** (6 cols restored)

Concrete example — Q4 FY27 prints in Feb 2027:
- Before: forecast Q1 FY28 → Q4 FY32 (20 Q / 5 FY); annual FY28 → FY32 (5 cols)
- Rollover adds: Q1-Q4 FY33 (4 quarterly cols) + FY33 annual (1 col)
- After: forecast Q1 FY28 → Q4 FY33 (24 Q / 6 FY); annual FY28 → FY33 (6 cols)

---

## Where do the new forecast VALUES come from?

**Per Sid 2026-05-28 (locked-in answer): extrapolate existing curves in `<ticker>_config.py`.**

The `_slowing` function auto-extends linearly when `forecast_periods` is bumped. Bumping from 23 → 27 (or 24 → 28 for the original pre-Q1 anchor) adds 4 new quarterly forecast points to the curve. The new FY33 forecast values continue the existing decel pattern toward LT — no analyst input required.

This works because:
- `revenue_yy_curve`: existing decel from current Y/Y to LT 13.5% — 4 new quarters extend further toward LT
- `cogs_pct_of_rev`, `sm_pct_of_rev`, `rd_pct_of_rev`, `ga_pct_of_rev`, `sbc_pct_of_rev`: each `_curve(start, end)` extends with one more linear step toward LT endpoint
- `fcf_margin`: same pattern
- Customer cohort `qq_curve`, NRR `nrr_curve`, AOV `new_cust_annual_rev_curve`: extend

What might NOT auto-extend:
- `buyback_per_qtr = dict(zip(_FCST, [220.0] * 24))` — hard-coded list; need to extend to `[220.0] * 28` (or new length)
- `effective_tax_rate = dict(zip(_FCST, [0.25] * 24))` — same
- `defrev_days` — dict comprehension over _FCST; auto-extends correctly via the new `_FCST` length

---

## Step-by-step procedure

### Step 1: Update `<ticker>_config.py` TimeAxis + _FCST

```python
TIME_AXIS = TimeAxis(
    ...
    last_reported_period='Q4 FY<YY>',     # ALREADY CURRENT — the slot-in OWNS the boundary advance (2026-06-03
                                          # fix, Sid). Each quarterly slot-in (incl the Q4 slot-in that runs
                                          # immediately before this rollover) advances last_reported to the just-
                                          # slotted quarter. So by the time you run the rollover, last_reported is
                                          # already 'Q4 FY<YY>'. Do NOT re-advance it — just VERIFY it equals the
                                          # newest hist col, else audit_time_axis_actuality FAILs.
    hist_periods_kept=<current>,          # already +4 over the FY (the 4 slot-ins each did +1). Trim oldest
                                          # hist here only if you keep a constant hist window; else leave as-is.
    forecast_periods=<current + 4>,       # the 4 slot-ins shrank it by 4; bump +4 to RESTORE the window
    hist_annual_years=<unchanged>,
    forecast_annual_years=<old + 1>,      # bump by 1 FY
    ...
)

_FCST = [...] + [
    f'Q{q} FY{YY+6}' for q in (1, 2, 3, 4)  # append new FY's quarters
]
```

Verify: `len(_FCST) == TIME_AXIS.forecast_periods` post-update.

**KEEP `manual_workbook_edits` set (2026-06-03).** Rollover is Excel-COM workbook surgery (col-insert +
recalc) on the existing model — it does NOT re-pull Canalyst or regenerate from config, so the hand-slotted
quarterly actuals are still NOT reproducible by a `build_3statement_model` rebuild. The model therefore
REMAINS MAINTAINED after rollover: leave `time_axis.manual_workbook_edits` set (refresh its note to the new
latest actual) so the rebuild abort-guard + `detect_maintained_model` keep firing. Verify post-rollover:
`python detect_maintained_model.py <TICKER>` → MAINTAINED.

### Step 2: Update hard-coded list curves in BUILD

```python
BUILD = BuildAssumptions(
    ...
    buyback_per_qtr = dict(zip(_FCST, [<existing_value>] * len(_FCST))),
    effective_tax_rate = dict(zip(_FCST, [<existing_value>] * len(_FCST))),
    ...
)
```

For ticker-specific patterns (e.g., declining buyback over time), extend the explicit list with 4 new values matching the trajectory.

`_curve(start, end)` and `_q1_lift(_curve(...))` will auto-extend because they're built from `len(_FCST)`.

### Step 3: Verify config compiles + curves extend correctly

```python
import sys; sys.path.insert(0, '<Builders/3-statement>')
from config_examples import <ticker>_config as cfg
print('forecast_periods:', cfg.TIME_AXIS.forecast_periods)
print('_FCST len:', len(cfg._FCST))
print('First/last fcst quarter:', cfg._FCST[0], cfg._FCST[-1])
print('Last 4 revenue YY:',
      [cfg.BUILD.sector_inputs['revenue_yy_curve'][p] for p in cfg._FCST[-4:]])
```

Expected: smooth decel through the new 4 quarters toward LT endpoint.

### Step 4: Add 4 new quarterly forecast cols in the Model template

The Model template was originally sized at 44 quarterly cols (K → BB). To extend to 48 quarterly cols (adding Q1-Q4 FY<YY+6>), insert 4 cols at the END of the quarterly section — between the last forecast quarter (currently BB) and the first annual col (BH after separator BC-BG).

**Approach via openpyxl insert_cols:**

```python
import openpyxl
wb = openpyxl.load_workbook(MODEL)
for sheet_name in ['Model', 'Build', 'Summary', 'DCF', 'Scenarios']:
    ws = wb[sheet_name]
    # Insert 4 cols at position 55 (BC) — pushes BC-BG separators + BH+ annuals right by 4
    ws.insert_cols(idx=55, amount=4)
wb.save(MODEL)
```

**Important caveats with insert_cols:**
- openpyxl's `insert_cols` does NOT automatically update formula references that point to shifted cols. Cross-tab references to absolute cols may break.
- Better alternative: **use Excel COM `Range.Insert`** which DOES update references properly:

```python
import win32com.client, pythoncom
xl = win32com.client.DispatchEx('Excel.Application')
xl.Visible = False; xl.DisplayAlerts = False
book = xl.Workbooks.Open(str(MODEL), UpdateLinks=0)
for sheet_name in ['Model', 'Build', 'Summary', 'DCF', 'Scenarios']:
    sht = book.Worksheets(sheet_name)
    # Select 4 cols starting at BC (col 55)
    sht.Range("BC:BF").Insert(Shift=-4108)  # xlShiftToRight = -4161; xlShiftDown = -4121
xl.CalculateFullRebuild(); book.Save(); book.Close(SaveChanges=False); xl.Quit()
```

Wait — actually, the BC-BG cols are currently BLANK separators. Inserting cols here is overkill; we can simply USE those blank cols as the new Q1-Q4 FY<YY+6> + leave one as separator. That's simpler:

**Alternative: repurpose existing blank separator cols (preferred):**
- BC = new Q1 FY<YY+6>
- BD = new Q2 FY<YY+6>
- BE = new Q3 FY<YY+6>
- BF = new Q4 FY<YY+6>
- BG = (remains separator, or used as the new FY annual — see step 5)

This avoids `insert_cols` entirely. The Model template's 5-col blank separator (BC-BG) absorbs 4 quarters of FY rollover; after that, future rollovers need actual col insertion.

### Step 5: Add 1 new FY annual col

Currently FY annual section: BH (FY<YY-5>) → BR (FY<YY+5>). To add FY<YY+6>, the natural slot is BS (col 71) — currently blank.

```python
ws.cell(row=3, column=71, value=f'FY{NEW_FY}E')  # 'FY2033E' for example
```

Apply across Model + Build + Summary + DCF + Scenarios.

If `BS` is already used (some templates put `24-27E CAGR` or other labels there), shift to next col (BT, BU, etc.) — confirm by reading row 3 for free cols.

### Step 6: Wire forecast formulas into the new cols

For each new col (BC-BF quarterly + BS annual), replicate the FORECAST formula pattern from the LAST EXISTING forecast col (BB Q4 FY<YY+5> for quarterly; BR FY<YY+5> for annual).

**Programmatic approach via Excel COM Range.Copy + .PasteSpecial:**

```python
xl = win32com.client.DispatchEx('Excel.Application')
xl.Visible = False; xl.DisplayAlerts = False
book = xl.Workbooks.Open(str(MODEL), UpdateLinks=0)
xlPasteFormulasAndNumberFormats = -4123  # paste formulas + number formats (not values)

for sheet_name in ['Model', 'Build', 'Summary', 'DCF', 'Scenarios']:
    sht = book.Worksheets(sheet_name)
    used_rows = sht.UsedRange.Rows.Count
    # Copy BB col (last existing forecast quarterly) to BC-BF
    src = sht.Range(f"BB3:BB{used_rows}")
    src.Copy()
    sht.Range(f"BC3:BF{used_rows}").PasteSpecial(Paste=xlPasteFormulasAndNumberFormats)
    # Copy BR col (last existing forecast annual) to BS
    src = sht.Range(f"BR3:BR{used_rows}")
    src.Copy()
    sht.Range(f"BS3:BS{used_rows}").PasteSpecial(Paste=xlPasteFormulasAndNumberFormats)
    xl.CutCopyMode = False

xl.CalculateFullRebuild(); book.Save(); book.Close(SaveChanges=False); xl.Quit()
```

Excel's PasteSpecial xlPasteFormulasAndNumberFormats auto-shifts relative cell references (so `=AB232*(1+0.135)` in BB becomes `=AC232*(1+0.135)` in BC, etc.).

**Period header overrides** (formulas in row 3 / row 5 of headers may have hardcoded text like "Q1-2033E"):
- After PasteSpecial, the period header in BC will be a formula like `="Q" & (...) & "E"` — should auto-compute from row 2 date refs
- Verify row 2 dates extend correctly (each col should have FY-end date offset by 3 months)
- If not, hand-input row 2 dates: BC2 = 2033-05-02 (= Q1 FY33 end), BD2 = 2033-08-01, BE2 = 2033-11-01, BF2 = 2034-01-30, BS2 = 2034-01-30 (FY33 annual)

### Step 7: Apply forecast formatting to new cols

Use Excel COM PasteSpecial xlPasteFormats from BB (last forecast Q) to BC-BF, from BR (last forecast FY) to BS:

```python
xlPasteFormats = -4122
for sheet_name in [...]:
    sht.Range(f"BB3:BB{used_rows}").Copy()
    sht.Range(f"BC3:BF{used_rows}").PasteSpecial(Paste=xlPasteFormats)
    sht.Range(f"BR3:BR{used_rows}").Copy()
    sht.Range(f"BS3:BS{used_rows}").PasteSpecial(Paste=xlPasteFormats)
```

This ensures the new cols have forecast styling (light-blue fill, italic, etc.).

### Step 8: Update CONSENSUS + GUIDANCE in `<ticker>_config.py` (if VA cons available for new FY)

If VA scrape post-print has cons data for FY<YY+6>:
```python
CONSENSUS = ConsensusData(
    values={
        ...
        ('revenue', '<BS_letter>'): <fy33_total_rev_cons>,
        ('gross_profit', '<BS_letter>'): <fy33_gp_cons>,
        ('adj_ebit', '<BS_letter>'): <fy33_op_inc_cons>,
        ...
    },
    kpi_values={
        ('product_revenue', '<BS_letter>'): <fy33_product_cons>,
        ...
    },
)
```

If VA cons doesn't cover the new FY yet (out-year cons may be sparse), leave the cons cell blank — `audit_va_consensus_delta` will show MISSING (not FAIL).

### Step 9: Excel COM recalc + verify

```bash
python _temp_recalc_<ticker>.py
```

Spot-check the new cols:
```python
ws = wb['Model']
for c in [55, 56, 57, 58, 71]:  # BC, BD, BE, BF, BS
    hdr = ws.cell(row=3, column=c).value
    rev = ws.cell(row=232, column=c).value
    print(f'  col {c} ({hdr}): r232 rev = {rev}')
```

Expected: smooth Y/Y decel continuing from BB into BC-BF, sensible FY annual at BS.

### Step 10: Light audit suite

Run `audit_model_comprehensive.py` + `audit_va_consensus_delta.py`. Expected:
- `audit_model_comprehensive`: All structural checks pass (BS Check ties; CF Check ties; formulas in new cols computed correctly)
- `audit_va_consensus_delta`: New FY<YY+6> shows MISSING cons (if VA doesn't have it) — that's OK, not a FAIL

### Step 11: Update `<TICKER>_methodology.md` + `<TICKER>_RESUME.md`

Document:
- Forecast horizon extended from FY<YY+5> to FY<YY+6>
- New FY values come from existing curve extrapolation (linear from current → LT endpoint)
- Note that new FY cons may be MISSING until VA panel updates (typically 1-2 weeks post-print)

---

## Common pitfalls

1. **DON'T let `forecast_periods` outgrow the Model template's quarterly capacity.** The original template was sized at 44 quarterly cols (K-BB) with 5 separator cols (BC-BG). After ONE rollover (using BC-BF for new quarterly), the separator drops to 1 col (BG). After a SECOND rollover, you'll need to actually insert cols via Excel COM `Range.Insert` — not just repurpose blanks. Plan ahead: at rollover #2, use COM insert.

2. **DON'T forget the hard-coded list curves.** `buyback_per_qtr = dict(zip(_FCST, [220.0] * 24))` will throw a ValueError when `len(_FCST)` ≠ 24. Bump the multiplier to match new `len(_FCST)`. Same for `effective_tax_rate`.

3. **DO verify formula references after openpyxl insert_cols.** openpyxl does NOT update cross-tab formula references; Excel COM `Range.Insert` does. Prefer COM for col insertion. If you must use openpyxl, manually audit and patch cross-tab refs after.

4. **DO check row 2 dates extend cleanly.** Many Model tabs have date drivers in row 2 (e.g., quarter-end dates). New cols should have dates following the 3-month offset pattern. If row 2 is a formula chain (`=AB2 + 90` etc.), it auto-extends; if literals, hand-input.

5. **DON'T skip the period header check.** New quarterly cols should display `Q1-2033E`, `Q2-2033E`, etc. (with E suffix since forecast). New FY annual col displays `FY2033E`. If the header formula is broken, hand-write the literal.

6. **DO recalc + visual-spot-check new cols.** Open in Excel and scroll BC-BF + BS. Verify:
   - Numbers populate (not blank / not #REF!)
   - Y/Y growth decel is sensible (not flat at terminal value unexpectedly)
   - Margins extend the existing trajectory (no jump up/down)
   - BS Check ties at 0 across new cols
   - DCF tab terminal value (if uses last forecast year as base) updates correctly

7. **DON'T rollover when consensus is fresh out-year data.** If VA has FY<YY+6> cons but your model doesn't yet, rollover ADD those cons cells to enable comparison. Then audit_va_consensus_delta will show OK / FAIL / WARN as appropriate.

---

## Cross-references

- [[quarterly-actuals-update-skill]] — runs BEFORE this skill (Q4 of prior FY must be slotted in first)
- [[feedback-fundamental-forecast-methodology]] — 5-step forecast framework; new cols extend the existing curves but should still respect the methodology
- [[3stmt-template-metrics]] — row-by-row metric reference for the template
- [[feedback-track-record-before-tune]] — if rollover surfaces a need to recalibrate curves (not just extend), the recalibration must follow archetype + half-beat discipline

---

## Implementation note (first execution will validate the skill)

This skill is DESIGNED 2026-05-28 (Sid + Claude collab during SNOW Q1 FY27 update) but NOT YET EXECUTED. First execution will be when:
- A covered ticker reports Q4 of its FY
- AND `quarterly_actuals_update_skill.md` has been applied to slot Q4 actuals

First-execution candidates by reporting calendar:
- ETSY: Q4 FY26 reports Feb-2027 (covers FY27 rollover to FY32)
- HUBS: Q4 FY26 reports Feb-2027
- MNDY: Q4 FY26 reports Feb-2027
- SNOW: Q4 FY27 reports Feb-2027 (would extend to FY33 — directly closes today's session work)
- KTB / BIRK / PUIG / ONON / WWW: per their respective FY-end calendars

During first execution: validate each step, note any edge cases, update this skill accordingly.

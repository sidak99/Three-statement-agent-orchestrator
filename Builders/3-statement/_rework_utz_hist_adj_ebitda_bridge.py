"""Rework UTZ_Model_Jun_26 HISTORICAL Adj EBITDA (r70) to tie the company's reported reconciliation.

Why (2026-06-19, supersedes the Q1-2024 Pasted-plug): the model built hist Adj EBITDA OI-up
(r70 = OI + D&A + r66 + r67), pulling only a SUBSET of the company's adjustment lines
(r66=Pasted 'Certain Non-Cash' r247; r67=Pasted r248:251 transformation/acquisition). That OI-up
base + partial adjustments cannot reproduce the company's reported Adj EBITDA when below-operating-
income items are material: it OMITS the warrant-remeasurement (Pasted r253) and financing (r252)
add-backs, and its OI base excludes the below-OI items the company's EBITDA-up reconciliation
includes. Normally it nets within ~2%; Q1-2024's one-time Good Health/R.W. Garcia divestiture gain
(-$38.4M in r250) blew it to -$0.6M vs reported $43.4M.

Verified reconciliation (all 21 hist periods): Pasted EBITDA(r246) + SUM(adjustments r247:r253)
== Pasted reported Adj EBITDA(r254), exactly. So anchoring hist r70 to the company's EBITDA line
plus the FULL adjustment set reproduces reported Adj EBITDA bottoms-up, per period — replacing the
single-cell plug with a transparent, auditable bridge (base EBITDA -> +non-cash -> +other adj).

Change (HIST quarterly cols K..AA only; annual = SUM(quarters) auto-rolls; FORECAST untouched —
it stays the OI-up forward build r70 = OI+D&A+SBC+restructuring, which has no one-time items):
  r66 : unchanged  = N(Pasted!{pc}247)                                  (Certain Non-Cash)
  r67 : EXPAND     = N(Pasted!{pc}248..253)  (add financing r252 + warrant-remeasurement r253)
  r70 : base swap  = Pasted!{pc}246 + {c}66 + {c}67   (company EBITDA + full adjustments)
{pc} (Pasted col) is read from each column's existing r67 formula so the period mapping is exact.

Touches ONLY the Model tab. Excel COM (Excel.Application, not Outlook); registered in the allowlist.
"""
import re
import sys
import win32com.client as win32
import pythoncom

PATH = r"C:\Users\SidSingh\alt-data\Finance\UTZ\Models\UTZ_Model_Jun_26.xlsx"
XL_OPENXML = 51
HIST_Q_COLS = list(range(11, 28))   # K..AA = the 17 historical quarters (Q1-2022 .. Q1-2026)
PCOL_RE = re.compile(r"Pasted_financials!([A-Z]+)248")


def col_letter(idx):
    s = ""
    while idx > 0:
        idx, r = divmod(idx - 1, 26)
        s = chr(65 + r) + s
    return s


def main():
    pythoncom.CoInitialize()
    xl = win32.DispatchEx("Excel.Application")
    xl.Visible = False
    xl.DisplayAlerts = False
    xl.AskToUpdateLinks = False
    xl.AlertBeforeOverwriting = False
    wb = xl.Workbooks.Open(PATH, UpdateLinks=0)
    try:
        ws = wb.Worksheets("Model")
        # Relabel r67 to reflect the expanded adjustment scope (col A; applies to the whole row).
        ws.Range("A67").Value = "  Add-back: Other non-GAAP adj. (transf./acq./financing/warrant)"
        patched = 0
        for ci in HIST_Q_COLS:
            cl = col_letter(ci)
            r67_existing = ws.Range(f"{cl}67").Formula
            m = PCOL_RE.search(r67_existing or "")
            if not m:
                print(f"  SKIP {cl}: no Pasted col found in r67 ({r67_existing!r})")
                continue
            pc = m.group(1)
            # r67 = full adjustment set r248:253 (adds financing r252 + warrant r253)
            ws.Range(f"{cl}67").Formula = (
                f"=N(Pasted_financials!{pc}248)+N(Pasted_financials!{pc}249)"
                f"+N(Pasted_financials!{pc}250)+N(Pasted_financials!{pc}251)"
                f"+N(Pasted_financials!{pc}252)+N(Pasted_financials!{pc}253)")
            # r70 = company reported EBITDA base + non-cash (r66) + other adj (r67)
            ws.Range(f"{cl}70").Formula = f"=Pasted_financials!{pc}246+{cl}66+{cl}67"
            patched += 1
        # Document the methodology on the Adj EBITDA row label cell.
        c = ws.Range("A70")
        if c.Comment is not None:
            c.Comment.Delete()
        c.AddComment(
            "HIST Adj EBITDA anchored to the company's reported reconciliation: r70 = reported EBITDA "
            "(Pasted r246) + Certain-Non-Cash (r66=r247) + Other adjustments (r67=r248:r253, incl. "
            "financing r252 + warrant-remeasurement r253). Verified to tie reported Adj EBITDA (Pasted "
            "r254) for all hist periods. The prior OI-up build (OI+D&A+partial add-backs) omitted the "
            "warrant line + below-OI items, breaking on the Q1-2024 divestiture-gain quarter. FORECAST "
            "rows keep the OI-up forward build (no one-time items). Reworked 2026-06-19.")
        c.Comment.Visible = False

        wb.Application.CalculateFull()
        print(f"patched {patched} hist quarterly cols")
        # Verify every hist quarter + annual ties reported Adj EBITDA (Pasted r254).
        pf = wb.Worksheets("Pasted_financials")
        pcol = {}
        for cc in range(2, pf.UsedRange.Columns.Count + 2):
            v = pf.Cells(5, cc).Value
            if isinstance(v, str) and v.strip() and not v.strip().endswith("E"):
                pcol.setdefault(v.strip(), cc)
        print("\nVERIFY (model r70 vs reported Pasted r254):")
        worst = 0.0
        for ci in HIST_Q_COLS + [60, 61, 62, 63]:   # hist quarters + hist annuals BH..BK
            lbl = ws.Cells(3, ci).Value
            r70 = ws.Cells(70, ci).Value
            pc = pcol.get(str(lbl).strip()) if lbl else None
            rep = pf.Cells(254, pc).Value if pc else None
            if isinstance(r70, (int, float)) and isinstance(rep, (int, float)):
                d = r70 - rep
                worst = max(worst, abs(d))
                flag = "" if abs(d) < 0.05 else "  ** OFF"
                print(f"  {str(lbl).strip():9} model={r70:8.2f}  reported={rep:8.2f}  d={d:+.3f}{flag}")
        print(f"\nworst |delta| = {worst:.3f}")
        try:
            wb.Save()
            print("saved via Save()")
        except Exception as e:
            print(f"Save() failed ({e}); SaveAs fallback...")
            wb.SaveAs(PATH, FileFormat=XL_OPENXML, ConflictResolution=2)
            print("saved via SaveAs()")
        wb.Close(SaveChanges=False)
        wb = None
    finally:
        try:
            if wb is not None:
                wb.Close(SaveChanges=False)
        except Exception:
            pass
        xl.Quit()
        del xl
        pythoncom.CoUninitialize()
    print("done")


if __name__ == "__main__":
    sys.exit(main())

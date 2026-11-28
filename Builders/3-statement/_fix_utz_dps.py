"""Fix UTZ_Model_Jun_26 Model-tab Dividend Per Share (DPS) — was zero hist AND forecast.

Root cause (2026-06-19): the DPS data row r255 was never wired (empty), so r145 'DPS' (=r255 hist;
=payout/shares fcst), r146 'Dividend payout' and r147 'payout ratio' all collapsed to 0 — even
though UTZ pays a dividend (Canalyst 'Dividend Per Share' r462 = 0.054/0.057/0.063; the total
dividend CASH is modeled at r326 from config dividend_per_period, but the per-share row was never
connected). The ANNUAL r145 additionally carried a leftover bps-delta template formula
(=(r144-prev144)*10000), not DPS.

Fix (Model tab only):
  HIST quarters (K..AA): r255 = Pasted 'Dividend Per Share' (r462) -> r145(=r255) ties reported DPS.
  FORECAST quarters (AB..AX): r146 = -r326 (modeled dividend $, a cash OUTFLOW) ; r147 = r146/AdjNI ;
     r145 (=r146/shares, existing formula) -> DPS = modeled dividend / shares.
  ANNUAL (BH..BQ): r145 = SUM(quarterly r145), r146 = SUM(quarterly r146) (replaces the bps formula).
Excel COM only (Excel.Application); registered in the allowlist.
"""
import re
import sys
import win32com.client as win32
import pythoncom

PATH = r"C:\Users\SidSingh\alt-data\Finance\UTZ\Models\UTZ_Model_Jun_26.xlsx"
XL_OPENXML = 51
HIST_Q = list(range(11, 28))                 # K..AA
FCST_Q = list(range(28, 51))                 # AB..AX
ANNUAL = list(range(60, 70))                 # BH..BQ
PCOL_RE = re.compile(r"Pasted_financials!([A-Z]+)246")     # from the r70 base I set earlier
RANGE_RE = re.compile(r"SUM\(([A-Z]+)70:([A-Z]+)70\)")     # from r70 annual = SUM(q1:q4)


def cl(i):
    s = ""
    while i > 0:
        i, r = divmod(i - 1, 26); s = chr(65 + r) + s
    return s


def main():
    pythoncom.CoInitialize()
    xl = win32.DispatchEx("Excel.Application")
    xl.Visible = False; xl.DisplayAlerts = False; xl.AskToUpdateLinks = False
    wb = xl.Workbooks.Open(PATH, UpdateLinks=0)
    try:
        ws = wb.Worksheets("Model")
        # HIST: wire DPS data row r255 from Canalyst 'Dividend Per Share' (Pasted r462), and FORCE the
        # hist convention on r145/r146/r147 (the last reported quarter, Q1-2026/AA, had been mis-built
        # with forecast-style dividend formulas -> off-by-one boundary; this normalises all hist qtrs).
        for ci in HIST_Q:
            c = cl(ci)
            m = PCOL_RE.search(ws.Range(f"{c}70").Formula or "")
            if not m:
                print(f"  SKIP hist {c}: no Pasted col in r70"); continue
            pc = m.group(1)
            ws.Range(f"{c}255").Formula = f"=Pasted_financials!{pc}462"
            ws.Range(f"{c}145").Formula = f"={c}255"
            ws.Range(f"{c}146").Formula = f"={c}145*{c}140"
            ws.Range(f"{c}147").Formula = f"=IFERROR({c}146/{c}125,0)"
        # FORECAST: payout = modeled dividend (-r326), ratio = payout/AdjNI; r145=payout/shares stays.
        for ci in FCST_Q:
            c = cl(ci)
            ws.Range(f"{c}146").Formula = f"=-{c}326"
            ws.Range(f"{c}147").Formula = f"=IFERROR({c}146/{c}125,0)"
        # ANNUAL: r145/r146 = SUM of their quarterly cols (replaces the bps-delta leftover in r145).
        for ci in ANNUAL:
            c = cl(ci)
            mm = RANGE_RE.search(ws.Range(f"{c}70").Formula or "")
            if not mm:
                print(f"  SKIP annual {c}: no SUM range in r70"); continue
            q1, q4 = mm.group(1), mm.group(2)
            ws.Range(f"{c}145").Formula = f"=SUM({q1}145:{q4}145)"
            ws.Range(f"{c}146").Formula = f"=SUM({q1}146:{q4}146)"
        wb.Application.CalculateFull()
        # Verify
        def v(addr): return ws.Range(addr).Value
        print("HIST DPS (r145) vs reported (Pasted r462):")
        for ci in (11, 15, 19, 23, 27):
            c = cl(ci)
            print(f"  {ws.Cells(3,ci).Value}: r145={v(c+'145')}  r255={v(c+'255')}")
        print("FORECAST DPS (r145) + payout (r146):")
        for ci in (28, 32, 40, 50):
            c = cl(ci)
            print(f"  {ws.Cells(3,ci).Value}: r145={v(c+'145')}  r146={v(c+'146')}")
        print("ANNUAL DPS (r145):")
        for ci in (60, 63, 64, 69):
            c = cl(ci)
            print(f"  {ws.Cells(3,ci).Value}: r145={v(c+'145')}")
        wb.Save(); print("saved")
        wb.Close(SaveChanges=False); wb = None
    finally:
        try:
            if wb is not None: wb.Close(SaveChanges=False)
        except Exception: pass
        xl.Quit(); del xl; pythoncom.CoUninitialize()
    print("done")


if __name__ == "__main__":
    sys.exit(main())

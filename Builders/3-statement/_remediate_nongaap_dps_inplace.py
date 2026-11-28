"""IN-PLACE non-GAAP/DPS remediation for a 3-statement model (Excel COM) — NO rebuild.

Applies the two builder-side fixes to an EXISTING model workbook WITHOUT regenerating it, so
HARDCODED quarterly actuals are PRESERVED (a full build_3statement_model rebuild would overwrite
them — see .claude/do_not_rebuild_models.json). This is the safe delivery path for the fleet
"tie-to-reported" remediation on maintained models (Sid 2026-06-19).

What it does (Model tab only):
  1. r70 Adj EBITDA -> REPORTED HEADLINE tie: locate the EBITDA base ('EBITDA' row above the headline)
     + the adjustment span (rows between base and headline) of the company's Canalyst reconciliation,
     and rebuild HIST r70 = r66(EBITDA base) + r67(full adjustments) = reported headline. Forecast
     rows keep the OI-up forward build (no one-time items).
  2. DPS chain: hist r255 = Canalyst 'Dividend Per Share'; r145=r255, r146=r145*shares, r147=payout/AdjNI;
     forecast r146 = -(dividend_model_row), r145=r146/shares; annual r145/r146 = SUM(quarters).

Headline row = CONFIG.build.adj_ebitda_canalyst_headline_row if declared, else the consensus-paired
'Adjusted/Non-GAAP EBITDA' row auto-detected in Pasted_financials.

USAGE: THREE_STMT_ALLOW_REBUILD is NOT needed (this is in-place, not a rebuild). But DO NOT run on a
maintained model without Sid's authorization — it changes r70's basis (valuation). Excel COM only;
registered in the allowlist.  Run: python _remediate_nongaap_dps_inplace.py <TICKER>
"""
import importlib
import re
import sys
from pathlib import Path

import win32com.client as win32
import pythoncom

REPO = Path(__file__).resolve().parent


def _col(idx):
    s = ""
    while idx > 0:
        idx, r = divmod(idx - 1, 26)
        s = chr(65 + r) + s
    return s


def _load_cfg(ticker):
    if str(REPO / 'config_examples') not in sys.path:
        sys.path.insert(0, str(REPO / 'config_examples'))
    return importlib.import_module(f'{ticker.lower()}_config').CONFIG


_EXCL = ('margin', 'consensus', '%', 'per share', 'eps', 'pre-acquisition', 'further', 'normalized',
         'excl', 'bridge', 'growth', 'ltm', '/', ' x', 'no adjustments', 'previous period')


def _find_headline_row(ws_pf, declared):
    """Declared row wins; else the consensus-paired 'Adjusted/Non-GAAP EBITDA' $-row."""
    maxr = ws_pf.UsedRange.Row + ws_pf.UsedRange.Rows.Count - 1
    if declared:
        return int(declared)
    labels = {r: str(ws_pf.Cells(r, 1).Value).lower().strip()
              for r in range(1, maxr + 1) if isinstance(ws_pf.Cells(r, 1).Value, str)}
    cands = [r for r, s in labels.items()
             if s in ('adjusted ebitda', 'non-gaap ebitda', 'non gaap ebitda') and not any(t in s for t in _EXCL)]
    consensus = {s.replace('consensus estimates - ', '') for s in labels.values() if s.startswith('consensus estimates - ')}
    paired = [r for r in cands if labels[r] in consensus]
    return (paired or cands or [None])[0]


def main(ticker):
    T = ticker.upper()
    cfg = _load_cfg(T)
    path = str(cfg.identity.output_path)
    declared = int(getattr(getattr(cfg, 'build', None), 'adj_ebitda_canalyst_headline_row', 0) or 0)
    div_row = int(getattr(getattr(cfg, 'build', None), 'dividend_model_row', 0) or 0)

    pythoncom.CoInitialize()
    xl = win32.DispatchEx("Excel.Application")
    xl.Visible = False; xl.DisplayAlerts = False; xl.AskToUpdateLinks = False
    wb = xl.Workbooks.Open(path, UpdateLinks=0)
    try:
        m = wb.Worksheets("Model"); pf = wb.Worksheets("Pasted_financials")
        # ---- column maps from labels: Model r3 <-> Pasted r5; r2 dates flag hist/forecast/annual ----
        pcol = {}
        pmax = pf.UsedRange.Row + pf.UsedRange.Rows.Count - 1
        pcmax = pf.UsedRange.Column + pf.UsedRange.Columns.Count - 1
        for c in range(2, pcmax + 1):
            v = pf.Cells(5, c).Value
            if isinstance(v, str) and v.strip():
                pcol.setdefault(v.strip(), c)
        hist_q, fcst_q, annual = [], [], []     # model cols
        for c in range(6, 75):
            lbl = m.Cells(3, c).Value
            if not isinstance(lbl, str) or not lbl.strip():
                continue
            lbl = lbl.strip()
            d2 = m.Cells(2, c).Value
            is_annual = lbl.startswith('FY') and len(lbl) <= 7
            if is_annual:
                annual.append((c, lbl)); continue
            if lbl.endswith('E'):
                fcst_q.append(c)
            elif lbl in pcol:
                hist_q.append((c, pcol[lbl]))    # (model col, pasted col)
        # annual quarter ranges: contiguous model quarter cols whose FY matches (use r70 SUM if present)
        def _annual_qrange(ac):
            f = m.Cells(70, ac).Formula
            mm = re.search(r"SUM\(([A-Z]+)\d+:([A-Z]+)\d+\)", f or "")
            return (mm.group(1), mm.group(2)) if mm else None

        # ---- (1) r70 reported-headline tie ----
        hr = _find_headline_row(pf, declared)
        tie_done = False
        if hr:
            base = None
            for r in range(hr - 1, max(hr - 25, 1), -1):
                v = pf.Cells(r, 1).Value
                if isinstance(v, str) and v.lower().strip() == 'ebitda':
                    base = r; break
            if base and base + 1 < hr:
                # Transparent bridge: r66=EBITDA base, r67=full adjustment span, r70=r66+r67.
                m.Range("A66").Value = "  Reported EBITDA (base)"
                m.Range("A67").Value = "  Reported non-GAAP adjustments"
                m.Range("A68").Value = None; m.Range("A69").Value = None
                for mc, pc in hist_q:
                    c, pcl = _col(mc), _col(pc)
                    m.Range(f"{c}66").Formula = f"=N(Pasted_financials!{pcl}{base})"
                    adj = "+".join(f"N(Pasted_financials!{pcl}{r})" for r in range(base + 1, hr))
                    m.Range(f"{c}67").Formula = f"={adj}"
                    m.Range(f"{c}70").Formula = f"={c}66+{c}67"
                    m.Range(f"{c}68").Value = None; m.Range(f"{c}69").Value = None
                tie_done = True
                print(f"  r70 tie (bridge): EBITDA r{base} + adj r{base+1}:r{hr-1} = headline r{hr} ({len(hist_q)} hist qtrs)")
            else:
                # Fallback: the reconciliation block isn't contiguous-locatable (layout varies by
                # ticker, e.g. NVDA Non-GAAP EBITDA r400) — tie hist r70 DIRECTLY to the reported
                # headline row. Still satisfies "r70 = reported headline"; the base/span bridge can be
                # shown later by declaring it in config. r66/r67 are zeroed+relabelled to avoid orphans.
                m.Range("A66").Value = "  Reported Adj EBITDA (direct tie to headline)"
                m.Range("A67").Value = None
                m.Range("A68").Value = None; m.Range("A69").Value = None
                for mc, pc in hist_q:
                    c, pcl = _col(mc), _col(pc)
                    m.Range(f"{c}70").Formula = f"=N(Pasted_financials!{pcl}{hr})"
                    m.Range(f"{c}66").Value = None; m.Range(f"{c}67").Value = None
                    m.Range(f"{c}68").Value = None; m.Range(f"{c}69").Value = None
                tie_done = True
                print(f"  r70 tie (direct): hist r70 = reported headline r{hr} ({len(hist_q)} hist qtrs); "
                      f"no contiguous EBITDA base found for the bridge.")
            if tie_done:
                # ANNUAL r70 = reported annual headline (ties the reported annual exactly; covers both
                # branches incl. tickers whose annual r70 is its own OI-up formula, not SUM-of-quarters).
                n_ann = 0
                for ac, albl in annual:
                    apc = pcol.get(albl)
                    if apc:
                        m.Range(f"{_col(ac)}70").Formula = f"=N(Pasted_financials!{_col(apc)}{hr})"
                        n_ann += 1
                print(f"    annual r70 -> reported headline r{hr} ({n_ann} annual cols)")

        # ---- (2) DPS chain ----
        dps_pf = None
        for r in range(1, pmax + 1):
            v = pf.Cells(r, 1).Value
            if isinstance(v, str) and v.lower().strip() == 'dividend per share':
                if any(isinstance(pf.Cells(r, c).Value, (int, float)) for c in range(2, pcmax + 1)):
                    dps_pf = r; break
        dps_done = False
        if dps_pf and any(isinstance(pf.Cells(dps_pf, pc).Value, (int, float)) and abs(pf.Cells(dps_pf, pc).Value) > 1e-9 for _mc, pc in hist_q):
            for mc, pc in hist_q:
                c, pcl = _col(mc), _col(pc)
                m.Range(f"{c}255").Formula = f"=N(Pasted_financials!{pcl}{dps_pf})"
                m.Range(f"{c}145").Formula = f"={c}255"
                m.Range(f"{c}146").Formula = f"={c}145*{c}140"
                m.Range(f"{c}147").Formula = f"=IFERROR({c}146/{c}125,0)"
            for mc in fcst_q:
                c = _col(mc)
                if div_row:
                    m.Range(f"{c}146").Formula = f"=-{c}{div_row}"
                    m.Range(f"{c}147").Formula = f"=IFERROR({c}146/{c}125,0)"
                    m.Range(f"{c}145").Formula = f"=IFERROR({c}146/{c}140,0)"
                else:
                    m.Range(f"{c}145").Formula = f"={_col(mc-1)}145"
            for ac, _lbl in annual:
                rng = _annual_qrange(ac)
                if rng:
                    c = _col(ac)
                    m.Range(f"{c}145").Formula = f"=SUM({rng[0]}145:{rng[1]}145)"
                    m.Range(f"{c}146").Formula = f"=SUM({rng[0]}146:{rng[1]}146)"
            dps_done = True
            print(f"  DPS: hist<-Pasted r{dps_pf}; forecast<-{'r'+str(div_row) if div_row else 'flat'}; annual=SUM")

        if not (tie_done or dps_done):
            print("  nothing to remediate (no headline EBITDA reconciliation and/or non-payer)")
        wb.Application.CalculateFull()
        wb.Save()
        print(f"  saved {Path(path).name}  (r70_tie={tie_done}, dps={dps_done})")
        wb.Close(SaveChanges=False); wb = None
    finally:
        try:
            if wb is not None:
                wb.Close(SaveChanges=False)
        except Exception:
            pass
        xl.Quit(); del xl; pythoncom.CoUninitialize()
    print("done")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python _remediate_nongaap_dps_inplace.py <TICKER>"); sys.exit(2)
    sys.exit(main(sys.argv[1]))

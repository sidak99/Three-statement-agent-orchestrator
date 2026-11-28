"""audit_net_debt_linkage.py — generalizable balance-sheet DEBT / net-debt linkage check.

Sid 2026-06-25 (LIME): a maintained model can carry real reported debt that the net-debt formula
NEVER SEES, because the debt was mapped into a NON-debt liability row. LIME mapped its term loan +
2021 Notes ($797M) into r281 "Deferred tax liability" and its 2020 Notes ($210M) into r283 "Other
liabilities", leaving r278 (Short-term debt) = r280 (Long-term debt) = 0. The net-debt formula
(r226 = r280 + r278 - r259) therefore reported ~$1.0bn of debt as ZERO -> net debt understated,
equity value overstated. BS Check still tied to 0 (the mis-mapped liability balances), and the DCF
read net cash, so nothing flagged it. This is the mechanical guard.

CHECK (at the LAST REPORTED / hist column, where the company's actual balance-sheet debt must live):
  L1  SOURCE debt = sum of Pasted_financials liability rows whose LABEL is a debt instrument
      (term loan / notes / convertible / borrowings / senior notes / credit facility / revolver /
       debentures / loans payable). Exclude operating-lease liabilities (not financial debt unless
       finance leases). If SOURCE debt > MATERIALITY and the model's mapped debt (r278+r280) is
       far below it -> FAIL: debt is mis-mapped to a non-debt row; net-debt is blind to it.
  L2  MISLABEL scan: any model liability row (r275-283) carrying a value that TIES a Pasted debt
      instrument (within tol) while its own label is NOT a debt label -> FAIL (mislabeled debt,
      e.g. LIME's "Deferred tax liability" = term loan + 2021 Notes).
  L3  Net-debt FORMULA integrity: r226 must equal (r280 + r278 - r259) at the checked col.

NOTE on post-recap / debt-free FORECASTS: the check runs at the LAST HIST col (reported actuals),
NOT the forecast — a legitimately debt-free forecast (e.g. LIME post-IPO recap) is fine; the point
is that the REPORTED historical debt must be correctly mapped into the debt rows.

USAGE: python audit_net_debt_linkage.py <TICKER>     (exit 0 PASS / 1 FAIL / 2 infra)
       python audit_net_debt_linkage.py --selftest
"""
from __future__ import annotations
import sys, re
from pathlib import Path

REPO = Path(__file__).resolve().parent
MATERIALITY = 25.0   # $M — below this, ignore (immaterial debt)
TOL_FRAC = 0.05      # 5% relative tolerance for "mapped reflects source"

# Pasted-financials liability LABELS that are financial debt (net-debt numerator)
_DEBT_RE = re.compile(r"\b(term loan|notes?|convertible|borrowing|senior notes|credit facility|"
                      r"revolver|revolving|debenture|loans? payable|long.?term debt|short.?term debt|"
                      r"current portion of (?:long.?term )?debt|finance lease)\b", re.I)
# labels that LOOK debt-ish but are NOT financial debt -> exclude
_NOT_DEBT_RE = re.compile(r"operating lease|deferred|accrued|payable to|trade|tax|contract|"
                          r"warrant|preferred|redeemable", re.I)
# model liability rows + the canonical mapping
ST_DEBT_ROW, LT_DEBT_ROW, CASH_ROW, NETDEBT_ROW = 278, 280, 259, 226
LIAB_ROWS = range(275, 284)   # the model's liability block
# model liability-row labels that are legitimately NOT debt (so a debt-valued one here = mislabel)
_DEBT_LABEL_RE = re.compile(r"debt|borrow|notes?|loan|convertible|finance lease", re.I)


def _num(x):
    return float(x) if isinstance(x, (int, float)) else 0.0


def _last_hist_col(mo):
    """Rightmost quarterly hist col (period label without trailing 'E')."""
    import openpyxl  # noqa
    best = None
    for c in range(11, 70):
        # row-3 label is a live formula; use the computed value sheet instead (caller passes data_only)
        pass
    return best


def assess(ticker: str) -> dict:
    import openpyxl
    mp = REPO.parent.parent / "Finance" / ticker.upper() / "Models"
    cands = [p for p in mp.glob(f"{ticker.upper()}_Model*.xlsx")
             if "_rebuild_backup" not in str(p) and "archive" not in str(p)] if mp.exists() else []
    if not cands:
        return {"status": "INFRA", "exit": 2, "detail": f"no model workbook for {ticker}"}
    wb = cands[0]
    dv = openpyxl.load_workbook(wb, data_only=True)
    m = dv["Model"]
    if "Pasted_financials" not in dv.sheetnames:
        return {"status": "INFRA", "exit": 2, "detail": "no Pasted_financials tab"}
    pf = dv["Pasted_financials"]

    # --- find the last reported (hist) col on Model: rightmost col whose row-3 value lacks 'E' ---
    hist_col = None
    for c in range(11, 70):
        v = m.cell(3, c).value
        if isinstance(v, str) and re.match(r"(Q\d|H\d)[- ]?\d{2,4}$", v.strip()) and not v.strip().endswith("E"):
            hist_col = c
    # fallback: rightmost col with any non-'E' Q/H label
    if hist_col is None:
        for c in range(11, 70):
            v = m.cell(3, c).value
            if isinstance(v, str) and v.strip() and not v.strip().endswith("E") and re.search(r"\d", v):
                hist_col = c

    # --- find the Pasted hist col matching the model's last hist period (same label) ---
    model_period = str(m.cell(3, hist_col).value).strip() if hist_col else None
    pf_col = None
    if model_period:
        for c in range(2, pf.max_column + 1):
            if str(pf.cell(5, c).value).strip() == model_period:
                pf_col = c
                break
    if pf_col is None:  # fallback: rightmost populated Pasted col
        for c in range(2, pf.max_column + 1):
            if pf.cell(5, c).value:
                pf_col = c

    # --- L1: sum SOURCE debt from the Pasted BALANCE-SHEET liabilities block ONLY ---
    # (restrict to rows between "Total Assets" and the equity section, so IS/CF lines that mention
    #  debt — interest expense, FV-of-notes loss, "amount drawn from facility", D&A — are excluded.)
    def _find(patt, lo=1, hi=None, last=False):
        hi = hi or (pf.max_row + 1); hit = None
        for r in range(lo, hi):
            lab = str(pf.cell(r, 1).value or pf.cell(r, 2).value or "")
            if re.search(patt, lab, re.I):
                hit = r
                if not last:
                    break
        return hit
    bs_start = _find(r"total\s+assets", last=True)
    bs_end = (_find(r"total.*equity|convertible preferred|stockholders.{0,3}equity|shareholders.{0,3}equity|total liabilities and",
                    lo=(bs_start or 0) + 1) if bs_start else None)
    if not (bs_start and bs_end and bs_end > bs_start):
        return {"status": "INFRA", "exit": 2,
                "detail": "could not locate the balance-sheet liabilities block in Pasted_financials"}
    source_debt = 0.0
    source_items = []
    for r in range(bs_start + 1, bs_end):
        lab = str(pf.cell(r, 1).value or pf.cell(r, 2).value or "").strip()
        if not lab:
            continue
        if _DEBT_RE.search(lab) and not _NOT_DEBT_RE.search(lab):
            v = _num(pf.cell(r, pf_col).value) if pf_col else 0.0
            if abs(v) >= 1.0:
                source_debt += v
                source_items.append((lab, round(v, 1)))

    mapped_debt = _num(m.cell(ST_DEBT_ROW, hist_col).value) + _num(m.cell(LT_DEBT_ROW, hist_col).value)

    fails, notes = [], []
    notes.append(f"hist col={model_period}; source debt ${source_debt:.1f}M ({', '.join(f'{l}:{v}' for l,v in source_items) or 'none'}); "
                 f"mapped r278+r280=${mapped_debt:.1f}M")

    # L1: material source debt not reflected in the debt rows
    if source_debt >= MATERIALITY and mapped_debt < source_debt * (1 - TOL_FRAC) - 1.0:
        fails.append(f"[L1] reported debt ${source_debt:.1f}M but model ST+LT debt (r278+r280) = "
                     f"${mapped_debt:.1f}M — debt is MIS-MAPPED to a non-debt row; net-debt is blind to it.")

    # L2: a model liability row carrying a debt-instrument value under a non-debt label (mislabel).
    # GUARD (2026-06-26, VC): only scan when debt is UNDER-MAPPED (same condition as L1) — L2 exists to
    # LOCATE debt missing from r278/r280; if all reported debt is already mapped there (mapped_debt >=
    # source_debt within tol), a liability row whose VALUE merely coincides (within 5%) with a debt
    # instrument is NOT hidden debt (VC false positive: r283 employee-benefits+other $282M vs LT debt
    # $279M). LIME's real mis-mapped-debt case still fires (its mapped_debt < source_debt -> L1+L2 both run).
    if source_debt >= MATERIALITY and mapped_debt < source_debt * (1 - TOL_FRAC) - 1.0:
        src_vals = [v for _, v in source_items]
        for r in LIAB_ROWS:
            if r in (ST_DEBT_ROW, LT_DEBT_ROW):
                continue  # the debt rows are SUPPOSED to hold debt — don't flag them as mislabeled
            lab = str(m.cell(r, 2).value or "").strip()
            val = _num(m.cell(r, hist_col).value)
            if val < MATERIALITY:
                # also check the forecast (the flat-rolled phantom shows there even if hist BS is blank)
                fc = None
                for c in range(hist_col + 1, 70):
                    vv = m.cell(r, c).value
                    if isinstance(vv, (int, float)) and abs(vv) >= MATERIALITY:
                        fc = vv; break
                val = max(val, _num(fc))
            if val >= MATERIALITY and not _DEBT_LABEL_RE.search(lab):
                # does this row's value tie a debt instrument or sum of them?
                ties = any(abs(val - sv) <= max(1.0, abs(sv) * TOL_FRAC) for sv in src_vals) or \
                       abs(val - sum(v for _, v in source_items if v > 0)) <= max(2.0, source_debt * TOL_FRAC)
                if ties:
                    fails.append(f"[L2] model r{r} '{lab}' = ${val:.1f}M ties a reported DEBT instrument "
                                 f"but its label is not a debt label — mislabeled debt.")

    # L3: net-debt formula integrity — but HONOR a documented bookings-platform override
    # (config.dcf.net_debt_excludes_deferred_rev_current => r226 is intentionally non-standard, e.g. RBLX).
    nd_override = False
    try:
        import importlib
        sys.path.insert(0, str(REPO / "config_examples"))
        _cfg = importlib.import_module(f"{ticker.lower()}_config").CONFIG
        nd_override = bool(getattr(getattr(_cfg, "dcf", None), "net_debt_excludes_deferred_rev_current", False))
    except Exception:
        pass
    if nd_override:
        notes.append("L3 skipped — config declares net_debt_excludes_deferred_rev_current (documented non-standard net-debt).")
    else:
        chk_col = None
        for c in range(11, 70):
            if isinstance(m.cell(NETDEBT_ROW, c).value, (int, float)) and abs(_num(m.cell(NETDEBT_ROW, c).value)) > 0:
                chk_col = c
        if chk_col:
            nd = _num(m.cell(NETDEBT_ROW, chk_col).value)
            recompute = _num(m.cell(LT_DEBT_ROW, chk_col).value) + _num(m.cell(ST_DEBT_ROW, chk_col).value) - _num(m.cell(CASH_ROW, chk_col).value)
            if abs(nd - recompute) > max(1.0, abs(recompute) * 0.02):
                fails.append(f"[L3] net-debt r{NETDEBT_ROW} ({nd:.1f}) != r280+r278-r259 ({recompute:.1f}) — formula integrity.")

    if fails:
        return {"status": "FAIL", "exit": 1, "detail": " ".join(notes) + " || " + " ".join(fails)}
    return {"status": "PASS", "exit": 0, "detail": " ".join(notes) + " — debt correctly mapped into ST/LT debt rows (or legitimately debt-free)."}


def _selftest() -> int:
    print("  (selftest: this audit reads live workbooks; run against real tickers — e.g. LIME (expect FAIL), GIL (expect PASS).)")
    return 0


def main():
    if "--selftest" in sys.argv:
        return _selftest()
    if len(sys.argv) < 2:
        print("usage: audit_net_debt_linkage.py <TICKER>"); return 2
    r = assess(sys.argv[1])
    icon = {"PASS": "[OK]", "FAIL": "[!!]", "INFRA": "[??]"}.get(r["status"], "[?]")
    print(f"{icon} {sys.argv[1].upper()} net-debt linkage: {r['status']}\n    {r['detail']}")
    return r["exit"]


if __name__ == "__main__":
    sys.exit(main())

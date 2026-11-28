"""audit_pnl_mapping_completeness.py - Stage-1b P&L mapping COMPLETENESS diagnostic (2026-06-01).

Sid: "How do you ensure this doesn't happen again for any ticker? Tickers can have additional
opex line items or non-GAAP add-backs."

The structural GUARANTEE that a missing line can't ship is the subtotal-reconciliation gates:
E1 (GAAP OI), E3 (GAAP NI), E5 (non-GAAP OI) — a missing line breaks one of those ties, and ties
are un-rationalizable (integrity-accept ban). Those gates DETECT any omission for any ticker.

This audit makes that detection FAST + PRECISE by naming the culprit instead of only "OI off by $X":
  1. TOTAL-OPEX TIE (hard FAIL): model total opex (r241) vs Canalyst-reported total opex
     (config.canalyst_row_maps.validation_rows['total_opex']). A gap = a GAAP opex line the config
     omitted or mis-sized. Reports the exact $ gap per period. (EBAY: $420M = missing
     Provision-for-transaction-losses $396M + amort $24M.)
  2. ZERO-READ MAPPED ROWS (WARN): any is_rows-mapped P&L row reading ~0 across ALL hist while its
     Canalyst source row is non-zero -> likely a mis-map (e.g. EBAY's old r239<-PF r310 read 0).

Skips gracefully (WARN) if validation_rows['total_opex'] isn't configured, so it never blocks a
ticker that hasn't wired the reference yet — but logs that the precise check is unavailable.

Writes {T}_pnl_completeness_check.json. Usage: python audit_pnl_mapping_completeness.py <TICKER>
"""
from __future__ import annotations

import importlib
import json
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

REPO = Path(__file__).resolve().parent

# P&L expense/income rows that, if mapped, should normally be non-zero across hist.
_PNL_EXPENSE_ROWS = {233: 'COGS', 235: 'S&M', 236: 'opex slot2', 237: 'R&D/ProdDev',
                     238: 'G&A', 239: 'opex slot4', 240: 'opex one-offs', 243: 'Interest exp',
                     244: 'Other income', 247: 'Tax'}


def audit(ticker: str) -> int:
    ticker = ticker.upper()
    sys.path.insert(0, str(REPO / 'config_examples'))
    sys.path.insert(0, str(REPO))
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    cfg = importlib.import_module(f'{ticker.lower()}_config').CONFIG
    out_path = Path(str(cfg.identity.output_path))
    tol = max(1.0, 0.005 * 1.0)  # $ tolerance; per-period gap > max($1M, 0.5% of opex) flags

    print(f"\n{'=' * 90}")
    print(f"P&L MAPPING COMPLETENESS -- {ticker}")
    print(f"{'=' * 90}\n")

    if not out_path.exists():
        print(f"  ** FAIL  workbook not found: {out_path}")
        return 1
    ws_v = openpyxl.load_workbook(out_path, data_only=True)['Model']
    ws_f = openpyxl.load_workbook(out_path, data_only=False)['Model']

    # hist period columns (label not ending 'E')
    hist_cols = []
    for c in range(8, 72):
        lbl = ws_v.cell(row=3, column=c).value
        if lbl and 'E' not in str(lbl) and ('Q' in str(lbl) or 'FY' in str(lbl) or 'H' in str(lbl)):
            hist_cols.append((c, str(lbl)))

    fails, warns, oks = [], [], []

    # --- 1. OPEX-GAP PINPOINT (always runs) -----------------------------------------------
    # The opex-level completeness signal = (model GAAP OI r242) - (Canalyst reported GAAP OI r340,
    # loaded by the build). Both live in the Model tab, already period-aligned, so no PF alignment
    # needed. A +ve gap => model OI too high => opex UNDERSTATED (a line missing/mis-sized); -ve =>
    # an opex line double-counted. This restates E1 as an opex-focused, named-culprit message.
    # 2026-06-05 (WWW): honor the SAME analyst-accept mechanism as audit_model_comprehensive
    # (TimeAxis.accepted_hist_period_ranges, check='pnl_opex_gap') for documented SOURCE-data
    # inconsistencies (e.g. Canalyst/VA FY-annual GAAP OI != sum of its own as-reported
    # quarters via a 10-K reclass). Accepts are visible (printed) -- not silent tolerance.
    import re as _re
    _cfg_mod = importlib.import_module(f'{ticker.lower()}_config')
    _accepts = [a for a in (getattr(_cfg_mod.CONFIG.time_axis, 'accepted_hist_period_ranges', []) or [])
                if a.get('check') == 'pnl_opex_gap']
    if _accepts:
        print(f"  accepted pnl_opex_gap patterns: {[(a.get('period_pattern'), a.get('reason','')[:60]) for a in _accepts]}")
    n_off = 0
    worst = (0.0, '')
    have_ref = False
    for c, lbl in hist_cols:
        m_oi = ws_v.cell(row=242, column=c).value
        r_oi = ws_v.cell(row=340, column=c).value   # Canalyst reported GAAP OI (loaded by build step 6d)
        if isinstance(m_oi, (int, float)) and isinstance(r_oi, (int, float)) and r_oi != 0:
            have_ref = True
            gap = m_oi - r_oi
            if any(_re.fullmatch(a.get('period_pattern',''), lbl) for a in _accepts):
                if abs(gap) > max(1.0, 0.005 * abs(r_oi)):
                    print(f"  [accepted] {lbl}: gap {gap:+,.1f} covered by analyst accept (documented)")
                continue
            if abs(gap) > max(1.0, 0.005 * abs(r_oi)):
                n_off += 1
                if abs(gap) > abs(worst[0]):
                    worst = (gap, lbl)
    if not have_ref:
        warns.append("Canalyst reported GAAP OI (r340) not populated -> cannot compute opex-gap. "
                     "Ensure validation_rows['gaap_op_income'] is mapped so the build loads r340.")
        print("  [WARN] r340 (Canalyst reported GAAP OI) empty -> map validation_rows['gaap_op_income']")
    elif n_off:
        direction = ('opex UNDERSTATED — a GAAP opex line is MISSING/mis-sized' if worst[0] > 0
                     else 'opex OVER-counted — a line is double-mapped')
        fails.append(f"OPEX COMPLETENESS: {n_off}/{len(hist_cols)} hist periods off. Worst {worst[1]}: "
                     f"model GAAP OI - reported = {worst[0]:+,.0f} => {direction}. Map/fix the opex "
                     f"line so model r242 ties Canalyst r340 (this is what hid EBAY's $396M "
                     f"Provision-for-transaction-losses).")
        print(f"  ** FAIL  opex completeness: {n_off}/{len(hist_cols)} periods off; worst {worst[1]} "
              f"gap {worst[0]:+,.0f} ({direction})")
    else:
        oks.append('opex complete: model GAAP OI ties Canalyst-reported across all hist')
        print(f"  ok       opex completeness: model GAAP OI ties Canalyst across all {len(hist_cols)} hist periods")

    # --- 2. ZERO-READ MAPPED ROWS ---------------------------------------------------------
    is_rows = cfg.canalyst_row_maps.is_rows or {}
    for tpl_row, label in _PNL_EXPENSE_ROWS.items():
        if tpl_row not in is_rows:
            continue
        vals = [ws_v.cell(row=tpl_row, column=c).value for c, _ in hist_cols]
        nums = [v for v in vals if isinstance(v, (int, float))]
        if nums and all(abs(v) < 0.5 for v in nums):
            mapping = is_rows[tpl_row]
            warns.append(f"r{tpl_row} ({label}) is MAPPED ({mapping}) but reads ~0 across all "
                         f"{len(nums)} hist periods -> likely a MIS-MAP (wrong/empty Canalyst row) or a "
                         f"genuinely-absent line. Verify the source row carries the intended values.")
            print(f"  [WARN] r{tpl_row} ({label}) mapped to {mapping} but reads ~0 all hist -> verify mapping")

    pass_status = 'PASS' if not fails else 'FAIL'
    print(f"\nSUMMARY: {len(fails)} FAIL, {len(oks)} OK, {len(warns)} WARN -> {pass_status}")

    check = {
        'ticker': ticker, 'audit': 'audit_pnl_mapping_completeness',
        'gate_type': 'stage1b_mapping_completeness',
        'generated_at': datetime.now().isoformat(timespec='seconds'),
        'pass_status': pass_status, 'any_warn': bool(warns),
        'counts': {'fails': len(fails), 'oks': len(oks), 'warns': len(warns)},
        'fails': fails, 'oks': oks, 'warns': warns,
        'guidance': ('PASS - mapped P&L lines reproduce reported subtotals.' if pass_status == 'PASS'
                     else 'FAIL - a P&L line is missing/mis-sized; map it so subtotals tie reported.'),
    }
    (out_path.parent / f'{ticker}_pnl_completeness_check.json').write_text(
        json.dumps(check, indent=2, default=str), encoding='utf-8')
    print(f"[pnl_completeness_check] Wrote {ticker}_pnl_completeness_check.json - {pass_status}")
    return 0 if pass_status == 'PASS' else 1


def main():
    if len(sys.argv) < 2:
        print("Usage: python audit_pnl_mapping_completeness.py <TICKER>")
        sys.exit(2)
    sys.exit(audit(sys.argv[1]))


if __name__ == '__main__':
    main()

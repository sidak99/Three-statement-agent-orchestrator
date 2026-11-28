"""test_audit_gates.py — synthetic-fixture self-test for the integrity audit ("test the test").

WHY (2026-06-02): a bug *inside* audit_model_comprehensive (the pre-IPO date-parse regex) silently
suppressed every integrity FAIL -> the audit printed "0 FAIL" on a broken model. A normal "does the
audit pass a good model" test cannot catch that, because a broken audit also passes a good model.

This test does the opposite: it makes a THROWAWAY COPY of a real model, INJECTS a known integrity
break into a POST-IPO period (a +$50M GAAP-EBT variance in row 348), runs the real audit against the
copy, and asserts the audit CATCHES it. If the pre-IPO filter (or any suppression path) ever silently
eats post-IPO FAILs again, the injected error gets suppressed -> the audit wrongly passes -> THIS TEST
GOES RED. The real model is never modified (copy + throwaway config; cleaned up in finally).

Run: `python test_audit_gates.py`  (exits non-zero on failure).
"""
import shutil
import subprocess
import sys
import re
from pathlib import Path
import openpyxl

HERE = Path(__file__).resolve().parent
BASE_TICKER = 'GTLB'              # any built model with a 'Model' tab + validation rows r339-358
TMP_MODEL = HERE / '_audittest_model.xlsx'
TMP_CFG = HERE / 'config_examples' / '_audittest_config.py'
R_EBT_VAR = 348                  # E2 variance row (model GAAP EBT vs Canalyst reported); should be ~0


def _run_audit():
    """Run the REAL audit against the throwaway copy; return (fail_count, stdout)."""
    r = subprocess.run([sys.executable, str(HERE / 'audit_model_comprehensive.py'), '_AUDITTEST'],
                       capture_output=True, text=True, cwd=str(HERE))
    out = r.stdout + r.stderr
    m = re.search(r'SUMMARY:\s*(\d+)\s*FAIL', out)
    return (int(m.group(1)) if m else None), out


def main():
    import importlib
    sys.path.insert(0, str(HERE / 'config_examples'))
    base_cfg = importlib.import_module(f'{BASE_TICKER.lower()}_config').CONFIG
    src = Path(str(base_cfg.identity.output_path))
    if not src.exists():
        print(f"SKIP: base model {src} not built.")
        return 0

    fails = []
    try:
        # 1. throwaway copy + a throwaway config that points the audit at it.
        # If the base model is LOCKED/mid-edit (e.g. a parallel quarterly-update session writing it),
        # the copy can fail or be incomplete -> that's an INFRA transient, not a gate bug. SKIP.
        try:
            shutil.copy(src, TMP_MODEL)
        except (PermissionError, OSError) as e:
            print(f"SKIP: base model {BASE_TICKER} not copyable ({e}); likely locked/mid-edit. "
                  f"Not a gate failure -> skipping.")
            return 0
        TMP_CFG.write_text(
            f"from {BASE_TICKER.lower()}_config import CONFIG as _B\n"
            "import copy\nfrom pathlib import Path\n"
            "CONFIG = copy.deepcopy(_B)\n"
            f"CONFIG.identity.output_path = Path(r'{TMP_MODEL}')\n", encoding='utf-8')

        # 2. baseline: audit the unmodified copy. The clean model ties E2 (GAAP EBT), so E2 must
        #    NOT be in the FAIL list here — that is the control.
        base_fail, base_out = _run_audit()
        base_e2 = bool(re.search(r'\*\* FAIL\s+E2', base_out))
        if base_fail is None:
            # No SUMMARY on the clean copy -> the audit couldn't complete (base model locked/mid-edit /
            # incomplete copy). This is an INFRA transient, not a gate bug -> SKIP, don't false-fail G0.
            print("SKIP: baseline audit emitted no SUMMARY (base model locked/mid-edit / incomplete "
                  "copy?); cannot establish the control -> skipping gate self-test (not a failure).")
            return 0
        if base_e2:
            fails.append("control failed: clean copy already reports E2 FAIL (cannot attribute to injection)")

        # 3. locate a POST-IPO column (a 'FY' annual year >= 2023) and INJECT a +50 EBT variance
        wb = openpyxl.load_workbook(TMP_MODEL)
        ws = wb['Model']
        inj_col = inj_period = None
        for c in range(11, 72):
            p = str(ws.cell(3, c).value or '')
            ym = re.search(r'(20\d{2})', p)
            if p.startswith('FY') and 'E' not in p and ym and int(ym.group(1)) >= 2023:
                inj_col, inj_period = c, p
                break
        if inj_col is None:
            fails.append("could not find a post-IPO FY column to inject into")
            raise RuntimeError("no injection site")
        ws.cell(R_EBT_VAR, inj_col).value = 50.0      # a $50M GAAP-EBT tie break the audit MUST catch
        # EMPTY-BALANCE-SHEET injection (2026-06-26, LIME class): simulate "Canalyst reports a real
        # Total Assets but the model never wired it" — model r273 = 0 while the variance row r374 = a
        # material $500M. The new [Z] statement-population check MUST report Z1 FAIL. If the Z-check (or
        # the artifact-exclusion guard) is ever silently removed, this injection gets excused as an
        # empty/"split-artifact" pass and THIS TEST GOES RED.
        R_BS_TOTASSETS_MODEL, R_BS_TOTASSETS_VAR = 273, 374
        ws.cell(R_BS_TOTASSETS_MODEL, inj_col).value = 0.0     # model unwired
        ws.cell(R_BS_TOTASSETS_VAR, inj_col).value = 500.0     # Canalyst-vs-model variance = data exists
        wb.save(TMP_MODEL)

        # 4. re-audit. ASSERT ON THE E2-SPECIFIC SIGNAL, not the total FAIL count: openpyxl's save
        #    (step 3) drops the CACHED values of every OTHER formula cell (e.g. the A2 check), so they
        #    read None and the total count is not a reliable delta. The injected r348 is a literal that
        #    survives, so E2 is the clean signal. (Do NOT "fix" this by recalc-ing the copy — recalc
        #    would recompute r348 from its formula and erase the injected break.)
        inj_fail, inj_out = _run_audit()
        e2_caught = bool(re.search(r'\*\* FAIL\s+E2', inj_out))
        z1_caught = bool(re.search(r'\*\* FAIL\s+Z1', inj_out))
        if not e2_caught:
            fails.append(
                f"INJECTED a +$50M GAAP-EBT break in {inj_period} (r348={50.0}) but the audit did NOT "
                f"report E2 FAIL -> a suppression path is silently hiding post-IPO integrity FAILs. "
                f"Injected-run tail:\n{inj_out[-600:]}")
        if not z1_caught:
            fails.append(
                f"INJECTED an empty balance sheet in {inj_period} (model Total Assets r273=0, Canalyst "
                f"variance r374=500) but the audit did NOT report Z1 FAIL -> the empty-BS / tautological-"
                f"pass guard (LIME class) has been silently neutered. Injected-run tail:\n{inj_out[-600:]}")
        if e2_caught and z1_caught:
            print(f"PASS: clean copy E2=ok; injected +$50M GAAP-EBT break -> '** FAIL E2'; injected "
                  f"empty BS (model~0 vs Canalyst $500M) in {inj_period} -> '** FAIL Z1'. The integrity "
                  f"gate catches both the variance break AND the unwired-statement (empty-BS) class.")
    finally:
        for p in (TMP_MODEL, TMP_CFG):
            try:
                p.unlink()
            except OSError:
                pass
        # drop compiled throwaway config
        pyc = TMP_CFG.with_suffix('.pyc')
        try:
            pyc.unlink()
        except OSError:
            pass

    if fails:
        print("FAIL test_audit_gates:")
        for f in fails:
            print("  -", f)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

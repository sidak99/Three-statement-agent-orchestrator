"""ONON hist variance probe - compare displayed/data Model rows vs Canalyst reported."""
from openpyxl import load_workbook
from pathlib import Path

wb_m = load_workbook(Path(r'C:\Users\SidSingh\alt-data\Finance\ONON\Models\ONON_Model_May_26.xlsx'), data_only=True)
ws_m = wb_m['Model']
wb_c = load_workbook(Path(r'C:\Users\SidSingh\Alt-Data\Finance\ONON\Models\Canalyst\On Holding AG ONON US.xlsx'), data_only=True)
ws_c = wb_c['Model']

periods_m = {str(ws_m.cell(3, c).value).strip(): c for c in range(1, 80) if ws_m.cell(3, c).value}
periods_c = {str(ws_c.cell(5, c).value).strip(): c for c in range(3, 80) if ws_c.cell(5, c).value}

# Need to find ONON's validation rows (gaap_op_income, gaap_ebt, gaap_ni, cfo) in the config
# Quick way: look at variance rows r342, r348, r352, r358 in model - they already do the diff
print(f"{'Period':<10} {'BS Chk':>9} {'Cash Chk':>9} | {'My EBIT':>10} {'Var EBIT':>9} | {'My EBT':>10} {'Var EBT':>9} | {'My NI':>10} {'Var NI':>9} | {'My CFO':>10} {'Var CFO':>9}")
print('-' * 160)

# ONON hist quarters
for q in sorted(periods_m.keys()):
    if not (q.startswith('Q') and '-202' in q): continue
    cm = periods_m[q]
    bs_chk = ws_m.cell(294, cm).value
    cf_chk = ws_m.cell(337, cm).value
    my_ebit = ws_m.cell(242, cm).value
    var_ebit = ws_m.cell(342, cm).value
    my_ebt = ws_m.cell(246, cm).value
    var_ebt = ws_m.cell(348, cm).value
    my_ni = ws_m.cell(249, cm).value
    var_ni = ws_m.cell(352, cm).value
    my_cfo = ws_m.cell(310, cm).value
    var_cfo = ws_m.cell(358, cm).value

    def f(v):
        if isinstance(v, (int, float)):
            if abs(v) < 0.05: return f'{"·":>9}'
            return f'{v:>+9,.1f}'
        return f'{"-":>9}'
    def f10(v):
        if isinstance(v, (int, float)): return f'{v:>10,.1f}'
        return f'{"-":>10}'

    print(f"{q:<10} {f(bs_chk)} {f(cf_chk)} | {f10(my_ebit)} {f(var_ebit)} | {f10(my_ebt)} {f(var_ebt)} | {f10(my_ni)} {f(var_ni)} | {f10(my_cfo)} {f(var_cfo)}")

wb_m.close(); wb_c.close()

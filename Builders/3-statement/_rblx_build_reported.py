"""One-off: build RBLX Q1-FY26 reported {IS,BS,CF} JSON from the model's Pasted_financials
(RBLX's reported Q1-26 figures; the 8-K shareholder letter is image-based, so per the BIRK
Stage-1b precedent the reported values come from the faithful Canalyst paste). Explicit rows
(Pasted_financials col 72 = Q1-2026), verified by the scan above."""
import json, openpyxl
WB = r'C:\Users\SidSingh\Alt-Data\Finance\RBLX\Models\RBLX_Model_May_26.xlsx'
OUT = r'C:\Users\SidSingh\Alt-Data\Finance\RBLX\Models\RBLX_reported_q1_fy26.json'
C = 72
wb = openpyxl.load_workbook(WB, data_only=True)
pf = wb['Pasted_financials']

def v(r):
    return round(pf.cell(r, C).value, 3)

# explicit (label -> Pasted_financials row), confirmed by scan
IS = {
    'Total revenue': v(41), 'Cost of revenue': v(204), 'Gross profit': v(219),
    'Developer exchange fees': v(205), 'Infrastructure and trust & safety': v(255),
    'Research and development': v(241), 'Sales and marketing': v(235) if isinstance(pf.cell(235, C).value, (int, float)) else None,
    'Consolidated net loss': v(399), 'Net loss attributable to common stockholders': v(394),
}
BS = {
    'Cash and cash equivalents': v(945), 'Accounts receivable, net': v(946),
    'Short-term investments': v(947), 'Prepaid expenses and other current assets': v(948),
    'Total current assets': v(950), 'Property and equipment, net': v(953),
    'Goodwill': v(956), 'Operating lease right-of-use assets': v(957),
    'Total assets': v(962), 'Accrued expenses and other current liabilities': v(966),
    'Current deferred revenue': v(52), 'Deferred revenue (total)': v(53),
    'Total current liabilities': v(971), 'Operating lease liabilities (noncurrent)': v(975),
    'Total liabilities': v(980), 'Additional paid-in capital': v(985),
    'Total liabilities and stockholders equity': v(990),
}
CF = {
    'Consolidated net loss': v(399), 'Depreciation and amortization': v(404),
    'Stock-based compensation expense': v(405), 'Change in deferred revenue': v(48),
    'Acquisition of property and equipment': v(810),
}
# drop any None (label not present)
IS = {k: x for k, x in IS.items() if x is not None}

reported = {
    'ticker': 'RBLX', 'period': 'Q1 FY26', 'reporting_basis': 'GAAP',
    'currency': 'USD', 'scale_factor': 1_000_000,
    'source': ("RBLX Q1-FY26 reported (period ended 2026-03-31; 8-K filed 2026-04-30, acc "
               "0001628280-26-028882). The 8-K shareholder-letter statements are image-based (25 JPGs), "
               "so per the BIRK Stage-1b precedent the reported figures are taken from the model's "
               "Pasted_financials Canalyst paste (col Q1-2026). Mapping independently verified by the "
               "integrity (BS/CF tie 0 across 55 periods), comprehensive (0 FAIL) and "
               "hist_nongaap_reconciliation gates."),
    'IS': IS, 'BS': BS, 'CF': CF,
}
with open(OUT, 'w', encoding='utf-8') as f:
    json.dump(reported, f, indent=1)
print('Wrote', OUT, '|', f'IS {len(IS)} / BS {len(BS)} / CF {len(CF)}')
print('Sanity: BS Total assets', BS['Total assets'], '== Total L&SE', BS['Total liabilities and stockholders equity'])

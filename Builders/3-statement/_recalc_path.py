"""Recalc a workbook by full path. Usage: python _recalc_path.py <fullpath>"""
import sys, win32com.client, pythoncom
src = sys.argv[1]
pythoncom.CoInitialize()
xl = win32com.client.Dispatch('Excel.Application')
xl.Visible = False
xl.DisplayAlerts = False
xl.AutomationSecurity = 3  # msoAutomationSecurityForceDisable (no macro prompts)
try:
    wb = xl.Workbooks.Open(src, UpdateLinks=0, ReadOnly=False, IgnoreReadOnlyRecommended=True)
    xl.CalculateFullRebuild()
    wb.Save()
    wb.Close(SaveChanges=False)
    print(f"Recalc done: {src}")
finally:
    xl.Quit()
    pythoncom.CoUninitialize()

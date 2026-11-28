"""Enumerate the Running Object Table to find ANY Excel workbook handle for GTLB
and close just that workbook. Does NOT quit Excel or kill the process."""
import pythoncom, win32com.client as win32

target = 'GTLB_Model_May_26.xlsx'
closed = False
pythoncom.CoInitialize()
ctx = pythoncom.CreateBindCtx(0)
rot = pythoncom.GetRunningObjectTable()
for moniker in rot.EnumRunning():
    try:
        name = moniker.GetDisplayName(ctx, None)
    except Exception:
        continue
    if 'GTLB_Model_May_26' in name:
        print("ROT entry:", name)
        try:
            obj = rot.GetObject(moniker)
            disp = win32.Dispatch(obj.QueryInterface(pythoncom.IID_IDispatch))
            # disp is the Workbook
            try:
                wbname = disp.Name
                print("  -> Workbook.Name =", wbname)
                if wbname.lower() == target.lower():
                    disp.Close(SaveChanges=False)
                    closed = True
                    print("  -> closed without saving")
            except Exception as e:
                print("  not a workbook or no Name:", e)
        except Exception as e:
            print("  GetObject failed:", e)
print("closed=", closed)
pythoncom.CoUninitialize()

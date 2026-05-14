from pywinauto import Application, findwindows

handles = findwindows.find_windows(title_re=".*[Ss]ensing.*")
if not handles:
    print("No SENSING window found.")
else:
    print(f"Found {len(handles)} window(s)\n")
    for handle in handles:
        app = Application(backend="uia").connect(handle=handle)
        win = app.top_window()
        print(f"Window title: {win.window_text()}\n")
        print(f"{'Control Type':<25} {'Text'}")
        print("-" * 80)
        for elem in win.descendants():
            try:
                ctrl_type = elem.element_info.control_type
                text = elem.window_text()
                if text.strip():
                    print(f"{str(ctrl_type):<25} {text[:100]}")
            except Exception:
                pass

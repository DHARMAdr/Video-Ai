"""
test_window.py - REAL Windows check of the window buttons (run by the build on a Windows machine).

WHY it exists:
    The window button logic (big / normal, title bar on / off, taskbar kept visible) was only tested with a fake
    window. Here a real native window is opened (with tkinter, which ships with Python) and the SAME code the app uses
    (shortsforge.app.winmodes.Win32Window + ModeController) is driven against it. Real Windows API calls, real checks.

HOW it works:
    1. Open a window called "ShortsForge" and give the adapter a tiny stand-in for the pywebview window.
    2. Press "big": the window must cover the work area (screen minus taskbar) and not be bigger than the screen.
    3. Press "big" again: it must return to its old size.
    4. Switch the Windows title bar on and off: the WS_CAPTION style bit must really change.
    5. Minimise: the window must report as iconic.
    Exit code 0 = all fine. Any failure prints what was seen and exits 1.

HOW TO IMPROVE:
    Also open the real app (pywebview) and drive it through /api/window; the runner's desktop is not always available.
"""
import sys
import time


def main() -> int:
    if sys.platform != "win32":
        print("skipped: not Windows")
        return 0
    import ctypes
    import os
    import tkinter as tk
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # so `shortsforge` is found when run as packaging/test_window.py
    from shortsforge.app.winmodes import ModeController, Win32Window

    user32 = ctypes.windll.user32
    root = tk.Tk()
    root.title("ShortsForge")
    root.geometry("800x600+100+100")
    root.update()
    time.sleep(0.5)

    class Fake:                                   # the bits of the pywebview window the adapter may call
        def minimize(self): user32.ShowWindow(user32.FindWindowW(None, "ShortsForge"), 6)
        def destroy(self): root.destroy()
        def maximize(self): user32.ShowWindow(user32.FindWindowW(None, "ShortsForge"), 3)
        def restore(self): user32.ShowWindow(user32.FindWindowW(None, "ShortsForge"), 9)

    adapter = Win32Window(Fake())
    ctrl = ModeController(adapter, framed=False)
    problems = []

    def check(name, ok, detail=""):
        print(("ok   " if ok else "FAIL ") + name + (f"  {detail}" if detail else ""))
        if not ok:
            problems.append(name)

    work = adapter.work_area()
    check("work area is known", work is not None, str(work))
    start = adapter.rect()
    ctrl.toggle_fill(); root.update(); time.sleep(0.3)
    big = adapter.rect()
    if work:
        check("big fills the work area (taskbar kept visible)", abs(big[2] - work[2]) <= 20 and abs(big[3] - work[3]) <= 20, f"{big} vs {work}")
        screen_h = user32.GetSystemMetrics(1)
        check("big is not taller than the screen", big[3] <= screen_h + 20, f"{big[3]} <= {screen_h}")
    ctrl.toggle_fill(); root.update(); time.sleep(0.3)
    back = adapter.rect()
    check("normal size comes back", abs(back[2] - start[2]) <= 20 and abs(back[3] - start[3]) <= 20, f"{back} vs {start}")

    hwnd = user32.FindWindowW(None, "ShortsForge")
    cap = lambda: bool(user32.GetWindowLongW(hwnd, -16) & 0x00C00000)
    adapter.set_frame(False); root.update()
    check("title bar switched OFF", not cap())
    adapter.set_frame(True); root.update()
    check("title bar switched ON", cap())

    ctrl.minimise(); root.update(); time.sleep(0.3)
    check("minimise works", bool(user32.IsIconic(hwnd)))
    try:
        root.destroy()
    except Exception:
        pass
    print("WINDOW CHECK:", "FAILED " + ", ".join(problems) if problems else "all fine")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

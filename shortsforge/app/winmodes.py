"""
winmodes.py - the two ways ShortsForge can fill the screen, and the switch between a borderless and a normal window.

WHY it exists:
    You asked for two clear choices:
      1. BORDERLESS: no Windows title bar, the app draws its own thin strip, and when it is made big it fills the
         screen EXCEPT the Windows taskbar (so you can still see and click the taskbar, like the Claude app).
      2. WINDOWED: the normal Windows frame with its own title bar, also kept above the taskbar.
    A plain "maximise" on a borderless window covers the taskbar too, which is the problem this file fixes.

HOW it works:
    - ModeController holds the small bit of logic (what the buttons do). It talks to the real window only
      through a tiny "adapter" object, so the logic can be tested here without Windows.
    - Win32Window is the real adapter. It uses plain Windows calls (ctypes) and asks Windows for the WORK AREA of
      the screen the window is on. The work area is the screen minus the taskbar.
    - "fill" remembers where the window was, then sets it to the work area. Pressing again puts it back.
    - "frame" switches the Windows title bar and border on or off while the app runs (no restart needed).

HOW TO IMPROVE:
    - Remember the last size and place between runs (save the restore rectangle in the prefs).
    - Add edge snapping (drag to the left or right edge for half screen) in the same style as fill().
    - Not tested on real Windows from the build machine: the first thing to check after a new build is that
      the Maximise button leaves the taskbar visible, and that the frame button shows or hides the title bar.
"""
from __future__ import annotations

import sys


class ModeController:
    """The behaviour of the window buttons. `win` is an adapter with:
         rect() -> (x, y, w, h)       where the window is now
         set_rect(x, y, w, h)         move and resize it
         work_area() -> (x, y, w, h) | None   the screen without the taskbar (None = unknown)
         set_frame(on: bool) -> bool  switch the Windows title bar and border; False if it could not
         minimise(), close(), native_maximise(), native_restore()   the old, simple calls
    """

    def __init__(self, win, framed: bool = False):
        self.win = win
        self.framed = framed          # True = the normal Windows title bar is showing
        self.filled = False           # True = the window currently fills the work area
        self._before = None           # where the window was before it was filled

    # -- what the page asks for ----------------------------------------------------------------
    def state(self) -> dict:
        return {"filled": self.filled, "frame": "system" if self.framed else "own"}

    def minimise(self) -> dict:
        self.win.minimise()
        return self.state()

    def close(self) -> dict:
        self.win.close()
        return self.state()

    def toggle_fill(self) -> dict:
        """Big <-> normal size. Big = the whole screen except the taskbar."""
        if self.filled:
            if self._before:
                self.win.set_rect(*self._before)
            else:
                self.win.native_restore()
            self.filled = False
            return self.state()
        area = self.win.work_area()
        if not area:                              # not Windows, or Windows would not tell: plain maximise
            self.win.native_maximise()
        else:
            self._before = self.win.rect()
            self.win.set_rect(*area)
        self.filled = True
        return self.state()

    def toggle_frame(self) -> dict:
        """Borderless <-> normal Windows title bar. Keeps a filled window filled (and above the taskbar)."""
        want = not self.framed
        if not self.win.set_frame(want):
            return dict(self.state(), ok=False, why="restart")      # the page then asks for a restart
        self.framed = want
        if self.filled:                           # the frame changes the usable size, so fit the work area again
            area = self.win.work_area()
            if area:
                self.win.set_rect(*area)
        return dict(self.state(), ok=True)

    def run(self, action: str) -> dict:
        table = {"min": self.minimise, "max": self.toggle_fill, "fill": self.toggle_fill,
                 "frame": self.toggle_frame, "close": self.close}
        fn = table.get(action)
        return fn() if fn else self.state()


class Win32Window:
    """The real adapter (Windows only). `title` is the window title used to find it; `webview_window` is the
    pywebview window for the simple calls (minimise, close)."""

    GWL_STYLE = -16
    WS_CAPTION, WS_THICKFRAME = 0x00C00000, 0x00040000
    SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED, SWP_NOMOVE, SWP_NOSIZE = 0x4, 0x10, 0x20, 0x2, 0x1

    def __init__(self, webview_window, title="ShortsForge"):
        self.w = webview_window
        self.title = title

    def _hwnd(self):
        import ctypes
        return ctypes.windll.user32.FindWindowW(None, self.title)

    def rect(self):
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(self._hwnd(), ctypes.byref(r))
        return (r.left, r.top, r.right - r.left, r.bottom - r.top)

    def set_rect(self, x, y, w, h):
        import ctypes
        ctypes.windll.user32.SetWindowPos(self._hwnd(), 0, int(x), int(y), int(w), int(h),
                                          self.SWP_NOZORDER | self.SWP_NOACTIVATE)

    def work_area(self):
        """The screen the window is on, minus the taskbar. None if Windows does not answer."""
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
            user32 = ctypes.windll.user32
            monitor = user32.MonitorFromWindow(self._hwnd(), 2)          # 2 = the nearest monitor
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                return None
            r = info.rcWork
            return (r.left, r.top, r.right - r.left, r.bottom - r.top)
        except Exception:                                                  # noqa: BLE001
            return None

    def set_frame(self, on: bool) -> bool:
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = self._hwnd()
            if not hwnd:
                return False
            style = user32.GetWindowLongW(hwnd, self.GWL_STYLE)
            bits = self.WS_CAPTION | self.WS_THICKFRAME
            style = (style | bits) if on else (style & ~bits)
            user32.SetWindowLongW(hwnd, self.GWL_STYLE, style)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, self.SWP_NOMOVE | self.SWP_NOSIZE | self.SWP_NOZORDER
                                | self.SWP_NOACTIVATE | self.SWP_FRAMECHANGED)
            return True
        except Exception:                                                  # noqa: BLE001
            return False

    def minimise(self):
        self.w.minimize()

    def close(self):
        self.w.destroy()

    def native_maximise(self):
        self.w.maximize()

    def native_restore(self):
        self.w.restore()


def make_controller(webview_window, framed: bool):
    """Used by desktop.py. On anything but Windows the work-area and frame calls report 'unknown', so the
    buttons fall back to the old maximise / restore."""
    adapter = Win32Window(webview_window)
    if sys.platform != "win32":
        adapter.work_area = lambda: None                     # type: ignore[method-assign]
        adapter.set_frame = lambda on: False                 # type: ignore[method-assign]
    return ModeController(adapter, framed=framed)

"""Tests for winmodes.py (the two window modes). A fake window stands in for Windows."""
import unittest
from shortsforge.app.winmodes import ModeController


class Fake:
    def __init__(self, area=(0, 0, 1920, 1040)):
        self.r, self.area, self.calls, self.frame_ok = (100, 100, 1280, 840), area, [], True
    def rect(self): return self.r
    def set_rect(self, x, y, w, h): self.r = (x, y, w, h)
    def work_area(self): return self.area
    def set_frame(self, on): self.calls.append(("frame", on)); return self.frame_ok
    def minimise(self): self.calls.append("min")
    def close(self): self.calls.append("close")
    def native_maximise(self): self.calls.append("nmax")
    def native_restore(self): self.calls.append("nrest")


class ModeTests(unittest.TestCase):
    def test_fill_uses_work_area_and_restores(self):
        w = Fake(); c = ModeController(w)
        self.assertTrue(c.run("max")["filled"]); self.assertEqual(w.r, (0, 0, 1920, 1040))   # 1040 < 1080: taskbar free
        self.assertFalse(c.run("max")["filled"]); self.assertEqual(w.r, (100, 100, 1280, 840))

    def test_fallback_when_work_area_unknown(self):
        w = Fake(area=None); c = ModeController(w)
        c.run("max"); c.run("max")
        self.assertEqual(w.calls, ["nmax", "nrest"])

    def test_frame_toggle_keeps_fill(self):
        w = Fake(); c = ModeController(w); c.run("max")
        s = c.run("frame")
        self.assertEqual(s["frame"], "system"); self.assertTrue(s["filled"]); self.assertEqual(w.r, (0, 0, 1920, 1040))
        self.assertEqual(c.run("frame")["frame"], "own")

    def test_frame_failure_asks_restart(self):
        w = Fake(); w.frame_ok = False; c = ModeController(w)
        s = c.run("frame"); self.assertFalse(s["ok"]); self.assertEqual(s["why"], "restart"); self.assertEqual(s["frame"], "own")

    def test_min_close_unknown(self):
        w = Fake(); c = ModeController(w); c.run("min"); c.run("close"); c.run("zzz")
        self.assertEqual(w.calls, ["min", "close"])


if __name__ == "__main__":
    unittest.main()

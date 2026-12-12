"""v0.24: export stops where the last visible content ends; a video moved to another row keeps its sound; page pieces exist."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shortsforge import editor

STATIC = Path(editor.__file__).parent / "app" / "static"


def make_video(path, seconds=6):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size=320x180:rate=25:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-shortest", "-pix_fmt", "yuv420p", str(path)], check=True)


def mean_volume(path):
    out = subprocess.run(["ffmpeg", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.search(r"mean_volume: (-?[0-9.]+) dB", out)
    return float(m.group(1)) if m else None


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
class RealRender(unittest.TestCase):
    def test_hidden_main_stops_at_last_visible_content(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); v = t / "a.mp4"; make_video(v, 8)
            tl = {"aspect": "9:16", "resolution": 360, "segments": [{"source": str(v), "start": 0, "end": 8}],
                  "tracks": [{"id": "main", "hidden": True}, {"id": "x", "layer": 2}],
                  "overlays": [{"kind": "video", "source": str(v), "start": 0, "end": 2, "src_start": 0, "scale": 1, "track": "x", "volume": 1}]}
            length = editor.render(tl, t / "out.mp4", preview=True)
            self.assertLess(length, 2.6)                     # not 8 seconds of black
            self.assertGreater(length, 1.5)

    def test_moved_video_keeps_its_sound(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); v = t / "a.mp4"; make_video(v, 4)
            tl = {"aspect": "9:16", "resolution": 360, "segments": [{"source": str(v), "start": 0, "end": 1}],
                  "tracks": [{"id": "main", "hidden": True}, {"id": "x", "layer": 2}],
                  "overlays": [{"kind": "video", "source": str(v), "start": 0, "end": 3, "src_start": 0, "scale": 1, "track": "x", "volume": 1}]}
            editor.render(tl, t / "out.mp4", preview=True)
            vol = mean_volume(t / "out.mp4")
            self.assertIsNotNone(vol); self.assertGreater(vol, -40)      # a real tone, not silence


class PageHasThePieces(unittest.TestCase):
    def setUp(self):
        self.js = (STATIC / "editor.js").read_text(encoding="utf-8")
        self.html = (STATIC / "index.html").read_text(encoding="utf-8")

    def test_new_row_zone_and_end_marker(self):
        for piece in ("__new__", "newzone", "contentEnd", "endmark", "Drop here to make a new row"):
            self.assertIn(piece, self.js + self.html)

    def test_copy_keeps_sound_and_no_starter_rows_by_default(self):
        self.assertNotIn("a copy is silent", self.js)
        self.assertIn("=== 'set'", self.js)

    def test_timeline_panel_does_not_scroll(self):
        self.assertIn("max-height: none; min-height: 120px; overflow-y: visible", self.html)
        self.assertIn("user-select: none", self.html)


if __name__ == "__main__":
    unittest.main()

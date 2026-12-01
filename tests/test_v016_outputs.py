"""
test_v016_outputs.py - the editor exports several outputs in one click, keeps the original quality.

WHY: you asked for a desktop AND a mobile version at once, typed sizes, and no quality loss
     (a 1080p video must not turn into 480p).
HOW: real ffmpeg on a small generated video; the real editor.render / edits.export.
HOW TO IMPROVE: test 4K sources (too slow for CI today).
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import editor, ingest   # noqa: E402
from shortsforge.app import edits   # noqa: E402


class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.video = cls.tmp / "wide.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=size=1280x720:rate=25:duration=3", "-f", "lavfi", "-i", "sine=duration=3",
                        "-shortest", "-pix_fmt", "yuv420p", str(cls.video)], check=True)

    def timeline(self, **extra):
        tl = {"aspect": "9:16", "segments": [{"source": str(self.video), "start": 0, "end": 2}]}
        tl.update(extra)
        return tl

    def size(self, path):
        info = ingest.probe(Path(path))
        return info["width"], info["height"]

    def test_canvas_sizes(self):
        plan = editor.clean(self.timeline(aspect="original", resolution=0))
        self.assertEqual(editor.canvas_size(plan), (1280, 720))          # original stays original
        plan = editor.clean(self.timeline(aspect="16:9", resolution=1080))
        self.assertEqual(editor.canvas_size(plan), (1920, 1080))
        plan = editor.clean(self.timeline(aspect="1280x720"))
        self.assertEqual(editor.canvas_size(plan), (1280, 720))          # typed size is exact
        self.assertEqual(editor.canvas_size(plan, preview=True), (640, 360))
        plan = editor.clean(self.timeline(aspect="9:16", resolution=1080))
        self.assertEqual(editor.canvas_size(plan, preview=True), (540, 960))   # a preview is half, not 1/3

    def test_bad_sizes_are_cleaned(self):
        plan = editor.clean(self.timeline(aspect="nonsense", outputs=[{"aspect": "99999x1"}, {"aspect": "16:9", "resolution": 5}] * 5))
        self.assertEqual(plan["aspect"], "9:16")
        self.assertLessEqual(len(plan["outputs"]), editor.MAX_OUTPUTS)
        self.assertEqual(plan["outputs"][1]["resolution"], 1080)

    def test_export_two_outputs_in_one_go(self):
        out = self.tmp / "out"
        tl = self.timeline(outputs=[{"aspect": "16:9", "resolution": 720}, {"aspect": "640x360"}])
        done = edits.export(out, tl, "Both", log=lambda *_: None)
        self.assertEqual(len(done["files"]), 3)
        sizes = [self.size(out / f) for f in done["files"]]
        self.assertEqual(sizes[0], (1080, 1920))     # mobile
        self.assertEqual(sizes[1], (1280, 720))      # desktop
        self.assertEqual(sizes[2], (640, 360))       # typed by hand

    def test_original_quality_is_kept(self):
        target = self.tmp / "orig.mp4"
        editor.render(self.timeline(aspect="original", resolution=0), target, log=lambda *_: None)
        self.assertEqual(self.size(target), (1280, 720))


if __name__ == "__main__":
    unittest.main()

"""
test_timeline_ops.py - tests of the editing actions Forge uses (cut a range, split, text, undo ...).

HOW: a small real video is made with ffmpeg so lengths are measured for real.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shortsforge import editor, timeline_ops as ops   # noqa: E402


def make_video(path, seconds=20):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc=size=320x180:rate=25:duration={seconds}", "-f", "lavfi", "-i",
                    f"sine=duration={seconds}", "-shortest", "-pix_fmt", "yuv420p", str(path)], check=True)


class OpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.video = Path(cls.dir.name) / "v.mp4"
        make_video(cls.video)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def base(self):
        return ops.add_video(ops.empty(), str(self.video))

    def test_add_and_describe(self):
        d = ops.describe(self.base())
        self.assertAlmostEqual(d["total_seconds"], 20, delta=0.3)
        self.assertEqual(len(d["pieces"]), 1)

    def test_keep_range_is_the_asked_part(self):
        tl = ops.keep_range(self.base(), 5, 12)
        self.assertAlmostEqual(ops.total_length(tl), 7, delta=0.05)
        self.assertAlmostEqual(tl["segments"][0]["start"], 5, delta=0.05)

    def test_remove_range_closes_the_gap(self):
        tl = ops.remove_range(self.base(), 5, 10)
        self.assertAlmostEqual(ops.total_length(tl), 15, delta=0.3)
        self.assertEqual(len(tl["segments"]), 2)

    def test_keep_range_after_speed_change_uses_timeline_time(self):
        tl = ops.change_piece(self.base(), 1, speed=2)           # now 10 s long
        tl = ops.keep_range(tl, 0, 4)                             # 4 s of timeline = 8 s of source
        self.assertAlmostEqual(tl["segments"][0]["end"] - tl["segments"][0]["start"], 8, delta=0.1)

    def test_split_move_delete(self):
        tl = ops.split(self.base(), 8)
        self.assertEqual(len(tl["segments"]), 2)
        tl = ops.move_piece(tl, 2, 1)
        self.assertAlmostEqual(tl["segments"][0]["start"], 8, delta=0.05)
        tl = ops.delete_piece(tl, 1)
        self.assertEqual(len(tl["segments"]), 1)

    def test_errors_are_readable(self):
        for bad in (lambda: ops.split(self.base(), 99), lambda: ops.delete_piece(self.base(), 5),
                    lambda: ops.keep_range(self.base(), 9, 3), lambda: ops.change_piece(self.base(), 1, filter="nope"),
                    lambda: ops.add_video(ops.empty(), "/no/such.mp4")):
            with self.assertRaises(ValueError):
                bad()

    def test_text_overlay_format(self):
        tl = ops.add_text(self.base(), "WOW", 1, 3)
        tl = ops.add_overlay(tl, str(self.video), 2, 5, scale=0.3)
        tl = ops.set_format(tl, aspect="1:1", resolution=1440, fps=24)
        plan = editor.clean(tl)
        self.assertEqual((plan["aspect"], plan["resolution"], plan["fps"]), ("1:1", 1440, 24))
        self.assertEqual(len(plan["overlays"]), 1)
        self.assertEqual(plan["texts"][0]["text"], "WOW")

    def test_draft_undo_redo(self):
        with tempfile.TemporaryDirectory() as d:
            draft = ops.Draft(d)
            draft.apply(ops.add_video, str(self.video))
            draft.apply(ops.split, 5)
            self.assertEqual(len(draft.load()["segments"]), 2)
            draft.undo()
            self.assertEqual(len(draft.load()["segments"]), 1)
            draft.redo()
            self.assertEqual(len(draft.load()["segments"]), 2)
            with self.assertRaises(ValueError):
                draft.redo()

    def test_real_render_of_a_cut(self):
        tl = ops.add_text(ops.keep_range(self.base(), 2, 5), "hi", 0, 2)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "o.mp4"
            seconds = editor.render({**tl, "resolution": 480}, out, log=lambda *_: None)
            self.assertAlmostEqual(seconds, 3, delta=0.3)
            self.assertTrue(out.stat().st_size > 1000)


if __name__ == "__main__":
    unittest.main()

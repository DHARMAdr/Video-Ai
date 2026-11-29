"""
test_v013.py - tests for v0.13: picture size/shape/fit, save to PC, combine all, new commands.

WHY: these features change how every short is made, so they must not break silently.
HOW: small fake videos are made with ffmpeg; no internet or AI model is needed.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shortsforge import combine, editor, ingest, reframe, savepc   # noqa: E402
from shortsforge.app import router                                  # noqa: E402


def make_video(path: Path, w=640, h=360, seconds=2):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc=size={w}x{h}:rate=25:duration={seconds}", "-f", "lavfi", "-i",
                    f"sine=duration={seconds}", "-shortest", "-pix_fmt", "yuv420p", str(path)], check=True)


class OutputTests(unittest.TestCase):
    def test_clean_output_defaults_and_limits(self):
        o = reframe.clean_output({"aspect": "bad", "size": 99999, "fit": "x", "quality": "?", "fps": 7})
        self.assertEqual(o["aspect"], "9:16")
        self.assertIn(o["fit"], reframe.FITS)
        self.assertIn(o["quality"], reframe.QUALITIES)
        self.assertEqual(reframe.clean_output({"size": "native"})["size"], "native")

    def test_frame_zoom_is_limited(self):
        f = reframe.clean_frame({"zoom": 99, "pan_x": -5, "fit": "blur"})
        self.assertEqual((f["zoom"], f["pan_x"], f["fit"]), (4.0, -1.0, "blur"))

    def test_default_size_is_full_hd_vertical(self):
        self.assertEqual(reframe.canvas_for("9:16", 1080, 1920, 1080, True), (1080, 1920))
        self.assertEqual(reframe.canvas_for("16:9", 1080, 1920, 1080, False), (1920, 1080))
        self.assertEqual(reframe.canvas_for("9:16", 2160, 1920, 1080, True), (2160, 3840))

    def test_native_never_enlarges(self):
        w, h = reframe.canvas_for("9:16", "native", 1920, 1080, True)
        self.assertLessEqual(h, 1080)
        self.assertLessEqual(w, 1920)
        self.assertAlmostEqual(w / h, 9 / 16, delta=0.02)          # the shape stays 9:16

    def test_enlargement_warns_for_crop_not_for_whole_picture(self):
        canvas = (1080, 1920)
        self.assertGreater(reframe.enlargement("center", 1920, 1080, canvas), 1.3)
        self.assertLess(reframe.enlargement("blur", 1920, 1080, canvas), 1.3)

    def test_editor_accepts_new_sizes(self):
        self.assertIn(2160, editor.RESOLUTIONS)
        self.assertEqual(editor._pick_number("1440", editor.RESOLUTIONS, 1080), 1440)
        self.assertEqual(editor._pick_number("abc", editor.RESOLUTIONS, 1080), 1080)

    def test_real_render_square_blur(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            src = d / "a.mp4"
            make_video(src)
            canvas = (720, 720)
            vf = reframe.build_filter("blur", 640, 360, None, canvas)
            out = d / "o.mp4"
            from shortsforge import render
            render.render_clip(src, 0, 1.5, out, vf, None, quality="draft")
            info = ingest.probe(out)
            self.assertEqual((info["width"], info["height"]), (720, 720))

    def test_real_render_crop_with_zoom(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            src = d / "a.mp4"
            make_video(src)
            vf = reframe.build_filter("center", 640, 360, None, (360, 640), 2.0, (0.5, 0.0))
            out = d / "o.mp4"
            from shortsforge import render
            render.render_clip(src, 0, 1.0, out, vf, None, quality="draft")
            info = ingest.probe(out)
            self.assertEqual((info["width"], info["height"]), (360, 640))


class SaveCombineTests(unittest.TestCase):
    def project(self, d: Path):
        proj = d / "proj"
        (proj / "clips").mkdir(parents=True)
        entries = []
        for i in range(2):
            make_video(proj / "clips" / f"c{i}.mp4", 360, 640, 1)
            entries.append({"file": f"c{i}.mp4", "title": f"T{i}: bad/name?", "score": {"total": i}})
        (proj / "shorts.json").write_text(json.dumps(entries), encoding="utf-8")
        return proj

    def test_save_copies_and_never_overwrites(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            os.environ["SHORTSFORGE_SAVE_DIR"] = str(d / "Saved")
            try:
                proj = self.project(d)
                a = savepc.save_clips(proj)
                b = savepc.save_clips(proj, [1])
                self.assertEqual(a["count"], 2)
                self.assertTrue(all(Path(f).is_file() for f in a["files"] + b["files"]))
                self.assertNotEqual(a["files"][0], b["files"][0])
                with self.assertRaises(ValueError):
                    savepc.save_clips(proj, [9])
            finally:
                os.environ.pop("SHORTSFORGE_SAVE_DIR")

    def test_combine_builds_editable_timeline_and_renders(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            proj = self.project(d)
            tl = combine.build_timeline(proj, order="best", transition="fade")
            self.assertEqual(len(tl["segments"]), 2)
            self.assertTrue(tl["segments"][0]["source"].endswith("c1.mp4"))    # best score first
            res = combine.combine(proj, d, transition="fade", log=lambda *_: None)
            self.assertTrue((d / res["file"]).is_file())
            self.assertTrue((d / "_editor" / "draft.json").is_file())


class CommandTests(unittest.TestCase):
    def test_phrases(self):
        self.assertEqual(router.parse("save clip 2 to my pc")["intent"], "save")
        self.assertEqual(router.parse("save all my shorts to my computer")["intent"], "save")
        self.assertEqual(router.parse("combine all my shorts into one video")["intent"], "combine")
        self.assertEqual(router.parse("join clips 1, 2 and 3")["intent"], "edit")


if __name__ == "__main__":
    unittest.main()

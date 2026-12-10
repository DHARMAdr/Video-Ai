"""v0.20 timeline tests: items longer than the main video, hidden main row, long timelines, settings file.

WHY: you asked for pictures / music that run longer than the main video (black behind them), for
hiding the main video, for no 10-minute limit, and for settings that survive a restart.
HOW: real small renders with ffmpeg, then ffprobe checks the length of the result.
HOW TO IMPROVE: also compare a frame's pixels (is it black at the end?) with ffmpeg's signalstats.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from shortsforge import editor, editor_layers
from shortsforge.app.prefs import Prefs


def make_video(path, seconds=3):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size=320x180:rate=25:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=duration={seconds}", "-shortest", "-pix_fmt", "yuv420p", str(path)], check=True)


def mean_luma(path, at):
    """Average brightness (0-255) of one frame; black = near 16."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-vf", "scale=32:18,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return sum(out) / max(1, len(out))


class Limits(unittest.TestCase):
    def test_limits_are_big(self):
        self.assertGreaterEqual(editor.MAX_SECONDS, 7200)
        self.assertGreaterEqual(editor.MAX_SEGMENTS, 500)
        self.assertGreaterEqual(editor_layers.MAX_OVERLAYS, 100)
        self.assertGreaterEqual(editor_layers.MAX_AUDIO, 100)

    def test_a_30_minute_video_can_be_cut_to_10_minutes(self):
        tl = {"segments": [{"source": __file__, "start": 600, "end": 1200}]}
        # clean() must not complain about length (it only checks the numbers; the file is not opened here)
        plan = editor.clean(tl)
        self.assertEqual(plan["segments"][0]["end"], 1200)

    def test_overlay_can_start_after_ten_minutes(self):
        got = editor_layers.clean_overlays([{"kind": "sticker", "source": "star", "start": 1500, "end": 1560}])
        self.assertEqual(got[0]["start"], 1500)


class Render(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.video = self.t / "a.mp4"
        make_video(self.video, 3)

    def tearDown(self):
        self.tmp.cleanup()

    def length(self, path):
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                    capture_output=True, text=True, check=True).stdout)

    def test_overlay_longer_than_main_makes_result_longer_with_black(self):
        tl = {"aspect": "9:16", "resolution": 360, "segments": [{"source": str(self.video), "start": 0, "end": 3}],
              "overlays": [{"kind": "sticker", "source": "star", "start": 0, "end": 6, "scale": 0.3}]}
        editor.render(tl, self.t / "o.mp4", preview=True)
        self.assertGreater(self.length(self.t / "o.mp4"), 5.5)
        self.assertLess(mean_luma(self.t / "o.mp4", 5.0), 40)           # after the main video: dark background

    def test_hidden_main_row_gives_black_but_keeps_length(self):
        tl = {"aspect": "9:16", "resolution": 360, "segments": [{"source": str(self.video), "start": 0, "end": 3}],
              "tracks": [{"id": "main", "hidden": True}]}
        editor.render(tl, self.t / "h.mp4", preview=True)
        self.assertGreater(self.length(self.t / "h.mp4"), 2.5)
        self.assertLess(mean_luma(self.t / "h.mp4", 1.0), 40)

    def test_visible_main_is_not_black(self):
        tl = {"aspect": "9:16", "resolution": 360, "segments": [{"source": str(self.video), "start": 0, "end": 3}]}
        editor.render(tl, self.t / "v.mp4", preview=True)
        self.assertGreater(mean_luma(self.t / "v.mp4", 1.0), 40)


class SettingsFile(unittest.TestCase):
    def test_prefs_survive_restart_and_ignore_junk(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "_prefs.json"
            a = Prefs(p)
            a.replace({"sf-bar": "off", "sf.panels": '{"x":1}', "evil": "no", "sf-num": 5})
            b = Prefs(p)                                   # a "restart"
            self.assertEqual(b.all(), {"sf-bar": "off", "sf.panels": '{"x":1}'})

    def test_damaged_file_starts_empty(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "_prefs.json"
            p.write_text("{not json")
            self.assertEqual(Prefs(p).all(), {})


if __name__ == "__main__":
    unittest.main()


class ClipTools(unittest.TestCase):
    """Flip / Enhance / text rotate: the numbers are kept, and a real render with all of them works."""

    def test_fields_are_kept(self):
        seg = editor.clean({"segments": [{"source": __file__.replace("test_v020_timeline.py", "../shortsforge/editor.py"),
                                          "start": 0, "end": 1}]}) if False else None
        got = editor_layers.clean_audio([{"path": __file__, "reverse": 1, "voice": 1, "denoise": 1}], {".py"})
        self.assertTrue(got[0]["reverse"] and got[0]["voice"] and got[0]["denoise"])

    def test_enhance_filters(self):
        self.assertEqual(editor_layers.enhance_video({}), [])
        self.assertIn("deshake", editor_layers.enhance_video({"stabilize": True})[0])
        keep = editor_layers.enhance_video({"enhance": True}, keep_see_through=True)
        self.assertFalse(any(x.startswith("eq=") for x in keep))
        self.assertTrue(any("afftdn" in x for x in editor_layers.enhance_audio({"denoise": True})))
        self.assertTrue(any("loudnorm" in x for x in editor_layers.enhance_audio({"voice": True})))

    def test_text_rotate_mirror_in_subtitle_file(self):
        ass = editor.build_text_file([{"text": "Hi", "start": 0, "end": 2, "x": .5, "y": .5, "size": 60, "color": "ffffff",
                                       "style": "outline", "rotate": 30, "mirror": True}], 360, 640)
        self.assertIn("\\frz-30.0", ass)
        self.assertIn("\\fry180", ass)

    def test_real_render_with_everything_on(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            video = t / "a.mp4"
            make_video(video, 4)
            tl = {"aspect": "9:16", "resolution": 360,
                  "segments": [{"source": str(video), "start": 0, "end": 3, "stabilize": True, "enhance": True, "voice": True,
                                "denoise": True, "mirror": True, "rotate": 90, "reverse": True}],
                  "overlays": [{"kind": "video", "source": str(video), "start": 0, "end": 3, "scale": 0.4, "reverse": True,
                                "mirror": True, "rotate": 45, "enhance": True, "stabilize": True, "volume": 1, "voice": True}],
                  "audio": [{"path": str(video), "start": 0, "end": 3, "reverse": True, "voice": True, "denoise": True}],
                  "texts": [{"text": "Hello", "start": 0, "end": 3, "rotate": 20, "mirror": True}]}
            editor.render(tl, t / "o.mp4", preview=True)
            self.assertTrue((t / "o.mp4").exists())


class SubjectCutout(unittest.TestCase):
    def test_object_on_black_background_is_cut_out(self):
        import cv2
        import numpy as np
        from shortsforge import matting
        pic = np.zeros((180, 320, 3), np.uint8)
        cv2.circle(pic, (160, 90), 50, (230, 120, 30), -1)
        alpha = matting.subject_matte(pic)
        self.assertGreater(alpha[90, 160], 0.9)          # the ball is kept
        self.assertLess(alpha[5, 5], 0.1)                # the black corner is gone

    def test_object_on_gradient_background_with_grabcut(self):
        import cv2
        import numpy as np
        from shortsforge import matting
        x = np.tile(np.linspace(40, 200, 320, dtype=np.uint8), (180, 1))
        pic = np.dstack([x, 255 - x, np.full_like(x, 90)])
        cv2.rectangle(pic, (110, 40), (210, 140), (250, 20, 20), -1)
        alpha = matting.subject_matte(pic)
        self.assertGreater(alpha[90, 160], 0.7)
        self.assertLess(alpha[4, 4], 0.4)

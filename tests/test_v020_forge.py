"""v0.20: the assistant can reach the new editor features (rows, flip, enhance, remove background, emoji stickers).
Why: every button must also work by talking to Forge. How: call timeline_ops directly (the assistant only wraps these).
Written with plain unittest because the build machine runs unittest (no pytest there)."""
import os
import subprocess
import tempfile
import unittest

from shortsforge import editor, timeline_ops as t


class ForgeEditorOps(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.video = os.path.join(self.dir.name, "a.mp4")
        self.pic = os.path.join(self.dir.name, "p.png")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=6",
                        "-pix_fmt", "yuv420p", self.video], check=True)
        from PIL import Image
        Image.new("RGB", (20, 20), "red").save(self.pic)

    def base(self):
        tl = t.empty()
        tl["segments"] = [{"source": self.video, "start": 0, "end": 5}]
        tl["tracks"] = [{"id": "main", "name": "clip", "locked": False, "hidden": False, "muted": False,
                         "volume": 1.0, "layer": 0}]
        return tl

    def test_rows_lock_hide_mute(self):
        tl = t.add_row(self.base(), "Music")
        tl = t.set_row(tl, "music", locked=True, hidden=True, muted=True)
        row = tl["tracks"][-1]
        self.assertTrue(row["locked"] and row["hidden"] and row["muted"])
        with self.assertRaises(ValueError):
            t.set_row(tl, "nope", locked=True)

    def test_flip_piece_and_enhance(self):
        tl = t.flip(self.base(), "piece", 1, reverse=True, mirror=True, rotate=360)
        seg = tl["segments"][0]
        self.assertTrue(seg["reverse"] and seg["mirror"])
        self.assertEqual(seg["rotate"], 0)           # 360 degrees is a full turn = 0
        tl = t.enhance(tl, "piece", 1, stabilize=True, quality=True, denoise=True, voice=True)
        self.assertTrue(all(tl["segments"][0][k] for k in ("stabilize", "enhance", "denoise", "voice")))

    def test_emoji_overlay_and_remove_bg(self):
        tl = t.add_overlay(self.base(), "emoji:\U0001F525", start=0, end=2)
        self.assertEqual(tl["overlays"][0]["kind"], "sticker")
        tl = t.add_overlay(tl, self.pic, start=0, end=2, kind="image")
        tl = t.remove_background(tl, 2)
        self.assertTrue(tl["overlays"][1]["remove_bg"])
        self.assertFalse(tl["overlays"][0].get("remove_bg"))
        self.assertIn("rows", t.describe(tl))


if __name__ == "__main__":
    unittest.main()

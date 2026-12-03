"""
test_v017_b.py - numbered catchy titles, trending words, removable kill pop-ups, full-frame bar colours.

WHY: your report: all 10 shots had the same title; a kill that was not yours got a pop-up; you wanted the
     whole 16:9 picture inside the 9:16 frame with a chosen top/bottom colour.
HOW: pure functions plus a small real ffmpeg render for the bar colour.
HOW TO IMPROVE: test the trends search with a recorded real answer.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import captions, editor, pipeline, titlegen, trends   # noqa: E402


class Titles(unittest.TestCase):
    def entries(self, n=10):
        return [{"label": "double kill", "kills": [1.0, 2.0]} for _ in range(n)]

    def test_ten_shots_have_ten_different_numbered_titles(self):
        posts = [titlegen.make_post(e, 1, i, "Proj", "valorant") for i, e in enumerate(self.entries(), 1)]
        self.assertEqual(len({p["title"] for p in posts}), 10)
        self.assertTrue(posts[6]["title"].startswith("1.07 "))
        for p in posts:
            self.assertTrue(p["description"] and len(p["hashtags"]) >= 5)
            self.assertIn("#valorant", p["hashtags"])

    def test_same_shot_same_text_until_regenerated(self):
        e = self.entries(1)[0]
        a = titlegen.make_post(e, 1, 3, "P", variant=0)
        b = titlegen.make_post(e, 1, 3, "P", variant=0)
        c = titlegen.make_post(e, 1, 3, "P", variant=1)
        self.assertEqual(a, b)
        self.assertNotEqual(a["title"], c["title"])

    def test_second_project_gets_a_different_number(self):
        e = self.entries(1)[0]
        self.assertNotEqual(titlegen.make_post(e, 1, 7, "A")["code"], titlegen.make_post(e, 2, 7, "B")["code"])

    def test_trending_words_come_first_and_junk_is_dropped(self):
        post = titlegen.make_post(self.entries(1)[0], 1, 1, "P", trend_words=["clutchtime", "#x", "ok!"])
        self.assertIn("#clutchtime", post["hashtags"])
        self.assertNotIn("#x", post["hashtags"])           # too short to be a real tag

    def test_regenerate_one_and_all(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            proj = tmp / "P"
            proj.mkdir()
            ents = self.entries(3)
            for i, e in enumerate(ents, 1):
                e["post"] = titlegen.make_post(e, 1, i, "P")
            (proj / "shorts.json").write_text(json.dumps(ents))
            before = json.loads((proj / "shorts.json").read_text())
            self.assertEqual(titlegen.regenerate(proj, tmp, 2), 1)
            after = json.loads((proj / "shorts.json").read_text())
            self.assertEqual(before[0]["post"], after[0]["post"])           # the others are untouched
            self.assertNotEqual(before[1]["post"]["title"], after[1]["post"]["title"])
            self.assertEqual(titlegen.regenerate(proj, tmp, None), 3)
            with self.assertRaises(ValueError):
                titlegen.regenerate(proj, tmp, 9)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_trends_offline_returns_old_words_and_never_raises(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            def boom(q):
                raise ValueError("Cannot reach the internet for searching.")
            self.assertEqual(trends.refresh(tmp, boom), [])
            found = {"results": [{"title": "Top #ClutchTime #clutchtime #Ace tags", "text": "#valorant #shorts #retake #retake"}]}
            words = trends.refresh(tmp, lambda q: found, force=True)
            self.assertEqual(words[0], "clutchtime")
            self.assertNotIn("valorant", words)
            self.assertEqual(trends.refresh(tmp, boom), words)            # cached for a day, even offline
            self.assertEqual(trends.refresh(tmp, boom, force=True), words)  # offline refresh keeps the old list
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Popups(unittest.TestCase):
    def test_removed_kill_is_gone_and_the_rest_are_renumbered(self):
        kills = [10.0, 11.0, 12.0]
        all_lines = captions.kill_events(kills, 9.0, 20.0)
        self.assertEqual(len(all_lines), 3)
        self.assertIn("TRIPLE KILL", all_lines[2])
        left = captions.kill_events(kills, 9.0, 20.0, hide=[2])      # the 2nd was not yours
        self.assertEqual(len(left), 2)
        self.assertIn("DOUBLE KILL", left[1])
        self.assertNotIn("TRIPLE", " ".join(left))
        self.assertEqual(captions.kill_events(kills, 9.0, 20.0, hide=[1, 2, 3]), [])

    def test_text_layer_is_cleaned(self):
        self.assertEqual(pipeline.clean_text_layer({"hide_kills": ["2", 2, "x", 99, 1], "hide_headline": 1}),
                         {"hide_kills": [1, 2], "hide_popups": False, "hide_headline": True})
        self.assertEqual(pipeline.clean_text_layer(None)["hide_kills"], [])


class FullFrame(unittest.TestCase):
    def test_bar_colour_is_really_used_and_picture_is_whole(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            src = tmp / "w.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0xff0000:size=640x360:rate=25:duration=2",
                            "-pix_fmt", "yuv420p", str(src)], check=True)
            out = tmp / "o.mp4"
            editor.render({"aspect": "9:16", "resolution": 480, "fit": "bars", "bar_color": "white",
                           "segments": [{"source": str(src), "start": 0, "end": 1.5}]}, out, log=lambda *_: None)
            png = tmp / "f.png"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-frames:v", "1", "-vf", "scale=9:16", str(png)], check=True)
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(png), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True, check=True).stdout
            top = raw[:3]                                   # first pixel (top row) is a bar
            mid = raw[(8 * 9 + 4) * 3:(8 * 9 + 4) * 3 + 3]  # middle pixel is the red picture
            self.assertGreater(min(top), 200)               # white-ish
            self.assertGreater(mid[0], 180)
            self.assertLess(mid[1], 90)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_unknown_bar_colour_falls_back_to_black(self):
        self.assertEqual(editor._bar_color("zzz"), "000000")
        self.assertEqual(editor._bar_color("Gray"), "808080")
        self.assertEqual(editor._bar_color("#FFAA00"), "ffaa00")


if __name__ == "__main__":
    unittest.main()

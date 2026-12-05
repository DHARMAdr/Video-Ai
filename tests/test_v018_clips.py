"""
test_v018_clips.py - Clips tab: titles that stay in sync, and combining / sending / saving only ticked shots.

WHY: you found that gaming clips were all called "Kill 1" and that a changed title did not show on the card.
     You also asked to tick some shots (for example 1-3 of 4) and treat them as a group.
HOW: the real server and real ffmpeg on a tiny video, like test_v017_server.
HOW TO IMPROVE: add a Playwright check of the checkboxes (done in the mock run, not in this suite).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import combine, editor, titlegen   # noqa: E402
from shortsforge.app import server                   # noqa: E402


class Titles(unittest.TestCase):
    def test_generic_titles_are_detected(self):
        for t in ("Kill 1", "Double Kill", "Triple Kill", "kill 3", ""):
            self.assertTrue(titlegen.is_generic(t), t)
        self.assertFalse(titlegen.is_generic("Jett ace on Haven - 3 Dec"))

    def test_headline_is_distinct_and_short(self):
        a = titlegen.headline({"kills": [1, 2, 3]}, 1, 1, today=__import__("datetime").date(2026, 12, 3))
        b = titlegen.headline({"kills": [1, 2, 3]}, 1, 2, today=__import__("datetime").date(2026, 12, 3))
        self.assertNotEqual(a, b)
        self.assertLessEqual(len(a), 48)
        self.assertIn("Triple Kill", a)
        self.assertIn("3 Dec", a)

    def test_set_title_updates_title_and_post(self):
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "P"
            proj.mkdir()
            (proj / "shorts.json").write_text(json.dumps([{"title": "Kill 1", "post": {"code": "P1", "title": "P1 Kill 1"}}]))
            titlegen.set_title(proj, 1, "  My   new  title ")
            e = json.loads((proj / "shorts.json").read_text())[0]
            self.assertEqual(e["title"], "My new title")
            self.assertIn("My new title", e["post"]["title"])


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        os.environ["SHORTSFORGE_SAVE_DIR"] = str(cls.tmp / "saved")
        cls.src = cls.tmp / "long.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=40",
                        "-f", "lavfi", "-i", "sine=duration=40", "-shortest", "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(cls.src)], check=True)
        cls.out = cls.tmp / "out"
        cls.state = server.AppState(cls.out)
        cls.httpd = server.make_server(cls.state)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.state.port}"
        proj = cls.out / "Demo"
        (proj / "clips").mkdir(parents=True)
        entries = []
        for i, (a, b) in enumerate([(1, 4), (6, 9), (11, 14), (16, 19)], 1):
            name = f"clip_{i}.mp4"
            editor.render({"aspect": "9:16", "resolution": 360, "segments": [{"source": str(cls.src), "start": a, "end": b}]},
                          proj / "clips" / name, log=lambda *_: None)
            entries.append({"file": name, "start": a, "end": b, "title": "Kill 1", "kills": [a + 1], "hashtags": []})
        (proj / "shorts.json").write_text(json.dumps(entries))
        (proj / "project.json").write_text(json.dumps({"video": str(cls.src), "duration": 40, "output": {"aspect": "9:16"}}))

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        os.environ.pop("SHORTSFORGE_SAVE_DIR", None)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if data is None else "POST")
        req.add_header("X-Token", self.state.token)
        if data:
            req.add_header("Content-Type", "application/json")
        return json.loads(urllib.request.urlopen(req, timeout=60).read())

    def wait(self, job):
        for _ in range(240):
            r = self.call(f"/api/job?id={job}&since=0")
            if r.get("status") not in ("running", "queued", "paused"):
                return r
            time.sleep(0.5)
        self.fail("job did not finish")

    def test_1_clip_title_route_returns_new_title(self):
        r = self.call("/api/clip_title", {"project": "Demo", "number": 2, "title": "Haven ace  clutch"})
        self.assertEqual(r["shorts"][1]["title"], "Haven ace clutch")
        again = self.call("/api/project?name=Demo")
        self.assertEqual(again["shorts"][1]["title"], "Haven ace clutch")

    def test_2_combine_only_ticked(self):
        r = self.call("/api/strip_build", {"project": "Demo", "aspect": "16:9", "size": 360, "keep_captions": False, "numbers": [1, 3]})
        done = self.wait(r["job"])
        self.assertEqual(done["status"], "done", done)
        p = self.call("/api/project?name=Demo")
        self.assertEqual(len(p["combined"]), 1)
        c = p["combined"][0]
        self.assertEqual(c["numbers"], [1, 3])
        self.assertEqual(c["pieces"], 2)
        self.assertAlmostEqual(c["seconds"], 6, delta=1)
        self.assertIsNone(p["strip"])                 # "All shots" video was not touched
        self.__class__.cid = c["id"]

    def test_3_combined_to_editor_and_delete(self):
        self.call("/api/strip_editor", {"project": "Demo", "id": self.cid})
        names = [s["name"] for s in self.call("/api/seq", {"do": "list"})["sequences"]]
        self.assertTrue(any("1, 3" in n or "1,3" in n for n in names), names)
        self.call("/api/combined_delete", {"project": "Demo", "id": self.cid})
        self.assertEqual(self.call("/api/project?name=Demo")["combined"], [])

    def test_4_bad_id_rejected(self):
        with self.assertRaises(Exception):
            self.call("/api/combined_delete", {"project": "Demo", "id": "../x"})

    def test_5_ticked_shots_to_editor(self):
        self.call("/api/shots_editor", {"project": "Demo", "numbers": [2, 4]})
        seqs = self.call("/api/seq", {"do": "list"})["sequences"]
        self.assertTrue(any("2, 4" in s["name"] for s in seqs), seqs)
        with self.assertRaises(Exception):
            self.call("/api/shots_editor", {"project": "Demo", "numbers": []})

    def test_6_save_ticked(self):
        r = self.call("/api/save", {"project": "Demo", "numbers": [1, 2]})
        self.assertEqual(r["count"], 2)

    def test_7_numbers_helper_cleans_input(self):
        self.assertEqual(server._numbers([3, 1, 1, "x", True, 0, -2, 5]), [1, 3, 5])
        self.assertEqual(combine._range_text([1, 2, 3, 5]), "1-3, 5")


if __name__ == "__main__":
    unittest.main()

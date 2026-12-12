"""v0.24 tests: effect packs (safe scan), random export title, legal route, cutout route. unittest style (the build machine has no pytest)."""
import io, json, sys, tempfile, unittest, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shortsforge import packs, titlegen


def make_zip(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("repo-HEAD/LICENSE", "MIT License\nCopyright")
        z.writestr("repo-HEAD/effects/fire_overlay.webm", b"x" * 50)
        z.writestr("repo-HEAD/stickers/star.png", b"x" * 20)
        z.writestr("repo-HEAD/sfx/boom.wav", b"x" * 20)
        z.writestr("repo-HEAD/luts/warm.cube", b"x" * 20)
        z.writestr("repo-HEAD/fonts/Bold.ttf", b"x" * 20)
        z.writestr("repo-HEAD/transitions/swipe.mp4", b"x" * 20)
        z.writestr("repo-HEAD/install.py", "print('hi')")          # code: must never be taken
        z.writestr("repo-HEAD/tool.exe", b"MZ")
        z.writestr("repo-HEAD/../evil.png", b"x")                   # zip-slip attempt
        z.writestr("repo-HEAD/README.md", "hello")


class PackTests(unittest.TestCase):
    def test_url_rules(self):
        self.assertEqual(packs.parse_repo_url("https://github.com/a/b"), ("a", "b"))
        self.assertEqual(packs.parse_repo_url("https://github.com/a/b.git"), ("a", "b"))
        self.assertEqual(packs.parse_repo_url("https://github.com/a/b/tree/main/x"), ("a", "b"))
        for bad in ("https://evil.com/a/b", "file:///etc/passwd", "github.com", "", None):
            with self.assertRaises(ValueError):
                packs.parse_repo_url(bad)

    def test_scan_keeps_data_only_and_sorts(self):
        with tempfile.TemporaryDirectory() as t:
            z = Path(t) / "r.zip"; make_zip(z)
            info = packs.scan_zip(z, Path(t) / "out")
            names = {i["name"]: i for i in info["items"]}
            self.assertNotIn("install", names); self.assertNotIn("tool", names); self.assertNotIn("evil", names)
            self.assertEqual(names["fire_overlay"]["tab"], "effects")
            self.assertEqual(names["star"]["tab"], "stickers")
            self.assertEqual(names["boom"]["tab"], "media")
            self.assertEqual(names["warm"]["tab"], "looks")
            self.assertEqual(names["Bold"]["tab"], "text")
            self.assertEqual(names["swipe"]["tab"], "transitions")
            self.assertIn("MIT", info["license"])
            self.assertTrue(all(not (Path(t) / "out" / i["file"]).parent != (Path(t) / "out") for i in info["items"]))
            self.assertFalse(any(p.suffix in (".py", ".exe") for p in (Path(t) / "out").iterdir()))

    def test_add_send_library_remove(self):
        with tempfile.TemporaryDirectory() as t:
            def fake(req, timeout=0):
                b = io.BytesIO(); make_zip(b); b.seek(0); return b
            fakez = io.BytesIO(); make_zip(fakez)
            class R(io.BytesIO):
                def __enter__(self): return self
                def __exit__(self, *a): pass
            m = packs.add_pack(t, "https://github.com/a/b", opener=lambda req, timeout=0: R(fakez.getvalue()))
            self.assertEqual(m["id"], "a__b"); self.assertFalse(m["sent"])
            self.assertEqual(packs.library_items(t), [])                 # not sent yet: the editor sees nothing
            packs.send(t, "a__b", True)
            items = packs.library_items(t)
            kinds = sorted(i["kind"] for i in items)
            self.assertEqual(kinds, ["audio", "image", "video", "video"])
            self.assertTrue(all(Path(i["path"]).is_file() for i in items))
            self.assertEqual(packs.list_packs(t)[0]["id"], "a__b")
            packs.remove(t, "a__b"); self.assertEqual(packs.list_packs(t), [])
            with self.assertRaises(ValueError): packs.detail(t, "a__b")
            with self.assertRaises(ValueError): packs.detail(t, "../../etc")

    def test_bad_zip_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as t:
            class R(io.BytesIO):
                def __enter__(self): return self
                def __exit__(self, *a): pass
            with self.assertRaises(ValueError):
                packs.add_pack(t, "https://github.com/a/b", opener=lambda req, timeout=0: R(b"not a zip"))
            self.assertEqual(packs.list_packs(t), [])


class TitleTests(unittest.TestCase):
    def test_random_game_title(self):
        a, b = titlegen.export_title("s1"), titlegen.export_title("s1")
        self.assertEqual(a, b)                                          # same seed, same title (testable)
        self.assertTrue(0 < len(a) <= 90)
        self.assertGreater(len({titlegen.export_title() for _ in range(30)}), 5)   # random when no seed

    def test_export_uses_it_when_empty(self):
        src = (Path(__file__).resolve().parent.parent / "shortsforge" / "app" / "edits.py").read_text(encoding="utf-8")
        self.assertIn("titlegen.export_title", src)


class PageTests(unittest.TestCase):
    root = Path(__file__).resolve().parent.parent / "shortsforge" / "app"

    def test_legal_pages_packed_and_linked(self):
        for n in ("privacy", "terms", "cookies", "refund", "accessibility"):
            self.assertTrue((self.root / "static" / "legal" / f"{n}.html").is_file(), n)
        html = (self.root / "static" / "index.html").read_text(encoding="utf-8")
        for token in ('data-legal="privacy"', 'id="legalDlg"', "SF.ask", "askyes", 'id="eTabs"', 'id="packScan"'):
            self.assertIn(token, html)
        self.assertNotIn("confirm(", "".join((self.root / "static" / f).read_text(encoding="utf-8") for f in ("editor.js", "find.js", "teach.js")).replace("SF.ask(", "").replace("await confirm", "x"))
        self.assertIn('"/api/legal"', (self.root / "server.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()


class RefTests(unittest.TestCase):
    def test_reference_scan_finds_the_red_frames(self):
        import subprocess
        import cv2
        import numpy as np
        from shortsforge import teach_refs
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            # a 6 s video: grey, with a red "blood" flash from 3 s to 4 s
            vid = t / "v.mp4"
            writer = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 180))
            for i in range(60):
                frame = np.full((180, 320, 3), 90, np.uint8)
                if 30 <= i < 40:
                    frame[:, :] = (20, 20, 200)
                writer.write(frame)
            writer.release()
            ref = t / "ref.png"
            cv2.imwrite(str(ref), np.full((90, 160, 3), (20, 20, 200), np.uint8))
            teach_refs.add_reference(t, ref, "blood")
            self.assertEqual(len(teach_refs.list_references(t)), 1)
            best = teach_refs.scan_video(t, vid, 0, 6, 0.5, top=3)
            self.assertTrue(3.0 <= best[0]["time"] <= 4.0, best)
            teach_refs.remove_reference(t, "ref_001.png")
            self.assertEqual(teach_refs.list_references(t), [])
            with self.assertRaises(ValueError):
                teach_refs.scan_video(t, vid)
            with self.assertRaises(ValueError):
                teach_refs.add_reference(t, t / "nothing.png")


class ForgePanelTests(unittest.TestCase):
    def test_panel_commands(self):
        from shortsforge.app import router
        self.assertEqual(router.parse("make the library panel small"), {"intent": "panel", "name": "Library", "op": "small"})
        self.assertEqual(router.parse("close the timelines panel")["op"], "close")
        self.assertNotEqual((router.parse("cut the timeline from 2 to 4 minutes") or {}).get("intent"), "panel")
        self.assertNotEqual((router.parse("make 5 shorts") or {}).get("intent"), "panel")

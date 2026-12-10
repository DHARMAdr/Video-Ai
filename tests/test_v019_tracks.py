"""
Tests for v0.19: many tracks inside ONE timeline, per-clip look, frame by frame, player keys.

WHY: tracks change what the finished video contains (hidden rows must disappear, muted rows must be
silent, the layer number decides who covers whom). These tests lock that in without needing a browser.
The window behaviour (dragging, buttons) is checked by the browser mock, not here.
HOW TO IMPROVE: add a real ffmpeg render test for a muted overlay track and listen to the audio level.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shortsforge import editor, editor_layers, tracks


class TrackRules(unittest.TestCase):
    def sample(self):
        return {"segments": [{"volume": 1}],
                "tracks": [{"id": "main", "name": "V1"}, {"id": "a", "name": "A", "muted": True},
                           {"id": "b", "name": "B", "volume": 2, "layer": 5}, {"id": "c", "name": "C", "hidden": True, "layer": 3}],
                "overlays": [{"track": "b", "volume": 0.5, "n": 1}, {"track": "a", "volume": 1, "n": 2}, {"track": "c", "n": 3}, {"n": 4}],
                "texts": [{"track": "c"}, {"track": "b"}],
                "audio": [{"track": "a"}, {"track": "b", "volume": 1}, {"track": "c"}]}

    def test_no_tracks_means_nothing_changes(self):
        tl = {"segments": [], "overlays": [{"n": 1}]}
        self.assertIs(tracks.apply(tl), tl)

    def test_hidden_track_is_left_out(self):
        out = tracks.apply(self.sample())
        self.assertNotIn(3, [o["n"] for o in out["overlays"]])
        self.assertEqual(len(out["texts"]), 1)
        self.assertEqual(len(out["audio"]), 1)

    def test_muted_track_is_silent_but_picture_stays(self):
        out = tracks.apply(self.sample())
        muted = [o for o in out["overlays"] if o["n"] == 2][0]
        self.assertEqual(muted["volume"], 0.0)

    def test_track_volume_multiplies_clip_volume(self):
        out = tracks.apply(self.sample())
        self.assertEqual([o for o in out["overlays"] if o["n"] == 1][0]["volume"], 1.0)
        self.assertEqual(out["audio"][0]["volume"], 2.0)

    def test_layer_decides_the_drawing_order_not_the_row_order(self):
        out = tracks.apply(self.sample())
        self.assertEqual([o["n"] for o in out["overlays"]], [2, 4, 1])     # layer 5 is drawn last = on top

    def test_main_row_mute_and_volume(self):
        tl = {"segments": [{"volume": 1}], "tracks": [{"id": "main", "muted": True}]}
        self.assertEqual(tracks.apply(tl)["segments"][0]["volume"], 0.0)
        tl = {"segments": [{"volume": 1}], "tracks": [{"id": "main", "volume": 0.5}]}
        self.assertEqual(tracks.apply(tl)["segments"][0]["volume"], 0.5)

    def test_bad_track_data_is_ignored(self):
        got = tracks.clean_tracks([None, 5, {"id": ""}, {"id": "x" * 99, "name": "y" * 99, "volume": "loud", "layer": "up"}, {"id": "x" * 24}])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["volume"], 1.0)
        self.assertLessEqual(len(got[0]["name"]), 40)
        self.assertEqual(len(tracks.clean_tracks([{"id": str(i)} for i in range(300)])), tracks.MAX_TRACKS)

    def test_the_render_check_applies_tracks(self):
        with tempfile.TemporaryDirectory() as t:
            video = Path(t) / "a.mp4"
            video.write_bytes(b"x")
            tl = {"aspect": "9:16", "segments": [{"source": str(video), "start": 0, "end": 3}],
                  "tracks": [{"id": "main"}, {"id": "h", "hidden": True}],
                  "overlays": [{"kind": "sticker", "source": "star", "start": 0, "end": 2, "track": "h"},
                               {"kind": "sticker", "source": "circle", "start": 0, "end": 2}]}
            try:
                plan = editor.clean(tl)
            except ValueError as exc:                      # a fake file may be refused by other checks: that is fine here
                self.skipTest(str(exc))
            self.assertEqual([o["source"] for o in plan["overlays"]], ["circle"])


class ClipLook(unittest.TestCase):
    def test_overlay_look_is_kept_and_limited(self):
        got = editor_layers.clean_overlays([{"kind": "sticker", "source": "star", "start": 0, "end": 2,
                                             "brightness": 9, "contrast": 0, "saturation": 99, "clarity": -5}])
        o = got[0]
        self.assertEqual((o["brightness"], o["contrast"], o["saturation"], o["clarity"]), (0.5, 0.5, 3.0, -1.0))

    def test_look_chain_only_when_changed(self):
        self.assertEqual(editor_layers.look_chain({}), [])
        chain = " ".join(editor_layers.look_chain({"brightness": 0.2, "contrast": 1.3, "saturation": 0.5}))
        self.assertIn("lutrgb", chain)
        self.assertIn("colorchannelmixer", chain)
        self.assertNotIn("eq=", chain)                     # eq would throw away see-through pixels

    def test_segment_clarity_is_clamped(self):
        with tempfile.TemporaryDirectory() as t:
            video = Path(t) / "a.mp4"
            video.write_bytes(b"x")
            try:
                plan = editor.clean({"segments": [{"source": str(video), "start": 0, "end": 3, "clarity": 7}]})
            except ValueError as exc:
                self.skipTest(str(exc))
            self.assertEqual(plan["segments"][0]["clarity"], 1.0)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is not installed")
class RealRender(unittest.TestCase):
    def test_overlay_track_with_look_renders(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            video = t / "a.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=3",
                            "-f", "lavfi", "-i", "sine=duration=3", "-shortest", "-pix_fmt", "yuv420p", str(video)], check=True)
            tl = {"aspect": "9:16", "resolution": 360,
                  "segments": [{"source": str(video), "start": 0, "end": 2, "clarity": 0.5}],
                  "tracks": [{"id": "main"}, {"id": "x", "layer": 4}, {"id": "h", "hidden": True}],
                  "overlays": [{"kind": "video", "source": str(video), "start": 0, "end": 2, "src_start": 0.5, "scale": 0.5, "track": "x",
                                "brightness": 0.2, "contrast": 1.2, "saturation": 0.3, "clarity": 0.6},
                               {"kind": "sticker", "source": "star", "start": 0, "end": 2, "track": "h"}]}
            try:
                length = editor.render(tl, t / "out.mp4", preview=True)
            except Exception as exc:                       # an ffmpeg build without a filter: report, do not hide
                self.fail(f"render failed: {exc}")
            self.assertTrue((t / "out.mp4").exists())
            self.assertGreater(length, 1.5)


class UiPiecesExist(unittest.TestCase):
    """Cheap guard: the v0.19 window pieces must stay in the shipped files (behaviour is checked in a browser mock)."""

    def _read(self, name):
        import shortsforge
        return (Path(shortsforge.__file__).parent / "app" / "static" / name).read_text(encoding="utf-8")

    def test_page_has_track_heads_frame_bar_and_icon_size(self):
        html = self._read("index.html")
        for needle in ("eHeads", "eFrameBar", "eExtract", "eAddTrack", 'data-icons', "iconSel", "syncChat", "pflash"):
            self.assertIn(needle, html, needle)

    def test_editor_has_track_and_player_code(self):
        js = self._read("editor.js")
        for needle in ("ensureTracks", "pieceToTrack", "extractRange", "setFrameMode", "stepFrames", "trackMenu", "lockedItem"):
            self.assertIn(needle, js, needle)

    def test_every_icon_used_by_the_new_buttons_exists(self):
        import re
        icons = self._read("icons.js")
        for name in ("lock", "lock-open", "eye-off", "ellipsis", "step-forward", "step-back", "frame", "list-plus", "chevrons-left", "chevrons-right", "arrow-up-to-line"):
            self.assertRegex(icons, r'"%s":' % re.escape(name))


if __name__ == "__main__":
    unittest.main()

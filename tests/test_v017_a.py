"""
test_v017_a.py - the first v0.17 fixes: one save folder, "Edit in editor" from the ORIGINAL video into a new sequence.

WHY: your report said (1) Clips and the Editor saved in different places, (2) "Edit in editor" only
     offered the long video or a finished 9:16 file, so "original" export was just blurry bars,
     (3) the combined video could not be exported and the shots seemed to vanish.
HOW: real ffmpeg on a small generated video and the real modules (no mocks of our own code).
HOW TO IMPROVE: add a test through the HTTP server once a test client exists.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import combine, editor, ingest, savepc, sequences, timeline_ops   # noqa: E402
from shortsforge.app import edits   # noqa: E402


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.save_root = self.tmp / "saved"
        os.environ["SHORTSFORGE_SAVE_DIR"] = str(self.save_root)
        self.src = self.tmp / "game.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=30",
                        "-f", "lavfi", "-i", "sine=duration=30", "-shortest", "-pix_fmt", "yuv420p", str(self.src)], check=True)
        self.out = self.tmp / "out"
        self.proj = self.out / "Game"
        (self.proj / "clips").mkdir(parents=True)
        entries = []
        for i, (a, b) in enumerate([(2, 6), (10, 15), (20, 24)], 1):
            name = f"clip_{i}.mp4"
            editor.render({"aspect": "9:16", "resolution": 480, "segments": [{"source": str(self.src), "start": a, "end": b}]},
                          self.proj / "clips" / name, log=lambda *_: None)
            entries.append({"file": name, "start": a, "end": b, "title": "kill, double kill", "hashtags": []})
        (self.proj / "shorts.json").write_text(json.dumps(entries), encoding="utf-8")
        (self.proj / "project.json").write_text(json.dumps({"video": str(self.src), "output": {"aspect": "9:16"}}), encoding="utf-8")

    def tearDown(self):
        os.environ.pop("SHORTSFORGE_SAVE_DIR", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def size(self, path):
        info = ingest.probe(Path(path))
        return info["width"], info["height"]


class SaveFolder(Fixture):
    def test_editor_export_goes_to_the_same_root_as_save_to_pc(self):
        tl = {"aspect": "9:16", "resolution": 480, "segments": [{"source": str(self.src), "start": 0, "end": 2}],
              "outputs": [{"aspect": "16:9", "resolution": 480}]}
        done = edits.export_and_save(self.out, tl, "Both", log=lambda *_: None)
        self.assertEqual(len(done["saved_files"]), 2)
        for f in done["saved_files"]:
            self.assertTrue(Path(f).is_file())
        clips = savepc.save_clips(self.proj)
        self.assertEqual(Path(done["saved_to"]).parent, Path(clips["folder"]).parent)   # same root folder
        self.assertEqual(Path(done["saved_to"]).parent, self.save_root)

    def test_preview_is_not_copied_and_a_save_failure_keeps_the_export(self):
        tl = {"aspect": "9:16", "resolution": 480, "segments": [{"source": str(self.src), "start": 0, "end": 1}]}
        done = edits.export_and_save(self.out, tl, log=lambda *_: None, preview=True)
        self.assertNotIn("saved_to", done)
        os.environ["SHORTSFORGE_SAVE_DIR"] = str(self.src / "nope")      # a FILE, so the folder cannot be made
        done = edits.export_and_save(self.out, tl, "x", log=lambda *_: None)
        self.assertIn("save_error", done)
        self.assertTrue((self.out / done["file"]).is_file())            # the video itself is kept


class EditInEditor(Fixture):
    def test_shot_is_cut_from_the_original_not_the_finished_clip(self):
        tl, title, note = combine.shot_timeline(self.proj, 2)
        seg = tl["segments"][0]
        self.assertEqual((seg["source"], seg["start"], seg["end"]), (str(self.src), 10.0, 15.0))
        self.assertEqual(note, "")

    def test_fallback_to_the_finished_file_says_so(self):
        self.src.unlink()
        tl, _, note = combine.shot_timeline(self.proj, 1)
        self.assertTrue(tl["segments"][0]["source"].endswith("clip_1.mp4"))
        self.assertIn("original video is missing", note)

    def test_new_sequence_leaves_sequence_one_alone(self):
        draft = timeline_ops.Draft(self.out)
        draft.apply(timeline_ops.add_video, str(self.src))           # sequence 1 = the uploaded video
        before = json.dumps(draft.load(), sort_keys=True)
        r = combine.shot_to_sequence(self.proj, self.out, 2)
        self.assertEqual(r["added"], "Shot 2 - kill, double kill")
        rows = sequences.listing(self.out)["sequences"]
        self.assertEqual([x["name"] for x in rows], ["Sequence 1", "Shot 2 - kill, double kill"])
        self.assertTrue(rows[1]["active"])
        sequences.switch(self.out, "Sequence 1")
        self.assertEqual(json.dumps(draft.load(), sort_keys=True), before)   # the original is untouched
        again = combine.shot_to_sequence(self.proj, self.out, 2)
        self.assertEqual(again["added"], "Shot 2 - kill, double kill (2)")   # names stay unique

    def test_editing_one_sequence_never_changes_another(self):
        combine.shot_to_sequence(self.proj, self.out, 1)
        combine.shot_to_sequence(self.proj, self.out, 1)
        draft = timeline_ops.Draft(self.out)
        draft.apply(timeline_ops.remove_range, 0.0, 2.0)             # cut inside the active copy
        self.assertAlmostEqual(timeline_ops.total_length(draft.load()), 2, delta=0.1)
        sequences.switch(self.out, "Shot 1 - kill, double kill")     # the empty first tab was reused for copy 1
        self.assertAlmostEqual(timeline_ops.total_length(draft.load()), 4, delta=0.1)   # still the whole shot

    def test_original_shape_export_is_really_wide_not_blurry_bars(self):
        tl, _, _ = combine.shot_timeline(self.proj, 1)
        tl["aspect"], tl["resolution"] = "original", 0
        target = self.tmp / "wide.mp4"
        editor.render(tl, target, log=lambda *_: None)
        self.assertEqual(self.size(target), (1280, 720))             # the real picture, no bars

    def test_combined_strip_stays_in_the_project_and_opens_in_a_new_sequence(self):
        info = combine.make_strip(self.proj, log=lambda *_: None)
        self.assertEqual(info["pieces"], 3)
        self.assertEqual(len(json.loads((self.proj / "shorts.json").read_text())), 3)   # shots still listed
        self.assertTrue((self.proj / "_strip" / "strip.mp4").is_file())
        combine.strip_to_editor(self.proj, self.out)
        names = [r["name"] for r in sequences.listing(self.out)["sequences"]]
        self.assertTrue(names[-1].startswith("All shots - Game"))

    def test_old_combine_of_finished_clips_can_be_exported_again(self):
        done = combine.combine(self.proj, self.out, log=lambda *_: None)
        combined = self.out / done["file"]
        tl = {"aspect": "original", "resolution": 480, "segments": [{"source": str(combined), "start": 0, "end": 3}],
              "outputs": [{"aspect": "16:9", "resolution": 480}]}
        out = edits.export_and_save(self.out, tl, "again", log=lambda *_: None)
        self.assertEqual(len(out["files"]), 2)


class Originals(Fixture):
    def test_first_upload_is_sequence_one_second_upload_is_sequence_two(self):
        sequences.register_original(self.out, "Game", self.src, 30.0)
        rows = sequences.listing(self.out)["sequences"]
        self.assertEqual([r["name"] for r in rows], ["Game"])                   # the empty first tab was filled
        other = self.tmp / "other.mp4"
        shutil.copy(self.src, other)
        sequences.register_original(self.out, "Second game", other, 30.0)
        sequences.register_original(self.out, "Second game", other, 30.0)       # asking twice adds nothing
        rows = sequences.listing(self.out)["sequences"]
        self.assertEqual([r["name"] for r in rows], ["Game", "Second game"])
        self.assertTrue(rows[0]["active"])                                      # your current tab is not switched

    def test_shot_edit_after_two_uploads_leaves_both_originals(self):
        sequences.register_original(self.out, "Game", self.src, 30.0)
        combine.shot_to_sequence(self.proj, self.out, 1)
        names = [r["name"] for r in sequences.listing(self.out)["sequences"]]
        self.assertEqual(names[0], "Game")
        self.assertTrue(names[1].startswith("Shot 1"))


if __name__ == "__main__":
    unittest.main()

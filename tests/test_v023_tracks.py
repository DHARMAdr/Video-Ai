"""v0.23: starter rows keep their kind, role and keep flags when the timeline is saved and cleaned."""
import unittest
from shortsforge import tracks


class StarterRowTests(unittest.TestCase):
    def test_kind_role_keep_survive_clean(self):
        raw = [{"id": "ov", "name": "V2", "kind": "v", "role": "Overlay", "keep": True},
               {"id": "main", "name": "clip", "seeded": True, "role": "Main video", "kind": "v"}]
        out = {t["id"]: t for t in tracks.clean_tracks(raw)}
        self.assertEqual(out["ov"]["role"], "Overlay"); self.assertTrue(out["ov"]["keep"]); self.assertEqual(out["ov"]["kind"], "v")
        self.assertTrue(out["main"]["seeded"])

    def test_bad_values_dropped(self):
        out = tracks.clean_tracks([{"id": "a", "kind": 5, "role": None, "keep": 0}])[0]
        self.assertNotIn("kind", out); self.assertNotIn("role", out); self.assertNotIn("keep", out)


if __name__ == "__main__":
    unittest.main()

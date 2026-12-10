"""v0.20: the general "main subject" cut-out. Without the model file it must still work (plain colour / GrabCut);
with the model file (u2netp.onnx) it must find a bright object on a dark busy picture."""
import os
import unittest

import numpy as np

from shortsforge import matting, paths


def picture():
    rng = np.random.default_rng(1)
    img = rng.integers(0, 60, (120, 160, 3)).astype(np.uint8)          # dark noisy background
    img[40:90, 55:110] = (230, 180, 40)                                  # bright "animal" in the middle
    return img


class SubjectMatte(unittest.TestCase):
    def test_works_without_the_model(self):
        os.environ["SHORTSFORGE_MODELS"] = os.devnull
        try:
            self.assertIsNone(matting.salient_matte(picture()) if paths.model_file(matting.SALIENT_NAME) is None else None)
            m = matting.subject_matte(picture())
        finally:
            os.environ.pop("SHORTSFORGE_MODELS", None)
        self.assertEqual(m.shape, (120, 160))
        self.assertGreater(float(m[65, 80]), 0.5)          # the bright block is kept
        self.assertLess(float(m[3, 3]), 0.5)               # the corner is background

    @unittest.skipUnless(paths.model_file("u2netp.onnx"), "model file not installed here")
    def test_net_finds_the_object(self):
        m = matting.salient_matte(picture())
        self.assertEqual(m.shape, (120, 160))
        self.assertGreater(float(m[65, 80]), float(m[3, 3]))


if __name__ == "__main__":
    unittest.main()

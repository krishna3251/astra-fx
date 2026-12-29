import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from punch_demo import FPS, N, generate
from zoom_punch import CLI, analyze, read, run


class ZoomPunch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        generate(cls.root)
        cls.reference = cls.root / "reference.mp4"
        cls.clip = cls.root / "clip.mp4"

    def test_motion(self):
        data = analyze(*read(self.reference))
        self.assertEqual(data["cut"], 48)
        self.assertIn(data["peak"], (47, 48))
        truth = json.loads((self.root / "truth.json").read_text())
        for row, target in zip(data["frames"], truth, strict=True):
            for key, tolerance in [
                ("scale", 0.02),
                ("rotation", 0.4),
                ("x", 2),
                ("y", 2),
            ]:
                self.assertAlmostEqual(row[key], target[key], delta=tolerance)
        self.assertGreater(data["frames"][47]["brightness_delta"], 20)
        self.assertGreater(data["frames"][47]["blur"], 0)
        self.assertAlmostEqual(data["frames"][data["peak"]]["easing"], 1.0)

    def test_no_transition(self):
        with self.assertRaises(ValueError):
            analyze(*read(self.clip))

    @unittest.skipUnless(
        shutil.which(CLI), "Install EffectCraft 0.27.0 for integration"
    )
    def test_render(self):
        out = self.root / "review"
        run(self.reference, self.clip, out)
        compare, fps = read(out / "compare.mp4")
        self.assertEqual(
            (len(compare), fps, compare[0].shape), (N, FPS, (424, 1280, 3))
        )
        rendered, _ = read(out / "render.mp4")
        ref, _ = read(self.reference)
        src, _ = read(self.clip)

        def error(frames):
            return np.mean(
                [
                    np.abs(a.astype(float) - b).mean()
                    for a, b in zip(frames[40:57], ref[40:57])
                ]
            )

        self.assertLess(error(rendered), 0.5 * error(src))
        self.assertTrue((out / "strip.png").is_file())
        self.assertTrue((out / "punch.ecproj").is_file())

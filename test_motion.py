import json
import shutil
import subprocess
import unittest
from pathlib import Path

from motion import evaluate, load, sample, upgrade, validate

ROOT = Path(__file__).resolve().parent


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.doc = load(ROOT / "push.json")
        self.keys = self.doc["tracks"]["zoom"]

    def test_auto_does_not_pause_or_overshoot(self):
        incoming = evaluate(self.keys, 22 - 1e-6)[1]
        outgoing = evaluate(self.keys, 22)[1]
        self.assertGreater(incoming, 0)
        self.assertAlmostEqual(incoming, outgoing, places=7)
        values = [evaluate(self.keys, f/10)[0] for f in range(451)]
        self.assertEqual(values, sorted(values))
        self.assertEqual(evaluate(self.keys, 45), (1.34, 0))

    def test_time_handles_are_inverted(self):
        # Parameter u=.5 gives time .2 and value .5 for these controls.
        track = [{"f": 0, "v": 0, "mode": "bezier", "cp": [.05, 0, .15, 1]},
                 {"f": 100, "v": 1, "mode": "auto"}]
        self.assertAlmostEqual(evaluate(track, 20)[0], .5, places=9)
        self.assertEqual(evaluate(track, -1), (0, 0))
        self.assertEqual(evaluate(track, 101), (1, 0))

    def test_analytic_velocity(self):
        for f in [11.25, 35, 50.25, 70]:
            a, b = [evaluate(self.keys, f+t)[0] for t in (-.001, .001)]
            self.assertAlmostEqual((b-a)/.002, evaluate(self.keys, f)[1], places=7)

    def test_hold_and_linear(self):
        self.keys[0]["mode"] = "hold"
        self.keys[1]["mode"] = "linear"
        self.assertEqual(evaluate(self.keys, 21.999), (1.04, 0))
        self.assertAlmostEqual(evaluate(self.keys, 33.5)[0], 1.22)
        self.assertAlmostEqual(evaluate(self.keys, 22)[1], .24/23)

    def test_track_independence(self):
        before = sample(self.doc, 40)
        self.keys[1]["f"] = 31
        after = sample(self.doc, 40)
        self.assertNotEqual(before.pop("zoom"), after.pop("zoom"))
        self.assertEqual(before, after)

    def test_upgrade_legacy_preserves_easing(self):
        old = load(ROOT / "impact.json")
        d = upgrade(old)
        self.assertEqual(old["version"], "0.1")
        self.assertAlmostEqual(sample(d, 38.25)["zoom"], 1.075 + .195 * .15625)
        self.assertEqual(sample(d, 45)["y"], 0)

    def test_invalid_controls_and_keys(self):
        for cp in [[.3, 1, .2, 1], [.2, 4, .9, 2], [0, 1, .3, 1], [1], None]:
            self.keys[2]["cp"] = cp
            with self.assertRaises(ValueError):
                validate(self.doc)
        self.keys[2]["cp"] = [.1, 1, .6, 1]
        self.keys[1]["f"] = 45
        with self.assertRaises(ValueError):
            validate(self.doc)

    @unittest.skipUnless(shutil.which("node"), "Node required for JS parity check")
    def test_editor_and_renderer_agree(self):
        script = """
        const {validate, sample} = require('./editor/curves.js')
        const demo = require('fs').readFileSync('editor/demo.js','utf8').split('=')[1]
        const p = validate(JSON.parse(demo))
        if (JSON.stringify(p)!==JSON.stringify(require('./push.json'))) throw Error('Demo changed')
        p.tracks.y[0].mode='hold'
        p.tracks.x[0].mode='linear'
        const result = Object.values(p.tracks).map(ks =>
          Array.from({length: 361}, (_,i)=>sample(ks,i/4)))
        console.log(JSON.stringify(result))
        """
        out = subprocess.check_output(["node", "-e", script], cwd=ROOT)
        self.doc["tracks"]["y"][0]["mode"] = "hold"
        self.doc["tracks"]["x"][0]["mode"] = "linear"
        for keys, results in zip(self.doc["tracks"].values(), json.loads(out), strict=True):
            for i, (v, speed) in enumerate(results):
                expected = evaluate(keys, i/4)
                self.assertAlmostEqual(v, expected[0], places=9)
                self.assertAlmostEqual(speed, expected[1], places=9)

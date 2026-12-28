import sys
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from astra import source_indices
from motion import PRESETS, TimeMap, evaluate, link_key, load, upgrade, validate

ROOT = Path(__file__).resolve().parent


def speed(points, mode="linear"):
    return [{"f": f, "v": v, "mode": mode} for f, v in points]


class RampTests(unittest.TestCase):
    def setUp(self):
        self.doc = load(ROOT/"ramp.json")
        self.ks = self.doc["tracks"]["speed"]

    def test_legacy_is_real_time(self):
        for file in ("impact.json", "push.json"):
            d = upgrade(load(ROOT/file))
            validate(d)
            self.assertEqual(d["version"], "0.3")
            for f in (0, 20, 44.2, 89):
                self.assertAlmostEqual(TimeMap(d["tracks"]["speed"])(f), f)

    def test_integral_and_freeze(self):
        clock = TimeMap(speed([(0, 0), (20, 2), (30, 0), (45, 0)]))
        self.assertAlmostEqual(clock(10), 5)
        self.assertAlmostEqual(clock(20), 20)
        self.assertAlmostEqual(clock(45), 30)
        self.assertEqual(clock(38), clock(30))
        step = TimeMap(speed([(0, 2), (12, 0), (20, 1)], "hold"))
        self.assertEqual(step(11), 22)
        self.assertEqual(step(20), 24)

    def test_demo_clock(self):
        clock = TimeMap(self.ks)
        for f in [0, 60, 120, 178, 179]:
            self.assertAlmostEqual(clock(f), f, places=8)
        samples = [clock(f) for f in range(180)]
        self.assertEqual(samples, sorted(samples))
        self.assertLess(clock(15), 15)
        self.assertGreater(clock(90), 90)

    def test_nonlinear_time_derivative(self):
        for mode in (*PRESETS, "auto", "ease", "bezier"):
            keys = speed([(0, .15), (40, 2), (80, 1)])
            keys[0]["mode"] = mode
            if mode == "bezier":
                keys[0]["cp"] = [.08, .4, .3, 1.5]
            clock = TimeMap(keys)
            for f in (1, 12.3, 35.6):
                derivative = (clock(f+.001)-clock(f-.001))/.002
                self.assertAlmostEqual(derivative, evaluate(keys, f)[0], places=6)

    def test_link_clamps_both_handles(self):
        for slope in (-100, .02, 22):
            link_key(self.doc, "speed", 1, slope)
            left = evaluate(self.ks, 15-1e-7)[1]
            right = evaluate(self.ks, 15)[1]
            self.assertAlmostEqual(left, right, places=6)
        self.ks[0]["cp"][3] = 3.5
        with self.assertRaises(ValueError):
            validate(self.doc)

    def test_invalid_speed(self):
        for v in [-.01, 8.01, True, float("nan")]:
            self.ks[0]["v"] = v
            with self.assertRaises(ValueError):
                validate(self.doc)

    @patch("astra.sp.check_output", return_value="60/1")
    def test_slow_motion_retains_sixty_fps(self, probe):
        self.doc["tracks"]["speed"] = speed([(0, .5), (179, .5)])
        rate, indices = source_indices(self.doc, "clip.mp4")
        self.assertEqual(rate, 60)
        self.assertEqual(indices, list(range(180)))

    @unittest.skipUnless(shutil.which("node"), "Node required for browser parity")
    def test_demo_parity(self):
        js = """
        const {validate,sample,timeMap,presets}=require('./editor/curves.js')
        const p=validate(JSON.parse(require('fs').readFileSync('editor/demo.js','utf8').split('=')[1]))
        if(JSON.stringify(p)!==JSON.stringify(require('./ramp.json')))throw Error('Demo changed')
        const clock=timeMap(p.tracks.speed)
        console.log(JSON.stringify([presets,Array.from({length:717},(_,i)=>
          [clock(i/4),...Object.values(p.tracks).map(ks=>sample(ks,i/4))])]))
        """
        presets, result = json.loads(subprocess.check_output(["node", "-e", js], cwd=ROOT))
        self.assertEqual(presets, {k:list(v) for k,v in PRESETS.items()})
        clock = TimeMap(self.ks)
        for i, row in enumerate(result):
            self.assertAlmostEqual(clock(i/4), row[0], places=8)
            for keys, pair in zip(self.doc["tracks"].values(), row[1:], strict=True):
                for value, expected in zip(pair, evaluate(keys, i/4), strict=True):
                    self.assertAlmostEqual(value, expected, places=9)

    def test_rendered_frames_follow_freeze_and_skip(self):
        # Each input frame is a unique gray level. Check decoded output pixels.
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder)/"clip.mp4"
            dest = Path(folder)/"test.mp4"
            job = Path(folder)/"job.json"
            raw = b"".join(bytes([20+i*12])*64**2 for i in range(16))
            subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","gray","-s","64x64",
                            "-r","30","-i","pipe:0","-c:v","libx264","-pix_fmt","yuv420p",str(clip)],
                           input=raw, check=True)
            d = self.doc
            d.update(width=64,height=64,frames=10)
            d["tracks"] = {n:speed([(0,int(n=="zoom")),(9,int(n=="zoom"))]) for n in d["tracks"]}
            d["tracks"]["speed"] = speed([(0,2),(3,0),(6,1),(9,1)], "hold")
            job.write_text(json.dumps(d))
            subprocess.check_output([sys.executable,
                                     "astra.py","render",str(job),str(clip),str(dest)],cwd=ROOT)
            def levels(path):
                data = subprocess.check_output(["ffmpeg","-v","error","-i",str(path),
                                                "-f","rawvideo","-pix_fmt","gray","pipe:1"])
                return np.frombuffer(data,np.uint8).reshape(-1,64,64).mean(axis=(1,2))
            expected = levels(clip)[[0,2,4,6,6,6,6,7,8,9]]
            np.testing.assert_allclose(levels(dest),expected,atol=3)

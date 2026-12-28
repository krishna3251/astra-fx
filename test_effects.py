"""Synthetic pixel, timing and encoded-media checks for the 0.6 effects engine."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

import effects
import fxspec
import motion
import timeline
from test_interpolation import fixture
from test_timeline import fixtures

ROOT = Path(__file__).resolve().parent


def render(a, stack, f=0, fps=24):
    return effects.apply_effects(a, fxspec.validate_stack(stack, 48), f, 48, fps)


def layer(kind, **params):
    return dict(type=kind, params=params)


class Effects(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((101, 149))
        self.a = np.stack((x*3, y*5, x+y), axis=2).astype(np.uint8)
        self.a[48:53, 72:77] = 255
        self.black = np.zeros_like(self.a)

    def test_all_ten_repeat_and_bypass(self):
        self.assertEqual(set(effects.FILTERS), set(fxspec.CONTROLS))
        self.assertEqual(len(effects.FILTERS), 10)
        original = self.a.copy()
        for name in fxspec.CONTROLS:
            with self.subTest(name=name):
                params = {"grade": {"temperature": .9},
                          "energy_stroke": {"path": [[0, 0], [1, 1]]}}.get(name, {})
                item = layer(name, **params)
                b = render(self.a, [item])
                self.assertEqual(b.dtype, np.uint8)
                self.assertEqual(b.shape, self.a.shape)
                self.assertFalse(np.array_equal(b, original))
                np.testing.assert_array_equal(render(self.a, [item]), b)
                np.testing.assert_array_equal(self.a, original)
                for bypass in (dict(enabled=False), dict(mix=0), dict(start=1)):
                    self.assertIs(render(self.a, [item | bypass]), self.a)

    def test_reflected_borders(self):
        a = np.full_like(self.a, 141)
        for item in [layer("directional_blur", angle=-41, length=.25),
                     layer("lens", strength=.7), layer("camera_shake", amplitude=.15, rotation=25),
                     layer("rgb_split"), layer("chromatic_aberration"), layer("displacement")]:
            np.testing.assert_allclose(render(a, [item]), a, atol=1)

    def test_directional_impulse(self):
        self.black[50, 74] = 255
        for angle, axis in [(0, 1), (90, 0)]:
            result = render(self.black, [layer("directional_blur", length=.15, angle=angle)])
            indices = np.nonzero(result[..., 0])
            self.assertGreater(np.ptp(indices[axis]), 10)
            self.assertEqual(np.ptp(indices[1-axis]), 0)

    def test_bloom(self):
        gray = self.black + 45
        self.assertIs(render(gray, [layer("bloom")]), gray)
        self.black[45:55, 70:80, 0] = 255
        halo = render(self.black, [layer("bloom")])
        self.assertGreater(halo[50, 81, 0], halo[50, 90, 0])
        self.assertGreater(halo[50, 90, 0], 0)
        self.assertEqual(halo[..., 1:].max(), 0)
        self.assertEqual(halo[50, 74, 0], 255)

    def test_split_vs_radial(self):
        split = render(self.a, [layer("rgb_split", distance=.1)])
        radial = render(self.a, [layer("chromatic_aberration", strength=.1)])
        for result in split, radial:
            np.testing.assert_array_equal(result[..., 1], self.a[..., 1])
        np.testing.assert_array_equal(radial[50, 74], self.a[50, 74])
        self.assertLess(split[50, 74, 0], 255)

    def test_stroke_arc_length_and_tail(self):
        item = layer("energy_stroke", path=[[0,.5],[.1,.5],[1,.5]], tail=.2,
                     progress={"from":0,"to":1,"ease":"linear"}) | dict(end=41)
        self.assertIs(render(self.black, [item]), self.black)
        mid = render(self.black, [item], 20)
        self.assertGreater(mid[50, 60, 2], 150)
        self.assertEqual(mid[50, 10, 2], 0)
        self.assertGreater(render(self.black, [item], 40)[50, 140, 2], 150)

    def test_shake_seed_and_flash_seconds(self):
        shake = layer("camera_shake", seed=12)
        a = render(self.a, [shake], 12)
        self.assertFalse(np.array_equal(a, render(self.a, [layer("camera_shake", seed=13)], 12)))
        np.testing.assert_array_equal(a, render(self.a, [shake], 24, fps=48))
        flash = layer("impact_flash", color=[255,0,0], decay=.1) | dict(start=4, end=20)
        self.assertGreater(render(self.black, [flash], 4).max(), render(self.black, [flash], 8).max())
        self.assertEqual(render(self.black, [flash], 4)[..., 1:].max(), 0)
        self.assertIs(render(self.black, [flash], 20), self.black)

    def test_order_and_grade(self):
        gray = layer("grade", saturation=0)
        flash = layer("impact_flash", color=[255, 0, 0])
        a = render(self.a, [flash, gray])
        b = render(self.a, [gray, flash])
        np.testing.assert_array_equal(a[...,0], a[...,1])
        self.assertFalse(np.array_equal(a, b))
        self.assertIs(render(self.a, [layer("grade")]), self.a)

    def test_control_ramp_and_window(self):
        item = layer("grade", exposure={"from":-1, "to":1, "ease":"sine"})
        stack = [item | dict(start=4, end=9, mix={"from":0, "to":1})]
        self.assertIs(render(self.a, stack, 4), self.a)
        mid, = fxspec.active(stack, 6, 48)
        self.assertAlmostEqual(mid["params"]["exposure"], 0, places=5)
        self.assertAlmostEqual(mid["mix"], .5)
        self.assertEqual(mid["age"], 2)
        self.assertEqual(next(fxspec.active(stack, 8, 48))["params"]["exposure"], 1)
        self.assertIs(render(self.a, stack, 9), self.a)

    def test_invalid_specs(self):
        for item in [layer("unknown"), layer("grade", e=1), layer("grade", contrast=float("nan")),
                     layer("bloom", strength=True), layer("camera_shake", seed=-1),
                     layer("energy_stroke", path=[[0,0],[0,0]]), layer("energy_stroke"),
                     layer("impact_flash", color=[256,0,0]), layer("impact_flash", decay=0),
                     layer("lens", strength={"from":0,"to":1}),
                     layer("grade") | dict(enabled=0), layer("grade") | dict(end=49),
                     layer("grade") | dict(end=1, mix={"from":0,"to":1})]:
            with self.assertRaises(ValueError):
                fxspec.validate_stack([item], 48)
        old = json.loads((ROOT/"motion.json").read_text())
        for invalid in (old | dict(effects=[]), old | dict(version="0.6")):
            with self.assertRaises(ValueError):
                motion.validate(invalid)

    def test_displaced_transition(self):
        a, b = self.a, self.black
        self.assertIs(effects.transition(a,b,0,9), a)
        self.assertIs(effects.transition(a,b,8,9), b)
        mid = effects.transition(a,b,4,9)
        self.assertFalse(np.array_equal(mid, effects.transition(a,b,4,9,distance=0)))
        self.assertGreater(mid.max(), 100)
        self.assertLessEqual(mid.max(), 128)

    def test_adjustment_local_clock_and_mask(self):
        base = Image.new("RGB", (100, 100))
        adjust = dict(type="adjustment", gain=1, mask=[0,0,.5,1], start=50, end=60,
                      effects=[layer("impact_flash") | dict(end=1)], opacity=.5)
        timeline.composite(base, adjust, None, 50)
        self.assertEqual(base.getpixel((49, 30))[0], 96)
        self.assertEqual(base.getpixel((50, 30))[0], 0)


def decode(path):
    streams = json.loads(sp.check_output(["ffprobe","-v","error","-show_streams",
                                          "-of","json",str(path)]))["streams"]
    v, audio = streams
    assert audio["codec_type"] == "audio"
    assert abs(float(audio["duration"])-float(v["duration"])) <= 1/30
    raw = sp.check_output(["ffmpeg","-v","error","-xerror","-i",str(path),
                           "-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
    return np.frombuffer(raw, np.uint8).reshape(60, v["height"], v["width"], 3)


class EncodedTests(unittest.TestCase):
    def test_shot(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)/"bar.mp4"
            fixture(src)
            for action in ("preview", "render"):
                output = src.with_name(action+".mp4")
                sp.check_output([sys.executable,"astra.py",action,"effects-shot.json",
                                 str(src),str(output)], cwd=ROOT)
                frames = decode(output)
                self.assertEqual(frames.shape, (60,96,192,3))
                self.assertLess(frames[29,0,0,0], 10)
                self.assertGreater(frames[30,0,0,0], 150)

    def test_two_sources(self):
        doc = json.loads((ROOT/"layers.json").read_text())
        first, second = doc["layers"][:2]
        incoming = second | {"start":20,"in":0,"transition":{"frames":10}}
        job = doc | dict(version="0.6", layers=[first,incoming],
                         effects=[layer("grade", saturation=0) | dict(start=40)])
        for change in [dict(start=21), dict(transition={"frames":1}), dict(transition={"frames":41})]:
            with self.assertRaises(ValueError):
                timeline.validate(job | dict(layers=[first, incoming | change]))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fixtures(root)
            project, output = root/"project.json", root/"out.mp4"
            project.write_text(json.dumps(job))
            sp.check_output([sys.executable,"timeline.py","render",str(project),str(output)], cwd=ROOT)
            frames = decode(output)
            self.assertEqual(frames.shape, (60,180,320,3))
            np.testing.assert_allclose(frames[20,90,160], [22,68,180], atol=6)
            np.testing.assert_allclose(frames[29,90,160], [196,56,32], atol=6)
            self.assertLess(np.ptp(frames[40,90,160]), 6)


if __name__ == "__main__":
    unittest.main()

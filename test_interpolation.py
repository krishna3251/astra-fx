"""Synthetic-only regression fixtures for fractional sampling."""
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from astra import source_positions
from interpolation import Sampler
from motion import load, validate

ROOT = Path(__file__).resolve().parent


def bar(x, y=24):
    a = np.zeros((96, 192, 3), np.uint8)
    a[y:y+48, x:x+12] = 240
    return a


def stream(*images, cuts=()):
    return Sampler(BytesIO(np.stack(images).tobytes()), (192, 96), cuts)


def fixture(path, seconds=1):
    # Bounce at each end to extend the synthetic input for faster demo speeds.
    frames = np.stack([bar(16+4*(29-abs(i % 58-29))) for i in range(30*seconds)])
    sp.run(["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", "192x96", "-r", "30", "-i", "pipe:0", "-f", "lavfi", "-i",
            f"anullsrc=r=48000:cl=stereo:d={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "12", "-c:a", "aac", str(path)], input=frames.tobytes(), check=True)


class MotionSampling(unittest.TestCase):
    def setUp(self):
        self.doc = load(ROOT/"motion.json")

    def test_subframes_and_cache(self):
        a, b = bar(40), bar(48, 28)
        reader = stream(a, b)
        for i in range(5):
            np.testing.assert_array_equal(reader.sample(i/4, i), bar(40+2*i, 24+i))
        self.assertEqual(reader.counts["interpolated"], 3)
        self.assertEqual(reader.counts["fallback"], 0)

    def test_opposite_motion_and_occlusion(self):
        def crossing(x):
            image = bar(x)
            image[34:82, 140-x:152-x] = (32, 90, 240)
            return image
        for x in (42, 60, 68):
            a, b = crossing(x), crossing(x+8)
            reader = stream(a, b)
            np.testing.assert_array_equal(reader.sample(.25, 0), a)
            np.testing.assert_array_equal(reader.sample(.75, 1), b)
            self.assertEqual(reader.reasons["conflict"], 2)

    def test_flash_hard_cut_and_cut_override(self):
        a = bar(16)
        white = np.full_like(a, 255)
        next_scene = np.full_like(a, (190, 24, 50))
        reader = stream(a, white, a, next_scene)
        for i, expected in enumerate([a, white, white, a, a, next_scene]):
            np.testing.assert_array_equal(reader.sample(i/2+.25, i, .5), expected)
        self.assertEqual(reader.reasons["cut"], 6)
        self.assertEqual(reader.counts["object_blurred"], 0)
        marked = stream(a, bar(20), cuts=[1])
        np.testing.assert_array_equal(marked.sample(.5, 0, .5), bar(20))
        self.assertEqual(marked.reasons["marked_cut"], 1)

    def test_object_blur_is_independent(self):
        a, b = bar(32), bar(42)
        a[2:6, 4:10] = b[2:6, 4:10] = 180
        sharp = stream(a, b).sample(.5, 0)
        reader = stream(a, b)
        soft = reader.sample(.5, 0, 1)
        self.assertTrue(0 < soft[44, 36, 0] < 240)
        self.assertEqual(sharp[44, 36, 0], 0)
        np.testing.assert_array_equal(soft[:12], a[:12])
        np.testing.assert_array_equal(soft, stream(a, b).sample(.5, 0, 1))
        self.assertEqual(reader.counts["object_blurred"], 1)

    def test_tail_hold_and_short_source(self):
        reader = stream(bar(12), bar(16))
        for f, pos in enumerate([0, .5, .5, 1, 1.5]):
            reader.sample(pos, f)
        self.assertEqual(reader.counts["repeated"], 2)
        self.assertEqual(reader.reasons["end"], 1)
        with self.assertRaisesRegex(ValueError, "Source ended"):
            reader.sample(2., 5)

    @patch("astra.sp.check_output", return_value="30000/1001")
    def test_time_map_native_rate(self, probe):
        rate, positions = source_positions(self.doc, "synthetic.mp4")
        self.assertAlmostEqual(positions[59], 59*float(rate)/60)
        for k in self.doc["tracks"]["speed"]:
            k["v"] = .5
        self.assertAlmostEqual(source_positions(self.doc, "synthetic.mp4")[1][59], positions[59]/2)
        for file in ("impact.json", "push.json", "ramp.json"):
            self.assertNotIn("interpolation", load(ROOT/file))

    def test_validation(self):
        for change in [dict(interpolation="blend"), dict(object_shutter=True),
                       dict(object_shutter=361), dict(interpolation="nearest", object_shutter=1),
                       dict(cuts=[0]), dict(cuts=[2,1]), dict(cuts=[1,1]), dict(cuts=[True])]:
            with self.assertRaises(ValueError):
                validate(self.doc | change)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_encoded_30_to_60(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)/"bar.mp4"
            fixture(src)
            for mode in ("motion", "nearest"):
                job = src.with_name(mode+".json")
                job.write_text(json.dumps(self.doc | dict(interpolation=mode)))
                out = job.with_suffix(".mp4")
                log = sp.check_output([sys.executable, "astra.py", "render", str(job), str(src),
                                       str(out)], cwd=ROOT, text=True, timeout=45)
                events = {r["status"]:r for r in map(json.loads, log.splitlines())}
                stats = events["sampling"]
                self.assertEqual(stats["interpolated"], 29 if mode=="motion" else 0)
                self.assertEqual(stats["repeated"], 1 if mode=="motion" else 30)
                self.assertEqual(stats["reasons"], {"end":1})
                info = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams",
                                                   "-of", "json", str(out)]))["streams"]
                self.assertEqual(info[0]["r_frame_rate"], "60/1")
                self.assertEqual(info[1]["codec_type"], "audio")
                self.assertLessEqual(abs(float(info[1]["duration"])-1), 1/60)
                raw = sp.check_output(["ffmpeg","-v","error","-i",str(out),"-pix_fmt","gray",
                                       "-f","rawvideo","pipe:1"])
                images = np.frombuffer(raw, np.uint8).reshape(60,96,192)
                for f, image in enumerate(images):
                    pixels = np.flatnonzero(image[42] > 128)
                    x = min(f/2 if mode=="motion" else (f+1)//2, 29)
                    np.testing.assert_array_equal(pixels, np.arange(16+4*x, 28+4*x))

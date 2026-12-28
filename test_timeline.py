"""Generate all inputs locally. No external sound assets or real footage."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from timeline import composite, validate


ROOT = Path(__file__).resolve().parent


def fixtures(root):
    folder = root/"local"/"layers"
    folder.mkdir(parents=True, exist_ok=False)
    for name, color in (("a", (22,68,180)), ("b",(196,56,32))):
        frames = np.empty((40,180,320,3), dtype=np.uint8)
        frames[:] = color
        for i, frame in enumerate(frames):
            frame[144:160, :64] = 10+6*i
        sp.run(["ffmpeg","-v","error","-n","-f","rawvideo","-s","320x180","-r","30",
                "-pix_fmt","rgb24","-i","pipe:0","-c:v","libx264","-pix_fmt","yuv420p",
                "-crf","12",str(folder/(name+".mp4"))],input=frames.tobytes(),check=True)
    title = Image.new("RGBA", (80,36))
    draw = ImageDraw.Draw(title)
    draw.rounded_rectangle((0,0,79,35), radius=6, fill=(255,240,200,255))
    draw.text((40,18), "ASTRA", font=ImageFont.load_default(), anchor="mm", fill="#151628")
    title.save(folder/"title.png")
    Image.new("RGBA",(320,180),(20,200,132,255)).save(folder/"foreground.png")
    marker = np.zeros(96000, dtype="<i2")
    marker[48000:48480] = np.rint(16000*np.sin(np.arange(480)*np.pi/24))
    with wave.open(str(folder/"marker.wav"),"wb") as audio:
        audio.setparams((1,2,48000,0,"NONE","not compressed"))
        audio.writeframes(marker.tobytes())


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((ROOT/"layers.json").read_text())

    def test_ranges(self):
        first = self.doc["layers"][0]
        for change in [{"in":-1}, {"end":61}, {"start":30}, {"opacity":True},
                       {"mask":[.6,0,.2,1]}, {"type":"unknown"}]:
            with self.assertRaises(ValueError):
                validate(self.doc | {"layers":[first | change]})

    def test_alpha_and_adjustment(self):
        base = Image.new("RGB",(8,8),(20,20,20))
        source = Image.new("RGBA",(8,8),(220,20,20,128))
        layer = self.doc["layers"][-1] | dict(opacity=.5, mask=[0,0,.5,1])
        composite(base, layer, source, 0)
        self.assertEqual(base.getpixel((0,0)), (70,20,20))
        self.assertEqual(base.getpixel((4,0)), (20,20,20))
        composite(base, self.doc["layers"][2], None, 0)
        self.assertEqual(base.getpixel((4,0)), (15,15,15))
        self.assertEqual(base.getpixel((4,2)), (20,20,20))

    def test_synthetic_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixtures(root)
            job = root/"layers.json"
            dest = root/"result.mp4"
            def run():
                job.write_text(json.dumps(self.doc))
                return sp.run([sys.executable, str(ROOT/"timeline.py"), "render", str(job), str(dest)],
                              text=True, capture_output=True, timeout=60)
            result = run()
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            def decode(*args):
                return sp.check_output(["ffmpeg","-v","error","-i",str(dest),*args,"pipe:1"])
            video = np.frombuffer(decode("-pix_fmt","rgb24","-f","rawvideo"),np.uint8).reshape(60,180,320,3)
            np.testing.assert_allclose(video[29,60,10], (22,68,180), atol=6)
            np.testing.assert_allclose(video[30,60,10], (196,56,32), atol=6)
            for f, src in [(0,3),(29,32),(30,6),(59,35)]:
                np.testing.assert_allclose(video[f,150,24], 10+6*src, atol=5)
            self.assertGreater(video[0,80,24].min(), 185)
            self.assertGreater(video[-1,80,260].min(), 185)
            green = video[30,76:104,120:200].astype(int)
            self.assertLess(np.abs(green-[20,200,132]).max(), 8)
            pcm = np.frombuffer(decode("-ar","48000","-ac","1","-f","s16le"), "<i2")
            onset = int(np.flatnonzero(np.abs(pcm.astype(int))>4000)[0])
            self.assertLessEqual(abs(onset-48000), 1600)
            print(f"Synthetic marker onset {onset}/48000, cut 30/30")
            self.assertNotEqual(run().returncode, 0)
            dest = root/"short.mp4"
            self.doc["layers"][0]["in"] = 35
            self.assertNotEqual(run().returncode, 0)
            self.assertFalse(dest.exists())


if __name__ == "__main__":
    fixtures(ROOT)

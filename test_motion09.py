"""Synthetic v0.9 geometry, tracking, timing and transition tests."""
import io
import json
from pathlib import Path
import subprocess as sp
import tempfile
import unittest

import numpy as np
from PIL import Image

import analyze
import flight
import mattes
import soundmix
import timeline
import transitions


class Masks(unittest.TestCase):
    def test_compound_operations(self):
        outer = dict(type="box",points=[[.1,.1],[.9,.9]])
        hole = dict(type="ellipse",op="subtract",points=[[.4,.4],[.6,.6]])
        tri = dict(type="polygon",op="intersect",points=[[0,0],[1,0],[.5,.9]])
        spec = dict(shapes=[outer,hole,tri])
        mattes.validate(spec,10)
        a = np.array(mattes.raster(spec,(100,100),0))
        self.assertEqual(a[50,50],0)
        self.assertEqual(a[70,15],0)
        self.assertEqual(a[25,50],255)
        inv = np.array(mattes.raster(spec|dict(invert=True),(100,100),0))
        np.testing.assert_array_equal(inv,255-a)

    def test_animated_feather(self):
        keys = [{"f":0,"points":[[0,0],[.3,1]],"mode":"linear"},
                {"f":8,"points":[[.6,0],[.9,1]]}]
        mask = dict(shapes=[dict(type="box",keys=keys,opacity=.8,feather=.03)])
        mattes.validate(mask,9)
        result = mattes.raster(mask,(100,100),4,(10,0))
        self.assertEqual(result.getpixel((55,50)),204)
        self.assertTrue(60<result.getpixel((40,50))<155)
        self.assertEqual(result.getpixel((25,50)),0)

    def test_guard_shape_and_keys(self):
        pos = [[0,0],[1,1]]
        rect = dict(type="box",points=pos)
        for shape in [dict(type="circle",points=pos),rect|dict(feather=-.1),rect|dict(op="subtract"),
                      dict(type="polygon",points=pos),dict(type="ellipse",points=pos[::-1]),
                      dict(type="box",keys=[dict(f=5,points=pos)]),
                      dict(type="box",keys=[dict(f=2,points=pos),dict(f=1,points=pos)])]:
            with self.assertRaises(ValueError):
                mattes.validate({"shapes":[shape]},5)

    def test_underlying_alpha_and_opacity(self):
        base = Image.new("RGB",(100,100))
        spec = {"shapes":[dict(type="box",points=[[0,0],[.4,1]])]}
        layer = {"type":"image","start":0,"end":3,"from":[0,0],"to":[0,0],"opacity":.5,"mask":spec}
        src = Image.new("RGBA",(80,80),(255,255,255,128))
        timeline.composite(base,layer,src,0,offset=(12,0))
        self.assertEqual(base.getpixel((10,20))[0],0)
        self.assertEqual(base.getpixel((51,20))[0],64)
        self.assertEqual(base.getpixel((52,20))[0],0)


class Tracking(unittest.TestCase):
    def test_translation_occlusion_recovery(self):
        rng = np.random.default_rng(49)
        patch = rng.integers(45,206,(16,22),dtype=np.uint8)
        images = []
        for i in range(17):
            img = rng.integers(0,25,(96,144),dtype=np.uint8)
            x,y = i*6,8+i*3
            if i not in [5,6,7]:
                img[y:y+16,x:x+22] = patch+i
            images.append(img)
        points = analyze.track_frames(images,[0,8,22,16],radius=9)
        for i,p in enumerate(points):
            if i in [5,6,7]:
                self.assertIsNone(p)
            else:
                self.assertEqual(p[:2],[11+i*6,16+i*3])
                self.assertGreater(p[2],.99)

    def test_low_detail_and_bounds(self):
        a = np.zeros((16,20),np.uint8)
        for box in [[0,0,14,14],[1,2,20,16],[-1,0,12,12],[1,1,0,0]]:
            with self.assertRaises(ValueError):
                analyze.track_frames([a],box)

    def test_hidden_frames_advance_stream(self):
        raw = io.BytesIO(bytes((255,0,0,255))*64+bytes((0,250,0,255))*64)
        canvas = Image.new("RGB",(8,8))
        layer = dict(type="video",file="fixture.mp4",opacity=1,start=0,end=2)
        timeline.composite(canvas,layer,raw,0,offset=None)
        self.assertEqual(canvas.getpixel((2,2)),(0,0,0))
        timeline.composite(canvas,layer,raw,1,offset=(0,0))
        self.assertEqual(canvas.getpixel((2,2)),(0,250,0))

    def test_encoded_tracking_slice_and_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            flight.shot(root,0,18)
            x,y = flight.center(2)
            job = analyze.track(root/"flight-0.mp4",768,432,24,16,[x-40,y-39,80,78],start=2)
            file = root/"track.json"
            file.write_text(json.dumps(job))
            delta = analyze.load_track(file,768,432,24,16)
            for i,xy in enumerate(delta):
                np.testing.assert_allclose(np.array(xy)+[x,y],flight.center(i+2),atol=2)
            for args in [(768,432,25,16),(768,432,24,15),(640,360,24,16)]:
                with self.assertRaises(ValueError):
                    analyze.load_track(file,*args)
            with self.assertRaisesRegex(ValueError,"Short source"):
                analyze.track(root/"flight-0.mp4",768,432,24,19,[x-40,y-39,80,78])


class Beats(unittest.TestCase):
    def test_steady_noisy_tempo_and_missing_hit(self):
        rng = np.random.default_rng(81)
        for bpm in [72,89.5,120,160,189]:
            pcm = rng.normal(0,.004,(48000*9,2)).astype("f")
            times = np.arange(.16,8.95,60/bpm)
            for i,t in enumerate(times):
                if i==4:
                    continue
                k = round((t+rng.uniform(-.006,.006))*48000)
                pcm[k:k+500,0] += .4*rng.normal(size=500)
            pcm[:,1] = -pcm[:,0]
            result = analyze.beat_grid(pcm,30)
            self.assertAlmostEqual(result["bpm"],bpm,delta=.25)
            np.testing.assert_allclose(result["beats"],np.rint(times*30),atol=1)
            self.assertEqual(len(result["onsets"]),len(times)-1)

    def test_accents_and_subdivisions(self):
        rng = np.random.default_rng(77)
        pcm = rng.normal(size=(480000,2))*.01
        for i in range(40):
            pcm[i*12000:i*12000+60] += .8 if not i%2 else .3
        result = analyze.beat_grid(pcm,24)
        self.assertEqual(result["beats"],list(range(0,240,12)))
        self.assertEqual(len(result["onsets"]),40)
        self.assertAlmostEqual(result["bpm"],120,delta=.2)

    def test_weak_evidence(self):
        pcm = np.zeros((144000,2))
        self.assertEqual(analyze.beat_grid(pcm,24)["beats"],[])
        pcm[18000:18020] = .9
        self.assertIsNone(analyze.beat_grid(pcm,24)["bpm"])
        with self.assertRaises(ValueError):
            analyze.beat_grid(pcm,24,150,90)

    def test_resolve_editable_markers(self):
        doc = {"version":"0.9","width":128,"height":96,"fps":30,"frames":60,"beats":[3,17,31],
               "audio":None,"mix":{"library":"index.json","cues":[{"id":"tick","frame":{"beat":2}}]},
               "effects":[{"type":"impact_flash","start":{"beat":1}}],
               "layers":[{"type":"video","file":"gen.mp4","in":0,"opacity":1,
                          "start":{"beat":0,"offset":-3},"end":{"beat":2,"offset":4}}]}
        resolved = timeline.validate(doc)
        self.assertEqual(resolved["layers"][0]["end"],35)
        self.assertEqual(resolved["effects"][0]["start"],17)
        self.assertEqual(resolved["mix"]["cues"][0]["frame"],31)
        self.assertIsInstance(doc["layers"][0]["start"],dict)
        for bad in [[3,17,17],[3,17],[3,17,60],[True,17,31]]:
            with self.assertRaises(ValueError):
                timeline.validate(doc|dict(beats=bad))

    def test_encoded_sfx_grid(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            flight.audio(root)
            data = analyze.beat_grid(soundmix.decode(root/"pulse.wav"),24)
            self.assertEqual(data["beats"],flight.BEATS)
            self.assertEqual(data["bpm"],120)


class Presets(unittest.TestCase):
    def test_endpoints_reversal_and_variety(self):
        a,b = np.random.default_rng(36).integers(0,256,(2,96,160,3),dtype=np.uint8)
        variants = set()
        for name in transitions.PRESETS:
            options = dict(frames=11,preset=name)
            transitions.validate(options,11)
            self.assertIs(transitions.apply(a,b,0,**options),a)
            self.assertIs(transitions.apply(a,b,10,**options),b)
            mid = transitions.apply(a,b,4,**options)
            self.assertEqual(mid.dtype,np.uint8)
            np.testing.assert_array_equal(mid,transitions.apply(b,a,6,reverse=True,**options))
            variants.add(mid.tobytes())
            self.assertFalse(np.array_equal(mid,transitions.apply(a,b,4,strength=0,**options)))
        self.assertEqual(len(variants),6)

    def test_invalid_and_legacy(self):
        for item in [dict(preset="unknown"),dict(frames=2),dict(strength=2),dict(reverse=1),dict(waves=2)]:
            with self.assertRaises(ValueError):
                transitions.validate(dict(frames=9,preset="iris")|item,10)
        transitions.validate({"frames":8,"waves":4},9)
        doc = dict(width=96,height=64,fps=24,frames=10,audio=None,effects=[],version="0.8")
        a = dict(type="video",file="x.mp4",opacity=1,start=0,end=10,**{"in":0})
        b = dict(a,start=4,transition=dict(preset="iris",frames=6))
        with self.assertRaises(ValueError):
            timeline.validate(dict(doc,layers=[a,b]))
        timeline.validate(dict(doc,version="0.9",layers=[a,b]))
        with self.assertRaisesRegex(ValueError,"overlapping"):
            timeline.validate(dict(doc,version="0.9",layers=[dict(a,end=9),b]))

    def test_encoded_six_presets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inputs = []
            for index in range(7):
                name = f"s{index}.mp4"
                color = "red" if index%2==0 else "blue"
                sp.run(["ffmpeg","-v","error","-f","lavfi","-i",f"color={color}:s=96x64:r=24:d=1",
                        "-c:v","libx264",str(root/name)],check=True)
                layer = {"type":"video","start":index*8,"end":index*8+15,"opacity":1,"in":0,"file":name}
                if index:
                    layer["transition"] = {"frames":7,"preset":transitions.PRESETS[index-1]}
                inputs.append(layer)
            doc = dict(version="0.9",height=64,width=96,frames=63,fps=24,effects=[],audio=None,layers=inputs)
            out = root/"all.mp4"
            timeline.render(doc,root,out)
            raw = sp.check_output(["ffmpeg","-v","error","-i",str(out),"-pix_fmt","rgb24","-f","rawvideo","-"])
            result = np.frombuffer(raw,np.uint8).reshape(63,64,96,3)
            for i in range(1,7):
                self.assertGreater(result[8*i,30,50,2*(1-i%2)],235)
                self.assertGreater(result[8*i+6,30,50,2*(i%2)],235)
            self.assertLess(result[51,30,50].max(),10)


if __name__=="__main__":
    unittest.main()

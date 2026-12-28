"""v1.0 numerical and end-to-end tests using generated inputs exclusively."""
import io
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

import dense
import engine
from interpolation import Sampler
import looks
import passes
import roto
import timeline
import typography

ROOT = Path(__file__).resolve().parent


def job(layer,frames=24):
    return dict(version="1.0",width=160,height=96,fps=24,frames=frames,layers=[layer],
                audio=None,effects=[])


def title():
    return dict(type="text",body="A B",size=34,position=[.5,.5],enter=6,exit=4,stagger=4,
                start=0,end=24,opacity=1)


class Synthetic(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)


class FlowTests(unittest.TestCase):
    def test_opposing_motion(self):
        rng = np.random.default_rng(30)
        a,b,truth = [np.zeros((120,224,3),np.uint8) for _ in range(3)]
        for x,dx in [(26,10),(135,-8)]:
            patch = rng.integers(50,250,(48,52,3),dtype=np.uint8)
            for im,k in [(a,0),(b,dx),(truth,dx//2)]:
                im[32:80,x+k:x+k+52] = patch
        reason,field = dense.estimate(a,b)
        self.assertEqual(reason,"dense")
        for x,dx in [(26,10),(135,-8)]:
            self.assertAlmostEqual(np.median(field[0][1][40:70,x+5:x+46]),dx,delta=.5)
        mid = dense.interpolate(a,b,.5,field)
        blend = (a.astype(float)+b)/2
        self.assertLess(np.abs(mid.astype(float)-truth).mean(),np.abs(blend-truth).mean()*.3)
        self.assertIs(dense.interpolate(a,b,0,field),a)
        self.assertIs(dense.interpolate(a,b,1,field),b)

    def test_static_and_cut_guards(self):
        a = np.zeros((96,160,3),np.uint8)
        b = a+230
        self.assertEqual(dense.estimate(a,a),("static",None))
        self.assertEqual(dense.estimate(a,b),("cut",None))
        stream = Sampler(io.BytesIO(a.tobytes()+b.tobytes()),(160,96),[1])
        np.testing.assert_array_equal(stream.sample(.25,0,mode="dense"),a)
        np.testing.assert_array_equal(stream.sample(.75,1,mode="dense"),b)
        self.assertEqual(stream.reasons["marked_cut"],2)

    def test_non_square_resolution_limit(self):
        a = np.random.default_rng(44).integers(0,90,(99,421,3),dtype=np.uint8)
        b = np.roll(a,5,axis=0)
        _,field = dense.estimate(a,b)
        mid = dense.interpolate(a,b,.4,field)
        self.assertEqual(mid.shape,a.shape)
        self.assertLess(np.abs(mid[20:-20].astype(float)-np.roll(a,2,axis=0)[20:-20]).mean(),8)


class RotoTests(Synthetic):
    def test_background_and_disconnected_noise(self):
        plate = np.zeros((96,160,3),np.uint8)+32
        frames = []
        for x in range(0,140,20):
            im = plate.copy()
            im[30:50,x:x+20] = 186
            frames.append(im)
        np.testing.assert_array_equal(roto.estimate(frames),plate)
        a = frames[3].copy()
        a[8,8] = 255
        m = roto.matte(a,plate,{"feather":0})
        self.assertEqual(m[8,8],0)
        self.assertEqual(np.count_nonzero(m),400)
        self.assertEqual(m[40,72],255)

    def test_feather_invert_largest(self):
        plate = np.zeros((96,160,3),np.uint8)
        a = plate.copy()
        a[30:60,70:105] = 200
        a[2:12,6:16] = 240
        options = {"largest":True,"feather":2}
        alpha = roto.matte(a,plate,options)
        self.assertEqual(alpha[6,9],0)
        self.assertTrue(0<alpha[31,90]<255)
        np.testing.assert_array_equal(roto.matte(a,plate,dict(options,invert=True)),255-alpha)

    def test_enclosed_hole_size_and_edge(self):
        plate = np.zeros((96,160,3),np.uint8)
        frame = plate+210
        frame[3:8,8:13] = 0
        frame[:5,24:29] = 0
        frame[35:65,50:80] = 0
        alpha = roto.matte(frame,plate,dict(max_hole=.003,feather=0,close=0))
        self.assertEqual(alpha[5,10],255)
        self.assertEqual(alpha[2,26],0)
        self.assertEqual(alpha[45,65],0)

    def test_clean_plate_mismatch_and_validation(self):
        Image.new("RGB",(8,8)).save(self.root/"test.png")
        for path in ("test.png","../escape.png"):
            with self.assertRaises(ValueError):
                roto.prepare(None,self.root,{"plate":path},(160,96),"",0,None,[])
        for invalid in ({"threshold":-2},{"largest":0},{"feather":float("nan")},{"close":True}):
            with self.assertRaises(ValueError):
                roto.validate(invalid)

    def test_still_foreground_with_plate_and_original_alpha(self):
        src = np.zeros((96,160,4),np.uint8)
        src[20:80,40:90] = [220,0,0,123]
        layer = dict(start=0,end=2,roto={"feather":0})
        video = passes.Video(io.BytesIO(src.tobytes()),layer,(160,96),1,np.zeros_like(src[:,:,:3]))
        self.assertEqual(video.frame().getpixel((60,45)),(220,0,0,123))


class ColorTests(Synthetic):
    def test_presets_and_neutrality(self):
        rgb = np.random.default_rng(4).integers(0,256,(233,68,3),dtype=np.uint8)
        np.testing.assert_array_equal(looks.apply(rgb,{"preset":"neutral"},0),rgb)
        self.assertIs(looks.apply(rgb,{"preset":"silver","mix":0},3),rgb)
        styles = {looks.apply(rgb,{"preset":name},0).tobytes() for name in looks.PRESETS}
        self.assertEqual(len(styles),len(looks.PRESETS))
        mono = looks.apply(rgb,{"preset":"silver"},0)
        np.testing.assert_array_equal(mono[...,0],mono[...,2])

    def test_repeatable_grain(self):
        rgb = np.full((130,125,3),127,np.uint8)
        settings = dict(grain=.04,vignette=.7)
        a = looks.apply(rgb,settings,0)
        np.testing.assert_array_equal(a,looks.apply(rgb,settings,0))
        self.assertFalse(np.array_equal(a,looks.apply(rgb,settings,1)))
        self.assertGreater(a[60:70,60:70].mean(),a[:10,:10].mean())

    def test_lut_red_fastest(self):
        path = self.root/"swap.cube"
        path.write_text("LUT_3D_SIZE 2\n"+"".join(f"{b} {g} {r}\n" for b in range(2)
                                                     for g in range(2) for r in range(2)))
        rgb = np.random.default_rng(17).integers(0,256,(141,108,3),dtype=np.uint8)
        actual = looks.apply(rgb,{"lut":"swap.cube"},0,looks.cube(path))
        np.testing.assert_array_equal(actual,rgb[...,::-1])

    def test_invalid_looks(self):
        path = self.root/"bad.cube"
        for value in ["LUT_3D_SIZE 3\n1 0 0","LUT_3D_SIZE 2\n"+"nan 1 0\n"*8]:
            path.write_text(value)
            with self.assertRaises(ValueError):
                looks.cube(path)
        for spec in (dict(mix=-1),dict(preset="missing"),dict(lift=True),dict(shadows=[0,0])):
            with self.assertRaises(ValueError):
                looks.validate(spec)


class TypeTests(unittest.TestCase):
    def test_alpha_and_stagger(self):
        t = typography.Title(title())
        self.assertIsNone(t.draw((160,96),0,(0,0)).getbbox())
        self.assertIsNone(t.draw((160,96),23,(0,0)).getbbox())
        early = np.array(t.draw((160,96),3,(0,0)))[...,3]
        self.assertTrue(early[:,:80].any())
        self.assertFalse(early[:,80:].any())
        self.assertTrue(np.asarray(t.draw((160,96),12,(0,0)))[:,80:,3].any())

    def test_styles_and_follow(self):
        results = set()
        for style in typography.STYLES:
            layer = dict(title(),style=style,shadow=.4,stroke=1)
            timeline.validate(job(layer))
            glyph = typography.Title(layer)
            before = glyph.draw((160,96),3,(0,0))
            results.add(tuple(glyph.draw((160,96),f,(0,0)).tobytes() for f in range(1,7)))
            after = glyph.draw((160,96),3,(5,0))
            self.assertEqual(before.getbbox()[0]+5,after.getbbox()[0])
        self.assertEqual(len(results),5)

    def test_invalid_timing_and_versions(self):
        for changes in (dict(enter=22),dict(body=""),dict(position=[1]),dict(style="unsupported"),
                        dict(size=9999),dict(color=[True,0,0])):
            with self.assertRaises(ValueError):
                timeline.validate(job(title()|changes))
        with self.assertRaises(ValueError):
            timeline.validate(job(title())|dict(version="0.9"))


class InterfaceTests(Synthetic):
    def test_legacy_dispatch_and_revision(self):
        for file,kind in [("impact.json","shot"),("effects-shot.json","shot"),("layers.json","timeline"),
                          ("orbit-scene.json","scene"),("tidal.json","timeline")]:
            actual,doc,revision = engine.project(ROOT/file)
            self.assertEqual(actual,kind)
            self.assertEqual(engine.sample(kind,doc,0)["frame"],0)
            self.assertEqual(len(revision),64)
        path = self.root/"edit.json"
        path.write_text(json.dumps(job(title())))
        a = engine.project(path)[2]
        path.write_text(json.dumps(job(dict(title(),size=40))))
        self.assertNotEqual(engine.project(path)[2],a)

    def test_error_stream_and_no_overwrite(self):
        out = self.root/"existing.mp4"
        out.write_bytes(b"preserve")
        result = sp.run([sys.executable,str(ROOT/"engine.py"),"preview",str(ROOT/"tidal.json"),str(out)],
                        capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout)["status"],"error")
        self.assertEqual(out.read_bytes(),b"preserve")

    def test_joint_export_and_short_source(self):
        out = self.root/"pass"
        frames = np.full((9,96,160,3),16,np.uint8)
        for i,frame in enumerate(frames):
            frame[24:55,12+11*i:43+11*i] = [235,160,70]
        sp.run(["ffmpeg","-v","error","-f","rawvideo","-s","160x96","-r","12","-pix_fmt","rgb24",
                "-i","pipe:0","-c:v","libx264","-crf","10",str(self.root/"test.mp4")],
               input=frames.tobytes(),check=True)
        layer = {"type":"video","file":"test.mp4","in":0,"start":0,"end":18,"opacity":1,
                 "flow":{"rate":12},"roto":{}}
        doc = timeline.validate(job(layer,18))
        stats = passes.export(doc,self.root,0,out)
        self.assertEqual(stats["sampling"]["interpolated"],8)
        self.assertEqual(stats["reasons"],{"end":1})
        with Image.open(out/"00004.png") as im:
            self.assertEqual(im.getpixel((45,40))[3],255)
            self.assertEqual(im.getpixel((120,70))[3],0)
        short = job(dict(layer,end=30),30)
        with self.assertRaises(ValueError):
            passes.export(short,self.root,0,self.root/"short")
        self.assertFalse((self.root/"short").exists())

    def test_reject_bad_flow(self):
        for settings in (dict(rate=0),dict(rate=24,speed=-1),dict(rate=24,cuts=[2,1]),dict(rate=True)):
            with self.assertRaises(ValueError):
                passes.validate(dict(flow=settings))


if __name__=="__main__":
    unittest.main()

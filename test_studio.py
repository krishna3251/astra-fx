"""Generated media only. Native host tests are simulations, never inventory evidence."""
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import ae_worker
import soundmix
import stage
import studio
import timeline

ROOT = Path(__file__).resolve().parent


class Local(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)


def scene():
    title = dict(type="text",body="H",size=2.4,extrude=.1,bevel=.01,
                 color=[.1,.8,1],position=[0,0,0],emission=.8)
    moving = dict(type="cube",position=[{"f":0,"v":[0,0,-1]},{"f":1,"v":[0,0,1]},
                                        {"f":2,"v":[1.2,0,1]}],
                  size=.6,color=[1,.01,.01],emission=1)
    return dict(version="0.7",width=192,height=128,frames=3,fps=12,samples=3,
                camera=dict(position=[0,0,6],target=[0,0,0],lens=50),
                lights=[dict(position=[1,3,4],target=[0,0,0],power=120,size=3,color=[1,1,1])],
                objects=[title,moving])


class StageTests(Local):
    def test_curves_and_bounds(self):
        doc = stage.load_scene(ROOT/"orbit-scene.json")
        baked = stage.bake(doc["camera"],doc["frames"])
        self.assertEqual(baked["position"][42],[-.9,.42,8.9])
        self.assertEqual(len(baked["position"]),120)
        self.assertNotEqual(baked["position"][11],baked["position"][12])
        for change in (dict(samples=True),dict(objects=[]),dict(camera={}),dict(width=193),
                       dict(objects=[scene()["objects"][0]|dict(body="")]),
                       dict(objects=[scene()["objects"][0]|dict(extrude=-1)])):
            with self.assertRaises(ValueError):
                stage.validate(scene()|change)
        with self.assertRaises(ValueError):
            stage.validate(scene()|dict(frames=2))

    def test_missing_blender(self):
        with patch("stage.shutil.which",return_value=None),self.assertRaisesRegex(ValueError,"Blender"):
            stage.render(scene(),self.root/"new")
        self.assertFalse((self.root/"new").exists())

    def test_bad_timing_or_version(self):
        scene_file = self.root/"orbit-scene.json"
        scene_file.write_text(json.dumps(scene()))
        timeline_doc = json.loads((ROOT/"orbit-timeline.json").read_text())
        with self.assertRaisesRegex(ValueError,"timing"):
            timeline.render(timeline_doc,self.root,self.root/"short.mp4")
        with self.assertRaises(ValueError):
            timeline.validate(timeline_doc|dict(version="0.6"))
        self.assertFalse((self.root/"short.mp4").exists())

    @unittest.skipUnless(shutil.which("blender"),"Blender required")
    def test_transparency_depth_and_holdout(self):
        doc = stage.validate(scene())
        for preview, name in [(True,"draft"),(False,"full")]:
            dest = self.root/name
            info = stage.render(doc,dest,preview)
            self.assertEqual((info["frames"],info["fps"]),(3,12))
            for f in range(3):
                with Image.open(dest/f"{f:05}.png") as img:
                    self.assertEqual(img.getpixel((0,0))[3],0)
                    r,g,b,a = img.getpixel((96,64))
                    self.assertEqual(a,255)
                    self.assertTrue(r>b if f==1 else b>r)
        doc["objects"][1]["holdout"] = True
        stage.render(doc,self.root/"matte")
        with Image.open(self.root/"matte"/"00001.png") as img:
            self.assertEqual(img.getpixel((96,64))[3],0)

    @unittest.skipUnless(shutil.which("blender"),"Blender required")
    def test_inline_scene(self):
        (self.root/"title.json").write_text(json.dumps(scene()))
        doc = dict(version="0.7",width=192,height=128,fps=12,frames=3,audio=None,effects=[],
                   layers=[dict(type="scene",file="title.json",start=0,end=3,opacity=1)])
        out = self.root/"shot.mp4"
        timeline.render(doc,self.root,out)
        raw = sp.check_output(["ffmpeg","-v","error","-i",str(out),"-f","rawvideo","-pix_fmt","rgb24","-"])
        a = np.frombuffer(raw,np.uint8).reshape(3,128,192,3)
        self.assertGreater(a[1,64,96,0],a[1,64,96,2])


class SoundTests(Local):
    def setup_audio(self):
        signal = np.full((4800,2),.4,dtype=np.float32)
        soundmix.write_wav(self.root/"test.wav",signal)
        manifest = {"click":dict(file="test.wav",source_or_permission="Generated waveform")}
        (self.root/"sounds.json").write_text(json.dumps(manifest))
        soundmix.index(self.root/"sounds.json",self.root/"index.json")
        return dict(version="0.8",frames=29,fps=29,audio=None,
                    mix=dict(library="index.json",cues=[dict(id="click",frame=7)]))

    def render(self, doc):
        out = self.root/"mix.wav"
        info = soundmix.render(doc,self.root,out)
        pcm = soundmix.decode(out)
        self.assertEqual(info["samples"],len(pcm))
        return pcm

    def test_bank(self):
        studio.effects_bank(self.root)
        info = json.loads((self.root/"index.json").read_text())
        self.assertEqual(len(info),10)
        self.assertTrue(all(x["samples"]>0 for x in info.values()))
        doc = timeline.validate(json.loads((ROOT/"studio.json").read_text()))
        pcm = self.render(doc)
        self.assertEqual(pcm.shape,(240000,2))
        self.assertLessEqual(np.abs(pcm).max(),10**(-2/20)+.00005)
        self.assertGreater(np.std(pcm[:,0]-pcm[:,1]),.005)

    def test_frame_rounding_and_pan(self):
        doc = self.setup_audio()
        doc["mix"]["cues"][0].update(gain_db=-6,pan=1,offset_ms=10,end=9)
        pcm = self.render(doc)
        self.assertEqual(len(pcm),48000)
        nonzero = np.flatnonzero(pcm[:,1])
        self.assertEqual(nonzero[0],round(7*48000/29))
        self.assertEqual(nonzero[-1]+1,round(9*48000/29))
        self.assertAlmostEqual(float(pcm[:,1].max()),.4*10**(-6/20),places=4)
        self.assertFalse(pcm[:,0].any())

    def test_master_padding_and_fades(self):
        doc = self.setup_audio()
        doc["audio"] = "test.wav"
        doc["mix"].update(master_db=-6)
        doc["mix"]["cues"][0].update(fade_in_ms=10,fade_out_ms=10)
        pcm = self.render(doc)
        f = round(7*48000/29)
        self.assertAlmostEqual(float(pcm[0,1]),.4*10**(-6/20),places=4)
        self.assertEqual(pcm[5000,1],0)
        self.assertEqual(pcm[f,1],0)
        self.assertAlmostEqual(float(pcm[f+240,1]),.2,places=2)
        self.assertEqual(pcm[f+4799,1],0)
        self.assertLess(pcm[f+4700,1],pcm[f+4500,1])

    def test_limiter(self):
        signal = np.zeros((30000,2),dtype=np.float32)
        signal[1000:2000] = [4,-2]
        signal[2100:] = [.4,-.2]
        out = soundmix.limit(signal,-6)
        self.assertLessEqual(np.abs(out).max(),10**(-6/20)+1e-6)
        np.testing.assert_allclose(out[:,0],-2*out[:,1])
        self.assertGreater(out[-1,0],.399)
        self.assertLess(out[2100,0],.1)

    def test_reject_bad_assets(self):
        doc = self.setup_audio()
        (self.root/"test.wav").write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError,"changed"):
            self.render(doc)
        with self.assertRaises(sp.CalledProcessError):
            soundmix.index(self.root/"sounds.json",self.root/"bad.json")
        for file,note in (("test.wav",""),("../outside.wav","test")):
            with self.assertRaises(ValueError):
                soundmix.inspect({"x":dict(file=file,source_or_permission=note)},self.root)
        self.assertFalse((self.root/"bad.json").exists())

    def test_invalid_cues(self):
        doc = self.setup_audio()
        for params in (dict(frame=True),dict(frame=-1),dict(frame=29),dict(gain_db=100),
                       dict(fade_in_ms=-1),dict(offset_ms=200),dict(id="missing"),dict(end=7)):
            broken = dict(doc,mix=dict(doc["mix"],cues=[dict({"id":"click","frame":7},**params)]))
            with self.assertRaises(ValueError):
                self.render(broken)

    def test_sequence_with_aac(self):
        doc = self.setup_audio()
        info = dict(width=96,height=64,fps=29,frames=29)
        (self.root/"pass.json").write_text(json.dumps(info))
        for f in range(29):
            Image.new("RGBA",(96,64),(255,0,0,128)).save(self.root/f"{f:05}.png")
        doc.update(info,effects=[],layers=[dict(type="sequence",file="pass.json",start=0,end=29,opacity=1)])
        out = self.root/"combined.mp4"
        timeline.render(doc,self.root,out)
        pcm = soundmix.decode(out)
        onset = np.flatnonzero(pcm[:,0]>.1)[0]
        self.assertLess(abs(onset-7*48000/29),48)
        (self.root/"00012.png").unlink()
        with self.assertRaises(OSError):
            timeline.render(doc,self.root,self.root/"missing.mp4")
        self.assertFalse((self.root/"missing.mp4").exists())


class HostSimulation(Local):
    def setUp(self):
        super().setUp()
        self.job = self.root/"probe"
        ae_worker.prepare(ROOT/"ae-smoke.json",self.job)
        self.config = json.loads((self.job/"job.json").read_text())

    def test_js_syntax_and_missing_application(self):
        if shutil.which("node"):
            sp.run(["node","--check"],input=(self.job/"build.jsx").read_bytes(),check=True)
            sp.run(["node",str(ROOT/"test_host.js"),str(self.job/"build.jsx"),
                    str(self.job/"job.json")],check=True)
        with patch("ae_worker.shutil.which",return_value=None),self.assertRaisesRegex(ValueError,"aerender"):
            ae_worker.run(self.job)
        with patch("ae_worker.shutil.which",return_value="simulation"),self.assertRaisesRegex(ValueError,"build.jsx"):
            ae_worker.run(self.job)
        self.assertFalse((self.job/"result").exists())

    def test_no_change_and_wrong_region(self):
        src = self.job/"source"
        edited = self.job/"edited"
        shutil.copytree(src,edited)
        for rect in (None,(0,0,20,20)):
            if rect:
                for path in edited.glob("*.png"):
                    with Image.open(path) as image:
                        image.paste("red",rect)
                        image.save(path)
            with self.assertRaisesRegex(ValueError,"Insufficient"):
                ae_worker.compare(src,edited,self.config)
        (edited/"00001.png").unlink()
        with self.assertRaisesRegex(ValueError,"count"):
            ae_worker.compare(src,edited,self.config)

    def test_invalid_host_receipt_and_missing_plugin(self):
        (self.job/"probe.aep").write_bytes(b"test double")
        (self.job/"loaded.txt").write_text("unrelated run")
        with patch("ae_worker.shutil.which",return_value="simulation"),self.assertRaisesRegex(ValueError,"mismatched"):
            ae_worker.run(self.job)
        (self.job/"loaded.txt").write_text("\n".join([self.config["id"],self.config["effect"],"mock","mock"]))
        result = sp.CompletedProcess([],0,"Warning: missing effect","")
        with patch("ae_worker.shutil.which",return_value="simulation"),patch("ae_worker.sp.run",return_value=result):
            with self.assertRaisesRegex(ValueError,"render error"):
                ae_worker.run(self.job)
        self.assertFalse((self.job/"result").exists())

    def test_simulated_render_pair(self):
        (self.job/"probe.aep").write_bytes(b"test double")
        (self.job/"loaded.txt").write_text("\n".join([self.config["id"],self.config["effect"],"mock","mock"]))
        def fake(args,**kwargs):
            self.assertEqual(args[args.index("-e")+1],"11")
            dest = Path(args[-1]).parent
            for p in (self.job/"source").glob("*.png"):
                with Image.open(p) as im:
                    if "AstraEffect" in args:
                        im.paste("red",(130,80,160,100))
                    im.save(dest/p.name)
            return sp.CompletedProcess(args,0,"","")
        with patch("ae_worker.shutil.which",return_value="simulation"),patch("ae_worker.sp.run",fake):
            result = ae_worker.run(self.job)
            self.assertEqual(result["status"],"review_required")
            self.assertTrue((self.job/"result"/"effect"/"pass.json").is_file())
        self.assertFalse((self.job/"readiness.json").exists())


if __name__ == "__main__":
    unittest.main()

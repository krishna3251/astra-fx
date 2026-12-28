import unittest, json, subprocess as sp, sys, tempfile
from pathlib import Path
import numpy as np
import astra as a

ROOT=Path(__file__).resolve().parent
class Checks(unittest.TestCase):
    def setUp(self):
        self.d=a.load(ROOT/'impact.json')
    def test_curve(self):
        self.assertEqual(a.sample(self.d['keys'],45)['zoom'],1.27)
        self.assertAlmostEqual(a.sample(self.d['keys'],40.5)['zoom'],(1.075+1.27)/2)
    def test_glow(self):
        im=np.zeros((128,256,3),dtype='uint8')
        im[40:88,104:152]=255
        self.assertTrue(np.array_equal(a.bloom(im,.5,0),im))
        halo=a.bloom(im,.5,1)
        self.assertGreater(halo[65,153,0],0)
        self.assertEqual(halo[0,0,0],0)
    def test_smooth_camera(self):
        im=np.zeros((180,320,3),dtype='uint8')
        im[:,::4]=255
        d=self.d|dict(width=320,height=180)
        result=a.camera(im,d,42)
        self.assertTrue(np.array_equal(result,a.camera(im,d,42)))
        self.assertFalse(np.array_equal(result,a.camera(im,d|{'shutter':0},42)))
        self.assertTrue(np.all(a.camera(np.full_like(im,255),d,45)>=254))
    def test_bad_fields(self):
        with tempfile.TemporaryDirectory() as out:
            path=Path(out)/'bad.json'
            for change in [{'samples':0},{'width':129},{'magic':1},{'keys':[{'f':0},{'f':0}]}]:
                path.write_text(json.dumps(self.d|change))
                with self.assertRaises(ValueError): a.load(path)
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as out:
            p=Path(out)
            clip=p/'silent.mp4'
            sp.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=160x90:rate=30:duration=1','-c:v','libx264',str(clip)],check=True)
            job=p/'job.json'
            job.write_text(json.dumps(self.d|dict(width=160,height=90,frames=12,keys=[{'f':0},{'f':11,'zoom':1.2}])))
            dest=p/'result.mp4'
            def run(project,output):
                r=sp.run([sys.executable,str(ROOT/'astra.py'),'render',str(project),str(clip),str(output)],capture_output=True,text=True)
                return r.returncode,json.loads(r.stdout.splitlines()[-1])
            code,data=run(job,dest)
            self.assertEqual(code,0,data)
            self.assertEqual(data['frames'],12)
            before=dest.read_bytes()
            self.assertNotEqual(run(job,dest)[0],0)
            self.assertEqual(before,dest.read_bytes())
            fail=p/'short.mp4'
            self.assertNotEqual(run(ROOT/'impact.json',fail)[0],0)
            self.assertFalse(fail.exists())

if __name__=='__main__': unittest.main()

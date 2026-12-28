"""Stream a source layer through motion interpolation and automatic alpha extraction."""
import json
import math
from pathlib import Path
import tempfile
from contextlib import contextmanager

import numpy as np
from PIL import Image, ImageChops

from interpolation import Sampler
from motion import check, number
import roto

COMMON = ["ffmpeg","-nostdin","-v","error","-xerror","-threads","2","-filter_threads","1"]


def validate(layer):
    if "roto" in layer:
        roto.validate(layer["roto"])
    if "flow" in layer:
        settings = layer["flow"]
        check(isinstance(settings,dict) and {"rate"}<=settings.keys()<={"rate","speed","cuts"}
              and number(settings["rate"],1,240) and number(settings.get("speed",1),.01,8),
              "Invalid flow rate or playback speed")
        cuts = settings.get("cuts",[])
        check(isinstance(cuts,list) and all(type(c) is int and c>(cuts[i-1] if i else 0)
              for i,c in enumerate(cuts)), "Use increasing local source cut indices")


class Video:
    def __init__(self,raw,layer,size,step,plate):
        self.layer,self.size,self.step,self.plate = layer,size,step,plate
        self.sampler = Sampler(raw,size,layer.get("flow",{}).get("cuts",[]),channels=4)
        self.f = 0

    def frame(self):
        raw = self.sampler.sample(round(self.f*self.step,9),self.f,mode="dense")
        self.f += 1
        image = Image.fromarray(raw)
        if self.plate is not None:
            mask = roto.matte(raw[:,:,:3],self.plate,self.layer["roto"])
            alpha = ImageChops.multiply(image.getchannel("A"),Image.fromarray(mask))
            image = image.copy()
            image.putalpha(alpha)
        return image


@contextmanager
def open_video(layer,root,path,size,fps,pipe):
    w,h = size
    start,count = layer["in"],layer["end"]-layer["start"]
    settings = layer.get("flow",{})
    rate = settings.get("rate",fps)
    step = rate*settings.get("speed",1)/fps
    last = round((count-1)*step,9)
    def filters(n):
        return (f"fps={rate},trim=start_frame={start}:end_frame={start+n},"
                f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}")
    plate = None
    if "roto" in layer:
        n = math.floor(last)+1
        plate = roto.prepare(path,root,layer["roto"],size,filters(n),n,pipe,COMMON)
    cmd = COMMON+["-i",str(path),"-map","0:v:0","-vf",filters(math.ceil(last)+1),
                  "-fps_mode","passthrough","-pix_fmt","rgba","-f","rawvideo","pipe:1"]
    with pipe(cmd) as raw:
        yield Video(raw,layer,size,step,plate)


def export(doc,root,layer_index,dest):
    """Save source RGBA, before layer opacity, transitions, masks or final grade."""
    from timeline import asset,pipe
    check(0<=layer_index<len(doc["layers"]),"Unknown layer")
    layer = doc["layers"][layer_index]
    check(layer["type"]=="video","Select a video layer")
    root = root.resolve()
    check(not dest.exists(),"Choose a new pass directory")
    dest.parent.mkdir(parents=True,exist_ok=True)
    size = doc["width"],doc["height"]
    frames = layer["end"]-layer["start"]
    info = dict(width=size[0],height=size[1],fps=doc["fps"],frames=frames)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/"pass"
        folder.mkdir()
        with open_video(layer,root,asset(root,layer["file"]),size,doc["fps"],pipe) as clip:
            for f in range(frames):
                clip.frame().save(folder/f"{f:05}.png")
        (folder/"pass.json").write_text(json.dumps(info))
        folder.rename(dest)
    return dict(**info,sampling=dict(clip.sampler.counts),reasons=dict(clip.sampler.reasons))

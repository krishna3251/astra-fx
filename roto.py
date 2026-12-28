"""Automatic foreground alpha for a locked camera with an estimated or supplied plate."""

import numpy as np
from PIL import Image
from scipy import ndimage as nd

from motion import check, number


def validate(options):
    check(isinstance(options,dict) and options.keys() <=
          {"plate","threshold","softness","feather","min_area","max_hole","close","largest","invert"},
          "Invalid roto options")
    if "plate" in options:
        check(isinstance(options["plate"],str) and options["plate"].strip(),"Expected a plate path")
    for key,lo,hi in (("threshold",1,254),("softness",0,128),("feather",0,32),("min_area",0,1),("max_hole",0,1)):
        check(number(options.get(key,lo),lo,hi),"Invalid roto "+key)
    check(type(options.get("close",1)) is int and 0<=options.get("close",1)<=12,"Invalid closing radius")
    for key in ("largest","invert"):
        check(type(options.get(key,False)) is bool,"Invalid roto "+key)


def estimate(images):
    check(len(images)>=3,"Automatic plate requires at least three source frames")
    # Process row strips so computing the median does not duplicate the full clip.
    out = np.empty_like(images[0])
    for y in range(0,len(out),64):
        strip = np.stack([im[y:y+64] for im in images])
        out[y:y+64] = np.median(strip,axis=0,overwrite_input=True)
    return out


def matte(frame,plate,options):
    delta = np.abs(frame.astype(np.int16)-plate)
    distance = delta.max(axis=2).astype(np.float32)
    threshold = options.get("threshold",26)
    solid = distance>=threshold
    radius = options.get("close",1)
    if radius:
        solid = nd.minimum_filter(nd.maximum_filter(solid,2*radius+1),2*radius+1)
    labels,count = nd.label(solid)
    areas = np.bincount(labels.ravel(),minlength=count+1)
    areas[0] = 0
    keep = areas>=max(1,solid.size*options.get("min_area",.0004))
    if options.get("largest",False):
        keep &= np.arange(len(areas))==areas.argmax()
    core = keep[labels]
    # Only fill small enclosed regions. Preserve holes connected to an image edge.
    max_hole = options.get("max_hole",0)
    if max_hole:
        holes,num = nd.label(~core)
        sizes = np.bincount(holes.ravel(),minlength=num+1)
        fill = sizes<=core.size*max_hole
        fill[0] = False
        fill[holes[[0,-1],:]] = False
        fill[holes[:,[0,-1]]] = False
        core |= fill[holes]
    soft = options.get("softness",14)
    alpha = core.astype(np.float32)
    if soft:
        rim = nd.maximum_filter(core,3)&~solid&~core
        alpha[rim] = np.clip((distance[rim]-threshold+soft)/soft,0,1)
    feather = options.get("feather",.75)
    if feather:
        alpha = nd.gaussian_filter(alpha,feather)
    if options.get("invert",False):
        alpha = 1-alpha
    return np.rint(255*alpha).astype(np.uint8)


def prepare(path, root, options, size, vf, count, pipe, common):
    if "plate" in options:
        plate = (root/options["plate"]).resolve()
        check(plate.is_relative_to(root) and plate.is_file(),"Missing or external plate")
        with Image.open(plate) as img:
            check(img.size==size,"Clean plate must match the output canvas")
            return np.asarray(img.convert("RGB"))
    w,h = size
    indices = np.unique(np.linspace(0,count-1,min(15,count),dtype=int))
    selector = "+".join(f"eq(n\\,{i})" for i in indices)
    cmd = common+["-i",str(path),"-map","0:v:0","-vf",vf+",select="+selector,
                  "-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","pipe:1"]
    samples = []
    with pipe(cmd) as stream:
        for _ in indices:
            raw = stream.read(w*h*3)
            check(len(raw)==w*h*3,"Short source for background estimation")
            samples.append(np.frombuffer(raw,np.uint8).reshape(h,w,3))
    return estimate(samples)

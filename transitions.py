"""Two-source presets, including the legacy displacement transition."""
import math

import numpy as np
from PIL import Image

from effects import _byte, _mix, directional_blur, transition
from fxspec import validate_transition
from motion import check, number

PRESETS = ("whip_pan","zoom_burst","light_leak","luma_wipe","iris","dip_black")


def validate(value,duration):
    check(isinstance(value,dict),"Expected transition settings")
    preset = value.get("preset","displacement")
    if preset=="displacement":
        validate_transition({k:v for k,v in value.items() if k!="preset"},duration)
        return
    check(preset in PRESETS and type(value.get("frames")) is int and 3<=value["frames"]<=duration,
          "Invalid preset or duration")
    check(value.keys()<={"frames","preset","strength","reverse"} and
          number(value.get("strength",1),0,1) and type(value.get("reverse",False)) is bool,
          "Invalid preset settings")


def smooth(t):
    u = np.clip(t,0,1)
    return u*u*(3-2*u)


def zoom(a,z):
    h,w = a.shape[:2]
    m = (1/z,0,w*(1-1/z)/2,0,1/z,h*(1-1/z)/2)
    return np.asarray(Image.fromarray(a).transform((w,h),Image.Transform.AFFINE,m,
                                                    Image.Resampling.BILINEAR))


def apply(a,b,step,frames,preset="displacement",strength=1,reverse=False,**options):
    if preset=="displacement":
        return transition(a,b,step,frames,**options)
    if step<=0:
        return a
    if step>=frames-1:
        return b
    if reverse:
        return apply(b,a,frames-1-step,frames,preset,strength)
    t = step/(frames-1)
    u = float(smooth(t))
    plain = _mix(a,b,u)
    if strength==0:
        return plain
    h,w = a.shape[:2]
    x = np.linspace(0,1,w,dtype=np.float32)[None,:]
    if preset=="whip_pan":
        start = round(w*smooth((t-.05)/.9))
        strip = np.concatenate((a,b),axis=1)[:,start:start+w]
        out = directional_blur(strip,.105*math.sin(math.pi*t)**2,0)
    elif preset=="zoom_burst":
        layers = [_mix(zoom(a,1+s*t**2),zoom(b,1+s*(1-t)**2),float(smooth((t-.28)/.44)))
                  for s in (.45,.62,.79,.96)]
        out = _byte(np.mean(layers,axis=0,dtype=np.float32))
    elif preset=="light_leak":
        band = np.exp(-((x-1.7*u+.35)/.29)**2)[...,None]*math.sin(math.pi*t)
        color = np.array([1,.48,.17],np.float32)
        out = _byte(255-(255-plain)*np.exp(-3.8*color*band))
    elif preset=="dip_black":
        out = _byte((a if t<=.5 else b)*float(smooth(abs(2*t-1))))
    else:
        if preset=="iris":
            y = np.linspace(0,1,h,dtype=np.float32)[:,None]
            rank = np.hypot((x-.5)*w,(y-.5)*h)/(.5*math.hypot(w,h))
        else:
            luma = (a[...,0]*.2126+a[...,1]*.7152+a[...,2]*.0722)/255
            rank = .35*x+.65*(1-luma)
        weight = smooth((u*1.16-rank)/.16)[...,None]
        out = _byte(a*(1-weight)+b*weight)
    return _mix(plain,out,strength)

"""Deterministic CPU effects on RGB8 frames. Only spatial resampling reflects edges."""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from fxspec import active


def _byte(a):
    return np.rint(np.clip(a, 0, 255)).astype(np.uint8)


def _mix(a, b, weight):
    if weight <= 0:
        return a
    if weight >= 1:
        return b
    return _byte(a.astype(np.float32)*(1-weight) + b.astype(np.float32)*weight)


def _indices(x, n):
    x = n-1 - np.abs(np.remainder(x, 2*(n-1)) - (n-1))
    a = np.floor(x).astype(np.int32)
    return a, np.minimum(a+1, n-1), (x-a).astype(np.float32)


def _warp(src, inverse):
    """Inverse bilinear sampling in bounded row tiles, including at frame edges."""
    h, w = src.shape[:2]
    out = np.empty_like(src)
    x = np.arange(w, dtype=np.float32)[None, :]
    for offset in range(0, h, 96):
        y = np.arange(offset, min(offset+96, h), dtype=np.float32)[:, None]
        u, v = inverse(x, y)
        i, j, f = _indices(u, w)
        k, l, g = _indices(v, h)
        if src.ndim == 3:
            f, g = f[..., None], g[..., None]
        top = src[k, i]*(1-f) + src[k, j]*f
        bottom = src[l, i]*(1-f) + src[l, j]*f
        out[offset:offset+96] = _byte(top*(1-g) + bottom*g)
    return out


def _vector(a, distance, angle):
    theta = math.radians(angle)
    radius = min(a.shape[:2])*distance
    return radius*math.cos(theta), radius*math.sin(theta)


def directional_blur(a, length, angle):
    if length == 0:
        return a
    dx, dy = _vector(a, length, angle)
    h, w = a.shape[:2]
    # Uniform line integral. Bound work at high resolutions.
    pad = 2 + math.ceil(max(abs(dx), abs(dy))/2)
    src = Image.fromarray(np.pad(a, ((pad,pad),(pad,pad),(0,0)), mode="reflect"))
    count = min(97, max(3, 2*math.ceil(math.hypot(dx,dy)/2)+1))
    acc = np.zeros_like(a, dtype=np.float32)
    for offset in np.linspace(-.5, .5, count):
        matrix = (1, 0, pad+offset*dx, 0, 1, pad+offset*dy)
        acc += np.asarray(src.transform((w,h), Image.Transform.AFFINE, matrix,
                                        Image.Resampling.BILINEAR))
    return _byte(acc/count)


def _linear(a):
    x = a.astype(np.float32)/255
    return np.where(x <= .04045, x/12.92, ((x+.055)/1.055)**2.4)


def _encode(x):
    x = np.clip(x, 0, 1)
    return _byte(255*np.where(x <= .0031308, x*12.92, 1.055*x**(1/2.4)-.055))


def _soft_blur(channel, sigma):
    """Downsample in float before blurring. Normalize each scale for dim highlights."""
    h, w = channel.shape
    scale = max(1, int(sigma/3))
    img = Image.fromarray(channel)
    if scale > 1:
        img = img.resize((max(1,w//scale), max(1,h//scale)), Image.Resampling.BOX)
    peak = float(channel.max())
    if not peak:
        return channel
    small = Image.fromarray(_byte(np.asarray(img)*(255/peak)))
    soft = small.filter(ImageFilter.GaussianBlur(sigma/scale))
    if scale > 1:
        soft = soft.resize((w,h), Image.Resampling.BILINEAR)
    return np.asarray(soft, dtype=np.float32)*(peak/255)


def bloom(a, threshold, knee, radius, strength):
    if strength == 0:
        return a
    base = _linear(a)
    peak = base.max(axis=2)
    hot = np.maximum(peak-threshold, 0)
    if knee:
        soft = np.clip(peak-threshold+knee, 0, 2*knee)
        hot = np.maximum(hot, soft*soft/(4*knee))
    if not hot.any():
        return a
    mask = np.minimum(1., hot/np.maximum(peak, 1e-7))
    for c in range(3):
        band = base[...,c]*mask
        light = np.zeros_like(band)
        for factor, weight in ((.12,.33),(.35,.31),(1,.23),(2.25,.13)):
            light += weight*_soft_blur(band, min(a.shape[:2])*radius*factor)
        # Screen with an exponential shoulder to preserve bright detail.
        base[...,c] += (1-base[...,c])*(-np.expm1(-strength*light))
    return _encode(base)


def rgb_split(a, distance, angle):
    if not distance:
        return a
    dx, dy = _vector(a, distance, angle)
    out = a.copy()
    for c, sign in ((0,1),(2,-1)):
        out[...,c] = _warp(a[...,c], lambda x,y: (x-sign*dx, y-sign*dy))
    return out


def lens(a, strength):
    if not strength:
        return a
    cx, cy = (a.shape[1]-1)/2, (a.shape[0]-1)/2
    def inverse(x, y):
        r2 = ((x-cx)**2 + (y-cy)**2)/(cx*cx+cy*cy)
        return x+(x-cx)*strength*r2, y+(y-cy)*strength*r2
    return _warp(a, inverse)


def chromatic_aberration(a, strength):
    if strength == 0:
        return a
    out = a.copy()
    out[...,0] = lens(a[...,0], strength)
    out[...,2] = lens(a[...,2], -strength)
    return out


def displacement(a, distance, waves, phase):
    if distance == 0:
        return a
    h, w = a.shape[:2]
    d = distance*min(w,h)
    def inverse(x, y):
        u = math.tau*(waves*y/h+phase)
        v = math.tau*(waves*x/w-phase)
        return x+d*np.sin(u+.38*np.cos(v)), y+.38*d*np.cos(v+.4*np.sin(u))
    return _warp(a, inverse)


def transition(outgoing, incoming, step, frames, distance=.09, waves=4):
    """Two-source displacement with clean endpoints and counter-moving samples."""
    if step <= 0:
        return outgoing
    if step >= frames-1:
        return incoming
    t = step/(frames-1)
    weight = t*t*(3-2*t)
    d = distance*math.sin(math.pi*t)
    left = displacement(outgoing, d, waves, t)
    right = displacement(incoming, -d, waves, t)
    return _mix(left, right, weight)


def energy_stroke(a, path, width, halo, intensity, progress, tail, color=(66,214,255)):
    if not intensity or not progress:
        return a
    h,w = a.shape[:2]
    xy = np.asarray(path, dtype=np.float64)*[w-1,h-1]
    lengths = np.linalg.norm(np.diff(xy,axis=0),axis=1)
    total = lengths.sum()
    lo, hi = total*max(0.,progress-tail), total*progress
    # Trim by arc length rather than by vertex count.
    points = []
    pos = 0.
    for p, q, size in zip(xy,xy[1:],lengths):
        if pos < hi and pos+size > lo:
            if not points:
                points.append(p+(q-p)*max(0., (lo-pos)/size))
            points.append(p+(q-p)*min(1., (hi-pos)/size))
        pos += size
    if len(points)<2:
        return a
    mask = Image.new("L",(2*w,2*h))
    pen = ImageDraw.Draw(mask)
    diameter = max(1, round(min(w,h)*width*2))
    line = [tuple(2*v for v in point) for point in points]
    pen.line(line, 255, width=diameter, joint="curve")
    r = diameter/2
    for x,y in (line[0],line[-1]):
        pen.ellipse((x-r,y-r,x+r,y+r),fill=255)
    core = np.asarray(mask.resize((w,h), Image.Resampling.LANCZOS), dtype=np.float32)/255
    glow = 2*_soft_blur(core, min(w,h)*width)+4*_soft_blur(core, min(w,h)*halo)
    light = intensity*(glow[...,None]*(np.asarray(color,np.float32)/255) + 2*core[...,None])
    return _encode(1-(1-_linear(a))*np.exp(-light))


def impact_flash(a, time, strength, decay, color=(255,245,222)):
    level = strength*math.exp(-time/decay)
    return _byte(a+(255.-a.astype(np.float32))*(np.asarray(color,np.float32)/255)*level)


def _noise(t, seed):
    """Smooth, stateless and independent of render order."""
    def point(i):
        x = (i*0x9e3779b1+seed*0x85ebca77) & 0xffffffff
        x = ((x ^ (x >> 16))*0x7feb352d) & 0xffffffff
        x = ((x ^ (x >> 15))*0x846ca68b) & 0xffffffff
        return (x ^ (x >> 16))/2147483648.-1
    i = math.floor(t)
    u = t-i
    return point(i)+(point(i+1)-point(i))*u*u*(3-2*u)


def camera_shake(a, time, amplitude, frequency, rotation, decay, seed=1):
    if not amplitude and not rotation:
        return a
    def motion(index):
        return sum(weight*_noise(time*frequency*scale, seed+31*index+i)
                   for i,(weight,scale) in enumerate(((.65,1),(.25,2.07),(.10,4.19))))
    h,w = a.shape[:2]
    gain = math.exp(-time*decay)
    dx,dy = [amplitude*min(w,h)*gain*motion(j) for j in (1,2)]
    angle = math.radians(rotation*gain*motion(3))
    c,s = math.cos(angle),math.sin(angle)
    cx,cy = (w-1)/2,(h-1)/2
    return _warp(a, lambda x,y: (cx+c*(x-cx-dx)+s*(y-cy-dy),
                                 cy-s*(x-cx-dx)+c*(y-cy-dy)))


def grade(a, exposure, contrast, saturation, temperature, tint):
    if (exposure,contrast,saturation,temperature,tint)==(0,1,1,0,0):
        return a
    linear = _linear(a)
    linear *= 2**exposure*np.array([1+.25*temperature+.08*tint,1-.18*tint,
                                    1-.25*temperature+.08*tint], np.float32)
    luma = (linear[...,0]*.2126+linear[...,1]*.7152+linear[...,2]*.0722)[...,None]
    linear = luma+(linear-luma)*saturation
    return _encode(.18+(linear-.18)*contrast)


FILTERS = {func.__name__: func for func in (
    directional_blur, bloom, rgb_split, lens, displacement, chromatic_aberration,
    energy_stroke, impact_flash, camera_shake, grade
)}


def apply_effects(rgb, stack, frame, frames, fps):
    """Apply a validated stack. No work or conversion on inactive layers."""
    for item in active(stack,frame,frames):
        kind, params = item["type"],item["params"]
        if kind in ("camera_shake","impact_flash"):
            params["time"] = item["age"]/fps
        result = FILTERS[kind](rgb, **params)
        rgb = _mix(rgb,result,item["mix"])
    return rgb

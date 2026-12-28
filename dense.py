"""Coarse-to-fine bidirectional Lucas–Kanade flow in pixel units."""
import numpy as np
from PIL import Image
from scipy import ndimage as nd

from motion import check


def resize(a, shape):
    if a.shape == shape:
        return a
    return np.asarray(Image.fromarray(a).resize(shape[::-1],Image.Resampling.BILINEAR))


def sample(a,y,x):
    return nd.map_coordinates(a,(y,x),order=1,mode="nearest",prefilter=False)


def solve(a,b):
    """Find the local (dy, dx) vector taking pixels of a into b."""
    pyramid = [(a,b)]
    while min(a.shape)>=48 and len(pyramid)<5:
        shape = tuple((n+1)//2 for n in a.shape)
        a,b = resize(a,shape),resize(b,shape)
        pyramid.append((a,b))
    dy = dx = None
    for a,b in reversed(pyramid):
        if dx is None:
            dy,dx = np.zeros((2,*a.shape),np.float32)
        else:
            dy = resize(dy,a.shape)*(a.shape[0]/dy.shape[0])
            dx = resize(dx,a.shape)*(a.shape[1]/dx.shape[1])
        y,x = np.indices(a.shape,dtype=np.float32)
        a,b = nd.gaussian_filter(a,.75),nd.gaussian_filter(b,.75)
        gy,gx = np.gradient(a)
        def mean(v):
            return nd.uniform_filter(v,9)
        for _ in range(4):
            aligned = sample(b,y+dy,x+dx)
            by,bx = np.gradient(aligned)
            iy,ix = (gy+by)*.5,(gx+bx)*.5
            dt = a-aligned
            # Robust weighting reduces the influence of newly uncovered pixels.
            wt = 1/np.sqrt(1+(dt/.12)**2)
            xx,yy,xy = mean(wt*ix*ix)+.00006,mean(wt*iy*iy)+.00006,mean(wt*ix*iy)
            xt,yt = mean(wt*ix*dt),mean(wt*iy*dt)
            det = xx*yy-xy*xy
            dx = nd.gaussian_filter(dx+np.clip((yy*xt-xy*yt)/det,-1.8,1.8),1.25)
            dy = nd.gaussian_filter(dy+np.clip((xx*yt-xy*xt)/det,-1.8,1.8),1.25)
    return dy,dx


def estimate(a,b,limit=320):
    """Return motion in both directions, or a safe reason to use a source frame."""
    check(a.shape==b.shape and a.ndim==3 and a.shape[2]==3,"Expected two RGB frames")
    h,w = a.shape[:2]
    scale = min(1,limit/max(w,h))
    size = (max(8,round(w*scale)),max(8,round(h*scale)))
    small = [np.asarray(Image.fromarray(v).resize(size,Image.Resampling.BOX),np.float32)/255
             for v in (a,b)]
    delta = np.max(np.abs(small[0]-small[1]),axis=2)
    if delta.mean()>.26 or (delta>.3).mean()>.57:
        return "cut",None
    if delta.max()<.025:
        return "static",None
    # A small contribution from the most active channel helps equal-luma edges.
    channel = np.abs(small[0]-small[1]).mean(axis=(0,1)).argmax()
    left,right = [v@np.array([.21,.5,.14],np.float32)+.15*v[...,channel] for v in small]
    return "dense",(solve(left,right),solve(right,left))


def interpolate(a,b,t,fields):
    """Invert the two forward maps at t, favoring consistent and visible samples."""
    if t<=0:
        return a
    if t>=1:
        return b
    h,w = a.shape[:2]
    fh,fw = fields[0][0].shape
    y,x = np.indices((fh,fw),dtype=np.float32)

    def project(source,p,q,amount):
        sy,sx = y-amount*p[0],x-amount*p[1]
        vy,vx = (sample(v,sy,sx) for v in p)
        sy,sx = y-amount*vy,x-amount*vx
        ty,tx = sy+vy,sx+vx
        residual = np.hypot(vy+sample(q[0],ty,tx),vx+sample(q[1],ty,tx))
        confidence = resize(1/(1+residual**2),(h,w))
        ry = np.arange(h,dtype=np.float32)[:,None]-resize(vy,(h,w))*(amount*h/fh)
        rx = np.arange(w,dtype=np.float32)[None,:]-resize(vx,(h,w))*(amount*w/fw)
        pixels = np.stack([sample(c,ry,rx) for c in source.transpose(2,0,1)],axis=-1)
        return pixels.astype(np.float32),confidence[...,None]

    fwd,rev = fields
    left,lw = project(a,fwd,rev,t)
    right,rw = project(b,rev,fwd,1-t)
    lw,rw = lw*(1-t),rw*t
    disagreement = np.max(np.abs(left-right),axis=2,keepdims=True)>48
    blend = (left*lw+right*rw)/(lw+rw)
    # Avoid double images on an occlusion or a large photometric conflict.
    return np.rint(np.where(disagreement,np.where(lw>rw,left,right),blend)).clip(0,255).astype(np.uint8)

"""Astra FX single-shot video renderer and motion CLI."""
import argparse, json, math, os, subprocess as sp, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

from fractions import Fraction
from interpolation import Sampler
from effects import apply_effects
from fxspec import active
from motion import SAMPLING_VERSIONS, TimeMap, check, load, evaluate, sample, upgrade

def event(**kw):
    print(json.dumps(kw, allow_nan=False), flush=True)

def matrix(d,t):
    v=sample(d,t)
    w,h=d['width'],d['height']
    s=t/d['fps']
    dx=w*v['x']+min(w,h)*v['shake']*(.68*math.sin(43*s)+.32*math.sin(79*s))
    dy=h*v['y']+min(w,h)*v['shake']*(.62*math.cos(31*s)+.38*math.sin(61*s))
    a=math.radians(v['roll'])
    c,b=math.cos(a)/v['zoom'],math.sin(a)/v['zoom']
    return c,b,w/2-c*(w/2+dx)-b*(h/2+dy),-b,c,h/2+b*(w/2+dx)-c*(h/2+dy)

def camera(frame,d,f):
    w,h=d['width'],d['height']
    n=d['samples'] if d['shutter'] else 1
    transforms=[matrix(d,f+((j+.5)/n-.5)*d['shutter']/360) for j in range(n)]
    if transforms[0]==(1,0,0,0,1,0) and len(set(transforms))==1: return frame
    # Reflect just enough source material to cover rotated and translated edges.
    pad=2+math.ceil(max(max(-u,u-w,-v,v-h,0)
          for a,b,c,e,g,k in transforms for x in (0,w) for y in (0,h)
          for u,v in [(a*x+b*y+c,e*x+g*y+k)]))
    src=Image.fromarray(np.pad(frame,((pad,pad),(pad,pad),(0,0)),mode='reflect'))
    acc=np.zeros(frame.shape,np.float32)
    for a,b,c,e,g,k in transforms:
        im=src.transform((w,h),Image.Transform.AFFINE,(a,b,c+pad,e,g,k+pad),Image.Resampling.BICUBIC)
        acc+=np.asarray(im)
    return np.rint(acc/n).astype('uint8')

def bloom(frame,threshold,amount):
    if not amount: return frame
    h,w=frame.shape[:2]
    base=np.power(frame.astype('float32')/255,2.2)
    peak=base.max(axis=2,keepdims=True)
    bright=base*(np.maximum(peak-threshold,0)/np.maximum(peak,1e-6))
    seed=Image.fromarray(np.rint(255*bright).astype('uint8'))
    out=base.copy()
    for div,weight in [(2,.5),(6,.32),(16,.18)]:
        small=seed.resize((max(1,w//div),max(1,h//div)),Image.Resampling.BOX)
        halo=small.filter(ImageFilter.GaussianBlur(max(1.25,min(h,w)/240))).resize((w,h),Image.Resampling.BILINEAR)
        out+=np.asarray(halo,dtype='float32')*(amount*weight/255)
    return np.rint(255*np.minimum(out,1)**(1/2.2)).astype('uint8')

def source_positions(d, source):
    """Sample the speed integral on a constant-rate decode grid, retaining high fps."""
    time_map = TimeMap(d["tracks"]["speed"])
    fps = d["fps"]
    rate = Fraction(fps)
    if d["version"] in SAMPLING_VERSIONS or any(k["v"] != 1 or any(v != 1 for v in k.get("cp", [])[1::2])
           for k in d["tracks"]["speed"]):
        raw = sp.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                               "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0",
                               str(source)], text=True).strip()
        if raw and raw not in ("0/0", "N/A"):
            candidate = Fraction(raw)
            if 0 < candidate <= 240:
                rate = candidate
        elif d["version"] in SAMPLING_VERSIONS:
            raise ValueError("Source frame rate unavailable")
        if d["version"] in SAMPLING_VERSIONS:
            check(0 < candidate <= 240, "Unsupported source frame rate")
    positions = [time_map(f)*float(rate)/fps for f in range(d["frames"])]
    if d["version"] in SAMPLING_VERSIONS:
        positions = [round(p, 9) for p in positions]
    return rate, positions


def source_indices(d, source):
    """Compatibility helper for nearest-only callers."""
    rate, positions = source_positions(d, source)
    return rate, [math.floor(pos + .5 + 1e-9) for pos in positions]


def render(d,source,target,preview):
    d=upgrade(d)
    stack=d.get("effects", [])
    check(source.is_file(),'Input file missing')
    check(target.suffix.lower()=='.mp4' and not target.exists(),'Use a new .mp4 output path')
    if preview:
        ratio=min(1,640/max(d['width'],d['height']))
        d=d|{k:2*round(d[k]*ratio/2) for k in ('width','height')}
    w,h,fps,N=d['width'],d['height'],d['fps'],d['frames']
    common=['ffmpeg','-nostdin','-v','error','-xerror']
    mode = d.get("interpolation", "nearest")
    rate, positions = source_positions(d, source)
    indices = [math.floor(pos+.5+1e-9) for pos in positions]
    if d["version"] not in SAMPLING_VERSIONS:
        positions = indices
    # Shutter angle is relative to an output frame. Limit the footprint to one
    # source interval and suppress object blur during speed holds at zero.
    angle = d.get("object_shutter", 0)/360
    exposure = [min(1., angle*float(rate)/fps*evaluate(d["tracks"]["speed"], f)[0])
                if angle else 0 for f in range(N)]
    last = math.floor(positions[-1])
    lookahead = (positions[-1]-last >= .5 if mode == "nearest" else
                 positions[-1] > last or any(blur for pos, blur in zip(positions, exposure) if pos >= last))
    event(status="mapping", source_rate=str(rate), last_source_index=indices[-1],
          interpolation=mode, last_position=positions[-1],
          skipped=sum(max(0,b-a-1) for a,b in zip(indices,indices[1:])),
          repeated=sum(a == b for a,b in zip(indices,indices[1:])))
    dec=common+['-i',str(source),'-map','0:v:0','-vf',f'fps={rate},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1','-frames:v',str(last+1+int(lookahead)),'-pix_fmt','rgb24','-f','rawvideo','pipe:1']
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        temp=Path(tmp)/'video.mp4'
        enc=common+['-f','rawvideo','-pixel_format','rgb24','-video_size',f'{w}x{h}','-framerate',str(fps),'-i','pipe:0','-i',str(source),'-map','0:v:0','-map','1:a:0?','-t',str(N/fps),'-c:v','libx264','-preset','veryfast','-crf','20' if preview else '16','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',str(temp)]
        reader=writer=None
        try:
            reader=sp.Popen(dec,stdout=sp.PIPE)
            writer=sp.Popen(enc,stdin=sp.PIPE)
            sampler = Sampler(reader.stdout, (w,h), d.get("cuts", ()))
            for f, position in enumerate(positions):
                frame = sampler.sample(position, f, exposure[f], mode)
                out=bloom(camera(frame,d,f),d['threshold'],sample(d,f)['glow'])
                if stack:
                    out=apply_effects(out,stack,f,N,fps)
                writer.stdin.write(out.tobytes())
                if f%max(1,fps//2)==0 or f==N-1: event(status='rendering',completed=f+1,total=N)
            writer.stdin.close()
            event(status="sampling", **sampler.counts, reasons=dict(sampler.reasons))
            check(reader.wait()==0 and writer.wait()==0,'FFmpeg failed')
        finally:
            for p in (reader,writer):
                if p is not None and p.poll() is None: p.kill(); p.wait()
        info=json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,nb_frames','-of','json',str(temp)]))['streams'][0]
        check((info['width'],info['height'],int(info['nb_frames']))==(w,h,N),'Output verification failed')
        os.link(temp,target)
        event(status='done',file=target.name,frames=N,width=w,height=h)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['validate','preview','render','sample','upgrade'])
    parser.add_argument('project',type=Path)
    parser.add_argument('source',nargs='?',type=Path)
    parser.add_argument('output',nargs='?',type=Path)
    parser.add_argument('--frame',type=float,default=0)
    args=parser.parse_args()
    try:
        d=load(args.project)
        if args.action=='validate': event(status='valid',version=d['version'],seconds=d['frames']/d['fps'])
        elif args.action=='sample':
            check(math.isfinite(args.frame), 'Frame must be finite')
            tracks=upgrade(d)['tracks']
            source_frame=TimeMap(tracks["speed"])(args.frame)
            extra = {}
            if "effects" in d:
                extra["effects"] = list(active(d["effects"], args.frame, d["frames"]))
            event(**extra, frame=args.frame, source_seconds=source_frame/d["fps"], values=sample(d,args.frame),
                  velocity_per_second={name:evaluate(keys,args.frame)[1]*d['fps'] for name,keys in tracks.items()})
        elif args.action=='upgrade':
            check(args.source and not args.output, 'Specify a new JSON path')
            migrated = upgrade(d)
            with args.source.open('x',encoding='utf8') as dest:
                json.dump(migrated,dest,indent=2)
                dest.write('\n')
            event(status='saved',version=migrated['version'],file=args.source.name)
        else:
            check(args.source and args.output,'Specify input and output files')
            render(d,args.source.resolve(),args.output.resolve(),args.action=='preview')
    except (ValueError,TypeError,OSError,sp.SubprocessError,OverflowError,KeyError,IndexError) as ex:
        event(status='error',message=str(ex)); sys.exit(1)

"""Offline analysis for 0.9 timelines. Outputs editable tracks and beat grids."""
import argparse
import json
from pathlib import Path
import subprocess as sp
import sys

import numpy as np

import soundmix
from motion import check, number


def correlation(image, reference):
    """Normalized cross correlation over valid windows via FFT and integral images."""
    h,w = reference.shape
    H,W = image.shape
    # Circular correlations in the valid (no wrap) region equal linear ones.
    shape = tuple(1 << (n-1).bit_length() for n in (H,W))
    def fft(a):
        return np.fft.rfft2(a,s=shape,axes=(0,1))
    def sums(a):
        table = np.pad(a,((1,0),(1,0))).cumsum(0).cumsum(1)
        return table[h:,w:]-table[:-h,w:]-table[h:,:-w]+table[:-h,:-w]
    ref = reference-reference.mean()
    dot = np.fft.irfft2(fft(image)*fft(ref).conj(),s=shape,axes=(0,1))[:H-h+1,:W-w+1]
    variance = sums(image*image)-sums(image)**2/(w*h)
    norm = np.sqrt(np.maximum(0,variance)*np.sum(ref*ref))
    return np.clip(np.divide(dot,norm,out=np.zeros_like(dot),where=norm>1e-5),-1,1)


def track_frames(images, box, radius=32, threshold=.68):
    """Match a fixed subject patch around predicted motion. Lost points stay explicit."""
    check(len(box)==4 and all(type(x) is int for x in box), "Box needs integer x y width height")
    check(type(radius) is int and 1<=radius<=512 and number(threshold,.1,1), "Invalid search settings")
    frames = iter(images)
    first = next(frames,None)
    check(first is not None,"Missing first frame")
    H,W = first.shape
    x,y,w,h = box
    check(8<=w<=min(512,W) and 8<=h<=min(512,H) and 0<=x<=W-w and 0<=y<=H-h,
          "Select an 8–512 pixel box inside the canvas")
    ref = first[y:y+h,x:x+w].astype(float)
    check(ref.std()>=4,"Choose a subject with more texture or contrast")
    points = [[x+w/2,y+h/2,1.0]]
    vx = vy = lost = 0
    for image in frames:
        check(image.shape==(H,W),"Unexpected frame size")
        # Expand after occlusion while keeping the original template free of drift.
        r = min(512,radius*(1+min(lost,4)))
        px = min(W-w,max(0,x+round(vx*min(3,lost+1))))
        py = min(H-h,max(0,y+round(vy*min(3,lost+1))))
        left,top = max(0,px-r),max(0,py-r)
        crop = image[top:py+h+r,left:px+w+r].astype(float)
        score = correlation(crop,ref)
        i,j = np.unravel_index(score.argmax(),score.shape)
        best = float(score[i,j])
        if best<threshold:
            points.append(None)
            lost += 1
            continue
        nx,ny = left+int(j),top+int(i)
        vx,vy = (nx-x)/(1+lost),(ny-y)/(1+lost)
        x,y,lost = nx,ny,0
        points.append([x+w/2,y+h/2,round(best,6)])
    return points


def track(path,width,height,fps,frames,box,radius=32,threshold=.68,start=0):
    from timeline import pipe
    check(all(type(v) is int and 64<=v<=3840 and v%2==0 for v in (width,height))
          and 1<=fps<=120 and 2<=frames<=36000 and start>=0,"Invalid tracking clock")
    vf = (f"fps={fps},trim=start_frame={start}:end_frame={start+frames},"
          f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}")
    cmd = ["ffmpeg","-v","error","-nostdin","-xerror","-i",str(path),"-map","0:v:0",
           "-vf",vf,"-fps_mode","passthrough","-pix_fmt","gray","-f","rawvideo","pipe:1"]
    with pipe(cmd) as stream:
        def read():
            for f in range(frames):
                raw = stream.read(width*height)
                check(len(raw)==width*height,f"Short source at tracking frame {f}")
                yield np.frombuffer(raw,np.uint8).reshape(height,width)
        points = track_frames(read(),box,radius,threshold)
    return dict(version="0.9",width=width,height=height,fps=fps,points=points)


def load_track(path, width, height, fps, duration):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    check(isinstance(doc,dict) and doc.get("version")=="0.9" and
          (doc.get("width"),doc.get("height"),doc.get("fps"))==(width,height,fps),
          "Track resolution or frame rate mismatch")
    points = doc.get("points")
    check(isinstance(points,list) and len(points)==duration and points[0] is not None,
          "Track must cover the layer and have a first point")
    result = []
    for p in points:
        if p is None:
            result.append(None)
        else:
            check(isinstance(p,list) and len(p)==3 and number(p[0],0,width)
                  and number(p[1],0,height) and number(p[2],0,1),"Invalid tracking point")
            result.append((p[0]-points[0][0],p[1]-points[0][1]))
    return result


def beat_grid(pcm, fps, low=65, high=190):
    """Flux onsets, periodicity search and robust constant-tempo grid. PCM is 48 kHz."""
    check(type(fps) is int and 1<=fps<=120 and 30<=low<high<=300, "Invalid fps or tempo range")
    check(pcm.ndim==2 and pcm.shape[1]==2 and len(pcm)>0 and np.isfinite(pcm).all(),"Invalid audio")
    hop, window = 240, 960
    rate = soundmix.RATE
    hz = rate/hop
    # Analyze the louder channel to avoid phase cancellation in a stereo downmix.
    signal = pcm[:,np.argmax(np.sum(pcm**2,axis=0))]
    padded = np.pad(signal,(window//2,window))
    blocks = np.lib.stride_tricks.sliding_window_view(padded,window)[::hop]
    taper = np.hanning(window)
    flux = []
    prev = np.zeros((1,window//2+1))
    for j in range(0,len(blocks),512):
        mag = np.abs(np.fft.rfft(blocks[j:j+512]*taper,axis=1))
        flux.extend(np.maximum(0,np.diff(mag,axis=0,prepend=prev)).sum(axis=1))
        prev = mag[-1:]
    flux = np.asarray(flux)
    blank = dict(fps=fps,bpm=None,confidence=0,beats=[],onsets=[])
    if flux.max()<1e-5:
        return blank
    med = np.median(flux)
    floor = max(flux.max()*.085,med+5*np.median(abs(flux-med)))
    peaks = np.flatnonzero((flux>=floor)&(flux>np.r_[0,flux[:-1]])&(flux>=np.r_[flux[1:],0]))
    keep = []
    for i in peaks:
        if not keep or i-keep[-1]>=round(hz*.10):
            keep.append(int(i))
        elif flux[i]>flux[keep[-1]]:
            keep[-1] = int(i)
    # Flux peaks just before a transient reaches the center of a Hann window.
    times = (np.array(keep)+1)/hz
    duration = len(pcm)/rate
    def frames(values):
        return sorted({int(t*fps+.5) for t in values if 0<=t<duration and int(t*fps+.5)<round(duration*fps)})
    blank["onsets"] = frames(times)
    if len(keep)<4:
        return blank
    strengths = flux[keep]
    # A strong alternating subdivision cancels the fundamental in an all-hit
    # periodogram. Try the accented train first, then retain quieter hits if needed.
    accent = strengths >= .62*np.percentile(strengths,85)
    if max(4,len(times)*.29)<=accent.sum()<=len(times)*.8:
        trial = _tempo(times[accent],strengths[accent],low,high)
        if trial is not None and trial[1]>=.78:
            return dict(blank,bpm=trial[0],confidence=trial[1],beats=frames(trial[2]))
    trial = _tempo(times,strengths,low,high)
    if trial is None:
        return blank
    return dict(blank,bpm=trial[0],confidence=trial[1],beats=frames(trial[2]))


def _tempo(times,strengths,low,high):
    weights = np.sqrt(strengths/strengths.max())
    # Score pulse trains against the strongest onsets, including missing-beat penalties.
    subset = np.argsort(-weights)[:min(1500,len(times))]
    periods = 60/np.arange(low,high+.01,.1)
    score = np.empty(len(periods))
    for j in range(0,len(periods),128):
        step = periods[j:j+128,None]
        phase = 2*np.pi*times[subset]/step
        response = np.abs(np.exp(1j*phase)@weights[subset])/weights[subset].sum()
        occupancy = np.minimum(1,len(times)*step[:,0]/(times[-1]-times[0]+step[:,0]))
        score[j:j+128] = response*np.sqrt(occupancy)
    period = periods[score.argmax()]
    phase = np.angle((np.exp(2j*np.pi*times/period)*weights).sum())*period/(2*np.pi)
    indices = np.rint((times-phase)/period)
    aligned = np.abs(times-phase-indices*period)<min(.06,period*.16)
    if score.max()<.48 or aligned.sum()<4:
        return None
    period,origin = np.polyfit(indices[aligned],times[aligned],1,w=weights[aligned])
    grid = origin+period*np.arange(int(indices[aligned].min()),int(indices[aligned].max())+1)
    return round(float(60/period),2),round(float(score.max()),4),np.maximum(0,grid)


def resolve(doc):
    """Expand beat references without changing the editable document."""
    marks = doc.get("beats",[])
    check(isinstance(marks,list) and all(type(f) is int and 0<=f<doc["frames"] and
          (i==0 or f>marks[i-1]) for i,f in enumerate(marks)), "Invalid beat markers")
    def stamp(v):
        if not isinstance(v,dict):
            return v
        check({"beat"}<=v.keys()<={"beat","offset"} and type(v["beat"]) is int and
              0<=v["beat"]<len(marks) and type(v.get("offset",0)) is int,"Invalid beat reference")
        return marks[v["beat"]]+v.get("offset",0)
    def timed(item):
        check(isinstance(item,dict),"Invalid timeline entry")
        return {k:stamp(v) if k in ("start","end","frame") else v for k,v in item.items()}
    out = dict(doc,layers=[timed(layer) for layer in doc["layers"]])
    if isinstance(doc.get("mix"),dict) and isinstance(doc["mix"].get("cues"),list):
        out["mix"] = dict(doc["mix"],cues=[timed(c) for c in doc["mix"]["cues"]])
    if isinstance(doc.get("effects"),list):
        out["effects"] = [timed(e) for e in doc["effects"]]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    for name in ("track","beats"):
        p = sub.add_parser(name)
        p.add_argument("source",type=Path)
        p.add_argument("output",type=Path)
        p.add_argument("--fps",type=int,required=True)
        if name=="track":
            p.add_argument("--size",type=int,nargs=2,required=True)
            p.add_argument("--box",type=int,nargs=4,required=True)
            p.add_argument("--frames",type=int,required=True)
            p.add_argument("--start",type=int,default=0)
            p.add_argument("--radius",type=int,default=32)
            p.add_argument("--threshold",type=float,default=.68)
        else:
            p.add_argument("--bpm",type=int,nargs=2,default=[65,190])
    a = parser.parse_args()
    if a.action=="track":
        data = track(a.source,*a.size,a.fps,a.frames,a.box,a.radius,a.threshold,a.start)
    else:
        data = beat_grid(soundmix.decode(a.source),a.fps,*a.bpm)
    with a.output.open("x",encoding="utf-8") as out:
        json.dump(data,out,indent=2)
    print(json.dumps(data if a.action=="beats" else {"frames":a.frames,"lost":data["points"].count(None)}))


if __name__ == "__main__":
    try:
        main()
    except (ValueError,OSError,sp.SubprocessError) as exc:
        sys.exit(str(exc))

"""Generate, analyze and render the synthetic v0.9 flight demo. No external media."""
import argparse
import json
import math
from pathlib import Path
import subprocess as sp
import tempfile

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

import analyze
from motion import check
import soundmix
import timeline
from transitions import PRESETS

W,H,FPS,N = 768,432,24,288
TRACK = 72
BEATS = list(range(6,N,12))
OUTPUT = "Astra-FX-v09-Drift.mp4"
PALETTES = [
    "386798 ffad74 fff4b8 d06a60 482755 161833 ff451b",
    "172d67 c982d3 ffdeb0 995999 332f73 0c1331 ffc34a",
    "136581 9dedde fff7d9 53b3b2 156477 082935 ff571c",
    "ef6b56 ffcb79 fff0ae c35c40 72384c 311f37 8a2452",
    "1f2962 6784cc ffe6be 485295 293267 121336 f57564",
    "5e3272 ff9c9b ffe5ba ad5e8d 5a3168 241736 ff9b24",
    "255c7b f6ad69 ffeac1 c66a54 4c354a 191a33 ef3c1f"
]


def font(size, bold=False):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSansMono.ttf",size)
    except OSError:
        return ImageFont.load_default()


def landscape(index):
    rng = np.random.default_rng(212+index)
    top,horizon,sun,far,mid,near,accent = [ImageColor.getrgb("#"+s) for s in PALETTES[index].split()]
    w = W+120
    y,x = np.mgrid[0:H,0:w]
    sx,sy = (603 if index%2==0 else 195), 157+(index%3)*20
    t = np.clip(y/(H*.74),0,1)[...,None]
    sky = (1-t)*top+t*horizon
    halo = np.exp(-((x-sx)**2+(y-sy)**2)/21000)[...,None]
    sky = sky*(1-.42*halo)+np.array(sun)*halo*.42
    sky += rng.normal(0,1.3,(H,w,1))
    im = Image.fromarray(np.clip(sky,0,255).astype(np.uint8))
    pen = ImageDraw.Draw(im,"RGBA")
    for r in [80,91,126]:
        pen.ellipse((sx-r,sy-r,sx+r,sy+r),outline=(*sun,62))
    pen.ellipse((sx-61,sy-61,sx+61,sy+61),fill=sun)
    for _ in range(29):
        cx,cy = rng.integers(0,w),rng.integers(75,260)
        size = rng.integers(22,150)
        pen.polygon([(cx-size,cy),(cx+size,cy),(cx+size//3,cy-3),(cx,cy-5)],fill=(*sun,65))
    for row,c in enumerate([far,mid]):
        base = 272+row*57
        peaks = [(u,int(base-rng.integers(35,99))) for u in range(-40,w+110,100)]
        for u,v in peaks:
            left = (u-159,base+35)
            right = (u+136,base+35)
            pen.polygon([left,(u,v),right],fill=c)
            pen.polygon([(u,v),(u+15,v+37),(u-7,v+58),(u+23,base+35),right],fill=(*near,77))
            pen.polygon([(u-48,round(.7*v+.3*(base+35))),(u,v),(u+27,round(.8*v+.2*(base+35))),
                         (u+3,v+10),(u-12,v+22),(u-9,v+12)],fill=(*sun,134))
        pen.rectangle((0,base+32,w,H),fill=c)
    for _ in range(8):
        bx,by = rng.integers(240,565),rng.integers(93,177)
        pen.line([(bx-5,by-2),(bx,by+1),(bx+6,by-3)],fill=(*near,170))
    front = Image.new("RGBA",(w,H))
    pen = ImageDraw.Draw(front)
    for u in range(w):
        v = int(352+34*math.sin(u/110+index)+9*math.cos(u/41))
        pen.line((u,v,u,H),fill=near)
        if rng.uniform()<.25:
            h = int(rng.integers(7,42))
            pen.polygon([(u-6,v+4),(u,v-h),(u+6,v+4)],fill=near)
    return im,front,accent,near


def balloon(accent,ink):
    art = Image.new("RGBA",(112*3,154*3))
    pen = ImageDraw.Draw(art)
    for x in (30,45,67,82):
        pen.line((x*3,89*3,(52 if x<56 else 60)*3,130*3),fill=ink,width=3)
    pen.rounded_rectangle((46*3,129*3,66*3,142*3),radius=6,fill=ink)
    pen.rectangle((46*3,129*3,66*3,132*3),fill="#ffc071")
    # Draw curved fabric panels from the crown to the burner.
    for i in range(9):
        def edge(j):
            a = math.cos(math.pi*j/9)
            return [(round(3*(56+49*a*math.sin(math.pi*t)**.6*(1.14-.31*t))),
                     round(3*(4+115*t))) for t in np.linspace(0,1,100)]
        base = accent if i%2==0 else (255,234,175)
        color = tuple(int(v*(.62+.36*math.sin((i+1)*math.pi/12))) for v in base)
        pen.polygon(edge(i)+edge(i+1)[::-1],fill=color)
    pen.rectangle((47*3,112*3,65*3,120*3),fill=ink)
    pen.ellipse((42*3,43*3,70*3,71*3),fill=ink)
    pen.polygon([(56*3,47*3),(63*3,64*3),(56*3,60*3),(49*3,64*3)],fill="#fff3bf")
    return art.resize((112,154),Image.Resampling.LANCZOS)


def center(f):
    return 142+round(6.3*f),197-round(63*math.sin(math.pi*f/82))


def shot(folder,index,frames):
    sky,front,accent,ink = landscape(index)
    craft = balloon(accent,ink)
    cmd = ["ffmpeg","-v","error","-n","-f","rawvideo","-s",f"{W}x{H}","-pix_fmt","rgb24",
           "-r",str(FPS),"-i","pipe:0","-c:v","libx264","-threads","3","-pix_fmt","yuv420p",
           "-crf","14",str(folder/f"flight-{index}.mp4")]
    with timeline.pipe(cmd,writing=True) as writer:
        for f in range(frames):
            a = round(f*.5)
            b = round(f*1.35)
            im = sky.crop((a,0,a+W,H))
            if index==0:
                x,y = center(f)
            else:
                x = (560-f*3 if index%2 else 200+f*3)
                y = round(185+33*math.sin(f/17+index))
            im.paste(craft,(x-56,y-57),craft)
            forest = front.crop((b,0,b+W,H))
            im.paste(forest,(0,0),forest)
            writer.write(im.tobytes())


def audio(folder):
    rng = np.random.default_rng(9)
    rate = soundmix.RATE
    # Generated calibration transients and wind. No songs or sampled material.
    wind = np.convolve(rng.normal(size=N*rate//FPS),np.ones(88)/88,mode="same")
    signal = wind*.095
    for f in BEATS:
        start = soundmix.samples(f,FPS)
        t = np.arange(6000)/rate
        transient = (.45*np.sin(2*math.pi*(92*t+2*(1-np.exp(-65*t))))*np.exp(-35*t)
                     + .17*rng.normal(size=len(t))*np.exp(-140*t))
        signal[start:start+len(t)] += transient
    soundmix.write_wav(folder/"pulse.wav",np.column_stack([signal,signal]))
    sweep = np.convolve(rng.normal(size=24000),np.ones(20)/20,mode="same")
    sweep *= .52*np.hanning(len(sweep))**2
    soundmix.write_wav(folder/"air.wav",np.column_stack([sweep,np.roll(sweep,30)]))
    (folder/"sounds.json").write_text(json.dumps({"sweep":dict(file="air.wav",
                                      source_or_permission="Generated noise in flight.py")}))
    soundmix.index(folder/"sounds.json",folder/"index.json")


def overlay(folder,beats):
    marker = Image.new("RGBA",(180,182))
    pen = ImageDraw.Draw(marker)
    for angle in (40,130,220,310):
        pen.arc((11,11,169,169),angle-15,angle+15,fill="white",width=2)
    pen.rectangle((56,166,124,181),fill="#112030")
    pen.text((90,174),"LOCK 01",anchor="mm",fill="#ffde90",font=font(12))
    marker.save(folder/"lock.png")
    dest = folder/"readout"
    dest.mkdir()
    (dest/"pass.json").write_text(json.dumps(dict(width=W,height=H,fps=FPS,frames=N)))
    big,small = font(26,True),font(14)
    labels = ["Tracked mask"]+[p.replace("_"," ").capitalize() for p in PRESETS]
    for f in range(N):
        i = sum(f>=beats[6+3*j]-6 for j in range(len(PRESETS)))
        im = Image.new("RGBA",(W,H))
        d = ImageDraw.Draw(im,"RGBA")
        d.rectangle((0,0,W,42),fill="#101628")
        d.rectangle((0,H-65,W,H),fill="#101628")
        d.text((25,21),"ASTRA FX    /    0.9",anchor="lm",font=small,fill="#f5f1df")
        d.text((W-25,21),"D R I F T     +     120 BPM",anchor="rm",font=small,fill="#ffce7c")
        d.text((25,H-33),f"0{i+1}",anchor="lm",font=small,fill="#ffce7c")
        d.text((63,H-34),labels[i],anchor="lm",font=big,fill="white")
        for j,beat in enumerate(beats):
            x = W-361+14*j
            h = 17 if abs(f-beat)<=1 else (8 if j%3==0 else 4)
            d.rectangle((x,H-33-h,x+3,H-33+h),fill="#ffcc6d" if beat<=f else "#565e76")
        im.save(dest/f"{f:05}.png")


def demo(folder):
    audio(folder)
    result = analyze.beat_grid(soundmix.decode(folder/"pulse.wav"),FPS)
    beats = result["beats"]
    check(beats==BEATS,"Synthetic beat grid mismatch: "+str(result))
    (folder/"beats.json").write_text(json.dumps(result,indent=2))
    print(result,flush=True)
    overlay(folder,beats)
    shot(folder,0,85)
    x,y = center(0)
    data = analyze.track(folder/"flight-0.mp4",W,H,FPS,TRACK,[x-40,y-39,80,78])
    error = [math.dist(point[:2],center(f)) if point else float("inf")
             for f,point in enumerate(data["points"])]
    print(dict(max_error=max(error),mean_error=np.mean(error)),flush=True)
    check(max(error)<=2,"Synthetic track drift")
    (folder/"track.json").write_text(json.dumps(data,indent=2))
    def rect(r):
        return [[(x-r)/W,(y-r)/H],[(x+r)/W,(y+r)/H]]
    loc = [(x-90)/W,(y-90)/H]
    layers = [
        {"type":"video","file":"flight-0.mp4","start":0,"end":85,"in":0,"opacity":1},
        {"type":"adjustment","start":0,"end":TRACK,"opacity":1,"gain":.86,"follow":"track.json",
         "effects":[{"type":"grade","params":{"saturation":.07}}],
         "mask":{"invert":True,"shapes":[{"type":"ellipse","feather":.018,
          "keys":[{"f":0,"points":rect(33)},{"f":16,"points":rect(80)},{"f":71,"points":rect(88)}]}]}},
        {"type":"image","file":"lock.png","start":0,"end":TRACK,"opacity":1,
         "follow":"track.json","from":loc,"to":loc}]
    cues = []
    for j,preset in enumerate(PRESETS):
        beat = 6+3*j
        start = {"beat":beat,"offset":-6}
        end = {"beat":beat+3,"offset":7} if j<5 else N
        last = beats[beat+3]+7 if j<5 else N
        shot(folder,j+1,last-(beats[beat]-6))
        layers.append({"type":"video","file":f"flight-{j+1}.mp4","start":start,"end":end,"in":0,
                       "opacity":1,"transition":{"preset":preset,"frames":13}})
        cues.append({"id":"sweep","frame":start,"gain_db":-3,"pan":.35*(-1)**j})
    layers.append(dict(type="sequence",file="readout/pass.json",start=0,end=N,opacity=1))
    doc = dict(version="0.9",width=W,height=H,fps=FPS,frames=N,audio="pulse.wav",beats=beats,
               mix=dict(library="index.json",cues=cues),effects=[],layers=layers)
    (folder/"flight.json").write_text(json.dumps(doc,indent=2))
    timeline.render(doc,folder,folder/OUTPUT)
    verify(folder)


def verify(folder):
    """Check the encoded picture and sound against generated ground truth."""
    path = folder/OUTPUT
    decoded = soundmix.decode(path)
    grid = analyze.beat_grid(decoded,FPS)
    check(grid["beats"]==BEATS,"Encoded beat positions changed")
    # The balloon retains color while the tracked adjustment removes color elsewhere.
    cmd = ["ffmpeg","-v","error","-xerror","-i",str(path),"-map","0:v:0",
           "-pix_fmt","rgb24","-f","rawvideo","pipe:1"]
    with timeline.pipe(cmd) as reader:
        for f in range(N):
            raw = reader.read(W*H*3)
            check(len(raw)==W*H*3,"Incomplete demo")
            im = np.frombuffer(raw,np.uint8).reshape(H,W,3)
            if f<TRACK:
                x,y = center(f)
                subject = im[y-27:y+25,x-23:x+23]
                sky = im[62:104,24:72]
                check(np.ptp(subject,axis=2).mean()>50 and np.ptp(sky,axis=2).mean()<30,
                      f"Mask lost subject on frame {f}")
        check(not reader.read(1),"Unexpected trailing frames")
    print(json.dumps(dict(frames=N,tracked=TRACK,beats=len(grid["beats"]),bpm=grid["bpm"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--out",type=Path)
    mode.add_argument("--verify",type=Path)
    args = parser.parse_args()
    if args.verify:
        verify(args.verify.resolve())
        raise SystemExit(0)
    if args.out:
        root = args.out.resolve()
        root.mkdir(parents=True,exist_ok=False)
    else:
        Path("local").mkdir(exist_ok=True)
        root = Path(tempfile.mkdtemp(dir="local",prefix="flight-")).resolve()
    print(root,flush=True)
    demo(root)

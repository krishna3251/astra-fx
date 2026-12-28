"""Synthetic 1.0 demo with independently measured foreground and motion."""
import json
import math
from pathlib import Path
import shutil
import subprocess as sp

import numpy as np
from PIL import Image, ImageDraw

from motion import check
import soundmix
import timeline

ROOT = Path(__file__).resolve().parent
W,H,FPS,N = 768,432,24,144
OUTPUT = "Astra-FX-v10-Tidal.mp4"


def water():
    y,x = np.indices((H,W))
    glow = np.exp(-2*((x/W-.45)**2+1.8*(y/H-.37)**2))
    rng = np.random.default_rng(11)
    base = [6,14,28]+glow[...,None]*[9,42,46]+rng.normal(0,1.8,(H,W,1))
    im = Image.fromarray(base.clip(0,255).astype(np.uint8))
    d = ImageDraw.Draw(im,"RGBA")
    for cx,cy in [(20,383),(702,394),(595,-160),(-28,68)]:
        for r in range(20,277,7):
            pts = [(cx+r*math.cos(a),cy+.82*r*math.sin(a)+10*math.sin(4*a+r/80))
                   for a in np.linspace(0,math.tau,220)]
            d.line(pts,fill=(91,190,203,round(58*(1-r/280))))
    for r in (165,171,181):
        d.arc((W/2-r,H/2-r,W/2+r,H/2+r),5,165,fill=(250,190,120,75))
        d.arc((W/2-r,H/2-r,W/2+r,H/2+r),185,345,fill=(250,190,120,75))
    for _ in range(290):
        px,py = rng.integers(0,W),rng.integers(0,H)
        r = rng.choice([0,0,1,1,2])
        d.ellipse((px-r,py-r,px+r+1,py+r+1),fill=(237,206,141,int(rng.integers(20,140))))
    for x,y in [(64,270),(665,91),(762,138),(131,406)]:
        for r in (9,14,23):
            d.ellipse((x-r,y-r,x+r,y+r),outline=(151,226,223,88))
    return im


def fish(f):
    """Articulated procedural koi. Render at 3x, project a curved spine and fin rays."""
    k = 3
    sprite = Image.new("RGBA",(460*k,420*k))
    d = ImageDraw.Draw(sprite)
    phase = f*.176
    def point(x,y):
        bend = .00082*(110-x)**2*math.sin(phase+.021*x)
        return (round(k*(x+258)),round(k*(210+y+bend)))
    def poly(pts,color):
        d.polygon([point(x,y) for x,y in pts],fill=color)
    def line(pts,color,width=1):
        d.line([point(x,y) for x,y in pts],fill=color,width=max(1,round(k*width)))
    def ellipse(x,y,r,color):
        cx,cy = point(x,y)
        d.ellipse((cx-k*r,cy-k*r,cx+k*r,cy+k*r),fill=color)
    # Long forked tail and two pairs of flexible fins.
    for sign in (-1,1):
        for root,length,span in [(-80,84,51),(-12,47,48),(55,58,67)]:
            spread = span*(.9+.14*math.cos(phase+root*.03))
            for j in range(22):
                u = j/21
                tip = (root-length*(.82+.23*math.sin(u*math.pi)+.15*u),
                       sign*spread*(.12+.88*u))
                pts = [(root-length*t*(1.3-.45*t)+t*t*(tip[0]-root+.85*length),
                        sign*spread*(.12+.88*u)*(1-(1-t)**1.45)) for t in np.linspace(0,1,21)]
                if j:
                    poly(prev+pts[::-1],"#ffb65e" if j%4 else "#ffe1ab")
                prev = pts
    def radius(x):
        u = (x+101)/211
        return 6+36*max(0,math.sin(math.pi*u**1.55))**.58
    axis = np.linspace(-101,110,160)
    for scale,color in [(1,"#c73f19"),(.94,"#f47228"),(.82,"#ffb33b"),(.67,"#fff0c6")]:
        poly([(x,-radius(x)*scale) for x in axis]+[(x,radius(x)*scale) for x in axis[::-1]],color)
    for c,side,breadth in [(-71,1,15),(-30,-1,24),(7,1,21),(42,-1,16),(76,0,20)]:
        pts = []
        for a in np.linspace(0,math.tau,65):
            x = c+breadth*math.cos(a)
            y = radius(x)*(.25*side+.55*math.sin(a)+.08*math.sin(a*4))
            pts.append((x,y))
        poly(pts,"#ed4a1c")
    for x in range(-75,65,9):
        for y in range(-25,26,10):
            if abs(y)+5<radius(x):
                line([(x+3*math.cos(a),y+4*math.sin(a)) for a in np.linspace(1.6,4.65,9)],
                     "#ffd691",.5)
    line([(x,-radius(x)*.6) for x in axis[9:125]],"#fff3ce",1.35)
    for sign in (-1,1):
        line([(60+6*t*t,sign*35*t) for t in np.linspace(0,1,24)],"#a33c1c",1.7)
        ellipse(89,sign*17,6,"#fff3c3")
        ellipse(90,sign*17,4.3,"#182a38")
        ellipse(91,sign*16,1.4,"white")
        line([(106,sign*5),(119,sign*12),(121,sign*22)],"#ffcb83",1.1)
    sprite = sprite.resize((460,420),Image.Resampling.LANCZOS)
    cx = round(-85+f*6.7)
    cy = round(210+62*math.sin(f*.055-.2))
    sprite = sprite.rotate(-24*math.cos(f*.055-.2),Image.Resampling.BICUBIC,center=(258,210))
    layer = Image.new("RGBA",(W,H))
    layer.alpha_composite(sprite,(cx-258,cy-210))
    return layer


def fixtures(folder):
    folder.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(ROOT/"tidal.json",folder/"tidal.json")
    plate = water()
    plate.save(folder/"water.png")
    cmd = ["ffmpeg","-v","error","-n","-f","rawvideo","-s",f"{W}x{H}","-pix_fmt","rgb24",
           "-r","12","-i","pipe:0","-c:v","libx264","-threads","2","-crf","12",
           "-pix_fmt","yuv420p",str(folder/"koi.mp4")]
    with timeline.pipe(cmd,writing=True) as stream:
        for f in range(0,N,2):
            layer = fish(f)
            frame = plate.copy()
            frame.paste(layer,(0,0),layer)
            stream.write(frame.tobytes())
    # Non-musical synthetic water and passing air.
    rate = soundmix.RATE
    t = np.arange(rate*N//FPS)/rate
    rng = np.random.default_rng(421)
    channels = []
    for side in (-1,1):
        texture = np.convolve(rng.normal(size=len(t)),np.ones(45)/45,"same")
        surf = .2+.7*np.exp(-((t-3.1-side*.52)/.81)**2)
        channels.append(texture*surf*np.sin(np.pi*t/t[-1])**.6)
    soundmix.write_wav(folder/"water.wav",np.column_stack(channels))


def verify(folder,output,passdir):
    info = json.loads(sp.check_output(["ffprobe","-v","error","-count_frames","-show_streams",
                                        "-of","json",str(output)]))["streams"]
    v,a = info
    check((v["width"],v["height"],int(v["nb_read_frames"]),v["r_frame_rate"])==(W,H,N,"24/1"),
          "Unexpected picture stream")
    check(a["channels"]==2 and abs(float(a["duration"])-N/FPS)<1/FPS,"Unexpected sound stream")
    reference = soundmix.decode(folder/"water.wav")
    audio = soundmix.decode(output)[:len(reference)]
    corr = np.corrcoef(reference.ravel(),audio.ravel())[0,1]
    check(corr>.9,"Audio timing mismatch")
    overlap = [[],[]]
    for f in range(N):
        truth = np.array(fish(f).getchannel("A"))>=128
        with Image.open(passdir/f"{f:05}.png") as im:
            actual = np.array(im.getchannel("A"))>=128
        if f==N-1:
            # There is no right neighbor for the final half-frame. Measure it separately.
            held = float((truth&actual).sum()/max(1,(truth|actual).sum()))
        elif truth.sum()>2000:
            overlap[f%2].append(float((truth&actual).sum()/(truth|actual).sum()))
    direct,between = [float(np.mean(group)) for group in overlap]
    check(direct>.9 and between>.8,f"Poor matte overlap: {direct}, {between}")
    return dict(frames=N,measured=[len(group) for group in overlap],input_iou=direct,
                interpolated_iou=between,held_last_iou=held,audio_correlation=float(corr))


def breakdown(folder):
    """Four synchronized views of the generated source, alpha, extracted fish and composite."""
    from PIL import ImageFont
    dest = folder/"Astra-FX-v10-Breakdown.mp4"
    check(not dest.exists(),"Choose a fresh demo directory")
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf",19)
        small = ImageFont.truetype("DejaVuSansMono.ttf",15)
    except OSError:
        font,small = ImageFont.load_default(size=19),ImageFont.load_default(size=15)
    y,x = np.indices((342,608))
    checks = (((x//18+y//18)%2)*14+31).astype("uint8")
    grid = Image.fromarray(np.stack([checks,checks+8,checks+14],axis=-1))
    background = Image.new("RGB",(1280,858),"#09121b")
    d = ImageDraw.Draw(background)
    d.text((24,26),"ASTRA FX   /   1.0                                        TIDAL",font=font,
           anchor="lm",fill="#f8d9a1")
    d.line((24,52,1256,52),fill="#344453")
    for x,y,label in ((24,80,"01     Source   /   12 fps"),(648,80,"02     Automatic matte"),
                      (24,477,"03     Interpolated cutout   /   24 fps"),(648,477,"04     Type + grade")):
        d.text((x,y),label,font=font,anchor="lm",fill="#d2eeee")
    def read(name):
        return timeline.pipe(["ffmpeg","-v","error","-xerror","-i",str(folder/name),
                              "-map","0:v:0","-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
    def tile(stream):
        raw = stream.read(W*H*3)
        return Image.frombytes("RGB",(W,H),raw).resize(grid.size,Image.Resampling.LANCZOS)
    args = ["ffmpeg","-v","error","-n","-f","rawvideo","-s","1280x858","-pix_fmt","rgb24",
            "-r","24","-i","pipe:0","-i",str(folder/OUTPUT),"-map","0:v","-map","1:a",
            "-c:a","copy","-c:v","libx264","-crf","16","-threads","3","-preset","veryfast",
            "-movflags","+faststart","-pix_fmt","yuv420p",str(dest)]
    with read("koi.mp4") as source,read(OUTPUT) as final,timeline.pipe(args,writing=True) as writer:
        for f in range(N):
            frame = background.copy()
            if f%2==0:
                original = tile(source)
            frame.paste(original,(24,100))
            with Image.open(folder/"alpha"/f"{f:05}.png") as im:
                cut = im.resize(grid.size,Image.Resampling.LANCZOS)
            frame.paste(cut.getchannel("A").convert("RGB"),(648,100))
            frame.paste(grid,(24,496))
            frame.paste(cut,(24,496),cut)
            frame.paste(tile(final),(648,496))
            tag = "SOURCE" if f%2==0 else "FLOW" if f<N-1 else "END HOLD"
            ImageDraw.Draw(frame).text((1256,26),f"{tag}    /    {f+1:03} OF {N}",font=small,
                                       anchor="rm",fill="#8fd3c7")
            writer.write(frame.tobytes())
    return dest

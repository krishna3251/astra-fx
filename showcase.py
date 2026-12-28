"""Reproducible, silent before/after lab using generated 3D orbits. No input media."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import timeline

ROOT = Path(__file__).resolve().parent
W, H, FPS = 640, 360, 24
LABELS = [
    ("Directional blur", "Angle  −19°     /     Length  0.4 – 9.5%"),
    ("Multiscale bloom", "Four radii     /     Soft highlight threshold"),
    ("RGB separation", "Opposite channel offsets     /     15°"),
    ("Lens distortion", "Barrel to pincushion     /     Reflected edges"),
    ("Displacement transition", "Hard cut vs. two-source warp     /     48 frames"),
    ("Chromatic aberration", "Radial red and blue offsets     /     Fixed center"),
    ("Energy stroke", "Animated path     /     Core + two halo radii"),
    ("Impact flash", "Warm pulse     /     230 ms decay"),
    ("Camera shake", "Three noise bands     /     Damped rotation"),
    ("Color grade", "Warmer highlights     /     Reduced saturation"),
    ("Effects together", "Shake  +  stroke  +  displacement  +  bloom  +  grade"),
]


def font(size, bold=False):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",size)
    except OSError:
        return ImageFont.load_default(size=size)


def scene(second):
    """Render a moving sphere with curved latitude bands, rim lighting and an orbit."""
    rng = np.random.default_rng(70+int(second))
    y,x = np.mgrid[0:H,0:W].astype(np.float32)
    radius = np.hypot((x-W*.5)/W,(y-H*.45)/H)
    bg = np.array([8,10,24]) + np.maximum(0,1-radius[...,None]*1.6)**2*(
        np.array([42,30,87]) if second else np.array([12,56,92]))
    plate = Image.fromarray(bg.astype(np.uint8))
    pen = ImageDraw.Draw(plate)
    for _ in range(240):
        px,py = rng.integers([W,H])
        lum = int(rng.integers(48,160))
        pen.point((px,py),(lum,lum,lum+20))
    for size in (294,315):
        pen.ellipse((320-size,180-size,320+size,180+size),outline=(51,54,83))
    for x0 in range(28,620,24):
        pen.line((x0,26,x0,30 if x0%96!=28 else 36),fill=(106,114,151))
    for x0 in (34,606):
        for y0 in (64,304):
            pen.line((x0-5,y0,x0+5,y0),fill=(119,145,190))
            pen.line((x0,y0-5,x0,y0+5),fill=(119,145,190))
    pen.text((56,295),"02    /    EMBER" if second else "01    /    TIDAL",
             font=font(13,True),fill="#cfdef9")
    size=100
    yy,xx=np.mgrid[-size:size+1,-size:size+1].astype(np.float32)/size
    zz=np.sqrt(np.maximum(0,1-xx*xx-yy*yy))
    disk=Image.fromarray(np.uint8(255*np.clip(zz*25,0,1)))
    lat=np.arcsin(np.clip(yy*.9+xx*.38+zz*.16,-1,1))
    longitude=np.arctan2(xx*.9-yy*.38,zz)
    light=np.clip(-.56*xx-.61*yy+.54*zz,0,1)
    rim=(1-zz)**2
    palette=np.array([255,91,34] if second else [39,168,245],np.float32)
    specular=np.maximum(0,-.36*xx-.37*yy+.856*zz)**65
    theta=np.linspace(0,2*math.pi,321)
    rx,ry=245*np.cos(theta),47*np.sin(theta)
    tilt=0.37 if second else -.37
    path=np.stack((rx*math.cos(tilt)-ry*math.sin(tilt),
                   rx*math.sin(tilt)+ry*math.cos(tilt)),axis=1)
    def paint(t):
        cx,cy=round(320+42*math.sin(t*1.32)),round(174+14*math.cos(t*1.5))
        image=plate.copy()
        draw=ImageDraw.Draw(image)
        points=[(cx+px,cy+py) for px,py in path]
        draw.line(points,fill="#8d99c3",width=2)
        phase=longitude+t*.8
        bands=np.sin(15*lat+1.5*np.cos(4*phase+2*lat)+.55*np.sin(9*phase))
        grain=.5+.5*np.cos(lat*115+6*np.cos(phase*3))
        stripe=np.exp(-((bands-.38)**2)*25)
        lum=(.16+.9*light)*(.82+.18*bands+.05*grain)
        pixels=palette*lum[...,None]+(24*rim+stripe*light*110+specular*170)[...,None]
        pixels+=np.array([90,116,185],np.float32)*rim[...,None]
        planet=Image.fromarray(np.clip(pixels+6,0,255).astype(np.uint8))
        image.paste(planet,(cx-size,cy-size),disk)
        draw.line(points[:161],fill="#e5ddff",width=2)
        px,py=points[int(80+72*math.sin(t*1.23))]
        draw.ellipse((px-8,py-8,px+8,py+8),fill="#fff5bc")
        draw.ellipse((px-14,py-14,px+14,py+14),outline="#b8b6db",width=1)
        return image
    return paint


def encode(path, size, frames):
    args=["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-s",size,
          "-r",str(FPS),"-i","pipe:0","-c:v","libx264","-preset","veryfast","-crf","15",
          "-threads","3","-pix_fmt","yuv420p","-movflags","+faststart",str(path)]
    with timeline.pipe(args,writing=True) as writer:
        for image in frames:
            writer.write(image.tobytes())


def compare(folder, count):
    inputs=["orbit-a.mp4","orbit-b.mp4","result.mp4"]
    def stream(name):
        return timeline.pipe(["ffmpeg","-v","error","-threads","2","-filter_threads","1",
                              "-i",str(folder/name),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
    def get(src):
        return Image.frombytes("RGB",(W,H),src.read(W*H*3))
    f1,f2,f3=font(16,True),font(28,True),font(16)
    with stream(inputs[0]) as a,stream(inputs[1]) as b,stream(inputs[2]) as out:
        for f in range(count):
            first=get(a) if f<240 else None
            second=get(b) if f>=192 else None
            frame=Image.new("RGB",(1360,556),"#0d1019")
            pen=ImageDraw.Draw(frame)
            num=f//48
            label,caption=LABELS[num]
            pen.text((32,19),"ASTRA  /  FX    0.6",fill="#8af1d5",font=f1)
            pen.text((32,46),label,fill="#f6f7ff",font=f2)
            pen.text((1328,58),caption,anchor="rm",fill="#c4c9de",font=f3)
            for x,title in ((32,"SOURCE"),(688,"EFFECTS")):
                pen.text((x,100),title,fill="#a1acc8" if x==32 else "#8af1d5",font=f1)
            frame.paste(first if f<216 else second,(32,128))
            frame.paste(get(out),(688,128))
            for j in range(len(LABELS)):
                x=32+j*108
                pen.rectangle((x,519,x+98,524),fill="#2f364e")
                if j<=num:
                    progress=1 if j<num else (f%48+1)/48
                    pen.rectangle((x,519,x+round(98*progress),524),fill="#8af1d5")
            pen.text((1328,522),f"{num+1:02d}  /  11",font=f1,fill="#eeeaff",anchor="rm")
            yield frame


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,help="Fresh directory for generated fixtures and MP4s")
    args=parser.parse_args()
    if args.out:
        folder=args.out.resolve()
        folder.mkdir(parents=True,exist_ok=False)
    else:
        (ROOT/"local").mkdir(exist_ok=True)
        folder=Path(tempfile.mkdtemp(dir=ROOT/"local",prefix="v06-"))
    print(folder,flush=True)
    shutil.copyfile(ROOT/"effects-demo.json",folder/"effects-demo.json")
    doc=timeline.validate(json.loads((folder/"effects-demo.json").read_text()))
    for i,layer in enumerate(doc["layers"]):
        paint=scene(bool(i))
        encode(folder/layer["file"],"640x360",
               (paint(f/FPS) for f in range(layer["end"]-layer["start"])))
    timeline.render(doc,folder,folder/"result.mp4")
    encode(folder/"Astra-FX-v06-Comparison.mp4","1360x556",compare(folder,doc["frames"]))


if __name__ == "__main__":
    main()

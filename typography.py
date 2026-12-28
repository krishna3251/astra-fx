"""Single-line, per-unit type animation. Use multiple layers for multi-line layouts."""
import math
import re
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from motion import number, check, evaluate
from fxspec import EASES

STYLES = ("rise","slide","pop","cascade","fade")


def units(layer):
    body = layer["body"]
    mode = layer.get("unit","letter")
    return [body] if mode=="line" else re.findall(r"\S+|\s+",body) if mode=="word" else list(body)


def validate(layer):
    check(isinstance(layer.get("body"),str) and 0<len(layer["body"].strip())<=180
          and layer["body"].isprintable(),"Expected one printable title line")
    check(layer.get("style","rise") in STYLES and layer.get("unit","letter") in ("line","word","letter")
          and layer.get("ease","decelerate") in EASES,"Invalid type animation")
    xy = layer["position"]
    check(isinstance(xy,list) and len(xy)==2 and all(number(x,-1,2) for x in xy),"Invalid title center")
    for key,lo,hi in (("size",6,640),("tracking",-64,200),("stroke",0,24),("stagger",0,600),
                      ("enter",0,36000),("exit",0,36000)):
        value = layer.get(key,lo)
        check(type(value) is int and lo<=value<=hi,"Invalid title "+key)
    for key in ("color","outline"):
        if key in layer:
            v = layer[key]
            check(isinstance(v,list) and len(v)==3 and all(type(n) is int and 0<=n<=255 for n in v),
                  "Expected RGB bytes")
    if "font" in layer:
        check(isinstance(layer["font"],str) and layer["font"].lower().endswith((".ttf",".otf")),
              "Expected a local TTF or OTF font")
    check(number(layer.get("shadow",0),0,1),"Invalid shadow")
    duration = layer["end"]-layer["start"]
    delay = (sum(not v.isspace() for v in units(layer))-1)*layer.get("stagger",0)
    check(delay+layer.get("enter",0)+layer.get("exit",0)<duration,"Animation exceeds title duration")


def ease(f,n,mode):
    if f<0:
        return 0
    if f>=n:
        return 1
    return evaluate([{"f":0,"v":0,"mode":mode},{"f":n,"v":1,"mode":"linear"}],f)[0]


class Title:
    def __init__(self,layer,font_path=None):
        self.spec = layer
        try:
            font = ImageFont.truetype(str(font_path or "DejaVuSans-Bold.ttf"),layer["size"])
        except OSError:
            if font_path:
                raise ValueError("Cannot read font")
            font = ImageFont.load_default(size=layer["size"])
        self.tiles = []
        cursor = 0
        stroke = layer.get("stroke",0)
        for word in units(layer):
            if not word.isspace():
                l,t,r,b = font.getbbox(word,anchor="ls",stroke_width=stroke)
                check(0<(r-l)*(b-t)<=12000000,"Text tile too large")
                tile = Image.new("RGBA",(r-l,b-t))
                pen = ImageDraw.Draw(tile)
                pen.text((-l,-t),word,font=font,anchor="ls",fill=tuple(layer.get("color",[255]*3)),
                         stroke_width=stroke,stroke_fill=tuple(layer.get("outline",[0]*3)))
                self.tiles.append((tile,cursor+l,t))
            cursor += font.getlength(word)+layer.get("tracking",0)
        self.width = cursor-layer.get("tracking",0)
        self.mid = (min(t for _,_,t in self.tiles)+max(t+tile.height for tile,_,t in self.tiles))/2

    def draw(self,size,step,offset):
        d = self.spec
        dur = d["end"]-d["start"]
        style = d.get("style","rise")
        canvas = Image.new("RGBA",size)
        x,y = [p*n+v for p,n,v in zip(d["position"],size,offset)]
        e = d.get("ease","decelerate")
        leave = ease(dur-1-step,d.get("exit",0),e)
        for i,(tile,l,t) in enumerate(self.tiles):
            arrive = ease(step-i*d.get("stagger",0),d.get("enter",0),e)
            opacity = arrive*leave
            if opacity<=0:
                continue
            drift = (leave-arrive)*d["size"]
            cx,cy = x+l+tile.width/2-self.width/2,y+t+tile.height/2-self.mid
            if style=="slide":
                cx -= drift
            elif style=="rise":
                cy += drift*.75
            elif style=="cascade":
                cy += drift*(1 if i%2==0 else -1)*.64
                tile = tile.rotate((1-opacity)*(-12 if i%2 else 12),Image.Resampling.BICUBIC,expand=True)
            elif style=="pop":
                scale = .3+.7*opacity+.37*math.sin(math.pi*opacity)
                tile = tile.resize(tuple(max(1,round(n*scale)) for n in tile.size),Image.Resampling.LANCZOS)
            if opacity<1:
                tile = tile.copy()
                tile.putalpha(tile.getchannel("A").point(lambda a: round(a*opacity)))
            canvas.alpha_composite(tile,(round(cx-tile.width/2),round(cy-tile.height/2)))
        if d.get("shadow",0):
            shadow = Image.new("RGBA",size)
            a = canvas.getchannel("A").filter(ImageFilter.GaussianBlur(d["size"]*.055))
            shadow.paste((0,0,0,255),(0,round(d["size"]*.045),size[0],size[1]+round(d["size"]*.045)),
                         a.point(lambda v: round(v*d["shadow"])))
            shadow.alpha_composite(canvas)
            return shadow
        return canvas

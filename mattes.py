"""Animated, antialiased compound masks. Local frame keys, normalized canvas points."""
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from fxspec import EASES
from motion import check, evaluate, number


def validate(mask, duration):
    check(isinstance(mask,dict) and {"shapes"}<=mask.keys()<={"shapes","invert"}
          and type(mask.get("invert",False)) is bool and isinstance(mask["shapes"],list)
          and 1<=len(mask["shapes"])<=32,"Invalid compound mask")
    for i,shape in enumerate(mask["shapes"]):
        check(isinstance(shape,dict) and shape.keys()<={"type","op","points","keys","feather","opacity"}
              and shape.get("type") in ("ellipse","box","polygon")
              and ("points" in shape)!=("keys" in shape),"Invalid mask shape")
        op = shape.get("op","add")
        check(op in ("add","subtract","intersect") and (i or op=="add")
              and number(shape.get("feather",0),0,.25)
              and number(shape.get("opacity",1),0,1),"Invalid mask operation")
        keys = shape.get("keys",[{"f":0,"points":shape.get("points")}])
        check(isinstance(keys,list) and 1<=len(keys)<=duration,"Invalid mask keys")
        prev,count = -1,None
        for k in keys:
            check(isinstance(k,dict) and {"f","points"}<=k.keys()<={"f","points","mode"}
                  and type(k["f"]) is int and prev<k["f"]<duration
                  and k.get("mode","ease") in EASES,"Invalid mask key")
            pts = k["points"]
            check(isinstance(pts,list) and (count is None or count==len(pts))
                  and all(isinstance(p,list) and len(p)==2 and
                          all(number(v,-2,3) for v in p) for p in pts),"Invalid mask points")
            if shape["type"]=="polygon":
                check(3<=len(pts)<=256,"Polygon needs 3–256 points")
            else:
                check(len(pts)==2 and all(a<b for a,b in zip(*pts)),"Expected ordered corners")
            prev,count = k["f"],len(pts)


def points(shape, f):
    if "points" in shape:
        return shape["points"]
    keys = shape["keys"]
    if f<=keys[0]["f"]:
        return keys[0]["points"]
    if f>=keys[-1]["f"]:
        return keys[-1]["points"]
    # Interpolate all vertices at the same eased fraction to preserve their order.
    curve = [dict(f=k["f"],v=i,mode=k.get("mode","ease")) for i,k in enumerate(keys)]
    pos = evaluate(curve,f)[0]
    i = min(int(pos),len(keys)-2)
    a,b = (np.array(k["points"]) for k in keys[i:i+2])
    return a+(b-a)*(pos-i)


def raster(mask,size,f,offset=(0,0)):
    w,h = size
    scale = 2
    result = Image.new("L",size)
    for shape in mask["shapes"]:
        high = Image.new("L",(scale*w,scale*h))
        xy = [(round((x*w+offset[0])*scale),round((y*h+offset[1])*scale))
              for x,y in points(shape,f)]
        draw = ImageDraw.Draw(high)
        alpha = round(255*shape.get("opacity",1))
        if shape["type"]=="polygon":
            draw.polygon(xy,fill=alpha)
        else:
            (l,t),(r,b) = xy
            if r>l and b>t:
                paint = draw.ellipse if shape["type"]=="ellipse" else draw.rectangle
                paint((l,t,r-1,b-1),fill=alpha)
        src = high.resize(size,Image.Resampling.BOX)
        radius = shape.get("feather",0)*min(w,h)
        if radius:
            src = src.filter(ImageFilter.GaussianBlur(radius))
        op = shape.get("op","add")
        if op=="add":
            result = ImageChops.screen(result,src)
        elif op=="subtract":
            result = ImageChops.multiply(result,ImageOps.invert(src))
        else:
            result = ImageChops.multiply(result,src)
    return ImageOps.invert(result) if mask.get("invert",False) else result

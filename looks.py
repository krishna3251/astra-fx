"""SDR film looks, tonal controls and trilinear .cube lookup."""
import numpy as np
from motion import check, number

# contrast, saturation, lift, shadow RGB, highlight RGB
PRESETS = {
    "neutral": (1,1,0,(0,0,0),(0,0,0)),
    "teal_amber": (1.15,1.09,.025,(-.04,.025,.06),(.08,.024,-.055)),
    "faded_print": (.96,.78,.075,(.015,.015,.04),(.07,.02,-.04)),
    "silver": (1.26,0,.018,(0,0,0),(0,0,0)),
    "moonlight": (1.18,.72,.02,(-.03,.01,.08),(-.055,.025,.095))
}


def validate(spec):
    check(isinstance(spec,dict) and spec.keys() <= {"preset","mix","exposure","contrast",
          "saturation","temperature","tint","lift","grain","vignette","lut","shadows","highlights"},
          "Invalid film look")
    check(isinstance(spec.get("preset","neutral"),str) and spec.get("preset","neutral") in PRESETS,
          "Unknown look preset")
    for key,lo,hi in (("mix",0,1),("exposure",-4,4),("contrast",.1,3),("saturation",0,3),
                      ("temperature",-1,1),("tint",-1,1),("lift",0,.3),("grain",0,.15),
                      ("vignette",0,1)):
        check(number(spec.get(key,lo),lo,hi),"Invalid look "+key)
    for key in ("shadows","highlights"):
        if key in spec:
            v = spec[key]
            check(isinstance(v,list) and len(v)==3 and all(number(x,-.5,.5) for x in v),
                  "Expected three tonal offsets")
    if "lut" in spec:
        check(isinstance(spec["lut"],str) and spec["lut"].strip(),"Missing LUT path")


def cube(path):
    check(path.suffix.lower()==".cube" and path.stat().st_size<=32*1024*1024,"Expected a .cube LUT")
    size,rows = None,[]
    domain = {"DOMAIN_MIN":[0,0,0],"DOMAIN_MAX":[1,1,1]}
    with path.open(encoding="utf-8-sig") as source:
        for raw in source:
            fields = raw.partition("#")[0].split()
            if not fields or fields[0]=="TITLE":
                continue
            if fields[0]=="LUT_3D_SIZE":
                check(size is None and len(fields)==2 and 2<=int(fields[1])<=65,"Invalid LUT size")
                size = int(fields[1])
            elif fields[0] in domain:
                check(len(fields)==4,"Bad LUT domain")
                domain[fields[0]] = list(map(float,fields[1:]))
            else:
                check(size and len(fields)==3 and len(rows)<size**3,"Invalid LUT data")
                rows.append(list(map(float,fields)))
    check(size and len(rows)==size**3,"Incomplete LUT")
    lo,hi = [np.array(domain[k],np.float32) for k in ("DOMAIN_MIN","DOMAIN_MAX")]
    table = np.asarray(rows,np.float32).reshape(size,size,size,3)
    check(np.isfinite(table).all() and np.isfinite([lo,hi]).all() and (hi>lo).all(),"Invalid LUT range")
    return table,lo,hi


def lookup(rgb,lut):
    table,lo,hi = lut
    grid = np.clip((rgb-lo)/(hi-lo),0,1)*(len(table)-1)
    idx = np.minimum(grid.astype(np.int32),len(table)-2)
    f = grid-idx
    out = np.zeros_like(rgb)
    for b in (0,1):
        for g in (0,1):
            for r in (0,1):
                weight = np.prod(np.where([r,g,b],f,1-f),axis=-1)
                out += weight[...,None]*table[idx[...,2]+b,idx[...,1]+g,idx[...,0]+r]
    return out


def apply(image,spec,frame,lut=None):
    mix = spec.get("mix",1)
    if mix==0 or not spec:
        return image
    contrast,saturation,lift,shadow,light = PRESETS[spec.get("preset","neutral")]
    h,w = image.shape[:2]
    out = np.empty_like(image)
    rng = np.random.default_rng(177+frame)
    for j in range(0,h,128):
        src = image[j:j+128].astype(np.float32)/255
        rgb = src*2**(spec.get("exposure",0)/2.2)
        temp,tint = spec.get("temperature",0),spec.get("tint",0)
        rgb *= np.array([1+.18*temp+.05*tint,1-.13*tint,1-.18*temp+.05*tint],np.float32)
        y = np.clip(rgb@np.array([.2126,.7152,.0722],np.float32),0,1)[...,None]
        rgb = y+(rgb-y)*spec.get("saturation",saturation)
        rgb += (1-y)**2*np.asarray(spec.get("shadows",shadow),np.float32)
        rgb += y**2*np.asarray(spec.get("highlights",light),np.float32)
        c = spec.get("contrast",contrast)
        rgb = np.clip(rgb,0,1)
        # S-curve with fixed endpoints, followed by lifted blacks.
        if c!=1:
            p = rgb**c
            rgb = p/(p+(1-rgb)**c)
        rgb += spec.get("lift",lift)*(1-rgb)
        if lut is not None:
            rgb = lookup(rgb,lut)
        if spec.get("vignette",0):
            x = np.linspace(-1,1,w,dtype=np.float32)
            v = np.arange(j,j+len(src),dtype=np.float32)*2/(h-1)-1
            rgb *= (1-spec["vignette"]*((x*x+v[:,None]**2)*.5)**1.5)[...,None]
        if spec.get("grain",0):
            noise = rng.standard_normal(y.shape,dtype=np.float32)
            rgb += spec["grain"]*noise*(.3+2.8*y*(1-y))
        out[j:j+128] = np.rint(255*np.clip(src+(rgb-src)*mix,0,1)).astype(np.uint8)
    return out

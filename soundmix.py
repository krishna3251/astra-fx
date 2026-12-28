"""Stereo 48 kHz timeline mixer with local asset indexing and a linked sample-peak limiter."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess as sp
import sys
import wave

import numpy as np

from motion import check, number

RATE = 48000


def samples(frame, fps):
    return (frame*RATE + fps//2)//fps


def local(root, name):
    check(isinstance(name,str) and name.strip() and not Path(name).is_absolute(),
          "Expected a relative sound file")
    path = (root/name).resolve()
    check(path.is_relative_to(root.resolve()) and path.is_file(), "Missing or external sound file")
    return path


def decode(path, limit=None):
    cmd = ["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe",
           "-i",str(path),"-map","0:a:0","-ac","2","-ar",str(RATE)]
    if limit is not None:
        cmd += ["-t",str(limit/RATE)]
    raw = sp.check_output(cmd+["-f","f32le","pipe:1"],timeout=180)
    audio = np.frombuffer(raw,dtype="<f4").reshape(-1,2)
    check(len(audio) and np.isfinite(audio).all(), "Empty or invalid decoded sound")
    return audio


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def inspect(manifest, root, indexed=False):
    check(isinstance(manifest,dict) and 1 <= len(manifest) <= 512, "Invalid sound library")
    result = {}
    fields = {"file","source_or_permission"} | ({"sha256","samples"} if indexed else set())
    for key, entry in manifest.items():
        check(isinstance(key,str) and key.strip() and isinstance(entry,dict)
              and entry.keys() == fields, "Invalid sound entry")
        note = entry["source_or_permission"]
        check(isinstance(note,str) and note.strip().lower() not in ("","unknown","pending","todo"),
              "Supply sound source or permission")
        path = local(root,entry["file"])
        sha = digest(path)
        if indexed:
            check(entry["sha256"] == sha and type(entry["samples"]) is int and entry["samples"]>0,
                  "Sound changed since indexing: "+key)
        else:
            pcm = decode(path)
            check(np.any(pcm), "Silent sound: "+key)
            entry = dict(entry,sha256=sha,samples=len(pcm))
        result[key] = entry
    return result


def index(source, target):
    check(source.parent.resolve() == target.parent.resolve(), "Keep the index beside the manifest")
    manifest = json.loads(source.read_text(encoding="utf-8-sig"))
    result = inspect(manifest,source.parent)
    with target.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2)
        stream.write("\n")
    return result


def validate(mix, frames):
    check(isinstance(mix,dict) and {"library","cues"} <= mix.keys() <=
          {"library","cues","master_db","ceiling_db"}, "Invalid audio mix")
    check(isinstance(mix["library"],str) and mix["library"].strip(), "Expected library path")
    check(number(mix.get("master_db",0),-96,18) and number(mix.get("ceiling_db",-2),-30,0),
          "Invalid mix levels")
    cues = mix["cues"]
    check(isinstance(cues,list) and 1 <= len(cues) <= 4096, "Invalid cues")
    for i, cue in enumerate(cues):
        msg = f"Invalid cue {i}"
        check(isinstance(cue,dict) and {"id","frame"} <= cue.keys() <=
              {"id","frame","gain_db","fade_in_ms","fade_out_ms","offset_ms","end","pan"},msg)
        check(isinstance(cue["id"],str) and cue["id"].strip(),msg)
        start,end = cue["frame"],cue.get("end",frames)
        check(type(start) is type(end) is int and 0 <= start < end <= frames,msg)
        check(number(cue.get("gain_db",0),-96,24) and number(cue.get("pan",0),-1,1),msg)
        for key in ("fade_in_ms","fade_out_ms","offset_ms"):
            check(number(cue.get(key,0),0,3600000),msg)


def limit(pcm, ceiling_db):
    """Link channels. Anticipate the next 5 ms block, recover over ~80 ms."""
    ceiling = 10**(ceiling_db/20)
    block = RATE//200
    padded = np.pad(pcm,((0,(-len(pcm))%block),(0,0)))
    peaks = np.abs(padded).reshape(-1,block,2).max(axis=(1,2))
    required = ceiling/np.maximum(ceiling,peaks)
    gains = np.minimum(np.r_[1.,required],np.r_[required,1.])
    release = 1-math.exp(-block/(RATE*.08))
    for i in range(1,len(gains)):
        gains[i] = min(gains[i],gains[i-1]+(1-gains[i-1])*release)
    ramp = np.linspace(0,1,block,endpoint=False,dtype=np.float32)
    for i in range(0,len(required),2048):
        a,b = i,min(i+2048,len(required))
        scale = gains[a:b,None]+np.diff(gains[a:b+1])[:,None]*ramp
        padded[a*block:b*block] *= scale.reshape(-1,1)
    return padded[:len(pcm)]


def write_wav(path, audio):
    with path.open("xb") as raw, wave.open(raw,"wb") as out:
        out.setparams((2,2,RATE,0,"NONE",""))
        out.writeframes(np.rint(np.clip(audio,-1,1)*32767).astype("<i2").tobytes())


def render(doc, root, target):
    mix, fps = doc["mix"],doc["fps"]
    validate(mix,doc["frames"])
    library = local(root,mix["library"])
    data = inspect(json.loads(library.read_text(encoding="utf-8")),library.parent,True)
    count = samples(doc["frames"],fps)
    pcm = np.zeros((count,2),np.float32)
    if doc["audio"]:
        master = decode(local(root,doc["audio"]),count)[:count]
        pcm[:len(master)] = master*10**(mix.get("master_db",0)/20)
    cache = {}
    for cue in mix["cues"]:
        name = cue["id"]
        check(name in data,"Unknown cue: "+name)
        if name not in cache:
            cache[name] = decode(local(library.parent,data[name]["file"]))
            check(len(cache[name]) == data[name]["samples"], "Re-index sound: "+name)
        start = samples(cue["frame"],fps)
        end = samples(cue.get("end",doc["frames"]),fps)
        offset = round(cue.get("offset_ms",0)*RATE/1000)
        sound = cache[name][offset:offset+end-start]
        check(len(sound)>0, "Cue begins after source ends: "+name)
        envelope = np.ones(len(sound),dtype=np.float32)
        for key, ramp in (("fade_in_ms",envelope),("fade_out_ms",envelope[::-1])):
            n = round(cue.get(key,0)*RATE/1000)
            check(n<=len(sound), "Fade exceeds cue: "+name)
            if n:
                ramp[:n] *= np.linspace(0,1,n)
        pan = cue.get("pan",0)
        level = 10**(cue.get("gain_db",0)/20)*np.array([min(1,1-pan),min(1,1+pan)])
        pcm[start:start+len(sound)] += sound*envelope[:,None]*level
    mixed = limit(pcm,mix.get("ceiling_db",-2))
    write_wav(target,mixed)
    return {"samples":count,"cues":len(mix["cues"]),"peak":float(np.abs(mixed).max())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["index","mix"])
    parser.add_argument("source",type=Path)
    parser.add_argument("target",type=Path)
    args = parser.parse_args()
    try:
        if args.action == "index":
            result = {"indexed":len(index(args.source,args.target))}
        else:
            from timeline import validate as timeline_validate
            doc = timeline_validate(json.loads(args.source.read_text(encoding="utf-8-sig")))
            check("mix" in doc,"Expected a timeline with mix")
            result = render(doc,args.source.parent,args.target)
        print(json.dumps(result))
    except (OSError,ValueError,sp.SubprocessError) as exc:
        sys.exit(str(exc))

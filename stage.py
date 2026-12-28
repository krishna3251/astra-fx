"""Validate a 0.7 scene and bake its curves into a transparent Blender pass."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from PIL import Image
from motion import MODES, check, evaluate, number

VECTORS = {"position": (-1000, 1000), "rotation": (-3600, 3600),
           "target": (-1000, 1000), "scale": (.001, 100)}
MATERIAL = {"color", "metallic", "roughness", "emission", "holdout"}
GEOMETRY = {"text": {"body", "size", "extrude", "bevel", "spacing", "font"},
            "sphere": {"radius"}, "ring": {"radius", "tube"}, "cube": {"size"}}
RANGES = {"radius": (.001, 100), "tube": (.001, 20), "size": (.001, 100),
          "extrude": (.001, 5), "bevel": (0, 1), "spacing": (.5, 5),
          "metallic": (0, 1), "roughness": (0, 1), "emission": (0, 50),
          "power": (0, 100000), "lens": (8, 300), "aperture": (.1, 128),
          "focus": (.01, 1000)}


def vector(v, lo, hi):
    return isinstance(v, list) and len(v) == 3 and all(number(n, lo, hi) for n in v)


def validate_node(item, role, frames):
    check(isinstance(item, dict), "Expected a scene object")
    required = {"position"}
    if role == "camera":
        required |= {"target", "lens"}
        allowed = required | {"aperture", "focus"}
        check(("aperture" in item) == ("focus" in item), "Set both focus and aperture")
    elif role == "light":
        required |= {"target", "color", "power", "size"}
        allowed = required
    else:
        kind = item.get("type")
        check(isinstance(kind, str) and kind in GEOMETRY, "Unknown geometry")
        required |= {"type", "color"} | (GEOMETRY[kind] - {"spacing", "font"})
        allowed = required | MATERIAL | GEOMETRY[kind] | {"rotation", "scale"}
        if kind == "text":
            check(isinstance(item.get("body"), str) and 0 < len(item["body"].strip()) <= 256,
                  "Expected a nonempty title")
            if "font" in item:
                check(isinstance(item["font"], str) and item["font"].strip(), "Invalid font path")
        if kind == "ring":
            check(number(item.get("radius"), .001, 100) and
                  number(item.get("tube"), .001, item["radius"]*.99), "Invalid ring")
        check(type(item.get("holdout", False)) is bool, "Invalid holdout")
    check(required <= item.keys() <= allowed, "Invalid " + role + " fields")
    for key, value in item.items():
        if key in VECTORS:
            bounds = VECTORS[key]
            if vector(value, *bounds):
                continue
            check(isinstance(value, list) and 2 <= len(value) <= frames, "Invalid " + key)
            last = -1
            for k in value:
                check(isinstance(k, dict) and {"f","v"} <= k.keys() <= {"f","v","mode"}
                      and type(k["f"]) is int and last < k["f"] < frames
                      and vector(k["v"], *bounds) and k.get("mode","ease") in MODES
                      and k.get("mode") != "bezier", "Invalid " + key + " keyframe")
                last = k["f"]
        if key in RANGES:
            check(number(value, *RANGES[key]), "Invalid " + key)
        if key == "color":
            check(vector(value, 0, 1), "Expected linear RGB in 0–1")


def validate(doc):
    fields = {"version","width","height","fps","frames","samples","camera","lights","objects"}
    check(isinstance(doc, dict) and doc.keys() == fields and doc["version"] == "0.7",
          "Expected a 0.7 Blender scene")
    for k, lo, hi in [("width",64,3840),("height",64,3840),("fps",1,120),
                      ("frames",2,36000),("samples",1,256)]:
        check(type(doc[k]) is int and lo <= doc[k] <= hi, "Invalid " + k)
    check(doc["width"]%2 == doc["height"]%2 == 0, "Use even dimensions")
    validate_node(doc["camera"], "camera", doc["frames"])
    for key, role, limit in [("lights","light",16),("objects","object",128)]:
        check(isinstance(doc[key],list) and 1 <= len(doc[key]) <= limit, "Invalid " + key)
        for item in doc[key]:
            validate_node(item, role, doc["frames"])
    return doc


def bake(node, frames):
    """Interpolate once with Astra's curve math, including exact frame holds."""
    result = dict(node)
    for key in VECTORS.keys() & node.keys():
        value = node[key]
        if isinstance(value[0],dict):
            tracks = [[dict(f=k["f"], v=k["v"][i], mode=k.get("mode","ease")) for k in value]
                      for i in range(3)]
            result[key] = [[evaluate(t,f)[0] for t in tracks] for f in range(frames)]
    return result


def load_scene(path):
    doc = validate(json.loads(path.read_text(encoding="utf-8-sig")))
    for obj in doc["objects"]:
        if "font" in obj:
            font = (path.parent/obj["font"]).resolve()
            check(font.is_relative_to(path.parent.resolve()) and font.is_file() and
                  font.suffix.lower() in (".ttf",".otf"), "Missing or external font")
            obj["font"] = str(font)
    return doc


def render(doc, folder, preview=False):
    blender = shutil.which("blender")
    check(blender, "Blender executable missing from PATH")
    folder = folder.resolve()
    check(not folder.exists(), "Choose a new pass directory")
    folder.parent.mkdir(exist_ok=True, parents=True)
    frames = doc["frames"]
    job = dict(doc, camera=bake(doc["camera"],frames),
               lights=[bake(n,frames) for n in doc["lights"]],
               objects=[bake(n,frames) for n in doc["objects"]])
    if preview:
        ratio = min(1, 480/max(job["width"],job["height"]))
        for k in ("width","height"):
            job[k] = 2*round(job[k]*ratio/2)
        job["samples"] = min(job["samples"], 2)
    with tempfile.TemporaryDirectory(dir=folder.parent) as work:
        task = Path(work)/"job.json"
        task.write_text(json.dumps(job), encoding="utf-8")
        output = Path(work)/"pass"
        output.mkdir()
        script = Path(__file__).with_name("blender_pass.py").resolve()
        with (Path(work)/"log").open("w+b") as log:
            proc = sp.run([blender,"-b","--factory-startup","--disable-autoexec","-t","6",
                           "--python-exit-code","1","--python",str(script),"--",str(task)],
                          stdout=log,stderr=sp.STDOUT, timeout=max(180,frames*300))
            if proc.returncode:
                log.seek(max(0,log.tell()-1600))
                raise ValueError("Blender failed: "+log.read().decode(errors="replace"))
        for f in range(frames):
            with Image.open(output/f"{f:05}.png") as image:
                check(image.size == (job["width"],job["height"]) and image.mode == "RGBA",
                      f"Invalid Blender frame {f}")
                image.verify()
        info = {key:job[key] for key in ("width","height","fps","frames","samples")}
        (output/"pass.json").write_text(json.dumps(info), encoding="utf-8")
        output.rename(folder)
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene",type=Path)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--preview",action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(render(load_scene(args.scene),args.folder,args.preview)))
    except (ValueError,OSError,sp.SubprocessError) as exc:
        sys.exit(str(exc))

"""Prepare an isolated test, run aerender locally and measure the effect on visible pixels."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import uuid

import numpy as np
from PIL import Image, ImageDraw
from motion import check, number

KEYS = {"version","effect","parameters","template","region","threshold","min_pixels"}


def label(value):
    return isinstance(value,str) and 0 < len(value.strip()) <= 180 and value.isprintable()


def validate(job):
    check(isinstance(job,dict) and job.keys() == KEYS and job["version"] == "0.8",
          "Expected an isolated 0.8 effect job")
    check(label(job["effect"]) and label(job["template"]), "Missing effect ID or output template")
    box = job["region"]
    check(isinstance(box,list) and len(box)==4 and all(number(v,0,1) for v in box)
          and box[0]<box[2] and box[1]<box[3], "Invalid test region")
    check(type(job["threshold"]) is int and 1 <= job["threshold"] <= 255 and
          type(job["min_pixels"]) is int and job["min_pixels"]>=1, "Invalid change threshold")
    check(isinstance(job["parameters"],list) and len(job["parameters"])<=256, "Invalid controls")
    for item in job["parameters"]:
        check(isinstance(item,dict) and item.keys()=={"property","value"}, "Invalid control")
        key,v = item["property"],item["value"]
        check(label(key) or (type(key) is int and key>0), "Invalid control ID")
        values = v if isinstance(v,list) else [v]
        check(1<=len(values)<=4 and all(number(n,-1e8,1e8) for n in values), "Expected numeric values")
    return job


def prepare(config, folder, source=None):
    job = validate(json.loads(config.read_text(encoding="utf-8-sig")))
    clock = dict(width=320,height=180,frames=12,fps=24)
    if source:
        source = source.resolve()
        data = json.loads((source/"pass.json").read_text())
        for key,top in (("width",3840),("height",3840),("fps",120),("frames",36000)):
            check(type(data.get(key)) is int and 1<=data[key]<=top, "Invalid source "+key)
            clock[key] = data[key]
        check(clock["frames"]>=2, "Need two or more test frames")
    job.update(clock,id=uuid.uuid4().hex)
    folder.mkdir(parents=True,exist_ok=False)
    dest = folder/"source"
    dest.mkdir()
    for f in range(job["frames"]):
        name = f"{f:05}.png"
        if source:
            path = (source/name).resolve()
            check(path.parent == source, "External source frame")
            with Image.open(path) as im:
                check(im.mode == "RGBA" and im.size == (job["width"],job["height"]), "Bad pass frame")
                im.save(dest/name)
        else:
            im = Image.new("RGBA",(320,180),(14,22,36,255))
            pen = ImageDraw.Draw(im)
            x = 65+17*f
            pen.rectangle((x-16,50,x+16,130),fill="#f9ffff")
            pen.ellipse((140,70,180,110),fill="#df5921")
            im.save(dest/name)
    template = Path(__file__).with_name("host_template.jsx").read_text(encoding="utf-8")
    encoded = json.dumps(job,ensure_ascii=True,allow_nan=False)
    (folder/"build.jsx").write_text(template.replace("__ASTRA_JOB__",encoded),encoding="utf-8")
    (folder/"job.json").write_text(encoded,encoding="utf-8")
    return dict(status="prepared",effect=job["effect"],script=str(folder/"build.jsx"))


def compare(control, effect, job):
    """Reject missing frames, wrong clocks, hidden-RGB deltas and unchanged test regions."""
    w,h,n = job["width"],job["height"],job["frames"]
    x,y,r,b = [round(v*k) for v,k in zip(job["region"],(w,h,w,h))]
    check(x<r and y<b, "Region smaller than one pixel")
    for directory in (control,effect):
        check(len(list(directory.glob("*.png"))) == n, "Unexpected host frame count")

    def read(path):
        with Image.open(path) as im:
            check(im.mode=="RGBA" and im.size==(w,h), "Expected RGBA at source dimensions")
            rgba = np.array(im.crop((x,y,r,b)),dtype=np.int32)
            rgba[:,:,:3] = (rgba[:,:,:3]*rgba[:,:,3:]+127)//255
            return rgba

    counts = []
    for frame in range(n):
        name = f"{frame:05}.png"
        base = read(control/name)
        after = read(effect/name)
        delta = np.abs(after-base).max(axis=2)
        counts.append(int((delta>=job["threshold"]).sum()))
    check(sum(c>=job["min_pixels"] for c in counts)>=2,
          "Insufficient visible change inside the requested region")
    return counts


def run(folder, aerender=None):
    binary = shutil.which(aerender or "aerender")
    check(binary, "aerender unavailable. Native rendering requires a licensed After Effects host.")
    folder = folder.resolve()
    job = json.loads((folder/"job.json").read_text(encoding="utf-8"))
    check(isinstance(job,dict) and job.keys()==KEYS|{"id","width","height","fps","frames"},
          "Invalid prepared job")
    validate({key:job[key] for key in KEYS})
    check(all(type(job[k]) is int and 1<=job[k]<=v for k,v in
              (("width",3840),("height",3840),("fps",120),("frames",36000))), "Invalid timing")
    project = folder/"probe.aep"
    check(project.is_file() and (folder/"loaded.txt").is_file(), "Run build.jsx in After Effects first")
    lines = (folder/"loaded.txt").read_text(encoding="utf-8-sig").splitlines()
    check(len(lines)==4 and lines[:2]==[job["id"],job["effect"]] and
          all(label(s) and s not in ("undefined","unknown") for s in lines[2:]),
          "Missing or mismatched native load evidence")
    target = folder/"result"
    check(not target.exists(), "Use a new job for each native run")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        for comp, name in [("AstraControl","control"),("AstraEffect","effect")]:
            dest = tmp/name
            dest.mkdir()
            args = [binary,"-project",str(project),"-comp",comp,"-s","0","-e",str(job["frames"]-1),
                    "-i","1","-OMtemplate",job["template"],"-output",str(dest/"[#####].png")]
            result = sp.run(args,capture_output=True,text=True,errors="replace",timeout=3600)
            log = result.stdout+"\n"+result.stderr
            check(result.returncode==0 and not re.search(
                r"(?i)missing effect|missing footage|not installed|aerender error|unlicensed|license error|watermark|replaced with",log),
                "After Effects render error: "+log[-800:])
        counts = compare(tmp/"control",tmp/"effect",job)
        report = dict(status="review_required",effect=job["effect"],plugin_version=lines[2],
                      host_version=lines[3],changed_pixels=counts,region=job["region"],id=job["id"])
        (tmp/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        info = {key:job[key] for key in ("width","height","fps","frames")}
        (tmp/"effect"/"pass.json").write_text(json.dumps(info))
        tmp.rename(target)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action",required=True)
    build = commands.add_parser("prepare")
    build.add_argument("config",type=Path)
    build.add_argument("folder",type=Path)
    build.add_argument("--pass-dir",type=Path,help="Generated synthetic RGBA pass")
    render = commands.add_parser("render")
    render.add_argument("folder",type=Path)
    render.add_argument("--aerender",help="Path to a trusted local aerender executable")
    args = parser.parse_args()
    try:
        result = (prepare(args.config,args.folder,args.pass_dir) if args.action=="prepare"
                  else run(args.folder,args.aerender))
        print(json.dumps(result))
    except (ValueError,OSError,sp.SubprocessError) as error:
        print(json.dumps(dict(status="blocked",reason=str(error))))
        sys.exit(1)

"""Local JSON/CLI interface shared by Codex, Claude and human editors."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys

import astra
from astra import event
import fxspec
import looks
import motion
from motion import check
import passes
import stage
import timeline
import transitions
import typography

VERSION = "1.0"
ACTIONS = ("validate","sample","preview","render","pass","demo","capabilities")


def capabilities():
    return dict(engine=VERSION,actions=ACTIONS,projects={"timeline":["0.5","0.6","0.7","0.8","0.9","1.0"],
                "shot":["0.1","0.2","0.3","0.4","0.6"],"scene":["0.7"]},
                tools={name:bool(shutil.which(name)) for name in ("ffmpeg","ffprobe","blender","aerender")},
                effects=sorted(fxspec.CONTROLS),looks=sorted(looks.PRESETS),type_styles=typography.STYLES,
                transitions=["displacement",*transitions.PRESETS],flow="bidirectional pyramidal",
                rotoscoping=["temporal median","clean plate"],interface="JSON lines")


def project(path):
    source = json.loads(path.read_text(encoding="utf-8-sig"))
    check(isinstance(source,dict),"Expected a project object")
    kind = "timeline" if "layers" in source else "scene" if "objects" in source else "shot"
    data = {"timeline":timeline.validate,"scene":stage.validate,"shot":motion.validate}[kind](source)
    raw = json.dumps(source,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    return kind,data,hashlib.sha256(raw).hexdigest()


def sample(kind,doc,f):
    check(type(f) is int and 0<=f<doc["frames"],"Frame outside project")
    if kind=="shot":
        tracks = motion.upgrade(doc)["tracks"]
        return dict(frame=f,values=motion.sample(doc,f),source_seconds=motion.TimeMap(tracks["speed"])(f)/doc["fps"],
                    velocity_per_second={k:motion.evaluate(v,f)[1]*doc["fps"] for k,v in tracks.items()},
                    effects=list(fxspec.active(doc.get("effects",[]),f,doc["frames"])))
    if kind=="scene":
        camera = stage.bake(doc["camera"],doc["frames"])
        return dict(frame=f,camera={k:v[f] if isinstance(v,list) and isinstance(v[0],list) else v
                                   for k,v in camera.items()})
    layers = []
    for i,layer in enumerate(doc["layers"]):
        if layer["start"]<=f<layer["end"]:
            step = f-layer["start"]
            rec = dict(index=i,type=layer["type"],local_frame=step)
            if "flow" in layer:
                config = layer["flow"]
                rec["source_position"] = layer["in"]+step*config["rate"]*config.get("speed",1)/doc["fps"]
            if "roto" in layer:
                rec["roto"] = "clean_plate" if "plate" in layer["roto"] else "auto"
            layers.append(rec)
    return dict(frame=f,layers=layers,effects=list(fxspec.active(doc.get("effects",[]),f,doc["frames"])),
                beat=f in doc.get("beats",[]),cues=[c["id"] for c in doc.get("mix",{}).get("cues",[])
                                                   if c["frame"]==f])


def run(action,project_path,output=None,*,source=None,frame=None,layer=None):
    """Validate once and dispatch by document shape. Never overwrite a project or output."""
    path = Path(project_path).resolve()
    kind,data,revision = project(path)
    header = dict(engine=VERSION,kind=kind,version=data["version"],revision=revision,
                  frames=data["frames"],fps=data["fps"])
    if action=="validate":
        event(status="valid",**header)
        return
    if action=="sample":
        event(status="sample",**header,**sample(kind,data,frame))
        return
    check(output is not None,"Supply a new destination")
    dest = Path(output).resolve()
    check(not dest.exists(),"Destination already exists")
    event(status="starting",action=action,**header)
    if action=="pass":
        check(kind=="timeline" and type(layer) is int,"Choose a timeline video layer")
        event(status="done",**passes.export(data,path.parent,layer,dest))
        return
    check(action in ("preview","render"),"Unknown job")
    check((kind=="shot")==bool(source),"Only single shots require --source")
    preview = action=="preview"
    if kind=="scene":
        event(status="done",**stage.render(stage.load_scene(path),dest,preview))
    elif kind=="timeline":
        timeline.render(data,path.parent,dest,preview)
    else:
        astra.render(data,Path(source).resolve(),dest,preview)


def demo(folder):
    import tidal
    folder = folder.resolve()
    tidal.fixtures(folder)
    path = folder/"tidal.json"
    run("validate",path)
    run("sample",path,frame=65)
    run("preview",path,folder/"preview.mp4")
    run("pass",path,folder/"alpha",layer=3)
    run("render",path,folder/tidal.OUTPUT)
    metrics = tidal.verify(folder,folder/tidal.OUTPUT,folder/"alpha")
    event(status="verified",output=str(folder/tidal.OUTPUT),breakdown=str(tidal.breakdown(folder)),**metrics)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action",required=True)
    for action in ACTIONS:
        sub = commands.add_parser(action)
        if action=="demo":
            sub.add_argument("folder",type=Path)
        elif action!="capabilities":
            sub.add_argument("project_path",type=Path)
            if action in ("preview","render","pass"):
                sub.add_argument("output",type=Path)
            if action in ("preview","render"):
                sub.add_argument("--source",type=Path)
            if action=="sample":
                sub.add_argument("--frame",required=True,type=int)
            if action=="pass":
                sub.add_argument("--layer",required=True,type=int)
    args = p.parse_args()
    if args.action=="capabilities":
        event(status="capabilities",**capabilities())
    elif args.action=="demo":
        demo(args.folder)
    else:
        run(**vars(args))


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,OSError,sp.SubprocessError) as exc:
        event(status="error",message=str(exc))
        sys.exit(1)

"""Offline 0.5–1.0 layer compositor. All in/out times use integer project frames."""
import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

import numpy as np
from effects import apply_effects
import analyze
import mattes
import transitions
from fxspec import validate_stack, validate_transition
from PIL import Image, ImageChops, ImageDraw

import soundmix
import looks
import passes
import typography
import stage
from astra import event
from motion import check, number


def validate(doc):
    check(isinstance(doc, dict) and doc.get("version") in ("0.5","0.6","0.7","0.8","0.9","1.0"),
          "Expected a 0.5–1.0 timeline")
    fx = doc["version"] != "0.5"
    spatial = doc["version"] in ("0.7","0.8","0.9","1.0")
    fields = {"version", "width", "height", "fps", "frames", "audio", "layers"}
    studio = doc["version"]=="1.0"
    modern = studio or doc["version"]=="0.9"
    if studio and "look" in doc:
        looks.validate(doc["look"])
        fields.add("look")
    if modern and "beats" in doc:
        fields.add("beats")
    if doc["version"] in ("0.8","0.9","1.0") and "mix" in doc:
        fields.add("mix")
    check(set(doc) == (fields | {"effects"} if fx else fields), "Invalid timeline fields")
    for key, lo, hi in (("width", 64, 3840), ("height", 64, 3840),
                        ("fps", 1, 120), ("frames", 2, 36000)):
        check(type(doc[key]) is int and lo <= doc[key] <= hi, "Invalid " + key)
    check(doc["width"] % 2 == doc["height"] % 2 == 0, "Use even dimensions")
    check(doc["audio"] is None or isinstance(doc["audio"], str) and doc["audio"].strip(),
          "Expected audio master path or null")
    check(isinstance(doc["layers"], list) and doc["layers"], "Missing layers")
    if modern:
        doc = analyze.resolve(doc)
    if "mix" in doc:
        soundmix.validate(doc["mix"],doc["frames"])
    if fx:
        validate_stack(doc["effects"], doc["frames"])
    for i, layer in enumerate(doc["layers"]):
        msg = f"Invalid layer {i}"
        check(isinstance(layer, dict), msg)
        kind = layer.get("type")
        fields = {"video": {"file", "in"}, "image": {"file", "from", "to"},
                  "adjustment": {"gain"}}
        if studio:
            fields["text"] = {"body","position","size"}
        if spatial:
            fields.update(scene={"file"},sequence={"file"})
        check(isinstance(kind, str) and kind in fields, msg)
        required = {"type", "start", "end", "opacity"} | fields[kind]
        optional = {"mask"}
        if studio and kind=="text":
            optional.update({"font","color","tracking","stagger","enter","exit","unit","style",
                             "ease","stroke","outline","shadow"})
        if studio and kind=="video":
            optional.update({"flow","roto"})
            passes.validate(layer)
        if studio and kind=="adjustment":
            optional.add("look")
            if "look" in layer:
                looks.validate(layer["look"])
        if modern:
            optional.add("follow")
            if "follow" in layer:
                check(isinstance(layer["follow"],str) and layer["follow"].strip()
                      and (kind in ("image","text") or isinstance(layer.get("mask"),dict)),
                      "Tracking requires a still or a compound mask")
        if fx and kind == "video":
            optional.add("transition")
        if fx and kind == "adjustment":
            optional.add("effects")
        check(required <= set(layer) <= required | optional, msg + " fields")
        check(type(layer["start"]) is type(layer["end"]) is int and
              0 <= layer["start"] < layer["end"] <= doc["frames"], msg + " range")
        check(number(layer["opacity"], 0, 1), msg + " opacity")
        if "effects" in layer:
            validate_stack(layer["effects"], layer["end"]-layer["start"])
        if "transition" in layer:
            validator = transitions.validate if modern else validate_transition
            validator(layer["transition"],layer["end"]-layer["start"])
            check(any(prev["type"]=="video" and prev["start"] <= layer["start"]
                      and prev["end"] >= layer["start"]+layer["transition"]["frames"]
                      for prev in doc["layers"][:i]), msg+" transition requires an overlapping video below")
        if "file" in layer:
            check(isinstance(layer["file"], str) and layer["file"].strip(), msg + " file")
        if kind == "video":
            check(type(layer["in"]) is int and 0 <= layer["in"] <= 2**31-doc["frames"]-1,
                  msg + " source in")
        elif kind == "text":
            typography.validate(layer)
        elif kind == "image":
            for key in ("from", "to"):
                point = layer[key]
                check(isinstance(point, list) and len(point) == 2 and
                      all(number(v, -2, 2) for v in point), msg + " position")
        elif kind == "adjustment":
            check(number(layer["gain"], 0, 4), msg + " gain")
        if "mask" in layer:
            mask = layer["mask"]
            if modern and isinstance(mask,dict):
                mattes.validate(mask,layer["end"]-layer["start"])
                continue
            check(isinstance(mask, list) and len(mask) == 4 and
                  all(number(v, 0, 1) for v in mask) and
                  mask[0] < mask[2] and mask[1] < mask[3], msg + " mask")
    return doc


def asset(root, name):
    path = (root/name).resolve()
    check(path.is_relative_to(root) and path.is_file(), "Missing or external asset: " + name)
    return str(path)


@contextmanager
def pipe(command, *, writing=False):
    """Abort both sides promptly on short video or failed encoding."""
    with sp.Popen(command, **({"stdin": sp.PIPE} if writing else {"stdout": sp.PIPE})) as proc:
        try:
            with (proc.stdin if writing else proc.stdout) as stream:
                yield stream
            check(proc.wait() == 0, "FFmpeg failed")
        finally:
            if proc.poll() is None:
                proc.kill()


def composite(base, layer, source, frame, fps=30, offset=(0,0)):
    """Paint one layer over an opaque RGB canvas. Mask coordinates are canvas-relative."""
    w, h = base.size
    if layer["type"] == "image":
        time = (frame-layer["start"])/max(1, layer["end"]-layer["start"]-1)
        xy = tuple(round(size*(a+(b-a)*time))
                   for size, a, b in zip(base.size, layer["from"], layer["to"]))
        top = Image.new("RGBA", base.size)
        if offset is not None:
            top.paste(source,tuple(round(a+b) for a,b in zip(xy,offset)))
    elif layer["type"]=="text":
        if offset is None:
            return
        top = source.draw(base.size,frame-layer["start"],offset)
    elif layer["type"] in ("scene","sequence"):
        file = source/f"{frame-layer['start']:05}.png"
        check(file.resolve().is_relative_to(source), "External pass frame")
        with Image.open(file) as image:
            check(image.mode == "RGBA" and image.size == base.size, "Pass must match canvas RGBA")
            top = image.copy()
    elif layer["type"] == "video":
        if isinstance(source,passes.Video):
            top = source.frame()
        else:
            raw = source.read(w*h*4)
            check(len(raw) == w*h*4, f"Short video at timeline frame {frame}: {layer['file']}")
            top = Image.frombytes("RGBA", base.size, raw)
        step = frame-layer["start"]
        if "transition" in layer and step < layer["transition"]["frames"]-1:
            # Blend two live sources, then apply the incoming mask and opacity.
            rgb = transitions.apply(np.asarray(base), np.asarray(top.convert("RGB")),
                             step, **layer["transition"])
            alpha = top.getchannel("A")
            top = Image.fromarray(rgb)
            top.putalpha(alpha)
    else:
        top = base.point(lambda value: min(255, round(value*layer["gain"])))
        if layer.get("effects"):
            rgb = apply_effects(np.asarray(top), layer["effects"], frame-layer["start"],
                                layer["end"]-layer["start"], fps)
            top = Image.fromarray(rgb)
        if "look" in layer:
            top = Image.fromarray(looks.apply(np.asarray(top),layer["look"],frame,source))
    if offset is None:
        return  # Video still advances when a target disappears.
    alpha = top.getchannel("A") if top.mode == "RGBA" else Image.new("L", base.size, 255)
    if isinstance(layer.get("mask"),dict):
        mask = mattes.raster(layer["mask"],base.size,frame-layer["start"],offset)
        alpha = ImageChops.multiply(alpha,mask)
    elif "mask" in layer:
        x0, y0, x1, y1 = (round(v*s) for v, s in zip(layer["mask"], (w, h, w, h)))
        mask = Image.new("L", base.size)
        if x1 > x0 and y1 > y0:
            ImageDraw.Draw(mask).rectangle((x0,y0,x1-1,y1-1), fill=255)
        alpha = ImageChops.multiply(alpha, mask)
    if layer["opacity"] != 1:
        alpha = alpha.point(lambda value: round(value*layer["opacity"]))
    base.paste(top.convert("RGB"), (0,0), alpha)


def render(doc, root, target, preview=False):
    doc = validate(doc)
    root = root.resolve()
    check(target.suffix.lower() == ".mp4" and not target.exists(), "Use a new MP4 path")
    w, h, fps, count = (doc[k] for k in ("width","height","fps","frames"))
    common = ["ffmpeg","-nostdin","-v","error","-xerror","-threads","2","-filter_threads","1"]
    def lut(spec):
        return looks.cube(Path(asset(root,spec["lut"]))) if "lut" in spec else None
    final_lut = lut(doc.get("look",{}))
    audio = doc["audio"]
    inputs = [asset(root, layer["file"]) if "file" in layer else None for layer in doc["layers"]]
    tracks = {i:analyze.load_track(Path(asset(root,layer["follow"])),w,h,fps,
                                   layer["end"]-layer["start"])
              for i,layer in enumerate(doc["layers"]) if "follow" in layer}
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder)/"timeline.mp4"
        if "mix" in doc:
            audio = Path(folder)/"mix.wav"
            event(status="mixed", **soundmix.render(doc,root,audio))
        elif audio:
            audio = asset(root,audio)
        for i, layer in enumerate(doc["layers"]):
            if layer["type"] not in ("scene","sequence"):
                continue
            path = Path(inputs[i])
            scene = layer["type"] == "scene"
            info = stage.load_scene(path) if scene else json.loads(path.read_text(encoding="utf-8"))
            check(isinstance(info,dict) and
                  all(type(info.get(k)) is int for k in ("width","height","fps","frames"))
                  and (info["width"],info["height"],info["fps"],info["frames"]) ==
                      (w,h,fps,layer["end"]-layer["start"]), "Pass dimensions or timing mismatch")
            if scene:
                inputs[i] = Path(folder)/f"pass-{i}"
                event(status="blender",layer=i)
                stage.render(info,inputs[i])
            else:
                inputs[i] = path.parent
        enc = common + ["-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}",
                        "-r",str(fps),"-i","pipe:0"]
        if audio:
            enc += ["-i",str(audio),"-map","0:v:0","-map","1:a:0","-af",
                    "asetpts=PTS-STARTPTS,apad","-c:a","aac","-b:a","192k"]
        ratio = min(1,640/max(w,h)) if preview else 1
        ow,oh = (2*round(v*ratio/2) for v in (w,h))
        if ratio<1:
            enc += ["-vf",f"scale={ow}:{oh}"]
        enc += ["-t",str(count/fps),"-c:v","libx264","-threads","2","-crf","21" if preview else "16",
                "-pix_fmt","yuv420p","-movflags","+faststart",str(temp)]
        with pipe(enc, writing=True) as writer, ExitStack() as stack:
            sources, decoders = {}, {}
            for frame in range(count):
                canvas = Image.new("RGB", (w,h))
                for i, layer in enumerate(doc["layers"]):
                    if not layer["start"] <= frame < layer["end"]:
                        continue
                    if frame == layer["start"]:
                        if layer["type"]=="text":
                            font = asset(root,layer["font"]) if "font" in layer else None
                            sources[i] = typography.Title(layer,font)
                        elif layer["type"]=="adjustment" and "look" in layer:
                            sources[i] = lut(layer["look"])
                        elif layer["type"]=="video" and ("flow" in layer or "roto" in layer):
                            decoders[i] = stack.enter_context(ExitStack())
                            sources[i] = decoders[i].enter_context(
                                passes.open_video(layer,root,inputs[i],(w,h),fps,pipe))
                        elif layer["type"] == "video":
                            start = layer["in"]
                            end = start + layer["end"] - layer["start"]
                            vf = (f"fps={fps},trim=start_frame={start}:end_frame={end},"
                                  f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}")
                            cmd = common + ["-i",inputs[i],"-map","0:v:0","-vf",vf,
                                            "-fps_mode","passthrough","-pix_fmt","rgba",
                                            "-f","rawvideo","pipe:1"]
                            # Close each decoder at its out point, even in long timelines.
                            decoders[i] = stack.enter_context(ExitStack())
                            sources[i] = decoders[i].enter_context(pipe(cmd))
                        elif layer["type"] in ("scene","sequence"):
                            sources[i] = inputs[i]
                        elif layer["type"] == "image":
                            with Image.open(inputs[i]) as image:
                                sources[i] = image.convert("RGBA")
                    offset = tracks[i][frame-layer["start"]] if i in tracks else (0,0)
                    composite(canvas, layer, sources.get(i), frame, fps, offset)
                    if frame+1 == layer["end"]:
                        source = sources.pop(i, None)
                        if isinstance(source,passes.Video):
                            event(status="sampling",layer=i,**source.sampler.counts,
                                  reasons=dict(source.sampler.reasons))
                        if i in decoders:
                            decoders.pop(i).close()
                rgb = np.asarray(canvas)
                if doc.get("effects"):
                    rgb = apply_effects(rgb,doc["effects"],frame,count,fps)
                if doc.get("look"):
                    rgb = looks.apply(rgb,doc["look"],frame,final_lut)
                writer.write(rgb.tobytes())
                if frame % fps == 0 or frame+1 == count:
                    event(status="rendering", completed=frame+1, total=count)
        streams = json.loads(sp.check_output(["ffprobe","-v","error","-of","json",
                    "-show_entries","stream=codec_type,width,height,nb_frames,duration",str(temp)]))["streams"]
        video = streams[0]
        check((video["width"],video["height"],int(video["nb_frames"])) == (ow,oh,count),
              "Timeline output mismatch")
        if audio:
            check(len(streams) == 2 and streams[1]["codec_type"] == "audio" and
                  abs(float(streams[1]["duration"])-count/fps) <= 1/fps, "Audio duration mismatch")
        os.link(temp, target)
        event(status="done", file=target.name, frames=count, audio=bool(audio))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("validate","render"))
    parser.add_argument("project", type=Path)
    parser.add_argument("output", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        doc = validate(json.loads(args.project.read_text(encoding="utf-8-sig")))
        if args.action == "validate":
            check(args.output is None, "No output needed for validation")
            event(status="valid", version=doc["version"], layers=len(doc["layers"]))
        else:
            check(args.output is not None, "Provide output.mp4")
            render(doc, args.project.parent, args.output.resolve())
    except (ValueError, TypeError, OSError, sp.SubprocessError, KeyError, IndexError) as exc:
        event(status="error", message=str(exc))
        sys.exit(1)

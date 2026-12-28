"""Show optional choices or render two generated examples in a fresh folder."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

import motion
import timeline
from test_interpolation import fixture
from test_timeline import fixtures

ROOT = Path(__file__).resolve().parent
SHOT = {
    "interpolation": "motion or nearest",
    "object_shutter": "0-360 degrees, requires motion above 0",
    "shutter": "0-360 degrees, needs at least 2 samples for camera blur",
    "samples": "1-16 whole samples",
    "threshold": "0-0.99 glow threshold",
}
LAYER = {
    "title_opacity": ("local/layers/title.png", "opacity", "0-1"),
    "foreground_opacity": ("local/layers/foreground.png", "opacity", "0-1"),
    "gain": (None, "gain", "0-4 masked adjustment"),
}


def choices(shot, stack):
    """Map names to their current values and limits in the generated demos."""
    for name, bounds in motion.LIMITS.items():
        keys = shot["tracks"][name]
        if len(keys) != 2 or keys[0]["v"] != keys[1]["v"] or keys[0]["mode"] != "linear":
            raise ValueError(f"Expected a constant demo track for {name}")
        yield name, keys[0], "v", f"{bounds[0]} to {bounds[1]}"
    for name, hint in SHOT.items():
        yield name, shot, name, hint
    for name, (file, key, hint) in LAYER.items():
        layer, = [item for item in stack["layers"] if item.get("file") == file and key in item]
        yield name, layer, key, hint


def configure(args):
    """Read only the bundled templates. Validate all choices before creating output."""
    shot = motion.load(ROOT / "motion.json")
    stack = timeline.validate(json.loads((ROOT / "layers.json").read_text(encoding="utf-8")))
    fields = {name: (target, key, hint) for name, target, key, hint in choices(shot, stack)}
    if args.list or args.ask:
        for name, (target, key, hint) in fields.items():
            print(f"{name}={target[key]}  ({hint})")
    tokens = args.values or []
    if args.ask and sys.stdin.isatty():
        try:
            reply = input("What would you like to add or change? "
                          "Enter zoom=1.15 glow=0.4, or press Enter to skip. ")
        except EOFError:
            reply = ""
        if reply.strip().casefold() not in ("", "skip", "default", "defaults", "use defaults"):
            tokens = reply.replace(",", " ").split()
    seen = set()
    for token in tokens:
        name, sep, raw = token.partition("=")
        if name not in fields or not sep or not raw or name in seen:
            raise ValueError(f"Expected a unique name=value from --list, got {token!r}")
        seen.add(name)
        target, key, hint = fields[name]
        if raw.casefold() in ("skip", "default", "defaults"):
            continue
        if name == "interpolation":
            value = raw.casefold()
        else:
            try:
                value = int(raw) if name == "samples" else float(raw)
            except ValueError:
                raise ValueError(f"{name} expects {hint}") from None
        target[key] = value
        if name in motion.LIMITS:
            shot["tracks"][name][-1]["v"] = value
    return motion.validate(shot), timeline.validate(stack)


def run(*args):
    sp.run([sys.executable, *map(str, args)], cwd=ROOT, check=True)


def verify(path, size, fps):
    streams = json.loads(sp.check_output([
        "ffprobe", "-v", "error", "-count_frames", "-show_entries",
        "stream=codec_type,width,height,nb_read_frames,r_frame_rate,duration",
        "-of", "json", str(path)]))["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    if ((video["width"], video["height"]) != size or int(video["nb_read_frames"]) != 60
            or video["r_frame_rate"] != f"{fps}/1" or abs(float(video["duration"])-60/fps) > 1/fps
            or not any(s["codec_type"] == "audio" for s in streams)):
        sys.exit("Unexpected output: " + str(streams))
    print("Verified", path, streams, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="show values without rendering")
    mode.add_argument("--ask", action="store_true", help="ask once in an interactive terminal")
    mode.add_argument("--set", dest="values", action="extend", nargs="+", metavar="NAME=VALUE",
                      help="change only the named settings")
    args = parser.parse_args(argv)
    try:
        shot, stack = configure(args)
    except ValueError as error:
        parser.error(str(error))
    if args.list:
        return
    for exe in ("ffmpeg", "ffprobe"):
        if not shutil.which(exe):
            sys.exit(f"Missing {exe} on PATH.")
    local = ROOT / "local"
    local.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="astra-demo-", dir=local))
    print("Demo folder", out, flush=True)
    for name, data in (("motion.json", shot), ("layers.json", stack)):
        (out / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    fixture(out / "bar.mp4", max(1, math.ceil(shot["tracks"]["speed"][0]["v"])))
    fixtures(out)
    run("astra.py", "validate", out / "motion.json")
    run("astra.py", "sample", out / "motion.json", "--frame", 45)
    run("astra.py", "preview", out / "motion.json", out / "bar.mp4", out / "motion-preview.mp4")
    verify(out / "motion-preview.mp4", (192, 96), 60)
    run("timeline.py", "validate", out / "layers.json")
    run("timeline.py", "render", out / "layers.json", out / "layers-preview.mp4")
    verify(out / "layers-preview.mp4", (320, 180), 30)


if __name__ == "__main__":
    main()

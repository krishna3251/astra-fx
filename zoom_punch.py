"""Measure a single zoom punch, build an editable EffectCraft project and compare."""

import argparse
import json
import subprocess as sp
from pathlib import Path

import cv2 as cv
import numpy as np

CLI = "effectcraft-cli"


def read(path):
    movie = cv.VideoCapture(str(path))
    fps = movie.get(cv.CAP_PROP_FPS)
    frames = []
    try:
        while True:
            ok, frame = movie.read()
            if not ok:
                break
            if (
                len(frames) >= 300
                or frame.shape[0] * frame.shape[1] * (len(frames) + 1) > 100_000_000
            ):
                raise ValueError("Trim to one short transition or reduce resolution")
            frames.append(frame)
    finally:
        movie.release()
    if not 1 <= fps <= 120 or len(frames) < 8:
        raise ValueError(f"Unreadable or short video: {path}")
    return frames, fps


def follow(a, b):
    points = cv.goodFeaturesToTrack(a, 500, 0.006, 5)
    if points is None or len(points) < 10:
        raise ValueError("Insufficient features")
    dest, ok, _ = cv.calcOpticalFlowPyrLK(a, b, points, None, winSize=(25, 25))
    valid = ok.ravel() == 1
    if valid.sum() < 10:
        raise ValueError("Tracking lost")
    matrix, inliers = cv.estimateAffinePartial2D(
        points[valid], dest[valid], ransacReprojThreshold=2.5
    )
    if matrix is None or inliers.sum() < 8 or inliers.mean() < 0.35:
        raise ValueError("Unreliable motion. Trim or choose a clearer reference")
    return np.vstack([matrix, [0, 0, 1]]), float(inliers.mean())


def measure_blur(aligned, current, light):
    # Search Gaussian widths on textured edges of the aligned handle.
    edges = cv.Canny(aligned, 50, 130) > 0
    if not edges.any():
        raise ValueError("No edges for blur estimation")

    def loss(sigma):
        test = cv.GaussianBlur(aligned, (0, 0), sigma) if sigma else aligned
        return np.median(abs(test[edges].astype(float) + light - current[edges]))

    return min((0, 0.5, 1, 1.5, 2, 3, 4), key=loss)


def analyze(frames, fps):
    h, w = frames[0].shape[:2]
    gray = [cv.cvtColor(f, cv.COLOR_BGR2GRAY) for f in frames]
    # A colour-discontinuous hard cut separates the two independent camera solves.
    thumbs = np.float32(
        [cv.resize(f, (48, 27), interpolation=cv.INTER_AREA) for f in frames]
    )
    diffs = np.mean(abs(np.diff(thumbs, axis=0)), axis=(1, 2, 3))
    cut = int(diffs.argmax()) + 1
    if min(cut, len(frames) - cut) < 4 or diffs.max() < max(12, 3 * np.median(diffs)):
        raise ValueError("Need a distinct cut and handles on both sides")
    rows = [None] * len(frames)
    for indices in (range(cut), range(len(frames) - 1, cut - 1, -1)):
        anchor = gray[indices[0]]
        transform = np.eye(3)
        prev = anchor
        for i in indices:
            current = gray[i]
            step, confidence = follow(prev, current)
            transform = step @ transform
            prev = current
            s = float(np.hypot(*transform[:2, 0]))
            dx, dy = (transform @ [w / 2, h / 2, 1])[:2] - [w / 2, h / 2]
            angle = float(np.degrees(np.arctan2(transform[1, 0], transform[0, 0])))
            aligned = cv.warpAffine(
                anchor, transform[:2], (w, h), borderMode=cv.BORDER_REFLECT
            )
            delta = current.astype(np.float32) - aligned
            light = float(np.median(delta))
            blur = measure_blur(aligned, current, light)
            rows[i] = {
                "frame": i,
                "time": i / fps,
                "scale": s,
                "x": float(dx),
                "y": float(dy),
                "rotation": angle,
                "blur": blur,
                "brightness": float(current.mean()),
                "brightness_delta": light,
                "confidence": confidence,
            }
    peak = max(range(len(rows)), key=lambda i: rows[i]["scale"])
    lift = rows[peak]["scale"] - 1
    if lift < 0.08 or abs(peak - cut) > max(3, fps * 0.25):
        raise ValueError("No clear zoom punch near the cut")
    for i, row in enumerate(rows):
        row["easing"] = (row["scale"] - 1) / lift
        row["scale_velocity"] = (
            0 if i in (0, cut) else (row["scale"] - rows[i - 1]["scale"]) * fps
        )
    active = [r["frame"] for r in rows if r["easing"] > 0.03]
    return {
        "width": w,
        "height": h,
        "fps": fps,
        "cut": cut,
        "start": min(active),
        "peak": peak,
        "end": max(active),
        "frames": rows,
    }


def build(data, clip, out):
    w, h, fps = data["width"], data["height"], data["fps"]
    steps = []

    def add(command, **params):
        steps.append({"command": command, "params": params})

    add(
        "comp.new",
        name="Punch",
        width=w,
        height=h,
        duration=len(data["frames"]) / fps,
        frameRate=fps,
    )
    add("file.import", paths=[str(clip.resolve())], addToComp=True)
    add("effect.apply", effect="Gaussian Blur")
    add("effect.apply", effect="Brightness & Contrast")
    add("prop.set", path="effects/#1/repeatEdge", value=True)
    add("prop.set", path="effects/#2/useLegacy", value=True)
    for r in data["frames"]:
        s = r["scale"] * 100
        values = {
            "transform/scale": [s, s, 100],
            "transform/position": [w / 2 + r["x"], h / 2 + r["y"], 0],
            "transform/rotation": r["rotation"],
            "effects/#1/blurriness": r["blur"] * 1.65 / r["scale"],
            "effects/#2/brightness": r["brightness_delta"] * 100 / 255,
        }
        for path, value in values.items():
            if not r["frame"]:
                add("prop.toggleAnimation", path=path)
            add("prop.set", path=path, time=r["time"], value=value)
    script = out / "commands.json"
    script.write_text(json.dumps(steps, indent=2))
    project = out / "punch.ecproj"
    sp.run(
        [CLI, "run", "--empty", "--commands", script, "--save-as", project],
        check=True,
        stdout=sp.DEVNULL,
    )
    for path in values:
        saved = json.loads(sp.check_output([CLI, "get", "Punch", "#1", path, project]))
        if len(saved["keys"]) != len(data["frames"]):
            raise RuntimeError("Missing keyframes on " + path)
    sp.run(
        [
            CLI,
            "render",
            project,
            "--comp",
            "Punch",
            "--audio",
            "off",
            "--out",
            out / "render.mp4",
        ],
        check=True,
    )


def compare(frames, data, out):
    rendered, fps = read(out / "render.mp4")
    if (
        len(rendered) != len(frames)
        or abs(fps - data["fps"]) > 0.01
        or rendered[0].shape != frames[0].shape
    ):
        raise ValueError("Render timing or geometry mismatch")
    w, h = data["width"], data["height"]
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-n",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{2 * w}x{h + 64}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        str(out / "compare.mp4"),
    ]
    with sp.Popen(cmd, stdin=sp.PIPE) as writer:
        for i, (a, b) in enumerate(zip(frames, rendered)):
            bar = np.full((64, w * 2, 3), (29, 20, 16), np.uint8)
            for x, title in [(0, "REFERENCE"), (w, "EFFECTCRAFT")]:
                cv.putText(
                    bar,
                    title,
                    (x + 16, 37),
                    cv.FONT_HERSHEY_DUPLEX,
                    min(0.62, w / 480),
                    (238, 245, 230),
                    1,
                    cv.LINE_AA,
                )
                cv.rectangle(
                    bar,
                    (x, 60),
                    (x + round(w * (i + 1) / len(frames)), 63),
                    (156, 239, 105),
                    -1,
                )
            writer.stdin.write(np.vstack([bar, np.hstack([a, b])]).tobytes())
    if writer.returncode:
        raise RuntimeError("Comparison encoding failed")


def run(reference, clip, out):
    if "0.27.0" not in sp.check_output([CLI, "--version"], text=True).split():
        raise ValueError("Install effectcraft-cli 0.27.0")
    frames, fps = read(reference)
    if any(v % 2 for v in frames[0].shape[:2]):
        raise ValueError("Use even dimensions")
    source, rate = read(clip)
    if (
        len(source) != len(frames)
        or abs(rate - fps) > 0.001
        or source[0].shape != frames[0].shape
    ):
        raise ValueError("Match source duration, resolution and FPS to the reference")
    del source
    data = analyze(frames, fps)
    out.mkdir(parents=True, exist_ok=False)
    (out / "motion.json").write_text(json.dumps(data, indent=2))
    strip = np.hstack(
        [
            cv.resize(frames[i], (240, round(240 * data["height"] / data["width"])))
            for i in np.linspace(data["start"], data["end"], 7).round().astype(int)
        ]
    )
    if not cv.imwrite(str(out / "strip.png"), strip):
        raise OSError("Strip write failed")
    build(data, clip, out)
    compare(frames, data, out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "clip", "out"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    run(args.reference, args.clip, args.out)

"""Versioned motion data. Time is measured in output frames, including subframes."""
import json
from bisect import bisect_right
from pathlib import Path

VERSION = "0.2"
LIMITS = dict(zoom=(1, 3), x=(-.25, .25), y=(-.25, .25), roll=(-25, 25),
              shake=(0, .05), glow=(0, 3))
DEFAULT = dict.fromkeys(LIMITS, 0) | {"zoom": 1}
MODES = ("auto", "ease", "linear", "hold", "bezier")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(n, lo, hi):
    return type(n) in (int, float) and lo <= n <= hi


def validate(d):
    check(isinstance(d, dict) and d.get("version") in ("0.1", VERSION), "Unsupported project")
    legacy = d["version"] == "0.1"
    fields = {"version", "fps", "width", "height", "frames", "threshold", "shutter", "samples"}
    check(set(d) == fields | {"keys" if legacy else "tracks"}, "Unexpected or missing project field")
    for key, lo, hi in [("width", 64, 3840), ("height", 64, 3840), ("frames", 2, 36000),
                        ("fps", 1, 120), ("samples", 1, 16)]:
        check(type(d[key]) is int and lo <= d[key] <= hi, "Invalid " + key)
    check(d["width"] % 2 == d["height"] % 2 == 0, "Use even dimensions")
    check(number(d["threshold"], 0, .99) and number(d["shutter"], 0, 360), "Invalid threshold or shutter")
    tracks = {"keys": d["keys"]} if legacy else d["tracks"]
    check(isinstance(tracks, dict) and (legacy or set(tracks) == set(LIMITS)), "Expected six tracks")
    for name, keys in tracks.items():
        check(isinstance(keys, list) and 2 <= len(keys) <= d["frames"], f"{name} needs two or more keys")
        prev = -1
        for i, k in enumerate(keys):
            msg = f"Invalid {name} key {i}"
            check(isinstance(k, dict) and type(k.get("f")) is int and prev < k["f"] < d["frames"], msg)
            prev = k["f"]
            if legacy:
                check(set(k) <= set(LIMITS) | {"f"}, msg)
                for channel, bounds in LIMITS.items():
                    check(number(k.get(channel, DEFAULT[channel]), *bounds), msg)
                continue
            mode = k.get("mode")
            check(number(k.get("v"), *LIMITS[name]) and mode in MODES, msg)
            custom = mode == "bezier"
            check(set(k) == ({"f", "v", "mode", "cp"} if custom else {"f", "v", "mode"}), msg)
            if custom:
                cp = k["cp"]
                check(i < len(keys)-1 and isinstance(cp, list) and len(cp) == 4
                      and number(cp[0], .01, .99) and number(cp[2], cp[0], .99)
                      and all(number(cp[j], *LIMITS[name]) for j in (1, 3)), msg + " handles")
        check(keys[0]["f"] == 0 and prev == d["frames"]-1, f"{name} needs both endpoints")
    return d


def load(path):
    return validate(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def upgrade(d):
    if d["version"] == VERSION:
        return d
    new = d.copy()
    keys = new.pop("keys")
    new["version"] = VERSION
    new["tracks"] = {
        name: [{"f": k["f"], "v": k.get(name, default), "mode": "ease"} for k in keys]
        for name, default in DEFAULT.items()
    }
    return validate(new)


def tangent(keys, i):
    """Nonuniform monotone cubic slope. Stop at extrema and the ends."""
    if i == 0 or i == len(keys)-1:
        return 0
    a, b, c = keys[i-1:i+2]
    h, k = b["f"]-a["f"], c["f"]-b["f"]
    left, right = (b["v"]-a["v"])/h, (c["v"]-b["v"])/k
    if left * right <= 0:
        return 0
    return 3*(h+k) / ((2*k+h)/left + (k+2*h)/right)


def controls(keys, i):
    a, b = keys[i:i+2]
    dt = b["f"]-a["f"]
    y, z, mode = a["v"], b["v"], a["mode"]
    if mode == "bezier":
        return a["cp"]
    if mode == "auto":
        return 1/3, y+tangent(keys, i)*dt/3, 2/3, z-tangent(keys, i+1)*dt/3
    if mode == "linear":
        return 1/3, y+(z-y)/3, 2/3, z-(z-y)/3
    return 1/3, y, 2/3, z


def cubic(a, b, c, d, u):
    r = 1-u
    return r*r*r*a + 3*r*r*u*b + 3*r*u*u*c + u*u*u*d


def evaluate(keys, frame):
    """Return (value, signed change per frame). At a key use the outgoing slope."""
    if frame < 0:
        return keys[0]["v"], 0
    if frame >= keys[-1]["f"]:
        return keys[-1]["v"], 0
    i = bisect_right(keys, frame, key=lambda k: k["f"])-1
    a, b = keys[i:i+2]
    if a["mode"] == "hold":
        return a["v"], 0
    span = b["f"]-a["f"]
    x1, y1, x2, y2 = controls(keys, i)
    x = u = (frame-a["f"])/span
    # Horizontal handles change time, so solve x(u) before evaluating y(u).
    if a["mode"] == "bezier" and x:
        lo, hi = 0., 1.
        for _ in range(40):
            u = (lo+hi)/2
            if cubic(0, x1, x2, 1, u) < x:
                lo = u
            else:
                hi = u
    r = 1-u
    dx = r*r*x1 + 2*r*u*(x2-x1) + u*u*(1-x2)
    dy = r*r*(y1-a["v"]) + 2*r*u*(y2-y1) + u*u*(b["v"]-y2)
    return cubic(a["v"], y1, y2, b["v"], u), dy/(span*dx)


def sample(data, t):
    # Retain the original Python sample(keys, t) interface for 0.1 users.
    if isinstance(data, list):
        data = upgrade({"version": "0.1", "keys": data, "frames": data[-1]["f"]+1,
                        "width": 64, "height": 64, "samples": 1, "fps": 30, "shutter": 0, "threshold": 0})
    return {name: evaluate(track, t)[0] for name, track in upgrade(data)["tracks"].items()}

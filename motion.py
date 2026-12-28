"""Versioned motion data. Time is measured in output frames, including subframes."""
import json
import math
from bisect import bisect_right
from pathlib import Path

VERSION = "0.6"
SAMPLING_VERSIONS = ("0.4", VERSION)
TRACK_VERSIONS = ("0.3", *SAMPLING_VERSIONS)
LIMITS = dict(zoom=(1, 3), x=(-.25, .25), y=(-.25, .25), roll=(-25, 25),
              shake=(0, .05), glow=(0, 3))
DEFAULT = dict.fromkeys(LIMITS, 0) | {"zoom": 1}
LIMITS["speed"] = (0, 8)
DEFAULT["speed"] = 1
# Normalized time and progress. Both axes are mapped to the current segment.
PRESETS = {
    "sine": (.37, 0, .63, 1),
    "accelerate": (.55, 0, .9, .35),
    "decelerate": (.1, .65, .45, 1),
    "expo": (.48, 0, .52, 1),
    "snap": (.12, .82, .24, 1),
    "anticipate": (.65, 0, .85, .20),
}
MODES = ("auto", "ease", "linear", "hold", "bezier", *PRESETS)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(n, lo, hi):
    return type(n) in (int, float) and lo <= n <= hi


def validate(d):
    check(isinstance(d, dict) and d.get("version") in ("0.1", "0.2", *TRACK_VERSIONS), "Unsupported project")
    legacy = d["version"] == "0.1"
    fields = {"version", "fps", "width", "height", "frames", "threshold", "shutter", "samples"}
    if d["version"] == VERSION:
        fields.add("effects")
    if d["version"] in SAMPLING_VERSIONS:
        fields.update(("interpolation", "object_shutter", "cuts"))
        check(d.get("interpolation") in ("nearest", "motion"), "Invalid interpolation")
        check(number(d.get("object_shutter"), 0, 360), "Invalid object shutter")
        check(d["interpolation"] == "motion" or not d["object_shutter"], "Object blur requires motion")
        cuts = d.get("cuts")
        check(isinstance(cuts, list) and all(type(c) is int and 0 < c <= 2**53-1 for c in cuts)
              and cuts == sorted(set(cuts)), "Expected increasing positive source cut indices")
    check(set(d) == fields | {"keys" if legacy else "tracks"}, "Unexpected or missing project field")
    for key, lo, hi in [("width", 64, 3840), ("height", 64, 3840), ("frames", 2, 36000),
                        ("fps", 1, 120), ("samples", 1, 16)]:
        check(type(d[key]) is int and lo <= d[key] <= hi, "Invalid " + key)
    check(d["width"] % 2 == d["height"] % 2 == 0, "Use even dimensions")
    check(number(d["threshold"], 0, .99) and number(d["shutter"], 0, 360), "Invalid threshold or shutter")
    if d["version"] == VERSION:
        from fxspec import validate_stack
        validate_stack(d["effects"], d["frames"])
    tracks = {"keys": d["keys"]} if legacy else d["tracks"]
    current = d["version"] in TRACK_VERSIONS
    channels = set(LIMITS) if current else set(LIMITS) - {"speed"}
    check(isinstance(tracks, dict) and (legacy or set(tracks) == channels), "Missing or extra tracks")
    for name, keys in tracks.items():
        check(isinstance(keys, list) and 2 <= len(keys) <= d["frames"], f"{name} needs two or more keys")
        prev = -1
        for i, k in enumerate(keys):
            msg = f"Invalid {name} key {i}"
            check(isinstance(k, dict) and type(k.get("f")) is int and prev < k["f"] < d["frames"], msg)
            prev = k["f"]
            if legacy:
                check(set(k) <= channels | {"f"}, msg)
                for channel, bounds in LIMITS.items():
                    check(number(k.get(channel, DEFAULT[channel]), *bounds), msg)
                continue
            mode = k.get("mode")
            check(number(k.get("v"), *LIMITS[name]) and mode in MODES, msg)
            custom = mode == "bezier"
            allowed = {"f", "v", "mode"}
            if custom:
                allowed.add("cp")
            if "linked" in k:
                check(current and k["linked"] is True and custom and 0 < i < len(keys)-1, msg + " link")
                allowed.add("linked")
            check(set(k) == allowed and (current or mode not in PRESETS), msg)
            if custom:
                cp = k["cp"]
                check(i < len(keys)-1 and isinstance(cp, list) and len(cp) == 4
                      and number(cp[0], .01, .99) and number(cp[2], cp[0], .99)
                      and all(number(cp[j], *LIMITS[name]) for j in (1, 3)), msg + " handles")
        for i, key in enumerate(keys):
            if key.get("linked"):
                a, b, c = keys[i-1:i+2]
                check(a["mode"] == "bezier", f"{name} key {i} needs two Bézier segments")
                left = (b["v"]-a["cp"][3])/((1-a["cp"][2])*(b["f"]-a["f"]))
                right = (b["cp"][1]-b["v"])/(b["cp"][0]*(c["f"]-b["f"]))
                check(math.isclose(left, right, rel_tol=1e-7, abs_tol=1e-8),
                      f"{name} key {i} has unequal linked slopes")
        check(keys[0]["f"] == 0 and prev == d["frames"]-1, f"{name} needs both endpoints")
    return d


def load(path):
    return validate(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def upgrade(d):
    if d["version"] in TRACK_VERSIONS:
        return d
    new = d.copy()
    if d["version"] == "0.2":
        new["version"] = "0.3"
        speed = [{"f": f, "v": 1, "mode": "linear"} for f in (0, d["frames"]-1)]
        new["tracks"] = dict(d["tracks"], speed=speed)
        return validate(new)
    keys = new.pop("keys")
    new["version"] = "0.3"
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
    if mode in PRESETS:
        x1, p1, x2, p2 = PRESETS[mode]
        return x1, y+(z-y)*p1, x2, y+(z-y)*p2
    if mode == "auto":
        return 1/3, y+tangent(keys, i)*dt/3, 2/3, z-tangent(keys, i+1)*dt/3
    if mode == "linear":
        return 1/3, y+(z-y)/3, 2/3, z-(z-y)/3
    return 1/3, y, 2/3, z


def cubic(a, b, c, d, u):
    r = 1-u
    return r*r*r*a + 3*r*r*u*b + 3*r*u*u*c + u*u*u*d


def parameter(x, x1, x2):
    if x == 0 or x == 1 or (x1 == 1/3 and x2 == 2/3):
        return x
    lo, hi = 0., 1.
    for _ in range(40):
        u = (lo+hi)/2
        if cubic(0, x1, x2, 1, u) < x:
            lo = u
        else:
            hi = u
    return u


def segment_area(keys, i, frame):
    """Integrate speed in source frames up to an output frame within this segment."""
    a, b = keys[i:i+2]
    if a["mode"] == "hold":
        return (frame-a["f"])*a["v"]
    span = b["f"]-a["f"]
    x1, y1, x2, y2 = controls(keys, i)
    upper = parameter((frame-a["f"])/span, x1, x2)
    # Three-point Gauss-Legendre integrates the degree-five y(u) * x'(u) exactly.
    total = 0.
    for node, weight in ((-.7745966692414834, 5/9), (0, 8/9), (.7745966692414834, 5/9)):
        u = upper*(node+1)/2
        r = 1-u
        dx = 3*(r*r*x1 + 2*r*u*(x2-x1) + u*u*(1-x2))
        total += weight * dx * cubic(a["v"], y1, y2, b["v"], u)
    return total * upper * span / 2


class TimeMap:
    """Prefix areas allow random access without accumulating rounding drift."""
    def __init__(self, keys):
        self.keys = keys
        self.prefix = [0.]
        for i, k in enumerate(keys[1:]):
            self.prefix.append(self.prefix[-1] + segment_area(keys, i, k["f"]))

    def __call__(self, frame):
        if frame <= 0:
            return 0.
        if frame >= self.keys[-1]["f"]:
            return self.prefix[-1] + (frame-self.keys[-1]["f"])*self.keys[-1]["v"]
        i = bisect_right(self.keys, frame, key=lambda k: k["f"])-1
        return self.prefix[i] + segment_area(self.keys, i, frame)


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
    u = parameter((frame-a["f"])/span, x1, x2)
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


def link_key(project, channel, index, slope=None):
    """Link an interior key in place. Slope is in channel units per output frame."""
    check(project["version"] in TRACK_VERSIONS, "Upgrade the project before linking")
    keys = project["tracks"][channel]
    check(0 < index < len(keys)-1, "Select an interior key")
    a, b, c = keys[index-1:index+2]
    check("hold" not in (a["mode"], b["mode"]), "A hold has no continuous tangent")
    p = list(controls(keys, index-1))
    q = list(controls(keys, index))
    left = (1-p[2])*(b["f"]-a["f"])
    right = q[0]*(c["f"]-b["f"])
    v = b["v"]
    if slope is None:
        slope = (q[1]-v)/right
    check(math.isfinite(slope), "Slope must be finite")
    lo, hi = LIMITS[channel]
    slope = min(max(slope, (v-hi)/left, (lo-v)/right), (v-lo)/left, (hi-v)/right)
    p[3] = min(hi, max(lo, v-slope*left))
    q[1] = min(hi, max(lo, v+slope*right))
    a.update(mode="bezier", cp=p)
    b.update(mode="bezier", cp=q, linked=True)
    return validate(project)

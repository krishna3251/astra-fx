"""Astra FX 0.6 effect format. Static values or eased ramps in output-frame time."""
import math
from motion import MODES, check, evaluate, number

# Scalar controls: (minimum, maximum, default). Distances use the shorter side.
CONTROLS = {
    "directional_blur": {"length": (0, .25, .04), "angle": (-360, 360, 0)},
    "bloom": {"threshold": (0, 1, .55), "knee": (0, .5, .08),
              "radius": (.001, .25, .05), "strength": (0, 8, 1.4)},
    "rgb_split": {"distance": (-.15, .15, .012), "angle": (-360, 360, 0)},
    "lens": {"strength": (-.32, .7, .25)},
    "displacement": {"distance": (-.35, .35, .09), "waves": (.25, 32, 4),
                     "phase": (-100, 100, 0)},
    "chromatic_aberration": {"strength": (-.15, .15, .035)},
    "energy_stroke": {"width": (.0005, .05, .005), "halo": (.001, .2, .04),
                      "intensity": (0, 5, 1.2), "progress": (0, 1, 1), "tail": (.001, 1, 1)},
    "impact_flash": {"strength": (0, 1, .75), "decay": (.005, 2, .08)},
    "camera_shake": {"amplitude": (0, .15, .025), "frequency": (.1, 60, 7),
                     "rotation": (0, 25, 1.2), "decay": (0, 40, 0)},
    "grade": {"exposure": (-4, 4, 0), "contrast": (0, 3, 1), "saturation": (0, 3, 1),
              "temperature": (-1, 1, 0), "tint": (-1, 1, 0)},
}
EXTRA = {"energy_stroke": {"path", "color"}, "impact_flash": {"color"},
         "camera_shake": {"seed"}}
EASES = tuple(m for m in MODES if m != "bezier")


def _scalar(value, lo, hi, duration, msg):
    if isinstance(value, dict):
        check({"from", "to"} <= value.keys() <= {"from", "to", "ease"} and duration >= 2, msg)
        check(value.get("ease", "ease") in EASES, msg)
        check(all(number(value[k], lo, hi) for k in ("from", "to")), msg)
    else:
        check(number(value, lo, hi), msg)


def validate_stack(stack, frames):
    check(isinstance(stack, list) and len(stack) <= 128, "Expected up to 128 effects")
    for i, item in enumerate(stack):
        msg = f"Invalid effect {i}"
        check(isinstance(item, dict) and
              set(item) <= {"type", "params", "enabled", "start", "end", "mix"}, msg)
        name = item.get("type")
        check(isinstance(name, str) and name in CONTROLS, msg + " type")
        check(type(item.get("enabled", True)) is bool, msg + " enabled")
        start, end = item.get("start", 0), item.get("end", frames)
        check(type(start) is type(end) is int and 0 <= start < end <= frames, msg + " range")
        _scalar(item.get("mix", 1), 0, 1, end-start, msg + " mix")
        p = item.get("params", {})
        check(isinstance(p, dict) and set(p) <= set(CONTROLS[name]) | EXTRA.get(name, set()),
              msg + " parameters")
        for field, (lo, hi, _) in CONTROLS[name].items():
            if field in p:
                _scalar(p[field], lo, hi, end-start, msg + " " + field)
        if "color" in p:
            check(isinstance(p["color"], list) and len(p["color"]) == 3 and
                  all(type(v) is int and 0 <= v <= 255 for v in p["color"]), msg + " color")
        if "seed" in p:
            check(type(p["seed"]) is int and 0 <= p["seed"] < 2**32, msg + " seed")
        if name == "energy_stroke":
            path = p.get("path")
            check(isinstance(path, list) and 2 <= len(path) <= 256 and
                  all(isinstance(xy, list) and len(xy) == 2 and
                      all(number(v, 0, 1) for v in xy) for xy in path) and
                  all(math.dist(a, b) > 0 for a, b in zip(path, path[1:])), msg + " path")
    return stack


def _resolve(v, t):
    if not isinstance(v, dict):
        return v
    return evaluate([{"f": 0, "v": v["from"], "mode": v.get("ease", "ease")},
                     {"f": 1, "v": v["to"], "mode": "linear"}], t)[0]


def active(stack, frame, frames):
    """Yield only enabled, visible layers in their declared order."""
    for item in stack:
        start, end = item.get("start", 0), item.get("end", frames)
        if not item.get("enabled", True) or not start <= frame < end:
            continue
        t = min(1., (frame-start)/max(1, end-start-1))
        mix = _resolve(item.get("mix", 1), t)
        if mix == 0:
            continue
        name = item["type"]
        params = {k: spec[2] for k, spec in CONTROLS[name].items()}
        params.update({k: _resolve(v, t) for k, v in item.get("params", {}).items()})
        yield dict(type=name, mix=mix, params=params, age=frame-start)


def validate_transition(value, duration):
    check(isinstance(value, dict) and value.keys() <= {"frames", "distance", "waves"}
          and type(value.get("frames")) is int and 2 <= value["frames"] <= duration,
          "Invalid displacement transition duration")
    for key in ("waves", "distance"):
        lo, hi, default = CONTROLS["displacement"][key]
        check(number(value.get(key, default), lo, hi), "Invalid transition " + key)

"""Private synthetic test inputs. Render the reference independently of EffectCraft."""

import json
import subprocess
import sys
from pathlib import Path

import cv2 as cv
import numpy as np

W, H, FPS, N = 640, 360, 24, 96


def poster(second):
    y, x = np.indices((H, W))
    r = np.hypot(x - 320, y - 180)
    colors = (
        ([18, 32, 246], [40, 118, 255], [20, 20, 55])
        if second
        else ([53, 22, 15], [105, 58, 19], [182, 251, 104])
    )
    a, b, ink = colors
    image = np.uint8(np.array(a) + (np.array(b) - a) * np.exp(-r[..., None] / 190))
    rng = np.random.default_rng(53 + second)
    for i in range(240):
        px, py = rng.integers([W, H])
        cv.circle(image, (int(px), int(py)), int(i % 4 == 0), ink, -1, cv.LINE_AA)
    for radius in (116, 125, 153, 238):
        cv.circle(image, (320, 180), radius, ink, 1, cv.LINE_AA)
    for i in range(96):
        t = i * np.pi / 48
        p = lambda d, t=t: (int(320 + d * np.cos(t)), int(180 + d * np.sin(t)))
        cv.line(image, p(131), p(144 if i % 4 == 0 else 135), ink, 1, cv.LINE_AA)
    for t in range(0, 180, 15):
        cv.ellipse(image, (320, 180), (226, 76), t, 0, 360, ink, 1, cv.LINE_AA)
    cv.circle(image, (320, 180), 105, ink, -1, cv.LINE_AA)

    def label(s, xy, k, c, n=1):
        cv.putText(image, s, xy, cv.FONT_HERSHEY_DUPLEX, k, c, n, cv.LINE_AA)

    label("02" if second else "01", (238, 220), 4, a, 7)
    label("SOLAR" if second else "LUNAR", (289, 134), 0.55, a)
    label("ASTRA / FX", (23, 37), 0.52, ink)
    label("SERIES    00" + str(1 + second), (489, 334), 0.48, ink)
    return image


def generate(folder):
    folder.mkdir(parents=True, exist_ok=True)
    plates = [poster(False), poster(True)]
    truth = []
    for name in ("clip", "reference"):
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
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-crf",
            "13",
            "-pix_fmt",
            "yuv420p",
            str(folder / (name + ".mp4")),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as writer:
            for i in range(N):
                second = i >= 48
                frame = plates[second].copy()
                cv.circle(
                    frame,
                    (
                        round(320 + 190 * np.cos(i * 0.065)),
                        round(180 + 125 * np.sin(i * 0.065)),
                    ),
                    7,
                    (250, 250, 250),
                    -1,
                    cv.LINE_AA,
                )
                if name == "reference":
                    u = (
                        max(
                            0,
                            1
                            - abs(i - (48 if second else 47)) / (20 if second else 14),
                        )
                        ** 2.6
                    )
                    s = 1 + 0.62 * u
                    angle = (6 if second else -6) * u
                    m = cv.getRotationMatrix2D((320, 180), -angle, s)
                    m[:, 2] += [21 * u, -9 * u]
                    frame = cv.warpAffine(
                        frame, m, (W, H), borderMode=cv.BORDER_REFLECT
                    )
                    if u > 0.02:
                        frame = cv.GaussianBlur(frame, (0, 0), max(0.1, 1.9 * u))
                    frame = cv.convertScaleAbs(frame, beta=32 * u)
                    truth.append(
                        {"scale": s, "x": 21 * u, "y": -9 * u, "rotation": angle}
                    )
                writer.stdin.write(frame.tobytes())
        if writer.returncode:
            raise RuntimeError("fixture encoding failed")
    (folder / "truth.json").write_text(json.dumps(truth))


if __name__ == "__main__":
    generate(Path(sys.argv[1]))

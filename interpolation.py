"""Conservative two-frame translation compensation on the native decode grid."""
from collections import Counter
import math

import numpy as np
from PIL import Image, ImageFilter

from motion import check


def _motion(a, b):
    """Reject transitions first. Fit one displacement, then test both directions."""
    delta = np.abs(a.astype(np.int16) - b)
    change = delta.max(axis=2)
    # A broad change of colour or exposure includes a single-frame flash.
    if (change > 36).mean() > .45 or change.mean() > 44:
        return "cut", None
    active = change > 16
    if not active.any():
        return "static", None

    # Measure the strongest changing channel so equal-luma coloured objects work.
    # Limit FFT size on large images. Refine on original pixels below.
    channel = delta.sum(axis=(0, 1)).argmax()
    h, w = active.shape
    scale = max(1, math.ceil(max(h, w) / 512))
    size = (math.ceil(w / scale), math.ceil(h / scale))

    def spectrum(frame):
        plane = Image.fromarray(frame[:, :, channel]).resize(size, Image.Resampling.BOX)
        values = np.asarray(plane, dtype=np.float32)
        return np.fft.rfft2(values - values.mean())

    product = spectrum(b) * spectrum(a).conj()
    corr = np.fft.irfft2(product / np.maximum(np.abs(product), 1e-6), s=size[::-1])
    # Static details can dominate the zero lag. Rank several nonzero peaks.
    corr[0, 0] = 0
    peaks = np.argpartition(corr.ravel(), -6)[-6:]
    y, x = np.nonzero(active)
    stride = max(1, len(y) // 4096)
    y, x = y[::stride], x[::stride]
    before, after = a[y, x].astype(np.int16), b[y, x].astype(np.int16)
    base = change[y, x]

    def error(vector):
        dy, dx = vector
        # Test changed pixels in both images, including disocclusions.
        ay, ax = y - dy, x - dx
        by, bx = y + dy, x + dx
        keep = (ay >= 0) & (ay < h) & (ax >= 0) & (ax < w)
        back = (by >= 0) & (by < h) & (bx >= 0) & (bx < w)
        if keep.mean() < .75 or back.mean() < .75:
            return math.inf
        left = np.abs(a[ay[keep], ax[keep]] - after[keep]).max(axis=1)
        right = np.abs(b[by[back], bx[back]] - before[back]).max(axis=1)
        return max(left.sum()/base[keep].sum(), right.sum()/base[back].sum())

    candidates = set()
    for peak in peaks:
        j, i = divmod(int(peak), size[0])
        dy = round((j if j <= size[1]//2 else j-size[1]) * h/size[1])
        dx = round((i if i <= size[0]//2 else i-size[0]) * w/size[0])
        if abs(dx) <= w/4 and abs(dy) <= h/4:
            candidates.add((dy, dx))
    if not candidates:
        return "conflict", None
    dy, dx = min(sorted(candidates), key=error)
    if scale > 1:
        for step in range(math.ceil(math.log2(scale))-1, -1, -1):
            dy, dx = min(((dy+j, dx+i) for i in (-2**step, 0, 2**step)
                          for j in (-2**step, 0, 2**step)), key=error)
    if error((dy, dx)) > .18:
        return "conflict", None

    # Restrict warping to the swept region. Leave stationary details alone.
    # Expand only along the measured displacement. A large square dilation
    # would also move nearby stationary titles during horizontal pans.
    mask = Image.fromarray(active.astype(np.uint8)*255)
    small = (max(1, w//(abs(dx)+1)), max(1, h//(abs(dy)+1)))
    region = mask.resize(small, Image.Resampling.BOX).filter(ImageFilter.MaxFilter(3))
    region = region.resize((w, h), Image.Resampling.NEAREST).point(lambda v: 255 if v else 0)
    return "motion", (dx, dy, region)


def _warp(a, b, t, vector, exposure):
    """Align both endpoints before mixing. Integrate object exposure separately."""
    dx, dy, region = vector
    h, w = a.shape[:2]
    pad = math.ceil(1.5*max(abs(dx), abs(dy)))+1

    def padded(image):
        return Image.fromarray(np.pad(image, ((pad,pad), (pad,pad), (0,0)), mode="reflect"))

    left, right = padded(a), padded(b)

    def shift(image, distance):
        return image.transform((w, h), Image.Transform.AFFINE,
                               (1, 0, pad-distance*dx, 0, 1, pad-distance*dy),
                               Image.Resampling.BILINEAR)

    def at(u):
        if u <= 0:
            return shift(left, u)
        if u >= 1:
            return shift(right, u-1)
        return Image.blend(shift(left, u), shift(right, u-1), u)

    if exposure:
        acc = np.zeros(a.shape, np.float32)
        for i in range(5):
            acc += np.asarray(at(t + (i-2)*exposure/5))
        result = Image.fromarray(np.rint(acc/5).astype(np.uint8))
    else:
        result = at(t)
    return np.asarray(Image.composite(result, Image.fromarray(a if t < .5 else b), region))


class Sampler:
    """Stream monotone positions with two decoded frames and one cached motion fit."""
    def __init__(self, stream, size, cuts=(), channels=3):
        self.channels = channels
        self.stream = stream
        self.w, self.h = size
        self.cuts = set(cuts)
        self.current = -1
        self.a = self.b = self.fit = None
        self.eof = False
        self.counts = Counter(interpolated=0, repeated=0, fallback=0, object_blurred=0)
        self.reasons = Counter()
        self.previous = None

    def _read(self):
        if self.eof:
            return None
        raw = self.stream.read(self.w*self.h*self.channels)
        if not raw:
            self.eof = True
            return None
        check(len(raw) == self.w*self.h*self.channels, "Incomplete RGB frame")
        return np.frombuffer(raw, dtype=np.uint8).reshape(self.h, self.w, self.channels)

    def sample(self, position, output_frame, exposure=0, mode="motion"):
        index = math.floor(position)
        check(index >= self.current, "Source time must be monotone")
        while self.current < index:
            self.a = self.b if self.b is not None else self._read()
            check(self.a is not None,
                  f"Source ended at decode index {self.current}, need {index} for output frame {output_frame}")
            self.current += 1
            self.b = self.fit = None
        t = position-index
        frame, token = self.a, index
        if mode == "nearest" and t < .5:
            t = 0
        if t or exposure:
            if self.b is None:
                self.b = self._read()
            if self.fit is None:
                if self.b is None:
                    self.fit = "end", None
                elif mode == "nearest":
                    self.fit = "nearest", None
                elif index+1 in self.cuts:
                    self.fit = "marked_cut", None
                elif mode == "dense":
                    from dense import estimate
                    self.fit = estimate(self.a[...,:3],self.b[...,:3])
                else:
                    self.fit = _motion(self.a, self.b)
            kind, vector = self.fit
            if vector is not None:
                if kind == "dense":
                    from dense import interpolate
                    frame = interpolate(self.a,self.b,t,vector)
                else:
                    frame = _warp(self.a, self.b, t, vector, exposure)
                token = (position, exposure) if exposure else position
                self.counts["interpolated"] += int(bool(t))
                self.counts["object_blurred"] += int(bool(exposure))
            else:
                if t >= .5 and self.b is not None:
                    frame, token = self.b, index+1
                if kind != "nearest":
                    self.reasons[kind] += 1
                    self.counts["fallback"] += 1
        self.counts["repeated"] += int(token == self.previous)
        self.previous = token
        return frame

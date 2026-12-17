"""Deterministic, frame-local BGR effects. Coordinates refer to a shot or its region."""

import math

import numpy as np

from .atmosphere import meteor, steam
from .droplet import droplet
from .objects import spin
from .water import liquid, ripple, surface

_RENDER = {
    "droplet": droplet,
    "surface": surface,
    "steam": steam,
    "ripple": ripple,
    "meteor": meteor,
    "spin": spin,
    "liquid": liquid,
}
EFFECTS = frozenset(_RENDER) | {"none"}


def _box(rect, width, height):
    x, y, w, h = map(float, rect)
    if not (
        0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 - x + 1e-9 and 0 < h <= 1 - y + 1e-9
    ):
        raise ValueError(
            "region/protect requires [x, y, width, height] inside the frame"
        )
    x0, x1 = round(x * width), round((x + w) * width)
    y0, y1 = round(y * height), round((y + h) * height)
    if x0 >= x1 or y0 >= y1:
        raise ValueError("region/protect is smaller than one pixel")
    return np.s_[y0:y1, x0:x1]


def apply(image, effect, t, duration, seed):
    """Update image in place and return it. t and duration are in local seconds."""
    if (
        not isinstance(image, np.ndarray)
        or image.dtype != np.uint8
        or image.ndim != 3
        or image.shape[2] != 3
    ):
        raise ValueError("motion needs a uint8 BGR image")
    kind = effect["type"]
    if kind not in EFFECTS:
        raise ValueError(f"Unknown effect {kind!r}")
    if not math.isfinite(duration) or duration <= 0 or not math.isfinite(t):
        raise ValueError("invalid time or duration")
    h, w = image.shape[:2]
    roi = image[_box(effect.get("region", (0, 0, 1, 1)), w, h)]
    h, w = roi.shape[:2]
    masks = [_box(p, w, h) for p in effect.get("protect", [])]
    strength = float(effect.get("strength", 1))
    if not 0 <= strength <= 1:
        raise ValueError("strength must be in [0, 1]")
    if kind == "none" or strength == 0:
        return image

    rng = np.random.default_rng(int(seed) % (2**64))
    now = min(max(t, 0), duration)
    original = roi.copy() if masks or strength < 1 else None
    _RENDER[kind](roi, effect, now, duration, rng)
    if strength < 1:
        import cv2 as cv

        cv.addWeighted(roi, strength, original, 1 - strength, 0, dst=roi)
    for area in masks:
        roi[area] = original[area]
    return image

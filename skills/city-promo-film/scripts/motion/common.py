"""Coordinate and compositing helpers."""

import math

import cv2 as cv
import numpy as np


def unit_pair(pair):
    x, y = map(float, pair)
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError("point must be inside the effect region")
    return x, y


def center(frame, opts, default=(0.5, 0.5)):
    h, w = frame.shape[:2]
    u, v = unit_pair(opts.get("center", default))
    return (w - 1) * u, (h - 1) * v


def param(opts, key, default, low, high):
    val = float(opts.get(key, default))
    if not math.isfinite(val) or not low <= val <= high:
        raise ValueError(f"{key} must be between {low} and {high}")
    return val


def grid(w, h):
    return np.arange(w, dtype=np.float32)[None, :], np.arange(h, dtype=np.float32)[
        :, None
    ]


def tint(frame, alpha, color):
    h, w = frame.shape[:2]
    if alpha.shape != (h, w):
        alpha = cv.resize(alpha, (w, h), interpolation=cv.INTER_LINEAR)
    # Work by channel to keep full-resolution temporaries small.
    for i, v in enumerate(color):
        p = frame[..., i]
        p[:] = p + alpha * (v - p.astype(np.float32)) + 0.5


def draw_path(frame, points, color, width=0, closed=False):
    coords = np.rint(np.asarray(points) * 16).astype(np.int32)
    if width:
        cv.polylines(frame, [coords], closed, color, width, cv.LINE_AA, shift=4)
    else:
        cv.fillPoly(frame, [coords], color, cv.LINE_AA, shift=4)

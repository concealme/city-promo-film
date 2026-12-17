"""Projected rigid motion."""

import math

import cv2 as cv
import numpy as np

from .common import center, grid, param


def spin(frame, opts, t, duration, rng):
    h, w = frame.shape[:2]
    cx, cy = center(frame, opts)
    rx = param(opts, "radius", 0.48, 0.005, 1) * w
    ry = rx * param(opts, "aspect", min(1, h / w), 0.02, 1)
    if cx - rx < -0.5 or cx + rx > w - 0.5 or cy - ry < -0.5 or cy + ry > h - 0.5:
        raise ValueError("spin needs an entire ellipse inside the region")
    degrees = t * param(opts, "rpm", 16.66667, -240, 240) * 6
    if degrees % 360 == 0:
        return
    theta = math.radians(degrees)
    c, s = math.cos(theta), math.sin(theta)
    # Inverse projection onto a circular platter, physical turn, then
    # orthographic projection back to the view plane. Positive RPM is clockwise.
    mapping = np.array([[c, -s * rx / ry], [s * ry / rx, c]], dtype=np.float64)
    origin = np.array([cx, cy])
    affine = np.column_stack([mapping, origin - mapping @ origin])
    moved = cv.warpAffine(
        frame, affine, (w, h), flags=cv.INTER_CUBIC, borderMode=cv.BORDER_REFLECT_101
    )
    # Capture a soft edge only within the disc. Anchor unchanging foreground
    # parts such as the cartridge with protect rectangles in the dispatcher.
    x, y = grid(w, h)
    distance2 = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
    alpha = np.clip((1 - distance2) * min(ry / 3, 90), 0, 1)
    for i in range(3):
        channel = frame[..., i]
        channel[:] = (
            channel + (moved[..., i].astype(np.float32) - channel) * alpha + 0.5
        )

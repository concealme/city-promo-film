"""Local liquid motion: moving contact line, refracted plate and soft box reflection."""

import cv2 as cv
import numpy as np

from .common import grid, param, unit_pair


def droplet(frame, opts, t, duration, rng):
    h, w = frame.shape[:2]
    a, b = unit_pair(opts.get("start", [0.35, 0.31]))
    c, d = unit_pair(opts.get("end", [0.71, 0.8]))
    r = max(1.5, param(opts, "radius", 0.027, 0.001, 0.25) * w)
    q = t / duration
    syrup = opts.get("syrup", False)
    # Integrate acceleration under linear drag. A thick film leaves a wet trail.
    k = 7 if syrup else 2.2
    p = (k * q + np.expm1(-k * q)) / (k + np.expm1(-k))
    cx = w * (a + (c - a) * p)
    cy = h * (b + (d - b) * p)
    ry = r * ((1.05 + 0.55 * p) if syrup else 0.85 + 0.035 * np.sin(q * 28))
    left, right = max(0, int(cx - 2 * r)), min(w, int(cx + 2 * r + 1))
    top, bottom = (
        max(0, int((h * b if syrup else cy) - 2 * ry)),
        min(h, int(cy + 2 * ry + 1)),
    )
    patch = frame[top:bottom, left:right]
    x, y = grid(right - left, bottom - top)
    u, v = (x + left - cx) / r, (y + top - cy) / ry
    if syrup:
        u = u + np.maximum(-v, 0) * (c - a) * w * ry / (r * max((d - b) * h, 1))
    dist = u * u + v * v
    wet = np.maximum(0, 1 - dist)
    if syrup:
        trail = (
            np.exp(-5 * u * u)
            * np.clip(-v, 0, 1)
            * np.clip((y + top - h * b) / ry, 0, 1)
        )
        wet = np.maximum(wet, trail * 0.50)
    z = np.sqrt(wet)
    alpha = np.minimum(wet * r * 0.65, 1)[..., None]
    # Approximate refraction through a convex cap over a textured surface.
    scale = (0.26 if syrup else 1.65) * z
    refract = cv.remap(
        frame,
        (x + left - scale * u * r).astype("f"),
        (y + top - scale * v * ry).astype("f"),
        cv.INTER_LINEAR,
        borderMode=cv.BORDER_REFLECT_101,
    )
    shade = np.exp(-2.4 * ((u - 0.24) ** 2 + (v - 0.58) ** 2))
    base = patch.astype("f") * (1 - 0.38 * shade[..., None])
    highlight = np.exp(-((u + 0.43) ** 2 * 45 + (v + 0.54) ** 2 * 112))
    rim = np.exp(-((z - 0.32) ** 2) * 53) * np.clip(-u - v, 0, 1)
    caustic = np.exp(-((z - 0.60) ** 2) * 30) * np.clip(u + v, 0, 1)
    if syrup:
        light = highlight * 150 + rim * 33 + caustic * 18 + trail * 9
        body = refract * [0.47, 0.52, 0.81] + light[..., None] * [0.74, 0.89, 1]
    else:
        light = highlight * 255 + rim * 151 + caustic * 95 + np.maximum(-v, 0) * 36
        body = refract * (0.36 + 0.64 * z[..., None]) + light[..., None] * [
            0.88,
            1,
            0.98,
        ]
    patch[:] = np.clip((1 - alpha) * base + alpha * body, 0, 255)

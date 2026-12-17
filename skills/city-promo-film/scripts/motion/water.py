"""Traveling capillary rings, ballistic spray and liquid-surface lighting."""

import math

import cv2 as cv
import numpy as np

from .common import center, draw_path, grid, param
from .native import kernel


def _slope(w, h, cx, cy, aspect, radius, spread, wavelength):
    native = kernel()
    if native is not None:
        field = np.empty((h, w), np.float32)
        native(field.ctypes.data, w, h, cx, cy, aspect, radius, spread, wavelength)
        return field
    x, y = grid(w, h)
    d = np.sqrt((x - cx) ** 2 + ((y - cy) / aspect) ** 2) - radius
    return np.exp(-((d / spread) ** 2)) * np.sin((math.tau / wavelength) * d)


def _rings(frame, seconds, origin, aspect, scale, power):
    # Simulate the surface normal at a bounded resolution, then relight the
    # fixed texture with a directional rim and a narrow specular component.
    h, w = frame.shape[:2]
    factor = min(1, 1100 / max(w, h))
    sw, sh = max(1, round(w * factor)), max(1, round(h * factor))
    cx, cy = origin[0] * factor, origin[1] * factor
    radius = scale * factor
    r = radius * math.log1p(seconds * 1.55)
    spread = max(1.5, radius * (0.135 + 0.15 * seconds))
    wave = max(2.7, radius * (0.116 + 0.08 * seconds))
    field = _slope(sw, sh, cx, cy, aspect, r, spread, wave)
    x, y = grid(sw, sh)
    dx = x - cx
    dy = (y - cy) / aspect
    normal = (dx * 0.5 + dy * 0.866) / np.sqrt(1 + dx * dx + dy * dy)
    edge = np.clip(
        np.minimum(np.minimum(x, sw - 1 - x), np.minimum(y, sh - 1 - y))
        / (0.05 * min(sw, sh)),
        0,
        1,
    )
    light = field * normal
    glint = np.maximum(light, 0) ** 5
    brightness = ((40 * light + 102 * glint) * edge) * (
        power * math.exp(-1.3 * seconds) * min(1, seconds * 35)
    )
    signed = np.rint(brightness).astype(np.int16)
    if (sw, sh) != (w, h):
        signed = cv.resize(signed, (w, h))
    cv.add(frame, cv.merge([signed, signed, signed]), dst=frame, dtype=cv.CV_8U)


def ripple(frame, opts, t, duration, rng):
    aspect = param(opts, "aspect", 0.45, 0.08, 1)
    delay = param(opts, "delay", 0, 0, duration)
    if t > delay:
        extent = min(frame.shape[1], frame.shape[0] / aspect)
        _rings(
            frame,
            t - delay,
            center(frame, opts),
            aspect,
            extent * param(opts, "radius", 0.37, 0.01, 2),
            1,
        )


def _bead(frame, x, y, r, stretch, ink):
    axes = (round(16 * r), round(16 * r * stretch))
    pt = (round(16 * x), round(16 * y))
    dark = tuple(int(0.55 * c) for c in ink)
    rim = tuple(int(0.42 * c + 146) for c in ink)
    cv.ellipse(frame, pt, axes, 0, 0, 360, dark, -1, cv.LINE_AA, shift=4)
    if r < 1:
        return
    cv.ellipse(
        frame, pt, axes, 0, 175, 300, rim, max(1, round(r * 0.09)), cv.LINE_AA, shift=4
    )
    cv.ellipse(
        frame,
        (pt[0], pt[1] - round(r * 3)),
        (round(r * 12), round(r * stretch * 16)),
        0,
        27,
        136,
        rim,
        max(1, round(r * 0.18)),
        cv.LINE_AA,
        shift=4,
    )
    cv.circle(
        frame,
        (pt[0] - round(r * 5), pt[1] - round(r * 6)),
        max(4, round(3 * r)),
        (248, 253, 255),
        -1,
        cv.LINE_AA,
        shift=4,
    )


def liquid(frame, opts, t, duration, rng):
    h, w = frame.shape[:2]
    x, y = center(frame, opts, (0.50, 0.63))
    impact = param(opts, "impact", min(0.6, duration * 0.45), 0, duration)
    aspect = param(opts, "aspect", 0.30, 0.08, 1)
    size = min(w, h * 2.2) * param(opts, "radius", 0.28, 0.01, 1.0)
    sample = frame[round(y), round(x)]
    ink = tuple(int(c * 0.72 + 32) for c in sample)
    age = t - impact
    if age < 0:
        p = max(0, 1 + age / min(impact, 0.55))
        drop = max(1, 0.027 * size)
        _bead(frame, x, (y + 2 * drop) * p * p - 2 * drop, drop, 1 + 0.4 * p, ink)
        return
    _rings(frame, age, (x, y), aspect, size, 1.38)
    if age >= 0.63:
        return
    # Crown rises under a fixed initial impulse, contracts, then falls back.
    a = min(age / 0.47, 1.0)
    radius = size * 0.21 * math.sqrt(a) * (1 - a**3)
    rise = size * 0.09 * (4 * a * (1 - a))
    if radius > 0.6:
        # Sample across a flared annular sheet. Back wall first, then front;
        # warm refraction and thin, directional glints share the moving rim.
        n = max(64, min(320, round(radius * 3)))
        angles = np.linspace(math.pi, 3 * math.pi, n * 2 + 1)
        c, s = np.cos(angles), np.sin(angles)
        teeth = 0.5 + 0.5 * np.cos(11 * angles + 0.65 * np.sin(3 * angles) + 0.17)
        height = rise * (0.44 + 0.43 * teeth**6 + 0.18 * np.cos(3 * angles))
        aperture = radius * (1.12 + 0.31 * teeth**3)
        lower = np.column_stack([x + radius * 0.74 * c, y + aspect * radius * 0.74 * s])
        upper = np.column_stack([x + aperture * c, y + aspect * aperture * s - height])
        glint = (
            np.maximum(0, np.cos(angles * 2.0 - 0.55 + 1.5 * np.sin(11 * angles))) ** 9
        )
        palette = np.array(ink)
        colors = np.clip(
            palette[None, :] * (0.51 + 0.29 * teeth[:, None] + 0.24 * c[:, None])
            + glint[:, None] * np.array([43, 99, 154]),
            0,
            255,
        ).astype(int)
        for j in range(2 * n):
            draw_path(
                frame,
                [upper[j], lower[j], lower[j + 1], upper[j + 1]],
                tuple(colors[j].tolist()),
            )
        for j in range(2 * n):
            color = np.clip(
                palette + (0.18 + 0.75 * glint[j]) * np.array([107, 167, 203]), 0, 255
            )
            draw_path(
                frame,
                upper[j : j + 2],
                tuple(color.astype(int).tolist()),
                max(1, round(0.002 * size)),
            )
    for _ in range(14):
        theta = rng.uniform(0, math.tau)
        flight = rng.uniform(0.27, 0.62)
        d = size * rng.uniform(0.15, 0.40) * age / flight
        radius = size * rng.uniform(0.0014, 0.005)
        if age < flight:
            height = 2.45 * size * age * (flight - age)
            _bead(
                frame,
                x + d * math.cos(theta),
                y + aspect * d * math.sin(theta) - height,
                radius,
                1.15,
                ink,
            )


def surface(frame, opts, t, duration, rng):
    """Wind ripples. Sum directional wave slopes with deep water dispersion."""
    height, width = frame.shape[:2]
    w, h = min(1080, width), min(400, height)
    x, y = grid(w, h)
    u = x / w
    v = y / h
    z = 1 / (0.68 + v * 0.54)
    slope = np.zeros((h, w), np.float32)
    scale = param(opts, "meters", 9, 1, 200)
    for i in range(13):
        k = math.tau * (4 * 1.26**i) / scale
        a = rng.uniform(-0.19, 0.19)
        phase = k * scale * (z * (1 + (u - 0.5) * a)) + rng.uniform(0, math.tau)
        slope += np.sin(phase - t * math.sqrt(9.81 * k)) / math.sqrt(13)
    edge = np.clip(
        np.minimum(np.minimum(u, 1 - u) * 35, np.minimum(v, 1 - v) * 14), 0, 1
    )
    luma = (
        cv.cvtColor(
            cv.resize(frame, (w, h), interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY
        ).astype(np.float32)
        / 255
    )
    light = (
        slope * (4 + 12 * luma) + np.maximum(0, slope - 0.55) ** 2 * luma * 32
    ) * edge
    # Reflection displacement follows the surface slope. Keep the shoreline fixed.
    drift = param(opts, "drift", 0, 0, 0.08)
    if drift:
        dy = cv.resize(slope * edge, (width, height)) * (height * drift)
        x, y = grid(width, height)
        frame[:] = cv.remap(
            frame,
            x + dy * 0.4,
            y + dy,
            cv.INTER_LINEAR,
            borderMode=cv.BORDER_REFLECT_101,
        )
    delta = cv.resize(light, (width, height), interpolation=cv.INTER_CUBIC)
    for c, gain in enumerate((0.80, 0.96, 1.0)):
        frame[:, :, c] = np.clip(frame[:, :, c] + gain * delta, 0, 255)

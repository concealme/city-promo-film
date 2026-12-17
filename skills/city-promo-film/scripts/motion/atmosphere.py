"""Layered atmosphere and silhouettes, sampled from shot-local time."""

import math

import cv2 as cv
import numpy as np

from .common import center, draw_path, grid, param, tint, unit_pair


def steam(frame, opts, t, duration, rng):
    # A rising turbulence field confined to two thin convection columns.
    h, w = frame.shape[:2]
    factor = min(1, 440 / max(h, w))
    sw, sh = max(1, round(w * factor)), max(1, round(h * factor))
    cx, cy = center(frame, opts, (0.5, 0.99))
    x, y = grid(sw, sh)
    u, v = (x - cx * factor) / sw, (cy * factor - y) / sh
    samples = np.zeros((sh, sw), np.float32)
    advection = param(opts, "speed", 0.33, 0, 3) * t
    for freq, weight in ((5, 0.50), (11, 0.29), (24, 0.15), (56, 0.06)):
        noise = rng.standard_normal((freq, freq * 2), dtype=np.float32)
        tx = (u * 2 + 0.08 * np.sin(7 * v - 3 * advection + 2 * u)) * freq
        ty = ((v - advection) + 0.09 * np.sin(9 * u + 3 * v - advection)) * freq
        samples += weight * cv.remap(
            noise, tx, ty, cv.INTER_CUBIC, borderMode=cv.BORDER_WRAP
        )
    mask = np.zeros_like(samples)
    for k in (-1, 1):
        path = (
            k * 0.105
            + 0.044 * np.sin(10 * v - 4 * advection + k * 2)
            + 0.028 * np.sin(5 * v - 2 * advection)
        )
        distance = (u - path + 0.018 * samples) / (0.03 + 0.095 * np.maximum(v, 0))
        mask += np.exp(-distance * distance)
    alpha = np.clip((0.11 + 0.11 * samples) * mask, 0, 0.38)
    alpha *= (
        np.clip(v * 14, 0, 1)
        * np.clip((0.99 - v) * 1.12, 0, 1)
        * np.clip(y / (0.12 * sh), 0, 1)
        * np.clip(np.minimum(x, sw - x) / (0.06 * sw), 0, 1)
    )
    tint(frame, alpha, (247, 250, 255))


def meteor(frame, opts, t, duration, rng):
    h, w = frame.shape[:2]
    speed = t / duration
    star_size = max(0.5, min(w, h * 3) / 1150)
    count = int(param(opts, "count", 8, 0, 60))
    for _ in range(count):
        x, y = rng.uniform((0.04, 0.06), (0.96, 0.92))
        level = int(166 + 58 * math.sin(t * rng.uniform(2, 5) + x * 72))
        cv.circle(
            frame,
            (round(x * w * 16), round(y * h * 16)),
            round(star_size * 16),
            (level + 26, level + 15, level),
            -1,
            cv.LINE_AA,
            shift=4,
        )
    u, v = unit_pair(opts.get("start", [0.72, 0.12]))
    a, b = unit_pair(opts.get("end", [0.18, 0.78]))
    phase = (speed - 0.13) / 0.66
    if phase <= 0 or phase >= 1.25:
        return
    alpha = min(phase * 8, 1, (1.25 - phase) * 4)
    x0, y0 = u * w, v * h
    dx, dy = (a - u) * w, (b - v) * h
    head = min(phase, 1)
    tail = max(0, phase - 0.25)
    light = np.zeros((h, w), np.uint8)
    for i in range(28):
        p = tail + (head - tail) * (i / 28)
        end = tail + (head - tail) * ((i + 1) / 28)
        draw_path(
            light,
            [(x0 + dx * p, y0 + dy * p), (x0 + dx * end, y0 + dy * end)],
            int(alpha * 241 * ((i + 1) / 28) ** 2),
            max(1, round(star_size * 1.35)),
        )
    cv.circle(
        light,
        (round((x0 + dx * head) * 16), round((y0 + dy * head) * 16)),
        round(star_size * 31),
        int(alpha * 255),
        -1,
        cv.LINE_AA,
        shift=4,
    )
    halo = cv.GaussianBlur(light, (0, 0), max(1, star_size * 2.4))
    lum = cv.addWeighted(light, 1, halo, 1.34, 0)
    cv.add(frame, cv.merge([lum, lum, cv.convertScaleAbs(lum, alpha=0.88)]), dst=frame)

"""Lens motion is independent of the subject, lettering and cut selection."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np

SKILL = Path(__file__).resolve().parents[1] / "skills/city-promo-film"
sys.path.insert(0, str(SKILL / "scripts"))
from timeline import validate
from transition import apply_zoom, scale_at, settings


class ZoomTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((SKILL / "assets/templates/hangzhou.json").read_text())

    def test_six_shots_and_final_hold(self):
        for row in self.cfg["shots"]:
            spec = settings(self.cfg, row)
            vals = [scale_at(spec, k) for k in range(64)]
            self.assertEqual(vals[:45], [1.0] * 45)
            self.assertAlmostEqual(vals[-1], 1.016)
            self.assertTrue(np.all(np.diff(vals[44:]) > 0))
            self.assertAlmostEqual(vals[45] - vals[44], vals[63] - vals[62])

    def test_override_and_short_take(self):
        self.assertIsNone(settings(self.cfg, {"frames": 1}))
        self.assertIsNone(settings(self.cfg, {"frames": 64, "exit_zoom": False}))
        self.assertIsNone(settings({"fps": 25}, {"frames": 64}))
        short = settings(self.cfg, {"frames": 5, "exit_zoom": {"percent": 2}})
        self.assertEqual(scale_at(short, 0), 1)
        self.assertAlmostEqual(scale_at(short, 4), 1.02)

    def test_limits_and_steam_only(self):
        for value in (0.9, 2.1, True, float("nan")):
            with self.assertRaises(ValueError):
                settings(self.cfg, {"exit_zoom": {"percent": value}, "frames": 64})
        self.cfg["shots"][0]["effects"] = [{"type": "steam"}]
        with self.assertRaisesRegex(ValueError, "主体运动"):
            validate(self.cfg, SKILL)

    def test_anchor(self):
        src = np.zeros((540, 960, 3), np.uint8)
        src[270, 480] = 255
        src[270, 780] = 255
        spec = settings(self.cfg, {"frames": 64, "exit_zoom": {"anchor": [0.5, 0.5]}})
        dst = apply_zoom(src, spec, 63)
        self.assertEqual(dst[270, 480, 0], 255)
        self.assertEqual(np.argmax(dst[270, 700:, 0]) + 700, 785)
        self.assertEqual(src[270, 780, 0], 255)

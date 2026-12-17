"""Regression checks for the macro direction and Hangzhou cut sheet."""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

SKILL = Path(__file__).resolve().parents[1] / "skills/city-promo-film"
sys.path.insert(0, str(SKILL / "scripts"))

from audio import synthesize
from composition import sample_profile
from render import choose_ink
from timeline import profile_score, validate


class MacroTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((SKILL / "assets/templates/hangzhou.json").read_text())

    def test_beat_and_cuts(self):
        shots = validate(self.cfg, SKILL)
        self.assertEqual(len(shots), 6)
        for shot in shots:
            self.assertAlmostEqual(
                (shot.start * self.cfg["music"]["bpm"] / (60 * self.cfg["fps"])) % 4, 0
            )
            self.assertTrue(shot.data["reference"].startswith("https://"))
            self.assertFalse(
                {"bell", "chime"} & {e["type"] for e in shot.data["sounds"]}
            )
        self.assertEqual(shots[-1].end, 384)

    def test_profiles(self):
        canvas = np.full((100, 500, 3), 40, np.uint8)
        canvas[50:] = 120
        self.assertEqual(sample_profile(canvas), [50] * 9)
        self.assertGreater(profile_score([50] * 9, [58] * 6 + [59] * 3), 0.6)
        self.assertLess(profile_score([50] * 9, [58] * 5 + [59] * 4), 0.6)
        self.cfg["shots"][1]["profile"] = [80] * 9
        with self.assertRaisesRegex(ValueError, "60%"):
            validate(self.cfg, SKILL)

    def test_static_and_low_contrast(self):
        row = self.cfg["shots"][1]
        row["effects"] = [{"type": "steam", "strength": 0}]
        with self.assertRaisesRegex(ValueError, "主体运动"):
            validate(self.cfg, SKILL)
        light = np.full((45, 70, 3), 225, np.uint8)
        self.assertEqual(choose_ink(light, "white"), "black")
        self.assertEqual(choose_ink(255 - light, "black"), "gold")

    def test_no_extra_sound_on_cut(self):
        with patch.dict(os.environ, {"CITY_PROMO_SAMPLES": ""}):
            a = self.cfg
            a["shots"] = [{"frames": 64}, {"frames": 64}]
            first = synthesize(a)[0]
            a["shots"] = [{"frames": 60}, {"frames": 68}]
            self.assertGreater(first.std(), 0.025)
            np.testing.assert_array_equal(first, synthesize(a)[0])

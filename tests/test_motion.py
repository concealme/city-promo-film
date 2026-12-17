"""Frame invariants for the public motion API."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/city-promo-film/scripts")
)

from motion import EFFECTS, apply, native


class TestMotion(unittest.TestCase):
    def setUp(self):
        self.source = np.random.default_rng(17).integers(
            5, 155, (180, 320, 3), np.uint8
        )

    def run_fx(self, fx, t, seed=1):
        return apply(self.source.copy(), fx, t, 2, seed)

    def test_bounds_and_repeatability(self):
        for kind in sorted(EFFECTS):
            with self.subTest(kind=kind):
                fx = {
                    "type": kind,
                    "region": [0.1, 0.1, 0.8, 0.6],
                    "protect": [[0, 0, 0.5, 0.5]],
                }
                frame = self.run_fx(fx, 0.84)
                np.testing.assert_array_equal(self.run_fx(fx, 0.84), frame)
                delta = frame != self.source
                self.assertEqual(bool(delta.any()), kind != "none")
                self.assertFalse(delta[:18].any() or delta[126:].any())
                self.assertFalse(delta[:, :32].any() or delta[:, 288:].any())
                self.assertFalse(delta[:72, :160].any())
                quiet = dict(fx, strength=0)
                np.testing.assert_array_equal(self.run_fx(quiet, 1), self.source)

    def test_spin_direction_and_foreground(self):
        self.source[:] = 0
        self.source[88:92, 230:234] = 255
        self.source[130:134, 173:177] = 137
        fx = {
            "type": "spin",
            "aspect": 0.5,
            "rpm": 15,
            "protect": [[0.52, 0.7, 0.1, 0.1]],
        }
        result = self.run_fx(fx, 1)
        ys, xs = np.where(result[..., 0] > 200)
        self.assertAlmostEqual(xs.mean(), 159.5, delta=1.0)
        self.assertAlmostEqual(ys.mean(), 125.5, delta=1.0)
        self.assertEqual(result[131, 174, 0], 137)

    def test_ripple_propagates(self):
        self.source[:] = 96
        fx = {"type": "ripple", "delay": 0.15, "aspect": 0.45}
        np.testing.assert_array_equal(self.run_fx(fx, 0.1), self.source)
        y, x = np.indices(self.source.shape[:2])
        radii = np.hypot(x - 159.5, (y - 89.5) / 0.45)
        ring = [
            np.average(
                radii, weights=np.abs(self.run_fx(fx, t)[..., 0].astype(float) - 96)
            )
            for t in (0.24, 0.38, 0.52, 0.66)
        ]
        self.assertTrue(np.all(np.diff(ring) > 9), ring)

    def test_warm_and_cold_motion(self):
        self.source[:] = 0
        sky = {"type": "meteor", "count": 0}
        xy = []
        for t in (0.6, 0.8, 1.0):
            y, x = np.unravel_index(self.run_fx(sky, t)[..., 0].argmax(), (180, 320))
            xy.append((x, y))
        self.assertTrue(
            all(x1 > x2 and y1 < y2 for (x1, y1), (x2, y2) in zip(xy, xy[1:]))
        )

        def difference(a, b):
            return np.abs(a.astype(float) - b).mean()

        steam = {"type": "steam"}
        f = self.run_fx(steam, 0.40)
        self.assertLess(
            difference(f, self.run_fx(steam, 0.44)),
            difference(f, self.run_fx(steam, 1.25)),
        )

    def test_impact_and_crown(self):
        self.source[:] = (16, 46, 68)
        fx = {"type": "liquid", "impact": 0.6}

        def center_y(t):
            y, _x = np.where(self.run_fx(fx, t)[..., 2] > 90)
            return y.mean()

        y0, y1, y2 = map(center_y, (0.3, 0.4, 0.5))
        self.assertGreater(y2 - y1, y1 - y0)
        splash = self.run_fx(fx, 0.8)
        self.assertGreater(np.count_nonzero(splash != self.source), 200)

    def test_invalid_inputs(self):
        for fx in (
            {"type": "other"},
            {"type": "ripple", "region": [0.4, 0, 1, 1]},
            {"type": "spin", "aspect": 0},
            {"type": "leaves", "strength": 1.2},
            {"type": "boat", "start": [-1, 0]},
            {"type": "meteor", "count": 100},
        ):
            with self.assertRaises(ValueError):
                self.run_fx(fx, 0.5)

    @patch("motion.native.subprocess.run", side_effect=OSError("no compiler"))
    @patch("motion.native.subprocess.check_output", return_value="sdk")
    def test_compiler_fallback(self, _sdk, _run):
        with self.assertWarns(RuntimeWarning):
            self.assertIsNone(native._compile.__wrapped__())

    @unittest.skipUnless(
        os.environ.get("CITY_PROMO_NATIVE") == "1", "optional C++17 path"
    )
    def test_native_matches_numpy(self):
        self.assertIsNotNone(native.kernel())
        for fx in ({"type": "ripple"}, {"type": "liquid"}):
            native_result = self.run_fx(fx, 0.86)
            with patch.dict(os.environ, CITY_PROMO_NATIVE="0"):
                base = self.run_fx(fx, 0.86)
            np.testing.assert_allclose(native_result, base, atol=1)

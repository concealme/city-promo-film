"""Timing, style, validation and isolation checks for generated sound."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/city-promo-film/scripts")
)

from audio import RATE, SOUNDS, synthesize, validate_audio


def project(*, style="jazz", sounds=(), fps=25):
    return {
        "city": "杭州",
        "seed": 12,
        "fps": fps,
        "music": {"style": style, "bpm": 90},
        "shots": [
            {"id": "lake", "frames": 27},
            {"id": "tea", "frames": 40, "sounds": list(sounds)},
        ],
    }


class AudioTests(unittest.TestCase):
    def test_cue_is_frame_locked_after_a_retime(self):
        config = project(sounds=[{"type": "drop", "frame": 6, "pan": -1}], fps=29)
        for length in (13, 24):
            config["shots"][0]["frames"] = length
            music, sound = synthesize(config)
            self.assertEqual(len(sound), round((length + 40) * RATE / 29))
            self.assertEqual(music.shape, sound.shape)
            self.assertEqual(sound.shape[1], 2)
            self.assertEqual(sound.dtype, np.float32)
            start = round((length + 6) * RATE / 29)
            self.assertEqual(np.max(np.abs(sound[:start])), 0)
            self.assertGreater(np.max(np.abs(sound[start : start + 64])), 0.02)
            self.assertEqual(np.max(np.abs(sound[:, 1])), 0)

    def test_visual_revisions_leave_both_tracks_intact(self):
        config = project(sounds=[{"type": "water"}, {"type": "chime", "frame": 31}])
        first = synthesize(config)
        config["shots"][0].update(caption="西湖", effects=[{"type": "boat"}])
        second = synthesize(config)
        for a, b in zip(first, second):
            np.testing.assert_array_equal(a, b)

    def test_score_stops_around_drop_only_on_request(self):
        config = project(sounds=[{"type": "drop", "frame": 8}])
        music, sound = synthesize(config)
        config["shots"][1]["sounds"][0]["duck"] = 1
        muted, effect = synthesize(config)
        start = round((27 + 8) * RATE / 25)
        self.assertGreater(np.max(np.abs(music[start : start + 6000])), 0.01)
        self.assertEqual(np.max(np.abs(muted[start : start + 6000])), 0)
        np.testing.assert_array_equal(sound, effect)
        np.testing.assert_array_equal(music[:RATE], muted[:RATE])
        np.testing.assert_array_equal(music[start + RATE :], muted[start + RATE :])

    def test_styles_and_theme(self):
        for style in ("jazz", "silk", "ambient"):
            config = project(style=style)
            original, empty = synthesize(config)
            self.assertTrue(np.isfinite(original).all())
            self.assertGreater(np.std(original), 0.02)
            self.assertFalse(np.any(empty))
            config["music"].update(
                instrument="reed", root=62, motif=[0, 3, 2, 1], mode="minor"
            )
            alternate, _ = synthesize(config)
            self.assertGreater(np.std(original - alternate), 0.01)
            config["music"]["gain"] = 0
            silent, _ = synthesize(config)
            self.assertFalse(np.any(silent))

    def test_all_foley_and_overlap(self):
        events = []
        for name in sorted(SOUNDS):
            event = {"type": name, "gain": 2}
            events.append(event)
            _, sound = synthesize(project(sounds=[event]))
            self.assertGreater(np.std(sound), 0.003, name)
        config = project(sounds=events * 3)
        config["music"]["gain"] = 2
        music, sound = synthesize(config)
        self.assertTrue(np.isfinite(music + sound).all())
        self.assertLess(np.abs(music + sound).max(), 0.93)
        self.assertEqual(np.max(np.abs(music[-1] + sound[-1])), 0)

    def test_invalid_cues(self):
        for bad in (
            None,
            {},
            {"type": "x"},
            {"type": "bell", "frame": 40},
            {"type": "wind", "frame": 0.5},
            {"type": "sizzle", "pan": -2},
            {"type": "drop", "duration": -1},
            {"type": "water", "gain": float("nan")},
        ):
            with self.subTest(event=bad), self.assertRaises(ValueError):
                validate_audio(project(sounds=[bad]))
        for bad in (
            {"bpm": True},
            {"bpm": 240},
            {"style": []},
            {"mode": "jazz"},
            {"instrument": "unknown"},
            {"motif": []},
            {"root": "C"},
        ):
            config = project()
            config["music"].update(bad)
            with self.subTest(music=bad), self.assertRaises(ValueError):
                validate_audio(config)

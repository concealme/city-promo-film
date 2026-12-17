"""Round-trip real video and audio streams through the delivery checker."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/city-promo-film/scripts"))

from verify import inspect_movie


class VerifyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(folder.cleanup)
        self.movie = Path(folder.name) / "clip.mp4"
        self.mix = self.movie.with_name("mix.wav")

    def encode(self, levels, fps=25, silent=False, audio_options=()):
        count = round(len(levels) * 48000 / fps)
        t = np.arange(count) / 48000
        signal = (
            np.zeros_like(t) if silent else np.sin(2 * np.pi * (333 * t + 400 * t**2))
        )
        pcm = np.rint(signal[:, None] * [8000, 4000]).astype(np.int16)
        wavfile.write(self.mix, 48000, pcm)
        frames = b"".join(bytes([level]) * (96 * 54 * 3) for level in levels)
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-loglevel",
                "error",
                "-nostdin",
                "-y",
                "-f",
                "rawvideo",
                "-s",
                "96x54",
                "-pix_fmt",
                "bgr24",
                "-framerate",
                str(fps),
                "-i",
                "pipe:0",
                "-i",
                str(self.mix),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "256k",
                *audio_options,
                str(self.movie),
            ],
            input=frames,
            check=True,
        )
        return pcm

    def test_tiny_and_silent_exports(self):
        for fps, levels, silent in [
            (120, [55], False),
            (25, [0, 0], True),
            (29, [99], True),
        ]:
            with self.subTest(fps=fps):
                self.encode(levels, fps=fps, silent=silent)
                report = inspect_movie(self.movie, 96, 54, fps, len(levels), [])
                self.assertEqual(report["frames"], len(levels))
                self.assertEqual(
                    report["audio_samples"], round(len(levels) * 48000 / fps)
                )
                self.assertEqual(report["audio_peak"] == 0, silent)
                json.dumps(report, allow_nan=False)

    def test_review_flags_and_planned_cut(self):
        levels = [10, 10, 0, 250, 240, 230, 170, 150, 40]
        self.encode(levels)
        report = inspect_movie(self.movie, 96, 54, 25, len(levels), [3])
        self.assertEqual(report["identical_frames"], [1])
        self.assertEqual(report["black_frames"], [2])
        self.assertEqual(report["unexpected_jumps"], [8])
        self.assertTrue(report["warnings"])

    def test_timing_and_signal_mismatches(self):
        pcm = self.encode([60] * 10)
        for bad in [(48, 54, 25, 10), (96, 54, 24, 10), (96, 54, 25, 9)]:
            with self.subTest(params=bad), self.assertRaises(ValueError):
                inspect_movie(self.movie, *bad, [])
        wavfile.write(self.mix, 48000, np.roll(pcm, 1920, axis=0))
        with self.assertRaisesRegex(ValueError, "音画同步"):
            inspect_movie(self.movie, 96, 54, 25, 10, [])
        wavfile.write(self.mix, 48000, pcm[:-1])
        with self.assertRaisesRegex(ValueError, "时长"):
            inspect_movie(self.movie, 96, 54, 25, 10, [])

    def test_reject_wrong_audio_format(self):
        for options in [("-ac", "1"), ("-ar", "44100"), ("-an",)]:
            with self.subTest(options=options):
                self.encode([60] * 3, audio_options=options)
                with self.assertRaises(ValueError):
                    inspect_movie(self.movie, 96, 54, 25, 3, [])

"""Verify genuine frame input and the absence of synthetic fallback images."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/city-promo-film/scripts"))
from export import export
from project import init
from render import Renderer
from timeline import read, validate, write


class FilmSources(unittest.TestCase):
    def setUp(self):
        work = ROOT / ".work"
        work.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "film"
        self.version = init(self.root, None, None, True)
        self.cfg = read(self.version / "project.json")

    def test_missing_media_is_not_replaced(self):
        self.assertEqual(
            [s["id"] for s in self.cfg["shots"] if "clip" in s], ["root", "shrimp"]
        )
        with self.assertRaises(FileNotFoundError):
            export(self.root, "preview")
        shot = self.cfg["shots"][0]
        for path in ("media/test.svg", "../external.jpg", "media/../../other.png"):
            shot["image"] = path
            with self.assertRaises(ValueError):
                validate(self.cfg, self.version)
        shot.pop("image")
        shot["scene"] = "lake"
        with self.assertRaises(ValueError):
            validate(self.cfg, self.version)

    def test_clip_offset_and_frame_rate(self):
        cfg = self.cfg
        cfg["shots"] = []
        for k, level in enumerate((30, 90, 165)):
            Image.new("RGB", (320, 180), (level,) * 3).save(
                self.version / "media" / f"{k}.png"
            )
            cfg["shots"].append(
                {"id": str(k), "frames": 3, "image": f"media/{k}.png", "blend": 0}
            )
        write(self.version / "project.json", cfg)
        base = export(self.root, "preview", width=320)
        (self.version / "media/source.mp4").write_bytes(
            (base / "film-180p.mp4").read_bytes()
        )
        cfg["shots"] = [
            {"id": "boat", "clip": "media/source.mp4", "offset": 2, "frames": 5}
        ]
        shots = validate(cfg, self.version)
        values = [
            float(img.mean())
            for img in Renderer(self.version, cfg, shots, 320).frames()
        ]
        np.testing.assert_allclose(values, [30, 90, 90, 90, 165], atol=4)
        cfg["fps"] = 24
        with self.assertRaises(ValueError):
            Renderer(self.version, cfg, shots, 320).clean(0, 0)

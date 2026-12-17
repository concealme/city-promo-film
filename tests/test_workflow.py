"""End-to-end reviews, shot selection and recovery using disposable media."""

import csv
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image, ImageFont
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "city-promo-film" / "scripts"))

import export
import project
import render
import storyboard
import timeline


def pixels(path):
    with Image.open(path) as image:
        return np.array(image)


def save_plate(version, key, level):
    Image.new("RGB", (320, 180), (level,) * 3).save(version / "media" / f"{key}.png")


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        work = ROOT / ".work"
        work.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "泉州 试片"
        self.base = project.init(self.root, "泉州", "声入泉州")
        try:
            render.font_path()
        except ValueError:
            # Keep the geometry and compositing tests portable on bare CI hosts.
            font = self.root / "test-font.ttf"
            font.write_bytes(ImageFont.load_default(size=18).font_bytes)
            env = patch.dict(os.environ, {"CITY_PROMO_FONT": str(font)})
            env.start()
            self.addCleanup(env.stop)

    def run_export(self, mode, **kwargs):
        with redirect_stdout(io.StringIO()):
            return export.export(self.root, mode, **kwargs)

    def fixture(self):
        config = timeline.read(self.base / "project.json")
        config["shots"] = []
        for name, value, frames, caption in [
            ("A", 30, 5, "钟"),
            ("B", 80, 4, "石桥"),
            ("C", 140, 5, "石桥"),
            ("D", 210, 5, "声入泉州"),
        ]:
            config["shots"].append(
                {
                    "id": name,
                    "frames": frames,
                    "image": f"media/{name}.png",
                    "caption": caption,
                }
            )
            save_plate(self.base, name, value)
        config["shots"][1]["sounds"] = [{"type": "bell", "frame": 1}]
        config["shots"][3].update(caption_in=2, dark=True)
        timeline.write(self.base / "project.json", config)
        return config, timeline.validate(config, self.base)

    def test_plan_without_plates_and_stale_approval(self):
        with self.assertRaises(FileExistsError):
            project.init(self.root, "无锡", "新片")
        plan = self.run_export("plan")
        timeline_data = timeline.read(plan / "timeline.json")
        self.assertEqual(timeline_data["captions"][-1]["text"], "茶汤")
        self.assertIn("声入泉州", (plan / "plan.md").read_text(encoding="utf-8"))
        self.assertIn("泉州", (plan / "plan.md").read_text(encoding="utf-8"))
        with self.assertRaises(FileNotFoundError):
            self.run_export("preview", width=320)
        project.approve(self.base, plan.name)
        record = timeline.read(self.base / "reviews.json")[plan.name]
        self.assertEqual(record["shots"], [s["id"] for s in timeline_data["shots"]])
        # Approvals are tied to the exact plates used when the plan was made.
        save_plate(self.base, "01", 90)
        with self.assertRaises(ValueError):
            project.approve(self.base, plan.name)
        output = io.StringIO()
        with redirect_stdout(output):
            project.status(self.root)
        self.assertIn("旧稿", output.getvalue())
        self.assertEqual(project.resolve(self.root), self.base)

    def test_adjacent_and_discontinuous_takes(self):
        cfg, shots = self.fixture()
        for request in ("B,B", "B,X"):
            with self.assertRaises(ValueError):
                timeline.select(shots, request)
        # Request order must not reorder takes. Only the inner cut can dissolve.
        adjacent = timeline.select(shots, "C,B")
        self.assertEqual(timeline.segments(adjacent), [(5, 14)])
        frames = list(render.Renderer(self.base, cfg, adjacent, 320).frames())
        self.assertEqual(
            [int(frame[0, 0, 0]) for frame in frames], [80] * 4 + [100, 120] + [140] * 3
        )
        self.assertEqual(len(timeline.cues(adjacent)), 1)
        self.assertIn("00:00:00,000 --> 00:00:00,360\n石桥", timeline.srt(adjacent, 25))
        separate = timeline.select(shots, "B,D")
        self.assertEqual(timeline.segments(separate), [(5, 9), (14, 19)])
        frames = list(render.Renderer(self.base, cfg, separate, 320).frames())
        self.assertEqual(
            [int(frame[0, 0, 0]) for frame in frames], [80] * 4 + [210] * 5
        )
        self.assertTrue(np.all(frames[5] == 210))
        self.assertLess(frames[6].min(), 210)
        self.assertIn(
            "00:00:00,240 --> 00:00:00,360\n声入泉州", timeline.srt(separate, 25)
        )

    def test_reel_decodes_with_matching_stems_and_trimmed_audio(self):
        self.fixture()
        full = self.run_export("preview", width=320)
        reel = self.run_export("reel", requested="B,D", width=320)
        report = timeline.read(reel / "film-180p.json")
        self.assertEqual((report["frames"], report["audio_samples"]), (9, 17280))
        reader = cv2.VideoCapture(str(reel / "film-180p.mp4"))
        try:
            levels = []
            while True:
                ok, frame = reader.read()
                if not ok:
                    break
                levels.append(frame[:20, :, :].mean())
        finally:
            reader.release()
        np.testing.assert_allclose(levels, [80] * 4 + [210] * 5, atol=5)
        rate, mix = wavfile.read(reel / "mix.wav")
        self.assertEqual(rate, 48000)
        music, fx = [
            wavfile.read(reel / name)[1] for name in ("music.wav", "foley.wav")
        ]
        np.testing.assert_array_equal(mix, music.astype(np.int32) + fx)
        source = wavfile.read(full / "mix.wav")[1]
        # Compare only the interior. The first and last 12 ms fade at each splice.
        step = rate // 25
        for start, length, target in [(5, 4, 0), (14, 5, 4)]:
            a, b = start * step, target * step
            np.testing.assert_array_equal(
                mix[b + 600 : b + length * step - 600],
                source[a + 600 : a + length * step - 600],
            )
        with (reel / "edits.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(
            [row[:4] for row in rows[1:]], [["B", "5", "0", "4"], ["D", "14", "4", "9"]]
        )

    def test_fork_edit_affects_only_take_and_its_outgoing_blend(self):
        cfg, shots = self.fixture()
        original = self.run_export("preview", width=320)
        project.approve(self.base, original.name)
        child = project.fork(self.root, self.base.name)
        self.assertEqual(timeline.read(child / "parent.json")["base"], self.base.name)
        self.assertEqual(project.resolve(self.root), child)
        self.assertEqual(project.resolve(self.root, self.base.name), self.base)
        self.assertFalse((child / "reviews.json").exists())
        self.assertFalse(project.runs(child))
        save_plate(child, "B", 20)
        self.assertFalse(
            np.array_equal(
                pixels(self.base / "media/B.png"), pixels(child / "media/B.png")
            )
        )
        old = render.Renderer(self.base, cfg, shots, 320).frames()
        new = render.Renderer(child, cfg, shots, 320).frames()
        changes = [
            i
            for i, (left, right) in enumerate(zip(old, new))
            if not np.array_equal(left, right)
        ]
        self.assertEqual(changes, list(range(5, 11)))
        revised = self.run_export("preview", width=320)
        self.assertEqual(
            (original / "mix.wav").read_bytes(), (revised / "mix.wav").read_bytes()
        )
        self.assertNotEqual(
            timeline.read(original / "run.json")["signature"],
            timeline.read(revised / "run.json")["signature"],
        )
        save_plate(child, "B", 22)
        with self.assertRaises(ValueError):
            project.approve(child, revised.name)

    def test_board_replace_one_cell_and_export_cover(self):
        self.fixture()
        run = self.run_export("board", width=320)
        self.assertFalse(list(run.glob("*.mp4")))
        self.assertTrue(np.all(pixels(run / "clean/B.png") == 80))
        self.assertFalse(np.all(pixels(run / "titled/B.png") == 80))
        original = run / "board.png"
        before = pixels(original)
        self.assertEqual(before.shape, (720, 1920, 3))
        target = self.root / "revised.png"
        storyboard.replace_tile(original, run / "titled/D.png", target, 3, 2)
        after = pixels(target)
        changed = np.any(before != after, axis=-1)
        self.assertTrue(changed[:360, 640:1280].any())
        changed[:360, 640:1280] = False
        self.assertFalse(changed.any())
        np.testing.assert_array_equal(before, pixels(original))
        with self.assertRaises(ValueError):
            storyboard.replace_tile(original, run / "titled/A.png", target, 3, 2)
        cover = self.run_export("cover", requested="B,C,D")
        self.assertEqual(pixels(cover / "cover.png").shape, (2048, 1536, 3))
        self.assertEqual(pixels(cover / "portrait.jpg").shape, (1286, 1536, 3))
        self.assertFalse(list(cover.glob("*.mp4")))

    def test_resume_does_not_touch_existing_files_or_completed_outputs(self):
        self.fixture()
        earlier = self.run_export("reel", requested="B,D", width=320)
        history = {f: f.read_bytes() for f in earlier.iterdir() if f.is_file()}
        with (
            patch.object(export, "movie", side_effect=RuntimeError("interrupted")),
            self.assertRaises(RuntimeError),
        ):
            self.run_export("reel", requested="B,D", width=320)
        interrupted = self.base / "outputs/reel-002"
        self.assertFalse((interrupted / "run.json").exists())
        notes = interrupted / "edits.csv"
        with notes.open("a", encoding="utf-8") as file:
            file.write("补充修改意见\n")
        partial = interrupted / "film-180p.part.mp4"
        partial.write_bytes(b"unfinished")
        preserved = {
            f: (f.stat().st_mtime_ns, f.read_bytes())
            for f in (notes, partial, interrupted / "mix.wav")
        }
        with self.assertRaises(ValueError):
            self.run_export("reel", requested="B", width=320, resume=interrupted.name)
        resumed = self.run_export(
            "reel", requested="B,D", width=320, resume=interrupted.name
        )
        self.assertEqual(interrupted, resumed)
        self.assertTrue((resumed / "run.json").is_file())
        self.assertTrue((resumed / "film-180p.mp4").is_file())
        for path, snapshot in preserved.items():
            self.assertEqual((path.stat().st_mtime_ns, path.read_bytes()), snapshot)
        for path, content in history.items():
            self.assertEqual(path.read_bytes(), content)
        with self.assertRaises(ValueError):
            self.run_export("reel", requested="B,D", width=320, resume=interrupted.name)

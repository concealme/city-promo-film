"""Editorial regression based on the public case description, without photographs."""

import copy
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "city-promo-film" / "scripts"))
from audio import synthesize
from timeline import cues, segments, select, srt, validate


def fixture():
    captions = [
        "黄浦江",
        "九曲桥",
        "豫园",
        "小笼包",
        "生煎",
        "黄鱼面",
        "蟹",
        "蟹",
        "月饼",
        "月饼",
        "蝴蝶酥",
        "盘扣",
        "量衣",
        "石库门",
        "武康大楼",
        "陆家嘴",
        "黑胶",
        "一杯上海",
    ]
    lengths = [30, 37, 33, 34, 33, 34, 19, 20, 18, 22, 28, 27, 55, 45, 55, 70, 50, 100]
    shots = [
        {"id": f"{i:02d}", "caption": text, "frames": n, "image": f"media/{i}.jpg"}
        for i, (n, text) in enumerate(zip(lengths, captions), 1)
    ]
    shots[14]["y"] = 0.272
    shots[-1].update(
        caption_in=43, fade=10, sounds=[{"type": "drop", "frame": 15, "duck": 1}]
    )
    return {"city": "上海", "title": "一杯上海", "fps": 25, "shots": shots}


class Shanghai(unittest.TestCase):
    def test_retimed_shots(self):
        data = fixture()
        shots = validate(data, ROOT)
        self.assertEqual((len(shots), shots[-1].end, len(cues(shots))), (18, 710, 16))
        self.assertEqual(shots[-1].start + 15, 625)
        self.assertIn("00:00:26,120 --> 00:00:28,400", srt(shots, 25))
        self.assertEqual(cues(shots)[12]["y"], 0.272)
        reel = select(shots, "02,16,17")
        self.assertEqual(segments(reel), [(30, 67), (490, 610)])
        self.assertEqual(sum(s.end - s.start for s in reel), 157)
        self.assertIn("00:00:04,280 --> 00:00:06,280", srt(reel, 25))

    def test_picture_only_revision(self):
        original = fixture()
        updated = copy.deepcopy(original)
        for i, kind in [(1, "ripple"), (15, "meteor"), (16, "spin")]:
            updated["shots"][i]["effects"] = [{"type": kind}]
        for a, b in zip(synthesize(original), synthesize(updated)):
            np.testing.assert_array_equal(a, b)
        updated["shots"].pop(2)
        version = validate(updated, ROOT)
        self.assertEqual(version[-1].start + 15, 592)
        self.assertEqual(version[2].key, "04")

"""Frame-based timeline shared by picture, captions, sound and cut lists."""

import json
import re
from dataclasses import dataclass
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    Path(path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def source(row):
    return row["clip"] if "clip" in row else row["image"]


def media_path(version, image):
    path = Path(image)
    if (
        path.is_absolute()
        or ".." in path.parts
        or not path.parts
        or path.parts[0] != "media"
    ):
        raise ValueError(f"素材必须位于本版 media/ 内 {image}")
    probe = version
    for part in path.parts:
        probe = probe / part
        if probe.is_symlink():
            raise ValueError(f"不支持符号链接 {image}")
    if path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov"):
        raise ValueError(f"不支持的素材 {image}")
    return probe


@dataclass(frozen=True)
class Shot:
    data: dict
    start: int
    end: int
    index: int

    @property
    def key(self):
        return self.data["id"]

    @property
    def still(self):
        return self.data.get(
            "still", (self.data.get("caption_in", 0) + self.end - self.start) // 2
        )

    @property
    def blend(self):
        return self.data.get("blend", min(2, self.data["frames"])) if self.index else 0


def profile_score(a, b):
    """Fixed x positions, tolerance of eight percentage points of frame height."""
    return sum(abs(y - z) <= 8 for y, z in zip(a, b)) / 9


def validate(config, version):
    from audio import validate_audio
    from motion import EFFECTS
    from transition import settings

    if any(
        not isinstance(config.get(k), str) or not config[k].strip()
        for k in ("city", "title")
    ):
        raise ValueError("city 和 title 必须填写")
    if type(config.get("fps")) is not int or not 1 <= config["fps"] <= 120:
        raise ValueError("fps 应为 1 到 120 的整数")
    if type(config.get("seed", 0)) is not int or not 0 <= config.get("seed", 0) < 2**32:
        raise ValueError("seed 必须是非负 32 位整数")
    if not isinstance(config.get("shots"), list) or not config["shots"]:
        raise ValueError("shots 不可为空")
    ids = set()
    shots = []
    pos = 0
    for i, row in enumerate(config["shots"]):
        key = row.get("id", "")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", key) or key.lower() in ids:
            raise ValueError(f"无效或重复的镜头 id {key}")
        ids.add(key.lower())
        n = row["frames"]
        if type(n) is not int or n <= 0:
            raise ValueError(f"{key} 帧数必须为正整数")
        settings(config, row)
        shot = Shot(row, pos, pos + n, i)
        if type(shot.blend) is not int or not 0 <= shot.blend <= n:
            raise ValueError(f"{key} 过渡帧数越界")
        if any(
            type(v) is not int or not 0 <= v < n
            for v in [row.get("caption_in", 0), shot.still]
        ):
            raise ValueError(f"{key} 字幕或静帧时间越界")
        if (
            type(row.get("fade", 3)) is not int
            or row.get("fade", 3) < 1
            or not 0.06 <= row.get("y", 0.26) <= 0.94
        ):
            raise ValueError(f"{key} 字幕参数错误")
        if not isinstance(row.get("caption", ""), str) or "\n" in row.get(
            "caption", ""
        ):
            raise ValueError(f"{key} 请使用单行文字")
        if ("clip" in row) == ("image" in row) or "scene" in row:
            raise ValueError(f"{key} 需要写实底图 image 或真实动态素材 clip，二选一")
        path = media_path(version, source(row))
        if (path.suffix.lower() in (".mp4", ".mov")) != ("clip" in row):
            raise ValueError(f"{key} 素材类型与扩展名不匹配")
        if type(row.get("offset", 0)) is not int or row.get("offset", 0) < 0:
            raise ValueError(f"{key} 视频入点需要非负整数帧")
        for effect in row.get("effects", []):
            if effect["type"] not in EFFECTS:
                raise ValueError(f"{key} 未知动效 {effect['type']}")
            x, y, w, h = effect.get("region", [0, 0, 1, 1])
            if not (
                x >= 0
                and y >= 0
                and w > 0
                and h > 0
                and x + w <= 1.000001
                and y + h <= 1.000001
            ):
                raise ValueError(f"{key} 动效区域越界")
        if row.get("ink", "auto") not in ("white", "black", "gold", "auto"):
            raise ValueError(f"{key} 字色需为 white、black、gold 或 auto")
        zoom, shift = row.get("framing", [1, 0])
        if not 1 <= zoom <= 3 or not 1 - zoom - 1e-6 <= shift <= 0.45:
            raise ValueError(f"{key} 取景参数越界")
        if "flat" in row and not 0.15 <= row["flat"] <= 0.65:
            raise ValueError(f"{key} 纯色区越界")
        if "profile" in row or (i and "profile" in shots[-1].data):
            profile = row.get("profile", [])
            if len(profile) != 9 or not all(
                type(v) in (int, float) and 0 <= v <= 100 for v in profile
            ):
                raise ValueError(f"{key} 请给出九点轮廓")
            if i and (
                "profile" not in shots[-1].data
                or profile_score(shots[-1].data["profile"], profile) < 0.6
            ):
                raise ValueError(f"{key} 与前镜轮廓匹配不足 60% 或缺少轮廓")
            if (
                not row.get("caption", "").strip()
                or row.get("y", 0.26) + 0.04 >= min(profile) / 100
            ):
                raise ValueError(f"{key} 物名需位于上方留白")
            if "image" in row and not any(
                e["type"] not in ("none", "steam") and e.get("strength", 1) > 0
                for e in row.get("effects", [])
            ):
                raise ValueError(f"{key} 缺少主体运动")
        shots.append(shot)
        pos += n
    validate_audio(config)
    return shots


def select(shots, requested):
    if not requested:
        return shots
    keys = requested.split(",")
    picked = [s for s in shots if s.key in keys]
    if len(keys) != len(picked):
        raise ValueError(f"镜号重复或不存在 {requested}")
    return picked


def segments(shots):
    """Merge only physically adjacent selections, so cuts keep their handles."""
    runs = []
    for shot in shots:
        if runs and runs[-1][1] == shot.start:
            runs[-1] = (runs[-1][0], shot.end)
        else:
            runs.append((shot.start, shot.end))
    return runs


def cues(shots):
    out = []
    offset = 0
    last = -1
    for s in shots:
        row = s.data
        text = row.get("caption", "").strip()
        begin = offset + row.get("caption_in", 0)
        stop = offset + row["frames"]
        y = row.get("y", 0.26)
        ink = row.get("ink", "black" if row.get("dark") else "auto")
        if text:
            if (
                out
                and last == s.start
                and out[-1]["text"] == text
                and out[-1]["end"] == begin
                and out[-1]["y"] == y
                and out[-1]["ink"] == ink
            ):
                out[-1]["end"] = stop
            else:
                out.append(
                    {
                        "start": begin,
                        "end": stop,
                        "text": text,
                        "y": y,
                        "ink": ink,
                        "fade": row.get("fade", 3),
                    }
                )
        last = s.end
        offset = stop
    return out


def stamp(frame, fps):
    seconds, ms = divmod(round(frame * 1000 / fps), 1000)
    minutes, s = divmod(seconds, 60)
    h, m = divmod(minutes, 60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def srt(shots, fps):
    return "".join(
        f"{i}\n{stamp(c['start'], fps)} --> {stamp(c['end'], fps)}\n{c['text']}\n\n"
        for i, c in enumerate(cues(shots), 1)
    )

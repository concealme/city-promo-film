"""Compose stationary plates, motion, titles and synchronized audio."""

import hashlib
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from scipy.io import wavfile

from audio import RATE, synthesize
from motion import apply
from timeline import cues, media_path, segments
from transition import apply_zoom, settings


def font_path():
    explicit = os.getenv("CITY_PROMO_FONT")
    filename = "南西初夏宋-简繁.ttf"
    dirs = [
        Path.home() / "Downloads" / "南西初夏宋free" / "南西初夏宋",
        Path.home() / "Library/Fonts",
        Path("/Library/Fonts"),
        Path.home() / ".local/share/fonts",
        Path("C:/Windows/Fonts"),
    ]
    for path in [Path(explicit)] if explicit else [d / filename for d in dirs]:
        if path.is_file():
            return str(path)
    raise ValueError("缺少南西初夏宋-简繁，请用 CITY_PROMO_FONT 指定本机字体文件")


# Colors in OpenCV BGR order. Evaluate WCAG relative luminance in linear light.
INK = {"white": (255, 255, 255), "gold": (158, 211, 236), "black": (0, 0, 0)}


def choose_ink(patch, requested="auto"):
    def luminance(bgr):
        v = np.asarray(bgr, dtype=float) / 255
        v = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
        return float(v @ [0.0722, 0.7152, 0.2126])

    bg = luminance(np.median(patch[::4, ::4], axis=(0, 1)))

    def contrast(name):
        a, b = sorted([luminance(INK[name]), bg])
        return (b + 0.05) / (a + 0.05)

    if requested != "auto" and contrast(requested) >= 4.5:
        return requested
    if contrast("gold") >= 7:
        return "gold"
    return max(("white", "black"), key=contrast)


@lru_cache(maxsize=48)
def label_mask(font, height, text):
    size = round(0.066 * height)
    face = ImageFont.truetype(
        font, size * 3, index=3 if font.endswith("/Songti.ttc") else 0
    )
    box = face.getbbox(text)
    space = round(size * 3 * 0.16)
    w, h = box[2] - box[0] + 12 + (len(text) - 1) * space, box[3] - box[1] + 12
    if w > height * 4.9 or h > height * 0.33:
        raise ValueError(f"请精简字幕 {text}")
    mask = Image.new("L", (w, h))
    draw = ImageDraw.Draw(mask)
    for i, ch in enumerate(text):
        x = round(face.getlength(text[:i])) + space * i
        draw.text((6 - box[0] + x, 6 - box[1]), ch, font=face, fill=255)
    small = mask.resize((max(1, w // 3), max(1, h // 3)), Image.Resampling.LANCZOS)
    alpha = np.asarray(small, dtype=np.float32) / 255
    return alpha[:, :, None]


def letter(image, cue, frame):
    if not cue:
        return image
    h, w = image.shape[:2]
    weight = min(1, (frame - cue["start"] + 1) / cue["fade"])
    if cue.get("fade_out", True):
        weight = min(weight, (cue["end"] - frame) / cue["fade"])
    alpha = label_mask(font_path(), h, cue["text"]) * weight
    ah, aw = alpha.shape[:2]
    x, y = (w - aw) // 2, round(h * cue["y"] - ah / 2)
    if x < 0 or y < 0 or y + ah > h:
        raise ValueError("字幕超出画面，请调整位置或缩短文字")
    patch = image[y : y + ah, x : x + aw]
    if "_locked" not in cue:
        cue["_locked"] = choose_ink(patch, cue.get("ink", "auto"))
    ink = INK[cue["_locked"]]
    patch[:] = patch * (1 - alpha) + alpha * ink
    return image


class Renderer:
    def __init__(self, version, config, shots, width):
        if width % 32 or not 320 <= width <= 3840:
            raise ValueError("宽度请用 320 至 3840 之间的 32 的倍数")
        self.w, self.h = width, width * 9 // 16
        self.cfg, self.version, self.shots = config, version, shots
        self.zoom = [settings(config, s.data) for s in shots]
        self.captions = cues(shots)
        if self.captions:
            self.captions[-1]["fade_out"] = self.captions[-1]["end"] != sum(
                s.data["frames"] for s in shots
            )
        self.plate = lru_cache(maxsize=2)(self._plate)

    def _plate(self, index):
        shot = self.shots[index]
        path = media_path(self.version, shot.data["image"])
        with Image.open(path) as src:
            original = ImageOps.exif_transpose(src).convert("RGB")
            still = ImageOps.fit(
                original, (self.w, self.h), method=Image.Resampling.LANCZOS
            )
        return self.compose(
            cv2.cvtColor(np.asarray(still), cv2.COLOR_RGB2BGR), shot.data
        )

    def compose(self, img, row):
        # Reframe the plate once, never animate the camera. Feather only in empty space.
        zoom, shift = row.get("framing", [1, 0])
        if zoom != 1 or shift:
            mat = np.float32(
                [[zoom, 0, (1 - zoom) * self.w / 2], [0, zoom, shift * self.h]]
            )
            img = cv2.warpAffine(
                img,
                mat,
                (self.w, self.h),
                flags=cv2.INTER_CUBIC,
                borderMode=cv2.BORDER_REPLICATE,
            )
        if row.get("flat"):
            stop = round(self.h * row["flat"])
            begin = round(self.h * (row["flat"] - 0.07))
            field = np.median(img[stop - 3 : stop, ::8], axis=(0, 1))
            img[:begin] = field
            t = np.linspace(0, 1, stop - begin, dtype=np.float32)[:, None, None]
            t = t * t * (3 - 2 * t)
            img[begin:stop] = img[begin:stop] * t + field * (1 - t)
        return img

    def _footage(self, i, frame):
        row = self.shots[i].data
        if getattr(self, "_current", None) != i:
            if hasattr(self, "_capture"):
                self._capture.release()
            path = media_path(self.version, row["clip"])
            cap = cv2.VideoCapture(str(path))
            if (
                not cap.isOpened()
                or abs(cap.get(cv2.CAP_PROP_FPS) - self.cfg["fps"]) > 0.001
            ):
                cap.release()
                raise ValueError(
                    f"{path.name} 无法解码或与项目帧率不一致，请先转成同帧率的恒定帧率视频"
                )
            self._current = i
            self._capture = cap
        cap = self._capture
        source_frame = row.get("offset", 0) + frame
        if round(cap.get(cv2.CAP_PROP_POS_FRAMES)) != source_frame and not cap.set(
            cv2.CAP_PROP_POS_FRAMES, source_frame
        ):
            raise ValueError(f"{row['id']} 无法定位原始画面")
        ok, img = cap.read()
        if not ok:
            raise ValueError(f"{row['id']} 源视频不足或无法解码第 {source_frame} 帧")
        h, w = img.shape[:2]
        cw, ch = min(w, round(h * 16 / 9)), min(h, round(w * 9 / 16))
        x, y = (w - cw) // 2, (h - ch) // 2
        return cv2.resize(
            img[y : y + ch, x : x + cw],
            (self.w, self.h),
            interpolation=cv2.INTER_AREA if cw >= self.w else cv2.INTER_CUBIC,
        )

    def clean(self, i, frame):
        shot = self.shots[i]
        fps = self.cfg["fps"]
        img = (
            self.compose(self._footage(i, frame), shot.data)
            if "clip" in shot.data
            else self.plate(i).copy()
        )
        raw = f"{self.cfg.get('seed', 0)}:{shot.key}".encode()
        seed = int.from_bytes(hashlib.sha256(raw).digest()[:4], "big")
        for n, fx in enumerate(shot.data.get("effects", [])):
            img = apply(
                img, fx, frame / fps, shot.data["frames"] / fps, (seed + n) % 2**32
            )
        return apply_zoom(img, self.zoom[i], frame)

    def caption(self, img, frame):
        cue = next((c for c in self.captions if c["start"] <= frame < c["end"]), None)
        return letter(img, cue, frame)

    def frames(self):
        pos = 0
        for i, shot in enumerate(self.shots):
            previous = self.shots[i - 1]
            count = shot.blend if i and previous.end == shot.start else 0
            old = self.clean(i - 1, previous.data["frames"] - 1) if count else None
            for local in range(shot.data["frames"]):
                img = self.clean(i, local)
                if local < count:
                    a = (local + 1) / (count + 1)
                    img = cv2.addWeighted(old, 1 - a, img, a, 0)
                yield self.caption(img, pos)
                pos += 1


def tracks(cfg, shots, out):
    fps = cfg["fps"]
    pieces = segments(shots)
    total = sum(b - a for a, b in pieces)

    def cut(source):
        data = np.zeros((round(total * RATE / fps), 2), np.float32)
        cursor = 0
        for start, end in pieces:
            left = round(start * RATE / fps)
            lo = round(cursor * RATE / fps)
            cursor += end - start
            hi = round(cursor * RATE / fps)
            seg = source[left : left + hi - lo]
            data[lo : lo + len(seg)] = seg
            if start or end != sum(item["frames"] for item in cfg["shots"]):
                n = min((hi - lo) // 2, int(0.012 * RATE))
                fade = np.linspace(0, 1, n)[:, None]
                data[lo : lo + n] *= fade
                data[hi - n : hi] *= fade[::-1]
        return np.rint(np.clip(data, -1, 1) * 32767).astype(np.int16)

    music, foley = map(cut, synthesize(cfg))
    mix = np.clip(music.astype(np.int32) + foley, -32768, 32767).astype(np.int16)
    for key, pcm in [("music", music), ("foley", foley), ("mix", mix)]:
        wavfile.write(out / (key + ".wav"), RATE, pcm)


def movie(renderer, out, name):
    target = out / (name + ".mp4")
    partial = out / (name + ".part.mp4")
    i = 1
    while partial.exists():
        partial = out / f"{name}.part-{i}.mp4"
        i += 1
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-nostdin",
        "-f",
        "rawvideo",
        "-s",
        f"{renderer.w}x{renderer.h}",
        "-pix_fmt",
        "bgr24",
        "-framerate",
        str(renderer.cfg["fps"]),
        "-i",
        "pipe:0",
        "-i",
        str(out / "mix.wav"),
        "-vf",
        "scale=out_color_matrix=bt709",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-preset",
        "veryfast",
        "-threads",
        "4",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:a",
        "aac",
        "-b:a",
        "256k",
        "-movflags",
        "+faststart",
        str(partial),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for img in renderer.frames():
            proc.stdin.write(memoryview(np.ascontiguousarray(img)))
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("FFmpeg 编码失败")
    partial.rename(target)
    return target

"""Decode an exported film and compare the soundtrack with its source mix."""

import math
import re
import subprocess
import wave
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

from audio import RATE


def _inspect_frames(path, width, height, fps, expected, cuts):
    reader = cv2.VideoCapture(str(path))
    black, still, jumps = [], [], []
    # An incoming dissolve can span several frames beyond its cut.
    handles = {cut + delta for cut in cuts for delta in range(4)}
    count = 0
    prev = None
    try:
        if not reader.isOpened():
            raise ValueError("无法打开视频")
        rate = reader.get(cv2.CAP_PROP_FPS)
        if not math.isclose(rate, fps, abs_tol=0.001):
            raise ValueError(f"实际帧率 {rate} 与预期 {fps} 不符")
        while True:
            ok, frame = reader.read()
            if not ok:
                break
            if frame.shape[:2] != (height, width):
                raise ValueError(f"第 {count} 帧画幅与预期 {width}×{height} 不符")
            step = max(1, width // 320)
            small = cv2.resize(
                frame, (width // step, height // step), interpolation=cv2.INTER_AREA
            )
            if np.count_nonzero(small > 7) < 0.001 * small.size:
                black.append(count)
            if prev is not None:
                if np.array_equal(small, prev):
                    still.append(count)
                elif count not in handles and cv2.absdiff(small, prev).mean() > 38:
                    jumps.append(count)
            prev = small
            count += 1
    finally:
        reader.release()
    if count != expected:
        raise ValueError(f"解码得到 {count} 帧，预期 {expected} 帧")
    warnings = []
    for kind, indices in [
        ("疑似黑帧", black),
        ("缩略图重复", still),
        ("切点外跳变", jumps),
    ]:
        if indices:
            warnings.append(
                f"{kind} {len(indices)} 帧，请复核，首处为第 {indices[0]} 帧（从 0 计）"
            )
    return {
        "frames": count,
        "width": width,
        "height": height,
        "fps": rate,
        "seconds": count / rate,
        "black_frames": black,
        "identical_frames": still,
        "unexpected_jumps": jumps,
        "warnings": warnings,
    }


def _reference(path, samples):
    try:
        with wave.open(str(path), "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (
                2,
                2,
                RATE,
            ):
                raise ValueError("mix.wav 需要 48 kHz 双声道 16 位 PCM")
            if wav.getnframes() != samples:
                raise ValueError("mix.wav 时长与时间线不符")
            data = wav.readframes(samples)
    except (OSError, EOFError, wave.Error) as exc:
        raise ValueError(f"读取 mix.wav 失败 {exc}") from exc
    if len(data) != samples * 4:
        raise ValueError("mix.wav 音轨不完整")
    return np.frombuffer(data, dtype="<i2").reshape(-1, 2).astype(np.float32) / 32768


def _inspect_audio(path, samples):
    reference = _reference(path.with_name("mix.wav"), samples)
    # Preserve stream format, and reflect timestamp offsets in the decoded PCM.
    args = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-xerror",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-af",
        "aresample=async=1:first_pts=0",
        "-t",
        str(samples / RATE + 0.125),
        "-c:a",
        "pcm_f32le",
        "-f",
        "f32le",
        "pipe:1",
    ]
    result = subprocess.run(args, capture_output=True, check=False)
    log = result.stderr.decode("utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"FFmpeg 音频解码失败 {log[-350:]}")
    source = log.partition("Stream mapping:")[0]
    if not re.search(r"Stream #0:[^\n]*Video: h264\b", source):
        raise ValueError("需要 H.264 视频流")
    stream = re.search(r"Stream #0:[^\n]*Audio: ([^\n]+)", source)
    if not stream or not re.search(r"^aac\b.*?, 48000 Hz, stereo,", stream[1]):
        raise ValueError("需要 48 kHz 双声道 AAC 音轨")
    decoded = np.frombuffer(result.stdout, dtype="<f4").reshape(-1, 2)
    padding = len(decoded) - samples
    # The last AAC-LC packet can carry padding up to the next 1024 samples.
    if not 0 <= padding < 1024:
        raise ValueError(f"AAC 音轨时长不符，实际 {len(decoded)} 采样，预期 {samples}")
    peak = float(np.max(np.abs(decoded)))
    if not 0 <= peak < 1:
        raise ValueError(f"解码音轨超出安全峰值 {peak}")
    # Compare the low band at *zero* lag. AAC loses high-frequency detail.
    n = (samples // 4) * 4
    original = reference[:n].reshape(-1, 4, 2).mean(axis=1)
    actual = decoded[:n].reshape(-1, 4, 2).mean(axis=1)
    rms = float(np.sqrt(np.mean(original**2)))
    error = float(np.sqrt(np.mean((actual - original) ** 2)))
    if error > max(0.0001, rms * 0.35):
        raise ValueError("解码音轨与 mix.wav 波形不符，请检查混音和音画同步")
    return {
        "audio_rate": RATE,
        "channels": 2,
        "audio_samples": samples,
        "aac_padding_samples": padding,
        "audio_peak": peak,
        "audio_rms_error": error,
    }


def inspect_movie(path, width, height, fps, frames, cuts):
    """Raise on invalid media and return zero-based visual review cues."""
    path = Path(path).resolve()
    if not path.is_file() or min(width, height, frames) <= 0 or not 1 <= fps <= 120:
        raise ValueError("请检查视频路径、画幅、帧数和帧率")
    try:
        report = _inspect_frames(path, width, height, fps, frames, cuts)
        report.update(_inspect_audio(path, round(frames * RATE / fps)))
    except (OSError, cv2.error, RuntimeError) as exc:
        raise ValueError(f"无法完成视频检查 {exc}") from exc
    return report

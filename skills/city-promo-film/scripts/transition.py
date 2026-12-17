"""Shot-local lens scale. Caption rasterization always follows the lens pass."""

import cv2


def settings(cfg, row):
    spec = row.get("exit_zoom", cfg.get("exit_zoom", False))
    if spec is False:
        return None
    if not isinstance(spec, dict):
        raise TypeError("exit_zoom 请使用对象或 false")
    percent = spec.get("percent", 1.6)
    seconds = spec.get("seconds", 0.8)
    anchor = spec.get("anchor", [0.5, 535 / 1080])
    if type(percent) not in (int, float) or not 1 <= percent <= 2:
        raise ValueError("镜尾放大幅度需为 1% 至 2%")
    if type(seconds) not in (int, float) or not 0 < seconds <= 60:
        raise ValueError("镜尾放大时长无效")
    if (
        not isinstance(anchor, list)
        or len(anchor) != 2
        or not all(type(v) in (float, int) and 0 <= v <= 1 for v in anchor)
    ):
        raise ValueError("镜尾锚点需为两个 0 到 1 之间的数值")
    length = min(row["frames"], max(2, round(seconds * cfg["fps"])))
    if length < 2:
        return None
    return (row["frames"] - length, length, percent, anchor)


def scale_at(spec, frame):
    if spec is None:
        return 1.0
    start, length, percent, _ = spec
    u = min(1.0, max(0.0, (frame - start) / (length - 1)))
    return 1 + 0.01 * percent * u * u * (3 - 2 * u)


def apply_zoom(image, spec, frame):
    scale = scale_at(spec, frame)
    if scale == 1:
        return image
    h, w = image.shape[:2]
    x, y = spec[3]
    matrix = cv2.getRotationMatrix2D((x * w, y * h), 0, scale)
    return cv2.warpAffine(
        image, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )

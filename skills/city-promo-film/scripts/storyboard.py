"""Review sheets, editable notes and shareable key art from the selected takes."""

import csv
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from render import font_path
from timeline import cues, profile_score, srt, write
from transition import settings


def cell(value):
    # Preserve literal text when opening the edit sheet in spreadsheet software.
    text = str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def plan(cfg, shots, out):
    fps = cfg["fps"]
    total = sum(s.data["frames"] for s in shots)
    write(
        out / "timeline.json",
        {
            "fps": fps,
            "frames": total,
            "shots": [dict(s.data, source_frame=s.start) for s in shots],
            "captions": cues(shots),
        },
    )
    (out / "subtitles.srt").write_text(srt(shots, fps), encoding="utf-8")
    lines = [
        f"# {cfg['title']}",
        cfg["city"] + f" · {total / fps:.2f} 秒 · {fps} fps",
        cfg.get("theme", ""),
    ]
    music = cfg.get("music", {})
    bpm = music.get("bpm", 93.75 if music.get("style") == "jiangnan" else 96)
    if music.get("research"):
        lines.extend([music["research"], f"{bpm} BPM · 每拍 {60 * fps / bpm:.2f} 帧"])
    previous = None
    with (out / "edits.csv").open("w", encoding="utf-8-sig", newline="") as f:
        table = csv.writer(f)
        table.writerow(
            [
                "镜号",
                "原片首帧",
                "片段首帧",
                "片段结束帧(不含)",
                "秒数",
                "字幕",
                "画面",
                "动效",
                "转场",
                "拟音",
                "素材",
                "拟改文字",
                "拟改时长",
                "替换素材",
                "修改意见",
            ]
        )
        cursor = 0
        for shot in shots:
            row = shot.data
            length = row["frames"]
            desc = row.get("visual", "")
            kinds = ", ".join(e["type"] for e in row.get("effects", []))
            events = ", ".join(
                f"{s['type']} +{s.get('frame', 0)}f" for s in row.get("sounds", [])
            )
            trans = row.get("transition", "")
            cap = row.get("caption", "")
            table.writerow(
                map(
                    cell,
                    [
                        shot.key,
                        shot.start,
                        cursor,
                        cursor + length,
                        f"{length / fps:.3f}",
                        cap,
                        desc,
                        kinds,
                        trans,
                        events,
                        row.get("image", row.get("clip")),
                        "",
                        "",
                        "",
                        "",
                    ],
                )
            )
            lines.extend(
                [
                    f"## {shot.key} · {cap}　{cursor / fps:.2f}–{(cursor + length) / fps:.2f} 秒",
                    desc,
                    trans,
                    "　".join(
                        part for part in (kinds, events, row.get("credit", "")) if part
                    ),
                ]
            )
            if row.get("reference"):
                lines.append("[原型资料](" + row["reference"] + ")")
            if "profile" in row:
                lines.append(
                    f"原片第 {shot.start} 帧 · 拍位 {shot.start * bpm / 60 / fps + 1:.2f} · 轮廓高度百分比 {row['profile']}"
                )
                if previous and previous.end == shot.start:
                    lines.append(
                        f"与前镜预设轮廓相符 {profile_score(previous.data['profile'], row['profile']):.0%}"
                    )
            zoom = settings(cfg, row)
            if zoom:
                start, count, percent, _ = zoom
                lines.append(
                    f"镜内第 {start} 至 {start + count - 1} 帧平滑放大至 {100 + percent:g}%，物名保持固定。"
                )
            previous = shot
            cursor += length
    (out / "plan.md").write_text("\n\n".join(lines).strip() + "\n", encoding="utf-8")


def photo(bgr):
    return Image.fromarray(np.ascontiguousarray(bgr[:, :, ::-1]))


def board(renderer, out):
    """Export the undecorated and typeset frame from exactly the same sample."""
    cols = min(3, len(renderer.shots))
    sheet = Image.new(
        "RGB", (cols * 640, 360 * math.ceil(len(renderer.shots) / cols)), (14, 20, 22)
    )
    for folder in ("clean", "titled"):
        (out / folder).mkdir(exist_ok=True)
    cursor = 0
    for i, s in enumerate(renderer.shots):
        frame = renderer.clean(i, s.still)
        photo(frame).save(out / "clean" / (s.key + ".png"))
        titled = photo(renderer.caption(frame, cursor + s.still))
        titled.save(out / "titled" / (s.key + ".png"))
        sheet.paste(
            titled.resize((640, 360), Image.Resampling.LANCZOS),
            ((i % cols) * 640, (i // cols) * 360),
        )
        cursor += s.data["frames"]
    sheet.save(out / "board.png")


def replace_tile(base, take, output, columns, index):
    """Replace one full-bleed 16:9 tile, retaining all surrounding pixels."""
    if Path(output).exists() or Path(output).suffix.lower() != ".png":
        raise ValueError("请指定一个新的 PNG 输出文件")
    with Image.open(base) as src, Image.open(take) as new:
        grid = src.convert("RGB")
        if columns < 1 or grid.width % (columns * 16):
            raise ValueError("底图宽度与列数不匹配")
        w = grid.width // columns
        h = w * 9 // 16
        if (
            grid.height % h
            or new.width * 9 != new.height * 16
            or not 1 <= index <= columns * (grid.height // h)
        ):
            raise ValueError("需要无间距 16:9 分镜总览和有效的格序号")
        row, col = divmod(index - 1, columns)
        grid.paste(
            new.convert("RGB").resize((w, h), Image.Resampling.LANCZOS),
            (col * w, row * h),
        )
        grid.save(output)


def fit_text(draw, center, text, size, max_width, color):
    font = ImageFont.truetype(font_path(), size)
    length = draw.textlength(text, font=font)
    if length > max_width:
        font = ImageFont.truetype(font_path(), max(1, int(size * max_width / length)))
    draw.text(center, text, font=font, fill=color, anchor="mm")


def social(renderer, out):
    """A triptych cover and a two-column shot list, both without burned-in labels."""
    shots = renderer.shots
    dark = "#0c1e20"
    cream = "#f8edd5"
    gold = "#dbb579"
    poster = Image.new("RGB", (1536, 2048), dark)
    ink = ImageDraw.Draw(poster)
    title = renderer.cfg["title"]
    fit_text(ink, (768, 147), title, 134, 1380, cream)
    fit_text(
        ink, (768, 290), renderer.cfg["city"] + "   /   城 市 影 像", 42, 1360, gold
    )
    rows = math.ceil(len(shots) / 2)
    tall = Image.new("RGB", (1536, 270 + rows * 508), dark)
    pen = ImageDraw.Draw(tall)
    fit_text(pen, (768, 118), title + "   ·   分镜手稿", 78, 1390, cream)
    picks = [0, len(shots) // 2, len(shots) - 1]
    for i, shot in enumerate(shots):
        thumb = photo(renderer.clean(i, shot.still))
        for j, k in enumerate(picks):
            if k == i:
                banner = thumb.resize((1536, 864), Image.Resampling.LANCZOS)
                poster.paste(banner.crop((0, 200, 1536, 750)), (0, 382 + j * 558))
        x, y = 48 + 728 * (i % 2), 222 + 508 * (i // 2)
        tall.paste(thumb.resize((704, 396), Image.Resampling.LANCZOS), (x, y))
        fit_text(
            pen,
            (x + 352, y + 441),
            f"{i + 1:02d}   {shot.data.get('caption', '')}   ·   {shot.start / renderer.cfg['fps']:.2f} s",
            33,
            695,
            cream,
        )
    poster.save(out / "cover.png")
    tall.save(out / "portrait.jpg", quality=94)


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description="替换无间距分镜总览的一格，序号从 1 开始")
    for arg in ("base", "take", "output"):
        cli.add_argument(arg)
    cli.add_argument("--columns", type=int, required=True)
    cli.add_argument("--index", type=int, required=True)
    replace_tile(**vars(cli.parse_args()))

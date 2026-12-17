"""Single local entry point. No publishing, model calls or network access."""

import argparse
from itertools import accumulate
from pathlib import Path

from project import resolve, signature
from render import Renderer, movie, tracks
from storyboard import board, plan, social
from timeline import media_path, read, select, source, validate, write

MODES = ("plan", "board", "reel", "preview", "master", "deliver", "cover")


def output_folder(version, mode):
    parent = version / "outputs"
    if parent.is_symlink():
        raise ValueError("输出目录不可为符号链接")
    parent.mkdir(exist_ok=True)
    n = 1
    while True:
        dest = parent / f"{mode}-{n:03d}"
        try:
            dest.mkdir()
            return dest
        except FileExistsError:
            n += 1


def export(root, mode, version=None, requested=None, width=None, resume=None):
    directory = resolve(root, version)
    cfg = read(directory / "project.json")
    all_shots = validate(cfg, directory)
    if mode not in MODES:
        raise ValueError(f"未知操作 {mode}")
    if requested and mode not in ("board", "reel", "plan", "cover"):
        raise ValueError("局部选镜只适用于 board、reel、plan 或 cover")
    if width and mode not in ("board", "reel", "preview"):
        raise ValueError("仅 board、reel 和 preview 可自选宽度")
    shots = select(all_shots, requested)
    if mode != "plan":
        for shot in shots:
            if not media_path(directory, source(shot.data)).is_file():
                raise FileNotFoundError(f"缺少第 {shot.key} 镜底图 {source(shot.data)}")
    size = width or (3840 if mode in ("board", "master", "deliver") else 1920)
    spec = {
        "mode": mode,
        "shots": [s.key for s in shots],
        "signature": signature(directory, cfg),
        "width": size,
    }
    if resume:
        if not resume.startswith(mode + "-") or not resume[len(mode) + 1 :].isdigit():
            raise ValueError("无效的续作编号")
        out = directory / "outputs" / resume
        if (
            out.parent.is_symlink()
            or out.is_symlink()
            or any(p.is_symlink() for p in out.rglob("*"))
        ):
            raise ValueError("不能续写符号链接")
        if (out / "run.json").exists() or read(out / "request.json") != spec:
            raise ValueError("该批次已完成或输入已变化，请另起批次")
    else:
        out = output_folder(directory, mode)
        write(out / "request.json", spec)
    print(out, flush=True)
    if not (out / "plan.done").exists():
        plan(cfg, shots, out)
        (out / "plan.done").touch()
    if mode != "plan" and any("profile" in s.data for s in shots):
        from composition import measure

        results = measure(Renderer(directory, cfg, shots, 960), out)
        for r in results:
            if "review" in r:
                print(r["id"], r["review"])
                if mode in ("master", "deliver"):
                    raise ValueError("请先核对 profiles.json，重新对齐构图")
    if mode in ("board", "deliver") and not (out / "board.done").exists():
        board(Renderer(directory, cfg, shots, size), out)
        (out / "board.done").touch()
    if mode == "cover":
        social(Renderer(directory, cfg, shots, size), out)
    if mode in ("preview", "reel", "master", "deliver"):
        from verify import inspect_movie

        if not (out / "audio.done").exists():
            tracks(cfg, shots, out)
            (out / "audio.done").touch()
        sizes = [1920, 3840] if mode == "deliver" else [size]
        ends = list(accumulate(s.data["frames"] for s in shots))
        for w in sizes:
            renderer = Renderer(directory, cfg, shots, w)
            name = f"film-{renderer.h}p"
            path = out / (name + ".mp4")
            if not path.exists():
                movie(renderer, out, name)
            report = inspect_movie(path, w, renderer.h, cfg["fps"], ends[-1], ends[:-1])
            write(out / (name + ".json"), report)
            for note in report.get("warnings", []):
                print("Review:", note)
    if signature(directory, read(directory / "project.json")) != spec["signature"]:
        raise ValueError("渲染中素材有变化，请新建输出")
    write(out / "run.json", spec)
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("--version", help="v001, v002, ...")
    cli.add_argument("--shots", help="Comma-separated shot IDs in timeline order")
    cli.add_argument("--width", type=int)
    cli.add_argument("--resume", help="Continue an incomplete output, e.g. deliver-001")
    args = cli.parse_args()
    try:
        export(args.root, args.mode, args.version, args.shots, args.width, args.resume)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as err:
        cli.error(str(err))


if __name__ == "__main__":
    main()

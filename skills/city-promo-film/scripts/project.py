"""Create, branch and review immutable output sets within a city project."""

import argparse
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from timeline import media_path, read, source, write

TEMPLATES = Path(__file__).resolve().parents[1] / "assets" / "templates"


def versions(root):
    if not (root / "city-film.json").is_file():
        raise ValueError("请选择已初始化的城市宣传片项目")
    result = sorted(
        p
        for p in root.iterdir()
        if re.fullmatch(r"v[0-9]{3,}", p.name)
        and p.is_dir()
        and not p.is_symlink()
        and (p / "project.json").is_file()
    )
    return sorted(result, key=lambda p: int(p.name[1:]))


def resolve(root, name=None):
    existing = versions(root)
    for path in reversed(existing):
        if not name or path.name == name:
            return path
    raise ValueError(f"找不到版本 {name}")


def signature(version, config):
    digest = hashlib.sha256(
        json.dumps(config, sort_keys=True, ensure_ascii=False).encode()
    )
    for item in sorted({source(s) for s in config["shots"]}):
        path = media_path(version, item)
        digest.update(item.encode())
        if path.is_file():
            with path.open("rb") as src:
                for block in iter(lambda: src.read(262144), b""):
                    digest.update(block)
        else:
            digest.update(b"missing")
    return digest.hexdigest()


def init(root, city, title, demo=False):
    if root.exists():
        raise FileExistsError(f"请指定新目录，已有 {root}")
    if not demo and not city:
        raise ValueError("请用 --city 指定城市或用 --demo 生成杭州分镜模板")
    data = read(TEMPLATES / ("hangzhou.json" if demo else "project.json"))
    if not demo:
        data["city"] = city
        data["title"] = title or city
    version = root / "v001"
    (version / "media").mkdir(parents=True)
    write(version / "project.json", data)
    write(root / "city-film.json", {"format": 1, "city": data["city"]})
    return version


def fork(root, name=None):
    source = resolve(root, name)
    media = source / "media"
    if media.is_symlink() or any(p.is_symlink() for p in media.rglob("*")):
        raise ValueError("素材目录含符号链接")
    dest = root / f"v{int(resolve(root).name[1:]) + 1:03d}"
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=root) as staging:
        tmp = Path(staging) / "new"
        shutil.copytree(media, tmp / "media")
        write(tmp / "project.json", read(source / "project.json"))
        write(tmp / "parent.json", {"base": source.name})
        tmp.rename(dest)
    return dest


def runs(version):
    path = version / "outputs"
    return sorted(path.glob("*/run.json")) if path.is_dir() else []


def approve(version, run_id):
    found = [p for p in runs(version) if p.parent.name == run_id]
    if not found:
        raise ValueError("请选择已完成的输出编号")
    data = read(found[0])
    if data["signature"] != signature(version, read(version / "project.json")):
        raise ValueError("素材或时间线已变化，请重新预览")
    record = version / "reviews.json"
    seen = read(record) if record.is_file() else {}
    seen[run_id] = {
        "mode": data["mode"],
        "signature": data["signature"],
        "shots": data["shots"],
    }
    write(record, seen)


def status(root):
    for version in versions(root):
        config = read(version / "project.json")
        sig = signature(version, config)
        approvals = version / "reviews.json"
        seen = read(approvals) if approvals.is_file() else {}
        print(version.name, config["title"], len(config["shots"]), "镜")
        for p in runs(version):
            state = (
                "旧稿"
                if read(p)["signature"] != sig
                else "已确认"
                if p.parent.name in seen
                else "待确认"
            )
            print(" ", p.parent.name, state)
        for partial in (version / "outputs").glob("*/"):
            if not (partial / "run.json").exists():
                print(" ", partial.name, "未完成")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="cmd", required=True)
    for name in ("init", "fork", "status", "approve"):
        p = sub.add_parser(name)
        p.add_argument("root", type=Path)
        if name == "init":
            p.add_argument("--city")
            p.add_argument("--title")
            p.add_argument("--demo", action="store_true")
        if name in ("fork", "approve"):
            p.add_argument("--version")
        if name == "approve":
            p.add_argument("run_id")
    args = cli.parse_args()
    if args.cmd == "init":
        print(init(args.root, args.city, args.title, args.demo))
    elif args.cmd == "fork":
        print(fork(args.root, args.version))
    elif args.cmd == "approve":
        approve(resolve(args.root, args.version), args.run_id)
    else:
        status(args.root)


if __name__ == "__main__":
    main()

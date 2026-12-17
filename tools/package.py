"""Build deterministic Codex and RED Skill archives from one local skill."""

import hashlib
import json
import posixpath
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
NAME = "city-promo-film"
VERSION = "1.0.0"
AGENT = "agents/openai.yaml"
REQUIRED = {"SKILL.md", "LICENSE.txt", "requirements.txt", AGENT}
EXTENSIONS = {
    "references": {".md"},
    "assets/templates": {".json"},
    "scripts": {".py"},
    "scripts/motion": {".py", ".cpp", ".h"},
}
DIRECTORIES = {"agents", "assets", *EXTENSIONS}
MAX_FILE_BYTES = 10_000_000
MAX_TOTAL_BYTES = 30_000_000

# Stop on likely private data without echoing its value in an error or log.
PRIVATE = re.compile(
    r"(?:/Users/|/home/|/var/folders/|/private/tmp/|/tmp/|/mnt/data/|[a-z]:[\\/]+Users[\\/])"
    r"|(?:file|codex|thread|sediment)://|chatgpt\.com/c/"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|(?:gh[pousr]_|github_pat_|sk-(?:proj-)?|xox[baprs]-)[\w-]{16,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}\b"
    r"|https?://[^/\s:@]+:[^/\s@]+@"
    r"|\bbearer\s+[\w.=-]{12,}"
    r"""|\b(?:api[_-]?key|token|secret|password|passwd)['"]?\s*[:=]\s*['"][^'"]+['"]""",
    re.IGNORECASE,
)
LINK = re.compile(
    r"(?:\]\(|^ {0,3}\[[^\]\n]+\]:)[ \t]*(?:<([^>\n]+)>|([^\s)]+))",
    re.MULTILINE,
)


def _collect(source):
    files = {}
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Expected a skill directory, not a symlink")

    def visit(folder):
        for item in sorted(folder.iterdir()):
            relative = item.relative_to(source)
            name = relative.as_posix()
            if item.is_symlink():
                raise ValueError(f"Symlinks are not supported: {name}")
            if item.name.startswith("."):
                continue
            if item.is_dir():
                if name in DIRECTORIES:
                    visit(item)
                continue
            allowed = EXTENSIONS.get(relative.parent.as_posix(), ())
            if name not in REQUIRED and item.suffix not in allowed:
                continue
            if not item.is_file() or not re.fullmatch(r"[\w.-]+", item.name):
                raise ValueError(f"Invalid release file: {name}")
            with item.open("rb") as stream:
                data = stream.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise ValueError(f"File exceeds 10 MB: {name}")
            if sum(map(len, files.values())) + len(data) > MAX_TOTAL_BYTES:
                raise ValueError("Uncompressed skill exceeds 30 MB")
            text = data.decode("utf-8")
            if "\x00" in text or PRIVATE.search(text):
                raise ValueError(f"Check binary or private content: {name}")
            if item.suffix == ".json":
                json.loads(text)
            files[name] = data

    visit(source)
    missing = REQUIRED.difference(files)
    if missing:
        raise ValueError(f"Missing required files: {sorted(missing)}")
    return files


def _check_links(files):
    for name, data in files.items():
        if not name.endswith(".md"):
            continue
        for angle, bare in LINK.findall(data.decode("utf-8")):
            url = urlsplit(angle or bare)
            if url.scheme in {"http", "https"} and url.netloc:
                continue
            path = unquote(url.path)
            if url.scheme or url.netloc or path.startswith("/") or "\\" in path:
                raise ValueError(f"Unsafe link in {name}")
            if not path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
            if target not in files and not any(
                f.startswith(target + "/") for f in files
            ):
                raise ValueError(f"Missing release link in {name}: {target}")


def _archive(path, files, prefix):
    _check_links(files)
    with ZipFile(path, "w") as archive:
        for name in sorted(files, key=lambda key: (key != "SKILL.md", key)):
            entry = ZipInfo(prefix + name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(
                entry, files[name], compress_type=ZIP_DEFLATED, compresslevel=9
            )
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError(f"Damaged ZIP: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(source, dist):
    """Validate both layouts before replacing any previously built artifacts."""
    source, dist = Path(source), Path(dist)
    files = _collect(source)
    red = {key: value for key, value in files.items() if key != AGENT}
    packages = {
        f"{NAME}-v{VERSION}.zip": (files, NAME + "/"),
        f"{NAME}-red-v{VERSION}.zip": (red, ""),
    }
    if dist.is_symlink() or source.resolve() in (
        dist.resolve(),
        *dist.resolve().parents,
    ):
        raise ValueError("Use a separate output directory")
    dist.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dist) as tmp:
        stage = Path(tmp)
        hashes = []
        for filename, (content, prefix) in packages.items():
            digest = _archive(stage / filename, content, prefix)
            hashes.append(f"{digest}  {filename}\n")
        manifest = "SHA256SUMS.txt"
        (stage / manifest).write_bytes("".join(hashes).encode("ascii"))
        paths = []
        for name in (*packages, manifest):
            paths.append((stage / name).replace(dist / name))
    return paths


if __name__ == "__main__":
    for output in build(ROOT / "skills" / NAME, ROOT / "dist"):
        print(f"{output.name}  {output.stat().st_size:,} bytes")

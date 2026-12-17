"""Exercise distribution layouts without reading personal project media."""

import hashlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import package


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        work = ROOT / ".work"
        work.mkdir(exist_ok=True)
        workspace = TemporaryDirectory(dir=work)
        self.addCleanup(workspace.cleanup)
        self.source = Path(workspace.name) / "city-promo-film"
        self.dist = Path(workspace.name) / "dist"
        self.write(
            "SKILL.md",
            "---\nname: city-promo-film\ndescription: Test\n---\n"
            "[说明](./references/demo.md#intro) [工具](scripts/) [链接](https://example.com)",
        )
        self.write("LICENSE.txt", "MIT")
        self.write("requirements.txt", "numpy")
        self.write("agents/openai.yaml", "interface: {}")
        self.write("references/demo.md", "[样例](../assets/templates/demo%2Ejson)")
        self.write("assets/templates/demo.json", '{"title":"示例"}')
        self.write("scripts/demo.py", "print('demo')")
        self.write("scripts/motion/liquid.cpp", "int demo() { return 1; }")

    def write(self, name, content):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_both_packages_are_reproducible_and_checksummed(self):
        for item in (
            "scripts/.local.py",
            "scripts/__pycache__/demo.py",
            "assets/templates/media.png",
            "scripts/old.zip",
            "agents/other.yaml",
            "notes/private.md",
        ):
            self.write(item, "excluded")
        codex, red, sums = package.build(self.source, self.dist)
        self.assertEqual(codex.name, "city-promo-film-v1.0.0.zip")
        self.assertEqual(red.name, "city-promo-film-red-v1.0.0.zip")
        names = {
            "SKILL.md",
            "LICENSE.txt",
            "requirements.txt",
            "references/demo.md",
            "assets/templates/demo.json",
            "scripts/demo.py",
            "scripts/motion/liquid.cpp",
        }
        with ZipFile(codex) as full, ZipFile(red) as slim:
            self.assertEqual(slim.namelist()[0], "SKILL.md")
            self.assertEqual(set(slim.namelist()), names)
            prefix = "city-promo-film/"
            self.assertEqual(
                set(full.namelist()),
                {prefix + name for name in names | {"agents/openai.yaml"}},
            )
            for name in names:
                self.assertEqual(slim.read(name), full.read(prefix + name))
        old = sums.read_bytes()
        (self.source / "SKILL.md").touch()
        package.build(self.source, self.dist)
        self.assertEqual(sums.read_bytes(), old)
        self.assertEqual(
            sums.read_text().splitlines(),
            [
                f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}"
                for p in (codex, red)
            ],
        )

    def test_link_integrity_including_red_only_failure(self):
        paths = package.build(self.source, self.dist)
        expected = [p.read_bytes() for p in paths]
        for uri in ("../missing.md", "../../secret.txt", "../agents/openai.yaml"):
            with self.subTest(uri=uri):
                self.write("references/demo.md", f"[bad]({uri})")
                with self.assertRaisesRegex(ValueError, "Missing release link"):
                    package.build(self.source, self.dist)
                self.assertEqual([p.read_bytes() for p in paths], expected)

    def test_sensitive_text_not_distributed_or_leaked_in_errors(self):
        for value in (
            "/" + "Users/private/still.jpg",
            "ghp_" + "x" * 36,
            "sediment" + "://file_local",
            '{"password":"example"}',
        ):
            self.write("references/demo.md", value)
            with self.assertRaisesRegex(ValueError, "private content") as context:
                package.build(self.source, self.dist)
            self.assertNotIn(value, str(context.exception))
        self.assertFalse(self.dist.exists())

    def test_limits_and_symlinks(self):
        for flag in ("MAX_FILE_BYTES", "MAX_TOTAL_BYTES"):
            with (
                patch.object(package, flag, 100),
                self.assertRaisesRegex(ValueError, "exceeds"),
            ):
                package.build(self.source, self.dist)
        (self.source / "references" / "alias.md").symlink_to("demo.md")
        with self.assertRaisesRegex(ValueError, "Symlinks"):
            package.build(self.source, self.dist)


if __name__ == "__main__":
    unittest.main()

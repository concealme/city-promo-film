"""Optional, process-local C++17 kernel. No persistent or user-supplied library is loaded."""

import ctypes
import functools
import os
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path


@functools.lru_cache(maxsize=1)
def _compile():
    try:
        directory = Path.cwd() / ".cache"
        if directory.is_symlink():
            raise OSError("refusing symlinked cache")
        directory.mkdir(exist_ok=True)
        source = Path(__file__).resolve().with_name("wave.cpp")
        flags = ["-shared"]
        if sys.platform == "darwin":
            sdk = subprocess.check_output(
                ["xcrun", "--show-sdk-path"], text=True
            ).strip()
            flags = ["-dynamiclib", "-isystem", sdk + "/usr/include/c++/v1"]
        elif not sys.platform.startswith("linux"):
            raise OSError("native support needs macOS or Linux")
        with tempfile.TemporaryDirectory(prefix="wave-", dir=directory) as root:
            target = Path(root) / "wave.so"
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-O3",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-fPIC",
                    *flags,
                    str(source),
                    "-o",
                    str(target),
                ],
                check=True,
                timeout=60,
                cwd=root,
                capture_output=True,
            )
            function = ctypes.CDLL(str(target)).slope
            function.restype = None
            function.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int] + [
                ctypes.c_float
            ] * 6
            return function
    except (OSError, subprocess.SubprocessError, AttributeError) as exc:
        warnings.warn(f"Native wave unavailable, using NumPy ({exc})", RuntimeWarning)
        return None


def kernel():
    return _compile() if os.environ.get("CITY_PROMO_NATIVE") == "1" else None

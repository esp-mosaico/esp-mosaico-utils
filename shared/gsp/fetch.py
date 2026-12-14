#!/usr/bin/env python3
"""Resolve caller-selected GSP host tools through esp-gsp-tools."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Iterator

MANAGER_REQUIREMENT = "esp-gsp-tools==0.1.*"
_MANAGER_CHECK_CODE = (
    "import importlib.metadata, re, sys; "
    "from gsp.execute import executable_from_environment; "
    "v = importlib.metadata.version('esp-gsp-tools'); "
    "sys.exit(0 if re.fullmatch(r'0\\.1(?:\\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?(?:\\.post[0-9]+)?(?:\\.dev[0-9]+)?(?:\\+[0-9A-Za-z.]+)?', v) else 1)"
)


def toolchain_version(path: Path, product: str) -> str:
    pins = json.loads(path.read_text(encoding="utf-8"))
    version = pins.get(product) if isinstance(pins, dict) else None
    if not isinstance(version, str) or not re.fullmatch(r"[0-9][0-9A-Za-z.+-]*", version):
        raise ValueError(f"Missing or invalid {product} version in {path}")
    return version


def _python() -> str:
    candidates = [sys.executable] if sys.version_info >= (3, 10) else []
    candidates += [p for p in (shutil.which(name) for name in
                   ("python3", "python3.14", "python3.13", "python3.12", "python3.11", "python3.10", "python")) if p]
    for candidate in dict.fromkeys(candidates):
        result = subprocess.run([candidate, "-c", "import sys; sys.exit(sys.version_info < (3, 10))"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if result.returncode == 0:
            return candidate
    raise RuntimeError("GSP tools require Python 3.10 or newer")


def _venv_root() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "esp-mosaico" / "esp-gsp-tools-venv"


def _venv_python(root: Path) -> Path:
    return root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _isolated_env(base: dict[str, str] | None = None) -> dict[str, str]:
    env = (base if base is not None else os.environ).copy()
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    return env


def _has_manager(python: str, *, isolated: bool = False) -> bool:
    cmd = [python, "-I", "-c", _MANAGER_CHECK_CODE] if isolated else [python, "-c", _MANAGER_CHECK_CODE]
    env = _isolated_env() if isolated else None
    return subprocess.run(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode == 0


@contextmanager
def _install_lock(lock_path: Path) -> Iterator[None]:
    """Acquire an OS-managed file lock that releases automatically on process exit."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            deadline = time.monotonic() + 120
            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError(f"Timed out waiting for esp-gsp-tools installation: {lock_path}")
                    time.sleep(0.1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            deadline = time.monotonic() + 120
            while True:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError(f"Timed out waiting for esp-gsp-tools installation: {lock_path}")
                    time.sleep(0.1)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _manager_python() -> str:
    python = _python()
    if _has_manager(python):
        return python
    root = _venv_root()
    executable = _venv_python(root)
    if executable.is_file() and _has_manager(str(executable), isolated=True):
        return str(executable)
    with _install_lock(root.with_name(root.name + ".install.lock")):
        try:
            if not executable.is_file() or not _has_manager(str(executable), isolated=True):
                if root.exists():
                    shutil.rmtree(root, ignore_errors=True)
                clean_env = _isolated_env()
                subprocess.run([python, "-m", "venv", str(root)], env=clean_env, check=True, capture_output=True, text=True)
                subprocess.run([str(executable), "-m", "pip", "install", "--quiet", MANAGER_REQUIREMENT],
                               env=clean_env, check=True, capture_output=True, text=True)
                if not _has_manager(str(executable), isolated=True):
                    raise RuntimeError(f"Installed esp-gsp-tools does not satisfy {MANAGER_REQUIREMENT}")
        except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
            shutil.rmtree(root, ignore_errors=True)
            detail = (getattr(error, "stderr", "") or str(error)).strip().splitlines()
            raise RuntimeError("Could not install esp-gsp-tools: " + (detail[-1] if detail else str(error))) from error
    return str(executable)


def resolve_release(*, product: str, version: str, env_var: str, cache_dir: Path | None = None) -> Path:
    """Return the selected executable; the manager verifies and caches releases."""
    if product not in {"gspc", "sim"} or not re.fullmatch(r"[0-9][0-9A-Za-z.+-]*", version):
        raise ValueError("Expected gspc/sim and a valid release version")
    expected = "GSPC_EXECUTABLE" if product == "gspc" else "GSP_SIM_EXECUTABLE"
    if env_var != expected:
        raise ValueError(f"Expected {expected} for {product}")
    override = os.environ.get(env_var)
    if override:
        executable = Path(override).expanduser()
        if not executable.is_absolute():
            raise RuntimeError(f"{env_var} must be an absolute path")
        if not executable.is_file():
            raise RuntimeError(f"{env_var} is not a file: {executable}")
        return executable

    env = os.environ.copy()
    # Precedence: explicit cache_dir > GSP_TOOLS_CACHE_DIR > legacy per-product cache dir.
    # Legacy roots may contain files named gspc and sim where the manager needs directories.
    if cache_dir is not None:
        env["GSP_TOOLS_CACHE_DIR"] = str(Path(cache_dir).expanduser() / "esp-gsp-tools")
    elif env.get("GSP_TOOLS_CACHE_DIR"):
        env["GSP_TOOLS_CACHE_DIR"] = str(Path(env["GSP_TOOLS_CACHE_DIR"]).expanduser())
    else:
        configured = env.get("GSPC_CACHE_DIR" if product == "gspc" else "GSP_SIM_CACHE_DIR")
        if configured:
            env["GSP_TOOLS_CACHE_DIR"] = str(Path(configured).expanduser() / "esp-gsp-tools")
        elif product == "sim":
            env.pop("GSPC_CACHE_DIR", None)
    code = ("import sys; from gsp.execute import executable_from_environment; "
            "print(executable_from_environment(sys.argv[1], version=sys.argv[2]))")
    manager_py = _manager_python()
    isolated = Path(manager_py) == _venv_python(_venv_root())
    if isolated:
        env = _isolated_env(env)
    cmd = [manager_py, "-I", "-c", code, product, version] if isolated else [manager_py, "-c", code, product, version]
    result = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    if result.returncode:
        lines = result.stderr.strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"Could not resolve {product} {version}")
    return Path(result.stdout.strip()).resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    version = parser.add_mutually_exclusive_group(required=True)
    version.add_argument("--tool-version")
    version.add_argument("--toolchain", type=Path)
    parser.add_argument("--sim", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    product = "sim" if args.sim else "gspc"
    try:
        pin = args.tool_version or toolchain_version(args.toolchain, product)
        executable = resolve_release(product=product, version=pin,
            env_var="GSP_SIM_EXECUTABLE" if args.sim else "GSPC_EXECUTABLE", cache_dir=args.output_dir)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"{product}: {error}", file=sys.stderr)
        return 1
    print(executable)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

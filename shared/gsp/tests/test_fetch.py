"""Exercise version selection and the shared manager adapter."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest

from shared.gsp import fetch


def _write_fake_manager(site_dir: Path, version: str) -> None:
    package = site_dir / "gsp"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("")
    (package / "execute.py").write_text('''
import os
from pathlib import Path
def executable_from_environment(product, *, version):
    override = os.environ.get("GSPC_EXECUTABLE" if product == "gspc" else "GSP_SIM_EXECUTABLE")
    if override:
        return Path(override)
    root = Path(os.environ.get("GSP_TOOLS_CACHE_DIR") or os.environ.get("GSPC_CACHE_DIR") or os.environ["TEST_DEFAULT_CACHE_DIR"])
    result = root / product / version / product
    result.parent.mkdir(parents=True, exist_ok=True)
    result.write_text(version)
    return result
''')
    dist_info = site_dir / f"esp_gsp_tools-{version}.dist-info"
    dist_info.mkdir(parents=True, exist_ok=True)
    (dist_info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: esp-gsp-tools\nVersion: {version}\n")


@pytest.fixture
def manager(tmp_path, monkeypatch):
    _write_fake_manager(tmp_path, "0.1.2")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("TEST_DEFAULT_CACHE_DIR", str(tmp_path / "default-cache"))
    monkeypatch.delenv("GSP_TOOLS_CACHE_DIR", raising=False)
    monkeypatch.delenv("GSPC_CACHE_DIR", raising=False)
    monkeypatch.delenv("GSP_SIM_CACHE_DIR", raising=False)
    monkeypatch.delenv("GSPC_EXECUTABLE", raising=False)
    monkeypatch.delenv("GSP_SIM_EXECUTABLE", raising=False)
    return tmp_path


@pytest.mark.parametrize("product,variable", [("gspc", "GSPC_EXECUTABLE"), ("sim", "GSP_SIM_EXECUTABLE")])
def test_manager_isolates_versions_alongside_legacy_files(manager, monkeypatch, product, variable):
    monkeypatch.setenv("GSPC_CACHE_DIR" if product == "gspc" else "GSP_SIM_CACHE_DIR", str(manager / "cache"))
    legacy = manager / "cache" / product
    legacy.parent.mkdir()
    legacy.write_text("legacy")
    old = fetch.resolve_release(product=product, version="0.1", env_var=variable)
    new = fetch.resolve_release(product=product, version="0.2", env_var=variable)
    assert old != new and old.read_text() == "0.1" and new.read_text() == "0.2"
    assert legacy.read_text() == "legacy"
    assert legacy.parent in new.parents
    assert fetch.resolve_release(product=product, version="0.2", env_var=variable,
                                 cache_dir=legacy.parent) == new


def test_cache_precedence_tilde_and_sim_isolation(manager, monkeypatch):
    monkeypatch.setenv("HOME", str(manager / "home"))
    monkeypatch.setenv("USERPROFILE", str(manager / "home"))
    monkeypatch.setenv("GSPC_CACHE_DIR", "~/legacy-gspc")

    # Resolving sim must not fall back into GSPC_CACHE_DIR.
    sim_default = fetch.resolve_release(product="sim", version="1.0", env_var="GSP_SIM_EXECUTABLE")
    assert (manager / "default-cache") in sim_default.parents

    # Legacy GSPC_CACHE_DIR expands ~.
    gspc_legacy = fetch.resolve_release(product="gspc", version="0.1", env_var="GSPC_EXECUTABLE")
    assert (manager / "home" / "legacy-gspc" / "esp-gsp-tools") in gspc_legacy.parents

    # GSP_TOOLS_CACHE_DIR takes precedence over legacy GSPC_CACHE_DIR.
    monkeypatch.setenv("GSP_TOOLS_CACHE_DIR", "~/tools-cache")
    gspc_tools = fetch.resolve_release(product="gspc", version="0.1", env_var="GSPC_EXECUTABLE")
    assert (manager / "home" / "tools-cache") in gspc_tools.parents

    # Explicit cache_dir takes precedence over GSP_TOOLS_CACHE_DIR.
    explicit = fetch.resolve_release(product="gspc", version="0.1", env_var="GSPC_EXECUTABLE",
                                     cache_dir=manager / "explicit")
    assert (manager / "explicit" / "esp-gsp-tools") in explicit.parents


@pytest.mark.parametrize("product,variable", [("gspc", "GSPC_EXECUTABLE"), ("sim", "GSP_SIM_EXECUTABLE")])
def test_offline_override(tmp_path, monkeypatch, product, variable):
    def resolve():
        return fetch.resolve_release(product=product, version="0.2", env_var=variable)

    override = tmp_path / "custom"
    override.write_text("custom")
    with patch.object(fetch, "_manager_python", side_effect=AssertionError("offline")):
        monkeypatch.setenv(variable, str(override))
        assert resolve() == override
        for invalid in ("relative", str(tmp_path / "missing")):
            monkeypatch.setenv(variable, invalid)
            with pytest.raises(RuntimeError, match=variable):
                resolve()


@pytest.mark.parametrize("product,flag,variable", [
    ("gspc", [], "GSPC_EXECUTABLE"),
    ("sim", ["--sim"], "GSP_SIM_EXECUTABLE"),
])
def test_standalone_cli_runs_offline_and_validates_arguments(tmp_path, standalone_shared, product, flag, variable):
    override = tmp_path / product
    override.write_text("tool")
    pins = tmp_path / "toolchain.json"
    pins.write_text(json.dumps({product: "0.2"}))
    env = dict(os.environ)
    for key in ("GSPC_EXECUTABLE", "GSP_SIM_EXECUTABLE", "PYTHONPATH"):
        env.pop(key, None)
    env[variable] = str(override)

    script = standalone_shared / "gsp/fetch.py"
    result = subprocess.run([sys.executable, "-S", str(script), "--toolchain", str(pins), *flag],
                            cwd=tmp_path, env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()) == override

    bad = subprocess.run([sys.executable, "-S", str(script)],
                         cwd=tmp_path, env=env, capture_output=True, text=True, timeout=20)
    assert bad.returncode == 2


def test_cmake_reselects_on_pin_change_and_preserves_override(manager, tmp_path):
    if not shutil.which("cmake"):
        pytest.skip("CMake unavailable")
    source = tmp_path / "src"
    source.mkdir()
    module = Path(fetch.__file__).with_name("compiler.cmake")
    (source / "CMakeLists.txt").write_text(f'''cmake_minimum_required(VERSION 3.16)
project(test NONE)
include("{module.as_posix()}")
file(WRITE "${{CMAKE_BINARY_DIR}}/selected" "${{GSPC_EXECUTABLE}}")
''')
    env = dict(os.environ, GSP_TOOLS_CACHE_DIR=str(tmp_path / "cache"))
    build = tmp_path / "build"
    def configure(*args):
        result = subprocess.run(["cmake", "-S", str(source), "-B", str(build), *args],
                                env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        return Path((build / "selected").read_text())
    assert configure("-DMOSAICO_GSPC_VERSION=0.1").read_text() == "0.1"
    assert configure("-DMOSAICO_GSPC_VERSION=0.2").read_text() == "0.2"
    explicit = tmp_path / "explicit"
    explicit.write_text("custom")
    assert configure(f"-DGSPC_EXECUTABLE={explicit}") == explicit
    assert configure("-DMOSAICO_GSPC_VERSION=0.3") == explicit


def test_cmake_toolchain_mode_and_missing_pin_error(manager, tmp_path):
    if not shutil.which("cmake"):
        pytest.skip("CMake unavailable")
    source = tmp_path / "src"
    source.mkdir()
    module = Path(fetch.__file__).with_name("compiler.cmake")
    (source / "CMakeLists.txt").write_text(f'''cmake_minimum_required(VERSION 3.16)
project(test NONE)
include("{module.as_posix()}")
file(WRITE "${{CMAKE_BINARY_DIR}}/selected" "${{GSPC_EXECUTABLE}}")
''')
    env = dict(os.environ, GSP_TOOLS_CACHE_DIR=str(tmp_path / "cache"))
    missing = subprocess.run(["cmake", "-S", str(source), "-B", str(tmp_path / "missing-build")],
                             env=env, capture_output=True, text=True)
    assert missing.returncode != 0
    assert "Set MOSAICO_GSPC_VERSION or MOSAICO_GSP_TOOLCHAIN" in missing.stderr

    pins = tmp_path / "toolchain.json"
    build = tmp_path / "toolchain-build"
    for ver in ("0.1", "0.2"):
        pins.write_text(json.dumps({"gspc": ver}))
        result = subprocess.run(["cmake", "-S", str(source), "-B", str(build),
                                 f"-DMOSAICO_GSP_TOOLCHAIN={pins}"],
                                env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert Path((build / "selected").read_text()).read_text() == ver


def test_cmake_reselects_when_fetch_returns_windows_backslashes(tmp_path):
    if not shutil.which("cmake"):
        pytest.skip("CMake unavailable")
    fake_gsp = tmp_path / "fake-gsp"
    fake_gsp.mkdir()
    shutil.copy2(Path(fetch.__file__).with_name("compiler.cmake"), fake_gsp / "compiler.cmake")
    # Emit a path with backslashes (Windows style) while keeping a real file on disk.
    (fake_gsp / "fetch.py").write_text('''
import sys
from pathlib import Path
ver = sys.argv[sys.argv.index("--tool-version") + 1]
root = Path(sys.argv[0]).parent / "out" / ver
root.mkdir(parents=True, exist_ok=True)
tool = root / "gspc"
tool.write_text(ver)
print(str(tool).replace("/", "\\\\"))
''')
    source = tmp_path / "src"
    source.mkdir()
    (source / "CMakeLists.txt").write_text(f'''cmake_minimum_required(VERSION 3.16)
project(test NONE)
include("{(fake_gsp / "compiler.cmake").as_posix()}")
file(WRITE "${{CMAKE_BINARY_DIR}}/selected" "${{GSPC_EXECUTABLE}}")
''')
    build = tmp_path / "build"
    env = dict(os.environ)
    env.pop("GSPC_EXECUTABLE", None)
    for ver in ("0.1", "0.2"):
        result = subprocess.run(["cmake", "-S", str(source), "-B", str(build),
                                 f"-DMOSAICO_GSPC_VERSION={ver}"],
                                env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        selected = (build / "selected").read_text()
        assert "\\" not in selected
        assert Path(selected).read_text() == ver


def test_toolchain_pin_validation(tmp_path):
    pins = tmp_path / "versions.json"
    pins.write_text(json.dumps({"gspc": "0.2"}))
    assert fetch.toolchain_version(pins, "gspc") == "0.2"
    with pytest.raises(ValueError):
        fetch.toolchain_version(pins, "sim")


def test_has_manager_enforces_compatible_version_and_reinstalls(monkeypatch, tmp_path):
    compat_site = tmp_path / "site-compat"
    _write_fake_manager(compat_site, "0.1.2")
    monkeypatch.setenv("PYTHONPATH", str(compat_site))
    assert fetch._has_manager(sys.executable) is True

    for incompatible in ("0.2.0", "0.10.0"):
        bad_site = tmp_path / f"site-{incompatible}"
        _write_fake_manager(bad_site, incompatible)
        monkeypatch.setenv("PYTHONPATH", str(bad_site))
        assert fetch._has_manager(sys.executable) is False

    # Existing cached venv with incompatible version must be replaced, and a leftover
    # legacy .lock directory must not block the new .install.lock file lock.
    cache_home = tmp_path / "xdg-cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache_home))
    venv_root = cache_home / "esp-mosaico" / "esp-gsp-tools-venv"
    venv_py = venv_root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("stale")
    legacy_lock_dir = venv_root.with_name(venv_root.name + ".lock")
    legacy_lock_dir.mkdir(parents=True)

    commands = []
    installed = False

    def fake_has_manager(py: str, *, isolated: bool = False) -> bool:
        return installed and isolated and py == str(venv_py)

    def fake_run(cmd, **kwargs):
        nonlocal installed
        commands.append(cmd)
        if "-m" in cmd and "venv" in cmd:
            venv_py.parent.mkdir(parents=True, exist_ok=True)
            venv_py.write_text("fresh")
        elif "-m" in cmd and "pip" in cmd:
            installed = True
        return subprocess.CompletedProcess(cmd, 0)

    with patch.object(fetch, "_python", return_value=sys.executable), \
         patch.object(fetch, "_has_manager", side_effect=fake_has_manager), \
         patch.object(fetch.subprocess, "run", side_effect=fake_run):
        assert fetch._manager_python() == str(venv_py)

    assert any("esp-gsp-tools==0.1.*" in cmd for cmd in commands)
    assert venv_py.read_text() == "fresh"
    assert legacy_lock_dir.is_dir()

    # Post-install verification failure must clean up the venv and report an error.
    installed = False
    with patch.object(fetch, "_python", return_value=sys.executable), \
         patch.object(fetch, "_has_manager", return_value=False), \
         patch.object(fetch.subprocess, "run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="does not satisfy"):
            fetch._manager_python()
    assert not venv_root.exists()


def test_isolated_venv_ignores_incompatible_pythonpath_and_reuses_venv(monkeypatch, tmp_path):
    import venv

    bad_site = tmp_path / "bad-site"
    _write_fake_manager(bad_site, "0.2.0")
    (bad_site / "gsp" / "execute.py").write_text(
        "def executable_from_environment(product, *, version):\n"
        "    raise RuntimeError('loaded incompatible 0.2.0 from PYTHONPATH')\n"
    )

    cache_home = tmp_path / "xdg-cache"
    venv_root = cache_home / "esp-mosaico" / "esp-gsp-tools-venv"
    venv.create(venv_root, with_pip=False, symlinks=(os.name != "nt"))
    venv_py = fetch._venv_python(venv_root)
    site_packages = Path(subprocess.check_output(
        [str(venv_py), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
        text=True,
    ).strip())
    _write_fake_manager(site_packages, "0.1.2")

    monkeypatch.setenv("XDG_CACHE_HOME", str(cache_home))
    monkeypatch.setenv("PYTHONPATH", str(bad_site))
    monkeypatch.setenv("GSP_TOOLS_CACHE_DIR", str(tmp_path / "tools-cache"))
    monkeypatch.delenv("GSPC_EXECUTABLE", raising=False)
    monkeypatch.delenv("GSPC_CACHE_DIR", raising=False)

    # Host Python sees 0.2.0 via PYTHONPATH and must be rejected; the isolated
    # venv loads its own 0.1.2 via -I and is reused without reinstalling.
    assert fetch._has_manager(sys.executable) is False
    assert fetch._has_manager(str(venv_py), isolated=True) is True
    resolved = fetch.resolve_release(product="gspc", version="0.13.0", env_var="GSPC_EXECUTABLE")
    assert resolved.read_text() == "0.13.0"
    assert fetch.resolve_release(product="gspc", version="0.13.0", env_var="GSPC_EXECUTABLE") == resolved


def test_install_pins_version_and_cleans_up_on_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    venv_root = tmp_path / "esp-mosaico" / "esp-gsp-tools-venv"
    commands = []

    def fake_run(cmd, **kwargs):
        commands.append(cmd)
        if "-m" in cmd and "venv" in cmd:
            venv_root.mkdir(parents=True, exist_ok=True)
            (venv_root / "partial").write_text("partial")
            return subprocess.CompletedProcess(cmd, 0)
        raise subprocess.CalledProcessError(1, cmd, stderr="offline")

    with patch.object(fetch, "_python", return_value=sys.executable), \
         patch.object(fetch, "_has_manager", return_value=False), \
         patch.object(fetch.subprocess, "run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="offline"):
            fetch._manager_python()

    assert any("esp-gsp-tools==0.1.*" in cmd for cmd in commands)
    assert not venv_root.exists()


@pytest.mark.parametrize("custom", [None, "shared", "absolute", "relative", "tilde"])
def test_cmake_migrates_legacy_cache(manager, tmp_path, monkeypatch, custom):
    if not shutil.which("cmake"):
        pytest.skip("CMake unavailable")
    gsp_dir = Path(fetch.__file__).parent
    if custom == "shared":
        shared_copy = tmp_path / "shared-copy"
        shutil.copytree(gsp_dir, shared_copy, ignore=shutil.ignore_patterns("__pycache__", "tests"))
        module = shared_copy / "compiler.cmake"
        old = shared_copy / ".cache/gspc/0.1/gspc"
    else:
        module = gsp_dir / "compiler.cmake"
        if custom == "tilde":
            monkeypatch.setenv("HOME", str(tmp_path / "home"))
            monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
            old = tmp_path / "home/custom/gspc"
            monkeypatch.setenv("GSPC_CACHE_DIR", "~/custom/")
        elif custom:
            old = tmp_path / "custom/gspc"
            root = str(old.parent) if custom == "absolute" else "../custom"
            monkeypatch.setenv("GSPC_CACHE_DIR", root + "/")
        else:
            old = tmp_path / "esp-mosaico/gspc/0.1/gspc"
    old.parent.mkdir(parents=True)
    old.write_text("old")
    source = tmp_path / "legacy-source"
    source.mkdir()
    (source / "CMakeLists.txt").write_text(f'''cmake_minimum_required(VERSION 3.16)
project(test NONE)
set(MOSAICO_GSPC_VERSION 0.2)
include("{module.as_posix()}")
file(WRITE "${{CMAKE_BINARY_DIR}}/selected" "${{GSPC_EXECUTABLE}}")
''')
    build = tmp_path / "legacy-build"
    env = dict(os.environ, GSP_TOOLS_CACHE_DIR=str(tmp_path / "new-cache"))
    env.pop("GSPC_EXECUTABLE", None)
    result = subprocess.run(["cmake", "-S", str(source), "-B", str(build),
                             f"-DGSPC_EXECUTABLE:FILEPATH={old}"], cwd=source, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    selected = Path((build / "selected").read_text())
    assert selected != old and selected.read_text() == "0.2"
    assert old.read_text() == "old"


@pytest.mark.parametrize("mode", ["env", "cli_define", "cmake_var"])
def test_cmake_preserves_explicit_override_matching_cache_dir_across_reconfigures(tmp_path, mode):
    if not shutil.which("cmake"):
        pytest.skip("CMake unavailable")
    tools = tmp_path / "tools"
    tools.mkdir()
    explicit = tools / "gspc"
    explicit.write_text("user-custom")
    source = tmp_path / "src"
    source.mkdir()
    module = Path(fetch.__file__).with_name("compiler.cmake")
    extra_cmake = f'set(GSPC_EXECUTABLE "{explicit.as_posix()}")\n' if mode == "cmake_var" else ""
    (source / "CMakeLists.txt").write_text(f'''cmake_minimum_required(VERSION 3.16)
project(test NONE)
set(MOSAICO_GSPC_VERSION 0.2)
{extra_cmake}include("{module.as_posix()}")
file(WRITE "${{CMAKE_BINARY_DIR}}/selected" "${{GSPC_EXECUTABLE}}")
''')
    build = tmp_path / "build"
    env = dict(os.environ, GSPC_CACHE_DIR=str(tools))
    env.pop("GSPC_EXECUTABLE", None)
    args = []
    if mode == "env":
        env["GSPC_EXECUTABLE"] = str(explicit)
    elif mode == "cli_define":
        args.append(f"-DGSPC_EXECUTABLE={explicit}")
    for _ in range(2):
        result = subprocess.run(["cmake", "-S", str(source), "-B", str(build), *args],
                                env=env, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert Path((build / "selected").read_text()) == explicit


@pytest.mark.parametrize("use_env", [True, False])
def test_cmake_override_without_pin(tmp_path, monkeypatch, use_env):
    if not shutil.which("cmake"):
        pytest.skip("CMake unavailable")
    module = Path(fetch.__file__).with_name("compiler.cmake")
    script = tmp_path / "resolve.cmake"
    script.write_text(f'include("{module.as_posix()}")\nfile(WRITE "selected" "${{GSPC_EXECUTABLE}}")\n')
    command = ["cmake"]
    compiler = Path(sys.executable)
    if use_env:
        monkeypatch.setenv("GSPC_EXECUTABLE", compiler.as_posix())
    else:
        monkeypatch.delenv("GSPC_EXECUTABLE", raising=False)
        command.append(f"-DGSPC_EXECUTABLE={compiler.as_posix()}")
    subprocess.run([*command, "-P", str(script)], cwd=tmp_path, check=True)
    assert Path((tmp_path / "selected").read_text()) == compiler

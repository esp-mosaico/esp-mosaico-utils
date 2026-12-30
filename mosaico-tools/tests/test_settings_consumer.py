"""Compile an independent, portable consumer without ESP-IDF or a device."""
from pathlib import Path
import shutil
import subprocess
import pytest

TOOLS = Path(__file__).resolve().parents[1]


def test_weather_settings(tmp_path):
    compiler = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not compiler:
        pytest.skip("C compiler required")
    binary = tmp_path / "weather.exe"
    subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-I", TOOLS / "components/esp_mosaico_settings/include",
                    TOOLS / "examples/settings_weather/main.c", "-o", binary], check=True)
    subprocess.run([binary], check=True, timeout=10)


def test_two_consumers_share_only_system_settings(tmp_path):
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        pytest.skip("C compiler required")
    recovery = TOOLS / "components/esp_mosaico_app_recovery"
    app = TOOLS / "templates/hello_world/components/app_config"
    fixtures = TOOLS / "tests/fixtures/template_contracts"
    for name in ("esp_err.h", "nvs.h", "nvs_flash.h", "mbedtls/platform_util.h"):
        header = tmp_path / name
        header.parent.mkdir(exist_ok=True)
        header.write_text('#include "config_sdk.h"\n')
    out = tmp_path / "shared.exe"
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", tmp_path,
                    "-I", fixtures, "-I", recovery / "include", "-I", TOOLS / "include",
                    "-I", app / "include", app / "app_config.c", recovery / "mosaico_shared.c",
                    recovery / "mosaico_system_settings.c", recovery / "mosaico_system_write.c",
                    fixtures / "system_settings.c", "-o", out], check=True)
    subprocess.run([out], check=True, timeout=10)

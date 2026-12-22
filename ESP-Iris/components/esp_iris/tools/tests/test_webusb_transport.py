"""Compile the production WebUSB callbacks and arbitration against a fake bus."""
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize("echo", [0, 1])
def test_webusb_transport(tmp_path, echo):
    root = Path(__file__).resolve().parents[2]
    host = root / "tools/tests/runtime_host"
    output = tmp_path / "webusb-test"
    subprocess.run([
        "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
        "-D_POSIX_C_SOURCE=200809L", "-DCONFIG_ESP_IRIS_TRANSPORT_USB=1",
        "-DCONFIG_ESP_IRIS_TRANSPORT_WEBUSB=1", "-DconfigTICK_RATE_HZ=1000",
        f"-DCONFIG_ESP_IRIS_TEST_WEBUSB_ECHO={echo}",
        "-include", str(host / "sdkconfig.h"),
        "-I", str(host), "-I", str(root / "include"), "-I", str(root / "src"),
        "-I", str(root / "tools/tests/webusb_host"),
        str(root / "tools/tests/webusb_host/main.c"), "-o", str(output),
    ], check=True, timeout=30)
    subprocess.run([str(output)], check=True, timeout=10)

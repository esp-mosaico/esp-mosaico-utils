"""Compile and exercise the production WebUSB transport callbacks on the host."""

import subprocess
from pathlib import Path


def test_webusb_descriptors(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    host = root / "tools/tests/runtime_host"
    output = tmp_path / "webusb-descriptors-test"
    subprocess.run(
        [
            "cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
            "-Wno-unused-parameter",
            "-D_POSIX_C_SOURCE=200809L", "-DCONFIG_ESP_IRIS_TRANSPORT_USB=1",
            "-DCONFIG_ESP_IRIS_TRANSPORT_WEBUSB=1", "-DconfigTICK_RATE_HZ=1000",
            "-include", str(host / "sdkconfig.h"),
            "-I", str(host), "-I", str(root / "include"), "-I", str(root / "src"),
            "-I", str(root / "tools/tests/webusb_host"),
            str(root / "tools/tests/webusb_host/descriptors.c"),
            "-o", str(output),
        ],
        check=True,
        timeout=30,
    )
    subprocess.run([str(output)], check=True, timeout=10)

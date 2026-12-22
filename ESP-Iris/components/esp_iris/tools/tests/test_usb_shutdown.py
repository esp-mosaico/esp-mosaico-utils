"""Stop S31/P4 USB DMA before CPU reset without tearing down a running worker."""
import os
import re
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize(("target", "auto_download"), [
    ("esp32s31", 0),
    ("esp32s31", 1),
    ("esp32p4", 0),
])
@pytest.mark.parametrize("host_wait_ms", [0, 1500])
@pytest.mark.parametrize("tick_rate_hz", [100, 1000])
def test_usb_shutdown_ownership_and_initialization_rollback(
    tmp_path, target, auto_download, host_wait_ms, tick_rate_hz
):
    tests = Path(__file__).resolve().parent
    source = tests.parents[1] / "src/esp_iris_transport_usb.c"
    for name in re.findall(r'#include "([^"]+)"', source.read_text()):
        header = tmp_path / name
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text((source.parent / name).read_text() if name == "esp_iris_usb_download.h"
                          else '#include "sdk.h"\n')
    copied = tmp_path / source.name
    copied.write_text(source.read_text())
    output = tmp_path / "usb-shutdown-test"
    defines = [
        "-DCONFIG_ESP_IRIS_USB_AUTO_DOWNLOAD=" + str(auto_download),
        "-DCONFIG_ESP_IRIS_USB_CONSOLE_HOST_WAIT_MS=" + str(host_wait_ms),
        "-DconfigTICK_RATE_HZ=" + str(tick_rate_hz),
        '-DUSB_SOURCE="' + str(copied) + '"',
    ]
    if target == "esp32p4":
        defines.append("-DCONFIG_IDF_TARGET_ESP32P4=1")
    subprocess.run([
        "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
        *defines,
        "-I" + str(tmp_path), "-I" + str(tests / "usb_host"),
        str(tests / "usb_host/main.c"), "-o", str(output),
    ], check=True, capture_output=True, timeout=30)
    subprocess.run([str(output)], check=True, capture_output=True, timeout=10)
    subprocess.run([str(output)], check=True, capture_output=True, timeout=10,
                   env={**os.environ, "IRIS_USB_SHUTDOWN_RACE": "1"})

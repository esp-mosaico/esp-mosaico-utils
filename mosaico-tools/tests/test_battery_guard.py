"""Run the actual device worker against a deterministic clock, bus and power switch."""
import shutil
import subprocess
from pathlib import Path

import pytest


def test_battery_worker(tmp_path):
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        pytest.skip("C compiler required")
    root = Path(__file__).resolve().parents[1]
    guard = root / "components/esp_mosaico_battery_guard"
    for name in ("bsp/esp_mosaico.h", "driver/i2c_master.h", "esp_log.h", "esp_timer.h",
                 "freertos/FreeRTOS.h", "freertos/task.h", "tusb.h", "esp_iris.h"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.touch()
    (tmp_path / "esp_err.h").write_text(
        "#pragma once\ntypedef int esp_err_t;\n"
        "enum {ESP_OK, ESP_FAIL, ESP_ERR_INVALID_STATE, ESP_ERR_INVALID_RESPONSE, ESP_ERR_NO_MEM};\n")
    binary = tmp_path / "guard.exe"
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", tmp_path,
                    "-I", guard, "-I", guard / "include", guard / "policy.c",
                    root / "tests/fixtures/battery/contract.c", "-o", binary], check=True)
    subprocess.run([binary], check=True, timeout=10)


def test_portable_battery_preview(tmp_path):
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        pytest.skip("C compiler required")
    root = Path(__file__).resolve().parents[1]
    view = root / "components/esp_mosaico_battery_guard/include"
    program = tmp_path / "preview.c"
    program.write_text(r"""
#include "mosaico_battery_preview.h"
#include <assert.h>
int main(void) {
    mosaico_battery_preview_t test = mosaico_battery_preview();
    char text[MOSAICO_BATTERY_TEXT_SIZE];
    mosaico_battery_snapshot_t v = mosaico_battery_preview_at(test, 0);
    if (!getenv("MOSAICO_BATTERY_PREVIEW")) {
        assert(!test.scenario && !mosaico_battery_blocks_input(v));
        return 0;
    }
    assert(v.percent == 20 && !mosaico_battery_blocks_input(v));
    mosaico_battery_text(v, test.chinese, text);
    assert(strstr(text, test.chinese ? "请充电" : "Low battery"));
    for (unsigned i = 0; i < 3; ++i) {
        v = mosaico_battery_preview_at(test, 5000 + 1000 * i);
        assert(v.percent == 5 && v.seconds == 3 - i && mosaico_battery_blocks_input(v));
    }
    v = mosaico_battery_preview_at(test, 7500);
    assert(v.powered && !mosaico_battery_blocks_input(v));
}
""", encoding="utf-8")
    import os
    binary = tmp_path / "preview.exe"
    subprocess.run([cc, "-std=c11", "-Wall", "-Werror", "-I", view, program, "-o", binary], check=True)
    env = os.environ.copy()
    env.pop("MOSAICO_BATTERY_PREVIEW", None)
    subprocess.run([binary], env=env, check=True)
    for lang in ("zh", "en"):
        subprocess.run([binary], env=dict(env, MOSAICO_BATTERY_PREVIEW=lang + ":cycle"), check=True)

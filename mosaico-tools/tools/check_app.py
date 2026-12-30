#!/usr/bin/env python3
"""Compile a trusted generated GSP application's real startup and controller on the host."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/template_contracts"
GUARD = ROOT / "components/esp_mosaico_battery_guard/include"


def compile_host(cc, directory, sources, includes, name):
    exe = directory / (name + ".exe")
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                    *(f"-I{x}" for x in includes), *sources, "-o", exe], check=True, timeout=45)
    return exe


def startup(cc, root, tmp):
    for name in ("esp_err.h", "nvs.h", "nvs_flash.h", "mbedtls/platform_util.h",
                 "esp_gsp_esp_lcd.h", "esp_iris.h", "esp_log.h", "iris_ota_support.h",
                 "iris_screen_mirror.h", "ui_bundle.h"):
        header = tmp / name
        header.parent.mkdir(parents=True, exist_ok=True)
        header.write_text('#include "config_sdk.h"\n')
    recovery = ROOT / "components/esp_mosaico_app_recovery"
    exe = compile_host(cc, tmp, [
        root / "components/app_config/app_config.c", root / "main/main.c",
        recovery / "mosaico_shared.c", recovery / "mosaico_system_settings.c",
        FIX / "config_contract.c",
    ], [tmp, FIX, GUARD, recovery / "include", ROOT / "include",
        *(root / "components" / name / "include" for name in ("app_config", "app_display", "app_hello"))],
        "startup")
    subprocess.run([exe], cwd=tmp, check=True, timeout=10)
    print("PASS startup: normal, guard failure, missing bundle, failed display and shared settings", flush=True)


def interaction(cc, root, tmp, scenario):
    """Bind only callbacks and setters present in the supplied scene."""
    app = root / "components/app_hello"
    scene = json.loads((app / "ui/main.json").read_bytes())
    steps = json.loads(scenario.read_bytes())
    if not isinstance(steps, list) or not steps:
        raise ValueError("Expected a nonempty list of actions and expectations")

    def identifier(value):
        if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", value):
            raise ValueError("Expected a C identifier for screen, callback or binding")
        return value

    screen = identifier(scene["screen"])
    bindings, callbacks = {}, set()
    declarations = ['#include "esp_gsp.h"']
    definitions = []
    for obj in scene["objects"]:
        if obj.get("callback"):
            name = identifier(obj["callback"])
            if name not in callbacks:
                callbacks.add(name)
                fn = f"bool gsp_{screen}_event_is_{name}(const esp_gsp_event_t *event)"
                declarations.append(fn + ";")
                definitions.append(fn + ' { return event && event_name && !strcmp(event_name, "' + name + '"); }')
        if not obj.get("bind"):
            continue
        name = identifier(obj["bind"])
        target = obj.get("bind_target", "text")
        if target == "resource" and name == "setup_qr":
            continue  # Device-only QR canvas; never expose it to the host.
        if name in bindings or target not in ("text", "visible"):
            raise ValueError(f"Duplicate or unsupported binding: {name} ({target})")
        arg, expr = ("bool v", 'v ? "true" : "false"') if target == "visible" else ("const char *v", "v")
        fn = f"esp_gsp_err_t gsp_{screen}_{name}_set_{target}(esp_gsp_handle_t ui, {arg})"
        declarations.append(fn + ";")
        definitions.append(fn + f" {{ assert(ui); return record({len(bindings)}, {expr}); }}")
        bindings[name] = len(bindings)

    # Only a setter called by the controller can supply an observed value.
    actions = ["int main(void) {", "struct fake_ui ui = {0};", "app_hello_handle_t handle = NULL;",
               "assert(app_hello_create(&ui, &handle) == ESP_GSP_OK && handle);"]
    for name in ("battery_notice", "battery_modal", "battery_text", "battery_critical_text"):
        if name not in bindings:
            raise ValueError(f"Missing battery UI binding: {name}")
    actions.extend([
        'if (getenv("MOSAICO_BATTERY_PREVIEW")) {',
        'advance(&ui, 200);',
        f'expect({bindings["battery_notice"]}, "warning", "true");',
        f'assert(values[{bindings["battery_text"]}][0]);',
        'advance(&ui, 4800);',
        f'expect({bindings["battery_modal"]}, "countdown", "true");',
        f'assert(values[{bindings["battery_critical_text"]}][0]);',
        'advance(&ui, 2600);',
        f'expect({bindings["battery_modal"]}, "charging", "false");',
        'assert(app_hello_destroy(&handle) == ESP_GSP_OK); return 0; }',
    ])
    seen = {}
    transition = False
    for i, step in enumerate(steps):
        if not isinstance(step, dict) or set(step) - {"tap", "ms", "expect"}:
            raise ValueError(f"Invalid scenario step {i}")
        if "tap" in step:
            name = identifier(step["tap"])
            if name not in callbacks:
                raise ValueError(f"Unknown scene callback: {name}")
            actions.append(f'tap(&ui, "{name}");')
        ms = step.get("ms", 0)
        if type(ms) is not int or not 0 <= ms <= 86400000:
            raise ValueError("Expected 0..86400000 milliseconds")
        actions.append(f"advance(&ui, {ms});")
        if not isinstance(step.get("expect", {}), dict):
            raise ValueError("Expected a binding-to-value object")
        for name, value in step.get("expect", {}).items():
            if name not in bindings or not isinstance(value, (str, bool)):
                raise ValueError(f"Unknown binding or invalid expectation: {name}")
            if isinstance(value, bool):
                value = str(value).lower()
            if "\0" in value:
                raise ValueError("Embedded NUL in expectation")
            transition |= name in seen and seen[name] != value and ("tap" in step or ms > 0)
            seen[name] = value
            literal = json.dumps(value, ensure_ascii=False)
            actions.append(f'expect({bindings[name]}, "{name}", {literal});')
    if not transition:
        raise ValueError("Assert two different values of the same binding across steps")
    actions.extend(["assert(app_hello_destroy(&handle) == ESP_GSP_OK);", "return 0;", "}"])
    declarations.append(f"#define BINDING_COUNT {len(bindings)}")
    (tmp / "bundle_gsp.h").write_text("\n".join(declarations), encoding="utf-8")
    (tmp / "scenario.inc").write_text("\n".join(definitions + actions), encoding="utf-8")
    # Compile a copy of the harness so the generated header precedes the Hello fixture.
    source = tmp / "interaction.c"
    shutil.copyfile(FIX / "interaction.c", source)
    exe = compile_host(cc, tmp, [app / "app_hello.c", source], [tmp, FIX, app / "include", root / "components/app_phone/include", GUARD], "interaction")
    env = os.environ.copy()
    env.pop("MOSAICO_BATTERY_PREVIEW", None)
    subprocess.run([exe], cwd=tmp, env=env, check=True, timeout=15)
    for lang in ("zh", "en"):
        subprocess.run([exe], cwd=tmp, env=dict(env, MOSAICO_BATTERY_PREVIEW=lang + ":cycle"),
                       check=True, timeout=15)
    print("PASS battery bindings: warning, countdown and cancellation (zh/en host cycles)")
    print(f"PASS controller: {len(steps)} steps (host callbacks, no rendering)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--scenario", type=Path, help="JSON tap/timer/binding expectations")
    args = parser.parse_args()
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        parser.error("Host C compiler required")
    with tempfile.TemporaryDirectory() as work:
        startup(cc, args.project.resolve(), Path(work))
        if args.scenario:
            interaction(cc, args.project.resolve(), Path(work), args.scenario)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"App check failed: {exc}")

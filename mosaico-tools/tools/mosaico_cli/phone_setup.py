"""Opt-in trusted LAN enrollment for a newly generated Hello World application."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import zlib


def _placeholder() -> bytes:
    """Unshared, opaque, unscaled RGB canvas for a version 6 QR plus quiet zone."""
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    size = 294
    rows = (b"\x00" + b"\xff" * (size * 3)) * size
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def _scene(source: bytes, charset: str) -> bytes:
    scene = json.loads(source)
    objects = scene["objects"]
    # Insert before the guard overlays, retaining the original parent indices.
    index = next(i for i, obj in enumerate(objects) if obj.get("bind") == "battery_notice")
    items = []

    def add(kind, parent, x, y, w, h, **props):
        items.append(dict(type=kind, parent=parent, x=x, y=y, w=w, h=h, **props))
        return index + len(items) - 1

    def label(parent, y, width, text, name, size=20):
        add("label", parent, 0, y, width, 38, text=text, font_size=size, fg_color="#ffffff",
            text_align="center", name=name, bind=name, bind_target="text",
            font="fonts/Setup.otf", font_charset=charset)

    # Replace the decorative four-square mark with a real action.
    for obj in objects:
        if obj.get("type") == "container" and obj["x"] >= 410 and obj["y"] < 70 and obj["w"] == 18:
            obj["hidden"] = True
    entry = add("button", -1, 298, 24, 148, 50, radius=14, bg_color="#134944",
                name="setup_open", callback="setup_open")
    label(entry, 6, 148, "Setup", "setup_entry")
    panel = add("container", -1, 0, 0, 480, 480, bg_color="#102422", name="setup_panel",
                bind="setup_panel", bind_target="visible", hidden=True)
    label(panel, 20, 480, "Phone setup", "setup_title")
    label(panel, 54, 480, "Trusted Wi-Fi only", "setup_hint", 16)
    guide = add("container", panel, 40, 120, 400, 238, bg_color="#193733", radius=22,
                name="setup_guide", bind="setup_guide", bind_target="visible")
    for i, text in enumerate(("1. Connect to Wi-Fi", "2. Scan with your phone", "3. Confirm on this device")):
        label(guide, 40 + i * 60, 400, text, "setup_step_" + str(i))
    code = add("container", panel, 93, 98, 294, 294, bg_color="#ffffff", hidden=True,
               name="setup_code", bind="setup_code", bind_target="visible")
    add("image", code, 0, 0, 294, 294, name="setup_qr", bind="setup_qr",
        bind_target="resource", image="setup.png", codec="raw")
    for x, name, text in [(46, "setup_cancel", "Back"), (248, "setup_accept", "Continue")]:
        button = add("button", panel, x, 404, 186, 52, radius=12, bg_color="#23675e",
                     name=name, callback=name, bind=name, bind_target="visible")
        label(button, 7, 186, text, name + "_label")
    for obj in objects[index:]:
        if obj.get("parent", -1) >= index:
            obj["parent"] += len(items)
    objects[index:index] = items
    return (json.dumps(scene, ensure_ascii=False, indent=2) + "\n").encode()


def enable(files: dict[str, bytes], tools: Path, template: Path, name: str) -> None:
    if template != (tools / "templates/hello_world/mosaico-template.json").resolve():
        raise ValueError("--phone-setup requires the bundled hello_world template")
    source = tools / "examples/phone_setup"
    starter = source / "starter"
    phone = "components/app_phone/"
    app = "components/app_hello/"
    for item in ("enrollment.hpp", "device.hpp", "profile.js"):
        files[phone + item] = (source / item).read_bytes()
    # NVS namespaces have a 15-character limit. Isolate even long project names.
    space = "app" + hashlib.sha256(name.encode()).hexdigest()[:12]
    files[phone + "device.hpp"] = files[phone + "device.hpp"].replace(b'"daily_line"', f'"{space}"'.encode())
    for item in ("app_phone.cpp", "CMakeLists.txt", "README.md"):
        files[phone + item] = (starter / item).read_bytes()
    files[phone + "include/app_phone.h"] = (starter / "app_phone.h").read_bytes()
    files["phone_check.json"] = (starter / "phone_check.json").read_bytes()
    files[app + "phone_ui.h"] = (starter / "phone_ui.h").read_bytes()
    for item in ("Setup.otf", "LICENSE-Setup.txt"):
        files[app + "ui/fonts/" + item] = (starter / item).read_bytes()
    files[app + "ui/setup.png"] = _placeholder()
    charset = (starter / "charset.txt").read_text(encoding="utf-8").strip() + " "
    files[app + "ui/main.json"] = _scene(files[app + "ui/main.json"], charset)
    files["sdkconfig.defaults"] += b"\nCONFIG_LV_USE_QRCODE=y\nCONFIG_ESP_WIFI_ENABLED=y\n"

    def replace(path, before, after):
        if files[path].count(before.encode()) != 1:
            raise ValueError(f"Phone setup integration point changed in {path}")
        files[path] = files[path].replace(before.encode(), after.encode())

    replace("CMakeLists.txt", "list(APPEND EXTRA_COMPONENT_DIRS",
            'list(APPEND EXTRA_COMPONENT_DIRS\n'
            '    "${MOSAICO_UTILS_ROOT}/mosaico-tools/components/esp_mosaico_settings"\n'
            '    "${MOSAICO_UTILS_ROOT}/mosaico-tools/components/esp_mosaico_settings_web"')
    replace(app + "host/CMakeLists.txt", "INCLUDE_DIRECTORIES ../include",
            "INCLUDE_DIRECTORIES ../include ../../app_phone/include")
    replace(app + "CMakeLists.txt", "PRIV_REQUIRES ", "PRIV_REQUIRES app_phone ")
    # Never expose live QR credentials through the starter's Iris screenshot RPC.
    replace("CMakeLists.txt", '\n    "${MOSAICO_UTILS_ROOT}/mosaico-tools/components/esp_mosaico_gsp_iris"', "")
    replace("main/CMakeLists.txt", " esp_mosaico_gsp_iris ", " ")
    replace("main/main.c", '#include "iris_screen_mirror.h"\n', "")
    for call in ("iris_screen_mirror_init()", "iris_screen_mirror_attach(application.ui)"):
        replace("main/main.c", f"    ESP_ERROR_CHECK({call});\n", "")
    replace("README.md", "Hello World does not start a Wi-Fi connection; use the loaded snapshot when\nadding a device networking component.",
            "Phone setup connects only on local request.")
    replace("AGENTS.md", "Hello World demonstrates reading configuration. Add connection lifecycle and\nretry behavior in a device networking component when the application needs it;",
            "Use the app_phone network owner for trusted LAN setup;")
    files["README.md"] = (starter / "README.md").read_bytes() + b"\n" + files["README.md"]
    markers = json.loads((starter / "profile-markers.json").read_text(encoding="utf-8"))
    replace(phone + "profile.js", markers["demo_name"], json.dumps([name, name]))
    for hint in markers["demo_hints"]:
        replace(phone + "profile.js", hint, "")
    files["AGENTS.md"] = (b"Keep the phone setup overlay, app_phone worker, physical confirmation and battery priority. "
                          b"Do not enable remote screenshots of the private QR. See components/app_phone/README.md.\n\n"
                          + files["AGENTS.md"])

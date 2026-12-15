"""Keep the Recovery bundle contract, image descriptor, and manifest checks working without repo binaries."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

import pytest


def _make_bundle(directory: Path, version: str = "0.5.0") -> Path:
    tools = Path(__file__).resolve().parents[1]
    boot_intent_path = tools / "tools/boot_intent.py"
    spec = importlib.util.spec_from_file_location("boot_intent_fixture", boot_intent_path)
    boot_intent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(boot_intent)

    contract = json.loads((tools / "product_contract.json").read_text(encoding="utf-8"))
    directory.mkdir(parents=True, exist_ok=True)

    app = bytearray(b"\xff" * 512)
    app[0] = 0xE9
    app[213] = 1
    app[32:36] = (0xABCD5432).to_bytes(4, "little")
    ver_bytes = version.encode("ascii") + b"\x00"
    proj_bytes = b"vibe-mode\x00"
    app[48:48 + len(ver_bytes)] = ver_bytes
    app[80:80 + len(proj_bytes)] = proj_bytes

    payloads = {
        "bootloader": ("bootloader.bin", 0x2000, b"\xe9" + b"\x00" * 255),
        "partition_table": ("partition-table.bin", 0x8000, b"\xaa\x50" + b"\x00" * 3070),
        "ota_data": ("ota_data_initial.bin", 0x9000, boot_intent.bootstrap_image()),
        "recovery": ("vibe-mode.bin", 0x20000, bytes(app)),
    }
    images = {}
    for key, (filename, offset, data) in payloads.items():
        (directory / filename).write_bytes(data)
        images[key] = {
            "file": filename,
            "offset": f"0x{offset:x}",
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    manifest = {
        "schema_version": 3,
        "compatibility": contract["compatibility"],
        "project": "vibe-mode",
        "profile": "recovery",
        "version": version,
        "target": "esp32s31",
        "idf_version": "188e3e55bb2",
        "source": {"commit": "0" * 40, "dirty": False},
        "layout": {
            "recovery_partition": {
                "name": "vibe_mode",
                "subtype": "test",
                "offset": "0x20000",
                "size": "0x1c0000",
            },
            "application_partition": {
                "name": "main_app",
                "subtype": "ota_0",
                "offset": "0x210000",
            },
        },
        "initial_boot": {
            "partition": "vibe_mode",
            "ota_data_image": "ota_data_initial.bin",
            "expected_mode": "recovery",
        },
        "security": {"secure_boot": False, "flash_encryption": False},
        "images": images,
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return directory


def test_prebuilt_recovery_release_contract(tmp_path):
    directory = _make_bundle(tmp_path / "recovery")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 3
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.+-]+)?", manifest["version"])
    assert len(manifest["version"]) <= 31
    assert manifest["target"] == "esp32s31"
    assert manifest["compatibility"]["recovery_abi"] == 2
    assert manifest["compatibility"]["layout_id"] == "mosaico-retained-test-2m-v2"
    assert manifest["layout"]["recovery_partition"]["subtype"] == "test"
    assert manifest["initial_boot"]["partition"] == "vibe_mode"
    assert manifest["initial_boot"]["expected_mode"] == "recovery"
    offsets = {"bootloader": 0x2000, "partition_table": 0x8000,
               "ota_data": 0x9000, "recovery": 0x20000}
    for name, offset in offsets.items():
        item = manifest["images"][name]
        data = (directory / item["file"]).read_bytes()
        assert int(item["offset"], 0) == offset
        assert len(data) == item["size"]
        assert hashlib.sha256(data).hexdigest() == item["sha256"]
    recovery = (directory / manifest["images"]["recovery"]["file"]).read_bytes()
    assert recovery[0] == 0xE9
    assert int.from_bytes(recovery[32:36], "little") == 0xABCD5432
    assert recovery[48:80].split(b"\0", 1)[0] == manifest["version"].encode()
    assert recovery[80:112].split(b"\0", 1)[0].decode() == manifest["project"]
    assert recovery[213] == 1
    assert len(recovery) <= 0x1C0000
    assert (directory / "bootloader.bin").stat().st_size <= 0x6000
    ota_data = (directory / "ota_data_initial.bin").read_bytes()
    assert ota_data == b"\xff" * 32 + b"MOSAICO-BOOT-02!" + b"\xff" * (0x2000 - 48)


def test_old_reviewed_bundle_is_not_accepted_by_02_tools(tmp_path):
    from mosaico_cli.errors import EnvironmentError
    from mosaico_cli.recovery import load_bundle

    (tmp_path / "manifest.json").write_text(json.dumps({"schema_version": 2}))
    with pytest.raises(EnvironmentError, match="schema is obsolete"):
        load_bundle(tmp_path, "esp32s31")


def test_reviewed_bundle_is_accepted_by_02_tools(tmp_path):
    from mosaico_cli.recovery import load_bundle

    bundle = _make_bundle(tmp_path / "recovery")
    manifest = load_bundle(bundle, "esp32s31")
    assert manifest == json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))

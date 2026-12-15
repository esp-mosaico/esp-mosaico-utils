"""Tests for multi-source Vibe Mode Recovery API resolution, caching, and unpinned install."""

from __future__ import annotations

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading
from types import SimpleNamespace
from unittest import mock

import pytest
from mosaico_cli import commands, recovery_feed
from mosaico_cli.cli import build_parser
from mosaico_cli.errors import EnvironmentError, RecoveryRequiredError, SelectionError
from mosaico_cli.product_contract import (
    COMPATIBILITY,
    CONTRACT_PATH,
    MINIMUM_RECOVERY_VERSION as CONTRACT_MINIMUM_VERSION,
)
from mosaico_cli.recovery import MINIMUM_RECOVERY_VERSION, load_bundle, recovery_verification_details
from mosaico_cli.recovery_feed import cache_root as actual_cache_root
from test_cli import REPOSITORY, WORKSPACE, workspace_for


def _below_version(version: str) -> str:
    (major, minor, patch), _ = recovery_feed.parse_recovery_version(version)
    if patch > 0:
        return f"{major}.{minor}.{patch - 1}"
    if minor > 0:
        return f"{major}.{minor - 1}.9"
    if major > 0:
        return f"{major - 1}.9.9"
    raise ValueError(f"Cannot derive a version below {version!r}")


def _above_version(version: str, *, minor_step: int = 1) -> str:
    (major, minor, _patch), _ = recovery_feed.parse_recovery_version(version)
    return f"{major}.{minor + minor_step}.0"


MIN_VERSION = CONTRACT_MINIMUM_VERSION
BELOW_MIN_VERSION = _below_version(MIN_VERSION)
ABOVE_MIN_VERSION = _above_version(MIN_VERSION, minor_step=1)
HIGHER_VERSION = _above_version(MIN_VERSION, minor_step=2)


def test_minimum_recovery_version_single_source_of_truth():
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    expected = contract["minimum_recovery_version"]
    assert CONTRACT_MINIMUM_VERSION == expected
    assert MINIMUM_RECOVERY_VERSION == expected
    assert recovery_feed.MINIMUM_RECOVERY_VERSION == expected
    recovery_feed.parse_recovery_version(expected)


@pytest.fixture(autouse=True)
def isolated_recovery_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(recovery_feed, "cache_root", lambda target: tmp_path / "cache" / target)
    monkeypatch.delenv("MOSAICO_RECOVERY_DIR", raising=False)


@pytest.mark.parametrize("configured", [None, "", "custom"])
def test_cache_root_follows_idf_tools_path(tmp_path, monkeypatch, configured):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    if configured is None:
        monkeypatch.delenv("IDF_TOOLS_PATH", raising=False)
    else:
        monkeypatch.setenv("IDF_TOOLS_PATH", str(tmp_path / configured) if configured else "")
    tools_root = tmp_path / "custom" if configured else tmp_path / "home" / ".espressif"
    assert actual_cache_root("esp32s31") == tools_root / "esp-mosaico" / "vibe-mode-firmware" / "esp32s31"


def _bootstrap_bytes() -> bytes:
    tools = Path(__file__).resolve().parents[1] / "tools"
    spec = importlib.util.spec_from_file_location("boot_intent_feed_test", tools / "boot_intent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.bootstrap_image()


def _make_release_files(
    version: str,
    *,
    compatibility: dict[str, object] | None = None,
    target: str = "esp32s31",
) -> tuple[dict[str, bytes], dict[str, object]]:
    compat = dict(compatibility or COMPATIBILITY)
    app = bytearray(b"\xff" * 512)
    app[0] = 0xE9
    app[213] = 1
    app[32:36] = (0xABCD5432).to_bytes(4, "little")
    ver_bytes = version.encode("ascii") + b"\x00"
    app[48:48 + len(ver_bytes)] = ver_bytes
    app[80:90] = b"vibe-mode\x00"

    raw_images = {
        "bootloader": ("bootloader.bin", 0x2000, b"\xe9" + version.encode("ascii") + b"\x00" * 200),
        "partition_table": ("partition-table.bin", 0x8000, b"\xaa\x50" + b"\x00" * 3070),
        "ota_data": ("ota_data_initial.bin", 0x9000, _bootstrap_bytes()),
        "recovery": ("vibe-mode.bin", 0x20000, bytes(app)),
    }
    images_meta = {}
    files_bytes: dict[str, bytes] = {}
    for key, (filename, offset, payload) in raw_images.items():
        files_bytes[filename] = payload
        images_meta[key] = {
            "file": filename,
            "offset": f"0x{offset:x}",
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
    manifest = {
        "schema_version": 3,
        "compatibility": compat,
        "project": "vibe-mode",
        "profile": "recovery",
        "version": version,
        "target": target,
        "idf_version": "188e3e55bb2",
        "source": {"commit": "a" * 40, "dirty": False},
        "layout": {
            "recovery_partition": {"name": "vibe_mode", "subtype": "test", "offset": "0x20000", "size": "0x1c0000"},
            "application_partition": {"name": "main_app", "subtype": "ota_0", "offset": "0x210000"},
        },
        "initial_boot": {"partition": "vibe_mode", "ota_data_image": "ota_data_initial.bin", "expected_mode": "recovery"},
        "security": {"secure_boot": False, "flash_encryption": False},
        "images": images_meta,
    }
    files_bytes["manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    return files_bytes, manifest


def _build_feed_entry(
    version: str,
    files_bytes: dict[str, bytes],
    manifest: dict[str, object],
    primary_base: str,
    secondary_base: str,
) -> dict[str, object]:
    files_meta = {}
    for key, filename in (
        ("manifest", "manifest.json"),
        ("bootloader", "bootloader.bin"),
        ("partition_table", "partition-table.bin"),
        ("ota_data", "ota_data_initial.bin"),
        ("recovery", "vibe-mode.bin"),
    ):
        payload = files_bytes[filename]
        files_meta[key] = {
            "file": filename,
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "urls": [
                f"{primary_base}/{version}/{filename}",
                f"{secondary_base}/{version}/{filename}",
            ],
        }
    return {
        "version": version,
        "bundle_schema_version": 3,
        "target": manifest["target"],
        "compatibility": manifest["compatibility"],
        "files": files_meta,
    }


class _StaticHandler(BaseHTTPRequestHandler):
    routes: dict[str, tuple[int, bytes]] = {}
    requests: list[str] = []

    def do_GET(self) -> None:  # noqa: N802
        self.__class__.requests.append(self.path)
        status, body = self.__class__.routes.get(self.path, (404, b"not found"))
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def _start_server(routes: dict[str, tuple[int, bytes]]) -> tuple[ThreadingHTTPServer, str, list[str]]:
    requests: list[str] = []

    class Handler(_StaticHandler):
        pass

    Handler.routes = routes
    Handler.requests = requests
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}", requests


def test_feed_failover_artifact_failover_and_cache_reuse():
    files_compat, manifest_compat = _make_release_files(ABOVE_MIN_VERSION)
    files_abi3, manifest_abi3 = _make_release_files(
        HIGHER_VERSION, compatibility={**COMPATIBILITY, "recovery_abi": 3}
    )

    server1, url1, req1 = _start_server({})
    server2, url2, req2 = _start_server({})
    try:
        feed_payload = {
            "schema_version": 1,
            "product": "esp-mosaico-vibe-mode",
            "channel": "stable",
            "latest_version": HIGHER_VERSION,
            "releases": [
                _build_feed_entry(HIGHER_VERSION, files_abi3, manifest_abi3, f"{url1}/files", f"{url2}/files"),
                _build_feed_entry(ABOVE_MIN_VERSION, files_compat, manifest_compat, f"{url1}/files", f"{url2}/files"),
            ],
        }
        server1.RequestHandlerClass.routes = {
            "/feed.json": (503, b"unavailable"),
            f"/files/{ABOVE_MIN_VERSION}/vibe-mode.bin": (200, b"tampered-bytes"),
        }
        server2.RequestHandlerClass.routes = {
            "/feed.json": (200, json.dumps(feed_payload).encode("utf-8")),
            **{f"/files/{ABOVE_MIN_VERSION}/{name}": (200, data) for name, data in files_compat.items()},
        }

        bundle_dir, resolved_manifest = recovery_feed.resolve_reviewed_bundle(
            "esp32s31",
            api_urls=[f"{url1}/feed.json", f"{url2}/feed.json"],
        )
        assert resolved_manifest["version"] == ABOVE_MIN_VERSION
        assert load_bundle(bundle_dir, "esp32s31") == manifest_compat
        assert "/feed.json" in req1
        assert f"/files/{ABOVE_MIN_VERSION}/vibe-mode.bin" in req1
        assert f"/files/{ABOVE_MIN_VERSION}/vibe-mode.bin" in req2

        # Second call reuses the verified cache without any HTTP request.
        req1.clear()
        req2.clear()
        cached_dir, cached_manifest = recovery_feed.resolve_reviewed_bundle(
            "esp32s31",
            api_urls=[f"{url1}/feed.json", f"{url2}/feed.json"],
        )
        assert cached_dir == bundle_dir
        assert cached_manifest == manifest_compat
        assert req2 == ["/feed.json"]
        assert not any(p.startswith("/files/") for p in req2)

        # Offline resolution selects the cached bundle without touching HTTP.
        req1.clear()
        req2.clear()
        offline_dir, offline_manifest = recovery_feed.resolve_reviewed_bundle(
            "esp32s31", offline=True
        )
        assert offline_dir == bundle_dir
        assert offline_manifest == manifest_compat
        assert req1 == [] and req2 == []
    finally:
        server1.shutdown()
        server2.shutdown()


def test_feed_skips_releases_below_minimum_version_and_rejects_below_minimum_request():
    files_low, manifest_low = _make_release_files(BELOW_MIN_VERSION)
    files_min, manifest_min = _make_release_files(MIN_VERSION)
    server, url, requests = _start_server({})
    try:
        feed_payload = {
            "schema_version": 1,
            "product": "esp-mosaico-vibe-mode",
            "latest_version": MIN_VERSION,
            "releases": [
                _build_feed_entry(BELOW_MIN_VERSION, files_low, manifest_low, f"{url}/files", f"{url}/files"),
                _build_feed_entry(MIN_VERSION, files_min, manifest_min, f"{url}/files", f"{url}/files"),
            ],
        }
        server.RequestHandlerClass.routes = {
            "/feed.json": (200, json.dumps(feed_payload).encode("utf-8")),
            **{f"/files/{BELOW_MIN_VERSION}/{name}": (200, data) for name, data in files_low.items()},
            **{f"/files/{MIN_VERSION}/{name}": (200, data) for name, data in files_min.items()},
        }

        with pytest.raises(SelectionError, match="older than the minimum supported version"):
            recovery_feed.resolve_reviewed_bundle(
                "esp32s31", version=BELOW_MIN_VERSION, api_urls=[f"{url}/feed.json"]
            )
        assert requests == []

        bundle_dir, resolved_manifest = recovery_feed.resolve_reviewed_bundle(
            "esp32s31", api_urls=[f"{url}/feed.json"]
        )
        assert resolved_manifest["version"] == MIN_VERSION
        assert load_bundle(bundle_dir, "esp32s31") == manifest_min
    finally:
        server.shutdown()


def test_feed_rejects_tampered_payload_across_all_sources():
    files_compat, manifest_compat = _make_release_files(ABOVE_MIN_VERSION)
    server, url, _ = _start_server({})
    try:
        feed_payload = {
            "schema_version": 1,
            "product": "esp-mosaico-vibe-mode",
            "latest_version": ABOVE_MIN_VERSION,
            "releases": [
                _build_feed_entry(ABOVE_MIN_VERSION, files_compat, manifest_compat, f"{url}/a", f"{url}/b")
            ],
        }
        server.RequestHandlerClass.routes = {
            "/feed.json": (200, json.dumps(feed_payload).encode("utf-8")),
            **{f"/a/{ABOVE_MIN_VERSION}/{name}": (200, data) for name, data in files_compat.items()},
            **{f"/b/{ABOVE_MIN_VERSION}/{name}": (200, data) for name, data in files_compat.items()},
            f"/a/{ABOVE_MIN_VERSION}/bootloader.bin": (200, b"bad-a"),
            f"/b/{ABOVE_MIN_VERSION}/bootloader.bin": (200, b"bad-b"),
        }
        with pytest.raises(EnvironmentError, match="Failed to download verified bootloader.bin"):
            recovery_feed.resolve_reviewed_bundle("esp32s31", api_urls=[f"{url}/feed.json"])
    finally:
        server.shutdown()


def test_feed_explicit_version_and_local_bundle_override(tmp_path):
    local_bundle = tmp_path / f"local-{MIN_VERSION}"
    files_min, manifest_min = _make_release_files(MIN_VERSION)
    local_bundle.mkdir()
    for name, data in files_min.items():
        (local_bundle / name).write_bytes(data)

    resolved_dir, resolved = recovery_feed.resolve_reviewed_bundle(
        "esp32s31", bundle_dir=local_bundle
    )
    assert resolved_dir == local_bundle.resolve()
    assert resolved == manifest_min

    with pytest.raises(SelectionError, match=f"expected {ABOVE_MIN_VERSION!r}"):
        recovery_feed.resolve_reviewed_bundle(
            "esp32s31", bundle_dir=local_bundle, version=ABOVE_MIN_VERSION
        )

    old_bundle = tmp_path / f"local-{BELOW_MIN_VERSION}"
    files_old, _ = _make_release_files(BELOW_MIN_VERSION)
    old_bundle.mkdir()
    for name, data in files_old.items():
        (old_bundle / name).write_bytes(data)

    with pytest.raises(EnvironmentError, match="older than the minimum supported version"):
        recovery_feed.resolve_reviewed_bundle("esp32s31", bundle_dir=old_bundle)

    with pytest.raises(EnvironmentError, match="No cached verified Vibe Mode"):
        recovery_feed.resolve_reviewed_bundle("esp32s31", offline=True)


def test_install_accepts_ota_upgraded_vibe_mode_without_pinning(tmp_path, monkeypatch):
    for accepted_version in (MIN_VERSION, ABOVE_MIN_VERSION):
        verified, details = recovery_verification_details(
            "dev-1",
            {"firmware_mode": "recovery", "app_version": accepted_version, "capability_names": ["ota"]},
            minimum_version=MINIMUM_RECOVERY_VERSION,
        )
        assert verified is True
        assert details["minimum_version"] == MINIMUM_RECOVERY_VERSION

    rejected, _ = recovery_verification_details(
        "dev-1",
        {"firmware_mode": "recovery", "app_version": BELOW_MIN_VERSION, "capability_names": ["ota"]},
        minimum_version=MINIMUM_RECOVERY_VERSION,
    )
    assert rejected is False

    project = tmp_path / "app"
    project.mkdir()
    image = project / "app.bin"
    image.write_bytes(b"app")
    pt = project / "partition-table.bin"
    pt.write_bytes(b"pt")
    artifacts = SimpleNamespace(
        image=image,
        elf=project / "app.elf",
        map_file=project / "app.map",
        partition_table=pt,
        project_name="app",
        project_version="1.0.0",
        target="esp32s31",
    )
    arguments = SimpleNamespace(
        project=str(project),
        skip_build=True,
        gateway_profile=None,
        device_id=None,
        validation="elf-sha256",
        timeout=30,
    )
    context = SimpleNamespace(
        workspace=workspace_for(tmp_path),
        repository=REPOSITORY,
        directory=tmp_path,
        log_path=tmp_path / "install.log",
        status=lambda *_args: None,
        note=lambda *_args: None,
    )
    session = SimpleNamespace(started_local=False)
    live_status = {
        "device_id": "dev-1",
        "firmware_mode": "recovery",
        "app_version": ABOVE_MIN_VERSION,
        "capability_names": ["ota"],
        "boot_id": 77,
    }
    monkeypatch.setattr(commands, "resolve_project", lambda *_a, **_kw: project)
    monkeypatch.setattr(commands, "discover_artifacts", lambda *_a, **_kw: artifacts)
    monkeypatch.setattr(commands, "ensure_gateway", lambda *_a, **_kw: session)
    monkeypatch.setattr(commands, "connected_devices", lambda *_a, **_kw: [live_status])
    monkeypatch.setattr(commands, "gateway_json", lambda *_a, **_kw: live_status)
    monkeypatch.setattr(commands, "load_bundle", mock.Mock(side_effect=AssertionError("must not load local bundle")))
    ota = mock.Mock(
        return_value={
            "result": {
                "recovery": {
                    "device_id": "dev-1",
                    "recovery_version": ABOVE_MIN_VERSION,
                    "boot_id": 77,
                }
            }
        }
    )
    monkeypatch.setattr(commands, "run_ota", ota)
    result = commands.install(arguments, context)
    assert result["status"] == "succeeded"
    assert "recovery_version" not in ota.call_args.kwargs["preconditions"]
    assert "partition_table_sha256" in ota.call_args.kwargs["preconditions"]

    # Reject below-minimum Vibe Mode when unpinned
    low_status = {**live_status, "app_version": BELOW_MIN_VERSION}
    monkeypatch.setattr(commands, "connected_devices", lambda *_a, **_kw: [low_status])
    monkeypatch.setattr(commands, "gateway_json", lambda *_a, **_kw: low_status)
    with pytest.raises(RecoveryRequiredError):
        commands.install(arguments, context)

    # Reject explicit --recovery-version below minimum
    pinned_low = SimpleNamespace(**vars(arguments), recovery_version=BELOW_MIN_VERSION)
    with pytest.raises(SelectionError, match="older than the minimum supported version"):
        commands.install(pinned_low, context)


def test_cli_rejects_reviewed_flags_with_current_source():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["recover", "--source", "current", "--source-path", "vibe", "--offline"])
    parsed = parser.parse_args([
        "recover", "--recovery-version", "0.5.0", "--recovery-api-url", "https://example.invalid/manifest.v1",
    ])
    assert parsed.recovery_version == "0.5.0"
    assert parsed.recovery_api_url == ["https://example.invalid/manifest.v1"]

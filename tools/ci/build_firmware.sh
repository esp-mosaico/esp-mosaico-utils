#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
iris_root="$repository_root/ESP-Iris"
build_group="${1:-all}"

usage() {
    echo "usage: $0 [all|baseline|multichip|media|ota|system]" >&2
    exit 2
}

[[ "$#" -le 1 ]] || usage

build_iris() {
    local name="$1"
    local project="$2"
    local defaults="${3:-}"
    local profile="${4:-}"
    local target="${5:-}"
    local build_dir="$iris_root/build-ci-$name"
    local arguments=(
        -C "$iris_root/components/esp_iris/$project"
        -B "$build_dir"
        -D "SDKCONFIG=$build_dir/sdkconfig"
    )
    if [[ -n "$defaults" ]]; then
        arguments+=(-D "SDKCONFIG_DEFAULTS=$defaults")
    fi
    if [[ -n "$profile" ]]; then
        arguments+=(-D "ESP_IRIS_BUILD_PROFILE=$profile")
    fi
    if [[ -n "$target" ]]; then
        arguments+=(-D "IDF_TARGET=$target")
    fi
    idf.py "${arguments[@]}" build
}

build_baseline() {
    build_iris tcp examples/minimal "" tcp
    build_iris usb examples/minimal sdkconfig.usb.defaults usb
    build_iris usj examples/minimal sdkconfig.usj.defaults usj
    build_iris multi examples/minimal sdkconfig.multi.defaults
    build_iris tcp-wifi examples/tcp_wifi
    build_iris tcp-pairing examples/tcp_pairing
    build_iris rpc-jobs examples/rpc_jobs
    build_iris rpc-jobs-usj examples/rpc_jobs sdkconfig.usj.defaults usj
}

build_multichip() {
    build_iris c2-uart test_apps/services_c2 "" uart esp32c2
    build_iris h2-usj test_apps/services_h2 "" usj esp32h2
    build_iris esp32-uart test_apps/services_uart "" uart esp32
}

build_media() {
    build_iris display-input examples/display_input
    build_iris media-streams examples/media_streams
    build_iris media-rgb888 examples/media_streams 'sdkconfig.defaults;sdkconfig.rgb888.defaults'
    build_iris media-jpeg examples/media_streams 'sdkconfig.defaults;sdkconfig.jpeg.defaults'
    build_iris media-png examples/media_streams 'sdkconfig.defaults;sdkconfig.png.defaults'
    build_iris file-transfer examples/file_transfer
    build_iris lifecycle examples/lifecycle
}

build_ota() {
    build_iris crash-recovery examples/crash_recovery sdkconfig.recovery.defaults
    build_iris crash-application examples/crash_recovery sdkconfig.application.defaults
    build_iris ota-recovery examples/ota sdkconfig.recovery.defaults
    build_iris ota-a examples/ota
    build_iris ota-b examples/ota sdkconfig.candidate.defaults
    build_iris ota-rollback examples/ota sdkconfig.rollback.defaults
    build_iris ota-application examples/ota sdkconfig.application.defaults
    build_iris ota-fallback examples/ota sdkconfig.fallback.defaults
    build_iris ota-project-match examples/ota sdkconfig.project-match.defaults
}

build_system() {
    build_iris services-usb test_apps/services_usb
    build_iris coredump test_apps/coredump
    build_iris system-inventory test_apps/system_inventory
    build_iris system-update test_apps/system_update
    build_iris disabled test_apps/disabled

    local recovery_build="$repository_root/build-ci-recovery"
    local ci_bundle="$recovery_build/ci-reviewed-bundle"
    python - "$repository_root" "$ci_bundle" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

repo = Path(sys.argv[1])
bundle = Path(sys.argv[2])
bundle.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(repo / "mosaico-tools" / "tools"))
from boot_intent import bootstrap_image

contract = json.loads((repo / "mosaico-tools" / "product_contract.json").read_text(encoding="utf-8"))
files = {
    "bootloader": ("bootloader.bin", 0x2000, b"\xe9" + b"\x00" * 255),
    "partition_table": ("partition-table.bin", 0x8000, b"\xaa\x50" + b"\x00" * 3070),
    "ota_data": ("ota_data_initial.bin", 0x9000, bootstrap_image()),
    "recovery": ("vibe-mode.bin", 0x20000, b"\xe9" + b"\x00" * 511),
}
images = {}
for key, (filename, offset, data) in files.items():
    (bundle / filename).write_bytes(data)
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
    "version": "0.2.0",
    "target": "esp32s31",
    "idf_version": "ci-fixture",
    "source": {"commit": "ci-fixture", "dirty": False},
    "layout": {
        "recovery_partition": {"name": "vibe_mode", "subtype": "test", "offset": "0x20000", "size": "0x1c0000"},
        "application_partition": {"name": "main_app", "subtype": "ota_0", "offset": "0x210000"},
    },
    "initial_boot": {"partition": "vibe_mode", "ota_data_image": "ota_data_initial.bin", "expected_mode": "recovery"},
    "security": {"secure_boot": False, "flash_encryption": False},
    "images": images,
}
(bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY
    idf.py \
        -C "$repository_root/mosaico-tools/recovery" \
        -B "$recovery_build" \
        -D "SDKCONFIG=$recovery_build/sdkconfig" \
        -D "RECOVERY_PREBUILT_DIR=$ci_bundle" \
        mosaico-recover-prepare

    local application_build="$repository_root/build-ci-recovery-app"
    idf.py \
        -C "$repository_root/mosaico-tools/tests/firmware/recovery_app" \
        -B "$application_build" \
        -D "SDKCONFIG=$application_build/sdkconfig" \
        build
}

check_artifact_budgets() {
    python "$iris_root/tools/check_esp_iris_budgets.py" \
        --group artifacts_bytes \
        --output "$iris_root/budget-results.json"
}

case "$build_group" in
    baseline) build_baseline ;;
    multichip) build_multichip ;;
    media) build_media ;;
    ota) build_ota ;;
    system)
        build_system
        check_artifact_budgets
        ;;
    all)
        build_baseline
        build_multichip
        build_media
        build_ota
        build_system
        check_artifact_budgets
        ;;
    *) usage ;;
esac

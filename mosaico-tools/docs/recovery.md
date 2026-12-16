# Base firmware recovery (`recover`)

`mosaico.py recover` prepares a base bundle and submits a single local Gateway
operation to flash via ROM Download Mode and verify Vibe Mode.

For normal application updates over Iris, see
[Device operations](device-operations.md).

## Reviewed bundles and cache

By default (`--source reviewed`), `recover` fetches an ABI-compatible Vibe Mode
bundle from the public multi-source Recovery API using the `recovery/` staging
project, verifies its SHA-256 hashes, and caches it locally without needing a
private source checkout.

To inspect published versions, verify release metadata, or download precompiled
bundles manually, visit the
[Vibe Mode release page](https://vibe-mode.mosaico.esp-claw.com/). For normal
online workflows, you do not need to download bundles manually—`mosaico.py
recover` fetches and verifies them automatically from these default read-only
manifest sources (in priority order):

1. Primary: `https://vibe-mode.mosaico.esp-claw.com/api/v1/recovery/stable/manifest.v1`
2. Fallback: `https://dl.espressif.com/AE/mosaico/recovery/stable/manifest.v1.json`

Override the default API list with `--recovery-api-url` or `recovery.api_urls`
in `.mosaico.json`.

- **Minimum supported version**: the minimum allowed Vibe Mode version is
  defined in a single place—`minimum_recovery_version` in
  [product_contract.json](../product_contract.json)—and enforced across
  Recovery API selection, offline cache reuse, local `--recovery-bundle-dir`
  overrides, `iris app-update` verification, and generated System Update
  manifests.
- **Cache location**: reviewed bundles are cached under
  `~/.espressif/esp-mosaico/vibe-mode-firmware/<target>/<version>/`
  (`%USERPROFILE%\.espressif` on Windows). If `IDF_TOOLS_PATH` is set, it
  replaces `~/.espressif` as the cache root.
- **Offline reuse**: pass `--offline` to reuse the newest cached reviewed
  bundle (or specify `--recovery-version`). Bundles cached in the previous
  platform-specific state directory are not moved automatically; run online once
  to populate the new cache before using `--offline`.

## Local precompiled bundle override

To use a local precompiled bundle instead of the Recovery API and cache (for
example, a bundle downloaded manually from the
[Vibe Mode release page](https://vibe-mode.mosaico.esp-claw.com/) for offline
or air-gapped environments):

```sh
python mosaico.py recover --recovery-bundle-dir /path/to/vibe-mode-bundle
```

Alternatively, set `MOSAICO_RECOVERY_DIR`, or add `"bundle_dir"` under
`"recovery"` in `.mosaico.json`:

- Configuration paths in `.mosaico.json` resolve relative to that file; CLI and
  environment paths resolve relative to the calling shell.
- Precedence when multiple are set: `--recovery-bundle-dir` >
  `MOSAICO_RECOVERY_DIR` > `recovery.bundle_dir`.
- The directory must contain a schema-version 3 `manifest.json` and all four
  declared images: bootloader, partition table, OTA data, and Vibe Mode (a
  single `.bin` file is not a complete bundle).
- The tool verifies target, Recovery compatibility, image sizes, and SHA-256
  hashes. If `--recovery-version` is set, the local bundle version must match.
  An invalid local bundle reports an error instead of falling back to a
  download.

## Candidate source builds

Building or validating against an unpublished Vibe Mode source project requires
explicit `current` arguments:

```sh
python mosaico.py recover --source current --source-path /path/to/firmware/vibe-mode
python mosaico.py iris app-update --recovery-source current --recovery-source-path /path/to/firmware/vibe-mode
```

Source paths are relative to the calling shell, must point to the Vibe Mode
firmware project itself, and are rejected with `--source reviewed`. The
prepared candidate is read from `PATH/build-mosaico-vibe-mode/recovery-current/`.
Current-source candidate builds do not replace the reviewed Recovery cache.

## ROM targeting, locking, and Device ID upgrade

- **Automatic admission and MAC targeting**: `recover` attempts automatic
  ESP-Iris admission before ROM detection; only an absent target allows recovery
  to proceed to ROM selection. When multiple ESP32-S31 devices are already in
  ROM Download Mode, select by factory eFuse Base MAC:

  ```sh
  python mosaico.py recover --hardware-mac 30:ed:a0:12:34:56 --source current --source-path /path/to/firmware/vibe-mode
  ```

  The CLI probes every registered ROM endpoint without writing, re-verifies the
  MAC immediately before flashing, and verifies the same MAC in Vibe Mode after
  re-enumeration.
- **Operation locks and timeouts**: ROM probes and flashing use process-owned
  endpoint locks and retain the operation ID, raw executor output, and
  verification evidence. A wait timeout leaves an active writer protected—inspect
  its `operation-status` before retrying. A completed failed operation releases
  its device reservation. The CLI and Workbench expose `offline`, `connecting`,
  `idle`, `busy`, and `needs-recovery` states independently of project
  ownership and firmware mode.
- **Upgrading from older ESP-Iris releases**: the live Device ID changes once
  from the NVS-stored random value to a deterministic hardware-derived value.
  The Gateway keeps the old ID and history offline; refresh saved `--device-id`
  values with `python mosaico.py iris list`. Upgrade Vibe Mode and normal
  firmware together, as mixed versions use different identity schemes. Pairing
  tokens and other retained NVS state are preserved.

# Migrating to mosaico-tools 0.2

Version 0.2 uses Gateway API major 2, Iris wire version 2, and
`esp-iris-system-update/0.2` bundles. Older devices, Gateways, and bundles must
be handled in a separate 0.1 environment; there is no compatibility parser,
protocol switching, or automatic artifact conversion.

## Compatibility boundary and state isolation

- Host project sessions, device ownership, and base-firmware validation records
  are isolated in the `esp-mosaico/0.2` state directory.
- Mosaico Ideas credentials and resume records also live there, so sign in again
  with `account login`.
- The old 0.1 state directory remains unchanged and is not imported
  automatically. Tools do not read, move, or delete old validation records, or
  take over a still-running older Gateway.
- Python dependency environments are separate from mutable device state; the old
  source-directory `.venv` is no longer reused.

## Entry points and workspace configuration

- Use `mosaico-tools/mosaico.py` directly or via the consuming workspace's root
  `mosaico.py` launcher. The former `mosaico.py` in the Vibe Mode directory, its
  Python forwarding package, and old build-script paths have been removed.
- Integrate applications through the
  [application integration guide](application-integration.md) and rebuild with
  the new test-partition contract. Changing an old bundle's version string alone
  is insufficient.
- Workspace `.mosaico.json` uses `schema_version: 2`; schema 1 is rejected
  immediately without a runtime converter. Recreate `.mosaico.json` for the
  current paths.
- The template descriptor schema is independent of the workspace schema and
  still uses `schema_version: 1`.

## Command mapping

Update command paths in automation scripts; legacy forms have no compatibility
aliases:

| Old path | 0.2 path |
| --- | --- |
| `init` | `project init` |
| `install` | `iris app-update` |
| `system-update` | `iris system-update` |
| `list` | `iris list` |
| `monitor` | `iris logs` |
| `memory` / `crash` / `rpc` | `iris memory` / `iris crash` / `iris rpc` |
| `session run` / `session status` | `iris run` / `iris status` |
| `device claim` / `release` / `reconcile` | `iris claim` / `iris release` / `iris reconcile` |
| `enter-recovery` / `recovery-wifi` | `iris test enter-recovery` / `iris test recovery-wifi` |

Unchanged top-level commands such as `doctor` and `recover` remain available.

## Updates, artifacts, and serial connections

- By default, use `iris system-update` to install a new project, partition
  layout, or resources, and `iris app-update` to update application code when
  the complete partition table is unchanged. Both require a separate high-speed
  USB or TCP data link.
- With only UART or USB Serial/JTAG, logs, RPC, status, and on-demand screenshots
  remain available, while Iris firmware updates fail explicitly. This
  restriction does not affect native `idf.py flash monitor` or base recovery
  through ROM Download Mode.
- Before writing a local project's System Update, the tools verify bundle and
  build-image hashes and archive BIN, ELF, and map files in the project Gateway
  for later crash decoding by full ELF hash. Installing with `--bundle` alone
  has no project debug files and never infers or borrows an ELF from another
  build.
- For an explicit serial connection, pass `--endpoint` and `--baudrate` (for
  example, `iris run --endpoint PORT --baudrate 74880`, or on initial-connection
  commands such as `iris claim` and `iris device-status`). The default baud rate
  is `115200` and must match the device's native console configuration.
  Explicitly specifying a USB Serial/JTAG port authorizes connecting to that
  console; automatic discovery does not proactively open Serial/JTAG or generic
  UART bridges. Live Device ID verification after handshake is still required.

## Base firmware recovery and candidate validation

- If matching 0.2 base firmware is already installed, stop the owning Gateway and
  use stock `idf.py monitor` or native flashing tools directly.
- For blank devices, devices fully flashed by third-party tools, or devices
  still running an older layout, run `recover` first, then verify live identity,
  mode, and product contract. See the
  [Recovery migration guide](../../docs/recovery-iris-migration.md) for erase/write
  scope and boot intent details.
- Reviewed Vibe Mode bundles (`--source reviewed`, the default for `recover` and
  `app-update`) are fetched from the public multi-source Recovery API and cached
  locally under `~/.espressif/esp-mosaico/vibe-mode-firmware/<target>/<version>/`
  (or supplied offline via `--recovery-bundle-dir`, `MOSAICO_RECOVERY_DIR`, or
  `recovery.bundle_dir`).
- To test unpublished candidate firmware from a local Vibe Mode source tree,
  run:

  ```sh
  python mosaico.py recover --source current --source-path /path/to/vibe-mode
  python mosaico.py iris app-update --recovery-source current --recovery-source-path /path/to/vibe-mode
  ```

  This validates against the prepared candidate without modifying or replacing
  the reviewed Recovery cache, and never falls back to another base bundle when
  the candidate is missing. Ordinary `app-update` validates against the
  reviewed bundle by default.

# ESP-Mosaico Utils

ESP-Mosaico Utils contains the ESP-Iris device link, Web Workbench and
ESP-Mosaico application toolchain. Vibe Mode uses ESP-Iris for installation and
device maintenance; ROM Download Mode is the chip-level flashing program.
Recovery commands, protocol identifiers and ABI names remain stable.

## Repository layout

| Path | Contents |
| --- | --- |
| [`ESP-Iris/`](ESP-Iris/README.md) | ESP-Iris component, Developer Gateway and Web Workbench (0.2.x) |
| [`mosaico-tools/`](mosaico-tools/README.md) | Host CLI and build runner (0.2.x), templates, public Recovery ABI, application adapter and bootloader integration |
| [`shared/`](shared/README.md) | GSP tool acquisition and Ideas display-resource generation |

See [component boundaries](docs/component-boundaries.md) for ownership and
public integration entry points.

The Gateway serves the committed Web Workbench without Node.js. Frontend
contributors regenerate and commit
`ESP-Iris/components/esp_iris/tools/frontend/dist` with their source changes.

## Use from an application workspace

Pin this repository once and resolve Iris and Tools from the same revision.
Run device commands through the consuming workspace's root `mosaico.py`.
The workspace owns `.mosaico.json`, applications, BSP pins and device evidence.

Vibe Mode firmware is no longer stored in `firmware/recovery/`; reviewed bundles
are downloaded and cached automatically by `mosaico.py` (or browse and download
published bundles from the
[Vibe Mode release page](https://vibe-mode.mosaico.esp-claw.com/)). See
[Base firmware recovery](mosaico-tools/docs/recovery.md) and the
[Mosaico Tools README](mosaico-tools/README.md) for details.

```sh
# Fetches and caches the latest ABI-compatible reviewed Vibe Mode bundle.
python mosaico.py recover --source reviewed

# Requires an explicitly supplied firmware project.
python mosaico.py recover --source current --source-path /path/to/firmware/vibe-mode

# Validate an app against that project's prepared candidate.
python mosaico.py iris app-update --recovery-source current --recovery-source-path /path/to/firmware/vibe-mode
```

Source paths are relative to the current working directory. `current` without a
path fails before building or accessing a device. See
[application integration](mosaico-tools/docs/application-integration.md) and
[0.2 migration](mosaico-tools/docs/migration-0.2.md).

## Development

Start with [AGENTS.md](AGENTS.md) and use [WORKFLOW.md](WORKFLOW.md) for the
check matching the changed owner. Ordinary edits use focused tests and cached
builds. Full host, frontend and firmware checks remain available in CI.

Vibe Mode, ESP-Iris and ESP-Mosaico Tools have independent versions and release
tags: `vX.Y.Z`, `esp-iris-vX.Y.Z` and `esp-mosaico-tools-vX.Y.Z`, respectively.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. The
[Contributions Guide](docs/en/contribute/index.md)
([中文](docs/zh_CN/contribute/index.md)) covers the contribution workflow, local
checks and the Contributor License Agreement. First-time contributors sign
Espressif's CLA through the CLA Assistant; the agreement text is in
[docs/en/contribute/contributor-agreement.md](docs/en/contribute/contributor-agreement.md)
([中文](docs/zh_CN/contribute/contributor-agreement.md)).

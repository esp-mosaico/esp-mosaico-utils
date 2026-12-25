# Application integration

Vibe Mode is the retained maintenance firmware that runs ESP-Iris; ROM
Download Mode is the chip flashing path without Iris. Recovery component paths,
ABI identifiers, and protocol names retain their technical spelling. The 0.2
implementation uses **Recovery ABI 2** and the `mosaico-retained-test-2m-v2`
partition layout. See the [0.2 migration guide](migration-0.2.md).

For installing Vibe Mode and adding optional Iris logging to an existing
application, start with the [Recovery migration guide](../../docs/recovery-iris-migration.md).
The integration below covers the complete Mosaico application build, preview,
and update workflow.

## Project and game templates

### Application templates (`project init` and `project sim`)

Mosaico Tools owns `templates/hello_world/mosaico-template.json` and the public
`mosaico.py project init` and `project sim` commands. Project creation requires
Python 3.10+, Git 2.28+, and this `esp-mosaico-utils` checkout, with no ESP-IDF,
BSP, or connected device required.

Template schema v1 provides `workspace`, `template`, `utils`, `tools`, `bsp`,
`esp_iris`, and `engine` path anchors. Paths are rendered relative to each output
file. `workspace.init_template` in `.mosaico.json` remains configurable.

### Game templates (`game create` / `new` / `prepare`)

- `game create` (or `game new`) defaults to the tools-owned
  `templates/blank_game/mosaico-template.json`.
- Passing `--template` with `shooter`, `sky-hop`, `tower-defense`, `last-zone`,
  `living-worlds`, or `neon-rift-rally` downloads the published Registry example
  via `idf.py create-project-from-example`, then copies its private shared
  launcher and Board.
- The blank template uses the exclusive application writer; Engine copies also
  refuse to overwrite an existing project. Firmware Engine dependencies are
  pinned to Registry `0.1.1` without a local source override.
- `mosaico.py game prepare` downloads the matching Host/blank-game source
  archive specified by `raylib-toolchain.json`, verifies its SHA-256, and
  atomically caches it under the workspace run directory. Game creation,
  simulation, and builds prepare it on demand; blank creation `--dry-run` does
  not download it.
- `game prepare --example last_zone_extraction --json` returns a separately
  downloaded Registry example path. First download requires the configured
  ESP-IDF SDK; cached examples can be located and copied offline. Named-game
  builds use this Registry example cache.
- An explicit `dependencies.raylib` in `.mosaico.json` selects developer
  Host/blank-game sources without changing Registry examples or the
  application's component dependency.

The blank game provides shared C state/update/rendering with separate device and
Host adapters, generated project identity, and the retained Vibe Mode layout. It
uses the Engine shared native launcher and selected Board for display, input,
and hardware access. Its Iris wrapper explicitly selects `esp_mosaico_raylib_iris`
for USB startup, screenshot/pointer registration, and first-frame health
acceptance, and contains no game assets, GSP canvas placeholder, or external
resource partition. Host and native targets share the same
`raylib_lite_game_module_v1()` implementation.

### Shared Git and quality management profile

All project and game creators supplement missing files from the tools-owned
profile (`templates/common/git_quality/mosaico-template.json`) and initialize an
independent Git repository on `main`:

- This profile provides configuration and guides; its hooks invoke
  `tools/quality/check_project.py` in the same `esp-mosaico-utils` checkout used
  by the workspace rather than copying the checker into applications.
- Existing template-owned configuration is preserved and reported; paths that
  conflict as files/directories fail creation.
- Project creation does not install hooks or create an initial commit. The
  generated quality guide documents enabling `pre-commit`, its eight check
  categories, and manual Cppcheck analysis against the compilation database.
- Custom templates keep schema v1 and their own application layout.
- JSON output adds `git` (`status`/`branch`) and `quality` (`guide`,
  `preserved_files`, and setup commands); `files` includes management files and
  excludes `.git` metadata. `--dry-run` reports planned setup without writing or
  downloading examples.

## Standard ESP-IDF application integration

Normal ESP-IDF applications integrate Mosaico builds and OTA support as follows:

1. Include `mosaico-tools/cmake/mosaico_idf_project.cmake` before `project()`,
   supplying `MOSAICO_BSP_ROOT` for the board-owned splash handoff.
2. Add `mosaico-tools/components/esp_mosaico_app_recovery` to
   `EXTRA_COMPONENT_DIRS` and call `iris_ota_support_start()`.
   - This component has no GSP, BSP, or display dependency.
   - Its configure gate validates the effective configuration (including
     existing `sdkconfig` files); the OTA writer itself remains in Vibe Mode.
3. For the ESP32-S31 retained product, keep `CONFIG_ESPTOOLPY_FLASHMODE_QIO=y`
   in both applications and Vibe Mode:
   - Native application flashing also replaces the bootloader, so all retained
     product images must agree on the Flash bus mode.
   - Shared defaults and build/host checks enforce this setting, including on
     reused builds (independent third-party IDF examples are exempt).
   - The pinned SDK intentionally emits `--flash-mode dio` for the bootloader
     image even when QIO is selected because its bootloader enables quad mode
     during initialization. Verify `CONFIG_ESPTOOLPY_FLASHMODE_QIO=y` and
     `CONFIG_ESPTOOLPY_FLASHMODE_VAL=1` in the effective configuration; do not
     override the generated flashing arguments.

### Applications built with another ESP-IDF release

The retained bootloader is built with the pinned ESP-IDF. On the ESP32-S31 its
`rtc_clk_init()` powers the BBPLL down unless the USB-Serial-JTAG console is
enabled, leaving the application to enable the PLLs it uses; applications built
with the pinned ESP-IDF enable the BBPLL on demand.

ESP-IDF v6.1.0 never enables the BBPLL on the ESP32-S31: its own bootloader
leaves the PLL running. Started by the retained bootloader, such an application
stops the first time a peripheral switches to a BBPLL-derived clock, for
example a UART on `PLL_F80M`, until the watchdog resets the chip and the trial
start returns to Vibe Mode.

Build applications with the pinned ESP-IDF where possible. An application that
must use another release powers the BBPLL up before any driver starts, for
example from a constructor, with the register writes of the pinned ESP-IDF's
`clk_ll_bbpll_enable()`; on a BBPLL that is already running they change
nothing. One such implementation is the
[XiaoTai launcher part](https://github.com/tangeai/xiaotai-esp32/blob/v0.5.5/sdk/parts/xiaotai_part_launcher/esp-idf/launcher.c#L22-L45).

## Optional ESP-GSP UI integration

For applications using ESP-GSP and the MOSGSP resource format:

- **Components**:
  - `mosaico-tools/components/esp_mosaico_gsp_bundle` (`ui_bundle_open`)
  - `mosaico-tools/components/esp_mosaico_gsp_iris` (`iris_screen_mirror_init` /
    `attach`), which owns the display-presenter link wrapper. Application display
    and touch policy stay in the template's `app_display` component.
- **CMake rules**:
  - Include `cmake/gsp_compiler.cmake` before IDF to resolve the pinned GSPC.
  - Include `cmake/gsp_bundle.cmake` in the application component, then call
    `mosaico_gsp_add_ui_bundle(${COMPONENT_LIB} "ui/main.json")`.
  - Keep authored scenes and fonts under the owning component's `ui/`
    directory; generated bindings and bundles remain build outputs.
  - Vibe Mode uses its own lightweight UI and does not require GSP or GSPC.
- **Upgrading ESP-GSP**:
  - Update Tools and the application's ESP-GSP dependency together. CMake
    selects GSPC from the project's `.gspc_version`, then a matching installed
    component, then [the Tools default](../.gspc_version). The
    [simulator pin](../gsp-toolchain.json) identifies the expected component
    release during configuration.
  - Reconfigure and rebuild both firmware and MOSGSP resources. CMake
    refreshes recognized compiler caches automatically; if an older custom
    compiler triggers a configuration ABI mismatch on the first reconfigure,
    check the project marker and `GSPC_EXECUTABLE` environment variable, remove
    any stale `GSPC_EXECUTABLE` entry from the CMake cache, and reconfigure.
  - Use `iris system-update` when the resource image changes.

> [!NOTE]
> Raylib integration defaults live in `cmake/defaults/raylib_lite_iris.defaults`;
> that profile is not a standalone project template.

## System Update and native IDF flashing

### System Update bundles

Include `cmake/system_update.cmake` after `project()` to declare System Update
artifacts. Additional data resources use `MOSAICO_SYSTEM_UPDATE_DATA_LABELS` and
per-label `IMAGE`/`TARGET` global properties. Normal application bundles never
replace the retained bootloader.

System Update bundles use `esp-iris-system-update/0.2`. Legacy `/v1` and `/v2`
manifest names are rejected; rebuild older applications and bundles with the
matching tools rather than relabeling manifests.

### Stock `idf.py flash` and `monitor`

With a matching 0.2 base installation, stock `idf.py flash monitor` writes the
normal image to `main_app` (`app/ota_0`, `0x210000`). The generated native flash
manifest also includes the matching product bootloader, partition table, and
standard blank `otadata`; it does not write `vibe_mode` (`app/test`, `0x20000`).
The shared CMake entry point installs the product bootloader selection code.

- Check the complete `flasher_args.json` (including declared resources) before
  device validation. Run `mosaico.py recover` first on a blank or incompatible
  board.
- Default delivery remains `mosaico.py iris system-update` or, for code-only
  changes with an identical full partition table, `iris app-update`. Both
  require the independent Iris data link; UART and USB Serial/JTAG provide
  control, logs, RPC, and on-demand screenshots, not Iris firmware updates.
- Stock IDF ROM flashing is unaffected by the Iris data-link restriction. Close
  the owning Gateway before opening stock `idf.py monitor` on the same console;
  no Iris host extension or protocol-mode switch is needed.
- With High-Speed USB, ROM and application CDC interfaces re-enumerate on reboot.
  The pinned IDF Monitor 1.9.0 exits if its first port-open occurs during that
  gap; start stock `idf.py monitor` after the application port appears. UART and
  USB Serial/JTAG retain their native combined flash/monitor workflow.

### Gateway-coordinated native flashing (`iris flash` / `app-flash`)

For local UART or USB Serial/JTAG development, `mosaico.py` can delegate native
IDF flashing to Gateway and resume the Iris console afterwards:

```sh
python mosaico.py iris flash --project /path/to/app --endpoint /dev/ttyUSB0 --monitor
python mosaico.py iris app-flash --project /path/to/app --endpoint /dev/ttyUSB0 --monitor
```

- `flash` and `app-flash` run the corresponding IDF target. IDF owns initial
  configuration, incremental builds, image selection, validation, and reset
  policy. The wrapper does not prebuild, inspect images, enforce a Mosaico
  partition layout, or hash build outputs. Custom resources registered with an
  IDF target retain native behavior; `--skip-build` is a compatibility no-op.
- Pass extra IDF options unchanged after `--`:

  ```sh
  python mosaico.py iris flash --project /path/to/app --endpoint /dev/ttyUSB0 -- -b 460800 -D SDKCONFIG_DEFAULTS=custom.defaults
  ```

- Select the serial port with `--endpoint` (no working Iris handshake required)
  so Gateway can coordinate ownership, or use `--device-id` for a connected
  board.
- Console baud defaults to `115200` (`--baudrate` overrides it, independent of
  IDF's `-b` flash baud rate). Native output is streamed (to `stderr` in JSON
  mode), and a failing IDF process retains its exit code.
- `--timeout` bounds observation only and never terminates an active port
  writer.
- `--monitor` follows the physical console even before `HELLO`, starting with
  `--reconnect-timeout 0` by default (without `--monitor`, the default is 10
  seconds). `--reconnect-timeout` bounds observation only and does not affect
  the native flash result. Gateway resumes the console without issuing an extra
  reset; because the native tool owns startup timing, early boot output may
  precede attachment.
- A successful write with a missing/mismatched Iris connection or attach failure
  is reported independently. After a timeout or Gateway interruption, inspect
  `iris operation-status OPERATION_ID` or run
  `iris operation-reconcile OPERATION_ID` to confirm worker completion without
  replaying the flash or reset.
- The generic operation and writer live in ESP-Iris; Mosaico supplies the build
  environment and project selection. No Recovery ABI or wire protocol changes
  are involved. This path has host test coverage; hardware acceptance is still
  required for each supported UART adapter and USB Serial/JTAG board.

## User-owned Raylib Lite games

Develop a game in its own repository, then build an Iris installation bundle:

```sh
python mosaico.py game build /path/to/my_game --target iris
# A relative path or --project /path/to/my_game works too.
python mosaico.py game build sky_hop --target iris
```

- **Toolchain and project layout**:
  - Run `mosaico.py game prepare` for the pinned Host/example toolchain, or set
    `dependencies.raylib` in `.mosaico.json` for a local Engine checkout.
  - Named examples and explicit project paths use the same wrapper. Explicit
    projects need a top-level ESP-IDF `CMakeLists.txt` containing `project(...)`
    and a `main/CMakeLists.txt` component, and do not need registration in
    Engine examples.
  - Use the Engine native game lifecycle and shared launcher; this wrapper
    supplies `app_main` through that launcher. Applications with their own
    `app_main` use the standard ESP-IDF integration path above.
- **Isolated builds and Board Manager generation**:
  - The wrapper references the original `main/` and optional `components/`
    children (excluding `gen_bmgr_codes`), keeping component-relative resources
    and `idf_component.yml` dependencies with user source without copying or
    editing source files, manifests, or existing build/`sdkconfig` files.
  - Generated wrapper projects and build outputs live under the workspace run
    directory, keyed separately per source path so equal game names and native
    vs. Iris builds never share `sdkconfig`.
  - Before application configuration, the CLI generates missing Board Manager
    code using pinned generator `0.7.5` in an isolated bootstrap project (`blank`
    uses the pinned Engine's `esp_mosaico` profile; Registry examples use
    `shared/boards/esp-mosaico/bmgr`). Native Board selections cannot leak into
    the Iris build, generation failures leave user source/sdkconfig untouched,
    and existing product configs are validated without overwriting (move any
    incomplete/mismatched component outside `components/` before retrying). No
    global `esp-bmgr-assist` installation or initial failed build is needed.
- **Packaging and configuration**:
  - Default product game builds exclude the retained base bootloader from
    `ALL` and compile the application and resources consumed by System Update.
    Explicit bootloader/flash targets retain IDF's dependencies and size checks.
    Partition offsets, bootloader implementation, and reviewed base binaries
    are unchanged.
  - The wrapper supplies the Engine Board and common native launcher, consumes
    user `sdkconfig.defaults` and `sdkconfig.application.defaults`, enables
    required Iris services and USB management, and applies the product partition
    table from `templates/blank_game/`. A project's own partition CSV and
    top-level CMake build logic are ignored by this wrapper (declare game
    resources and custom component logic in component CMake files, or use
    standard native builds for other layouts).
  - An optional `version.txt` sets the numeric CMake project/bundle version
    (default `1.0.0`); an explicit `CONFIG_APP_PROJECT_VER` still takes
    precedence. `game build` only builds the bundle and does not flash a device.

## Contract and host validation

- `mosaico-tools/product_contract.json` owns host identity and fixed partition
  values; the C ABI remains in `mosaico-tools/include/mosaico_recovery_contract.h`.
  Contract tests verify consistency across the product manifest, configuration,
  and partition tables.
- Run host validation with `pytest mosaico-tools/tests` (hardware acceptance
  remains separate). No consuming workspace source is required, and old
  workspace paths have no forwarding layer—migrate to these public entry points
  and rebuild.

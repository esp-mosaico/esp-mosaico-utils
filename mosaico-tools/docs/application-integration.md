# Application integration

Vibe Mode is the retained firmware that runs ESP-Iris; ROM Download Mode is the
chip flashing path without Iris. Recovery component paths, ABI and protocol
names retain their technical spelling. The 0.2 implementation uses Recovery
ABI 2 and the `mosaico-retained-test-2m-v2` layout. See the
[0.2 migration guide](migration-0.2.md).

For Vibe Mode installation and optional Iris logging in an existing application,
start with the [migration guide](../../docs/recovery-iris-migration.md).
The integration below adds the complete Mosaico application update workflow.

The tools repository owns `templates/hello_world/mosaico-template.json` and the
public `mosaico.py project init` / `project sim` commands. Creation needs Python
3.8+, Git 2.28+ and this utilities checkout, with no IDF, BSP or device requirement.

Template schema v1 provides `workspace`, `template`, `utils`, `tools`, `bsp`,
`esp_iris`, and `engine` path anchors. Paths are rendered relative to each
output file. `workspace.init_template` remains configurable. `game create/new`
defaults to the tools-owned `templates/blank_game/mosaico-template.json`.
`--template shooter`, `sky-hop`, `tower-defense`, `last-zone`, `living-worlds`
or `neon-rift-rally` downloads the published Registry example through
`idf.py create-project-from-example`, then copies its private shared launcher/Board. The blank
template uses the exclusive application writer; Engine copies also refuse to
overwrite an existing project. Firmware Engine dependencies are pinned to Registry `0.1.1` without a local
source override. `mosaico.py game prepare` downloads the matching Host/blank-game
source archive specified by `raylib-toolchain.json`, verifies its SHA-256 and
atomically caches it under the workspace run directory. Game creation, simulation
and builds prepare it on demand; blank creation dry runs do not download it.
`game prepare --example last_zone_extraction --json` returns a separately downloaded
Registry example path. First download needs the configured SDK; cached examples
can be located/copied offline. Named-game builds use this Registry example cache.
An explicit `dependencies.raylib` selects developer Host/blank-game sources,
without changing Registry examples or the application's component dependency.

All creators supplement missing files from the tools-owned project management
profile (`templates/common/git_quality/mosaico-template.json`) and initialize a
separate Git repository on `main`. This profile contains configuration and guides;
its hooks reference `tools/quality/check_project.py` in the same utils checkout
used by the workspace. The checker is maintained and tested centrally, and its
version follows the workspace's pinned utils revision. It is not copied into apps. Existing template
configuration is preserved and reported; paths that conflict as files/directories
are errors. Project creation does not install hooks or make a first commit.
The generated quality guide documents enabling pre-commit, its eight categories
of checks, and manual Cppcheck analysis using the actual compilation database.
Custom templates retain schema v1 and their application layout. The public JSON
result adds `git` (status/branch) and `quality` (guide, preserved files and setup
commands); `files` includes management files but excludes internal Git metadata.
Dry-run reports the planned setup without writing or downloading an example.
Template-owned configuration is discovered and preserved during actual creation.

The blank game provides shared C state/update/rendering with separate device and
Host adapters, generated project identity and the retained Vibe Mode layout. It
uses the Engine shared native launcher and selected Board for display, input,
hardware access. The Iris wrapper explicitly selects `esp_mosaico_raylib_iris`
for USB startup, screenshot/pointer registration and first-frame health acceptance. It contains no game assets,
GSP canvas placeholder or external resource partition. Host and native use the
same `raylib_lite_game_module_v1()` implementation.

Normal apps include `mosaico-tools/cmake/mosaico_idf_project.cmake`
before project(), supplying MOSAICO_BSP_ROOT for the board-owned splash handoff.
Add `mosaico-tools/components/esp_mosaico_app_recovery` to
EXTRA_COMPONENT_DIRS and call iris_ota_support_start(). This component has no
GSP, BSP or display dependency. Its configure gate validates the effective
configuration, including existing sdkconfig files; the OTA writer stays in Vibe Mode.
For the S31 retained product, keep `CONFIG_ESPTOOLPY_FLASHMODE_QIO=y` in both
applications and Vibe Mode. Native application flashing also replaces the
bootloader, so all retained product images must agree on the Flash bus mode.
The shared defaults and both build/host checks
enforce this setting, including reused builds. This product constraint does
not apply to independent third-party IDF examples.

The pinned SDK intentionally emits `--flash-mode dio` for the bootloader image
even when QIO is selected: its bootloader enables quad mode during initialization.
Check `CONFIG_ESPTOOLPY_FLASHMODE_QIO=y` and `CONFIG_ESPTOOLPY_FLASHMODE_VAL=1`
in the effective configuration; do not override the generated flashing arguments.

Optional GSP components are `mosaico-tools/components/esp_mosaico_gsp_bundle`
(ui_bundle_open) and `esp_mosaico_gsp_iris` (iris_screen_mirror_init/attach).
The latter owns the display-presenter link wrapper. Application display and touch
policy stays in the template's `app_display` component. Both components use ESP-GSP
and the MOSGSP resource format.

Use `cmake/gsp_compiler.cmake` before IDF to resolve the pinned GSPC. Include
`cmake/gsp_bundle.cmake` in the application component, then call
`mosaico_gsp_add_ui_bundle(${COMPONENT_LIB} "ui/main.json")`. Keep authored scenes
and fonts under the owning component's `ui/` directory; generated bindings and
bundles remain build outputs.
Vibe Mode uses its own lightweight UI and does not require GSP/GSPC.

When upgrading an existing application, update Tools and the application's
ESP-GSP dependency together. CMake selects GSPC from the project's
`.gspc_version`, then a matching installed component, then
[the Tools default](../.gspc_version). The [simulator pin](../gsp-toolchain.json)
identifies the expected component release during configuration.

Reconfigure and rebuild the firmware and MOSGSP resources. CMake refreshes
recognized compiler caches automatically. An older custom compiler can cause
a configuration ABI mismatch on the first reconfigure. If that happens, check
the project marker and the `GSPC_EXECUTABLE` environment variable, then remove
any stale `GSPC_EXECUTABLE` entry from the CMake cache and reconfigure.
Use a system update when the resource image changes.

Raylib integration defaults live in `cmake/defaults/raylib_lite_iris.defaults`;
that profile is not a separate project template.
Include `cmake/system_update.cmake` after project() to declare System Update
artifacts. Other resources
use MOSAICO_SYSTEM_UPDATE_DATA_LABELS and per-label IMAGE/TARGET global properties.
No normal application bundle replaces the retained bootloader.
The Hello World template therefore excludes the `bootloader` target from the
default build, as product game builds do; explicit bootloader/flash targets keep
IDF's normal dependency and size checks.

With a matching 0.2 base installation, stock `idf.py flash monitor` writes the
normal image to `main_app` (`app/ota_0`, `0x210000`). The generated native flash
manifest also contains the matching product bootloader, partition table and
standard blank otadata; it does not write `vibe_mode` (`app/test`, `0x20000`).
The shared CMake entry point installs the product bootloader selection code.
Check the complete `flasher_args.json`, including declared resources, before
device validation. Use `mosaico.py recover` first on a blank or incompatible board.

The default delivery flow remains `mosaico.py iris system-update` or, for an
identical full partition table and code-only changes, `iris app-update`.
Firmware and file delivery require the independent Iris data link. UART and
USB Serial/JTAG provide control, logs, RPC and on-demand screenshots; they do
not carry Iris firmware updates. Stock IDF ROM flashing is independent of this
restriction. Close the owning Gateway before opening stock monitor on the same
console. No Iris host extension or device protocol-mode switch is needed.
With HS USB, the ROM and application CDC interfaces re-enumerate on reboot.
The pinned IDF Monitor 1.9.0 exits if its first port-open occurs during that
gap; start stock `idf.py monitor` after the application port appears. UART and
USB Serial/JTAG keep their native combined flash/monitor workflow.

For a local UART or USB Serial/JTAG development connection, the workspace
launcher can delegate native IDF flashing to Gateway and resume the existing
Iris console afterwards:

```sh
python mosaico.py iris flash --project /path/to/app --endpoint /dev/ttyUSB0 --monitor
python mosaico.py iris app-flash --project /path/to/app --endpoint /dev/ttyUSB0 --monitor
```

`flash` and `app-flash` execute the corresponding IDF target. IDF owns initial
configuration, incremental builds, image selection, validation and reset policy.
The wrapper does not prebuild, inspect images, enforce a Mosaico partition layout
or hash build outputs. Custom resources registered with an IDF target retain that
target's native behavior. `--skip-build` remains a compatibility no-op; IDF still
runs the target's dependencies. Product installation checks belong to
`system-update`, `app-update` and `recover`.

Pass IDF options unchanged after `--`, for example:

```sh
python mosaico.py iris flash --project /path/to/app --endpoint /dev/ttyUSB0 -- -b 460800 -D SDKCONFIG_DEFAULTS=custom.defaults
```

Select the serial port with `--endpoint` so Gateway can coordinate its ownership.
Native output is streamed (to stderr in JSON mode), and a failing IDF process
retains its exit code. The wrapper's `--timeout` bounds observation only; it does
not terminate a writer still holding the port.

An explicit `--endpoint` requires no working Iris handshake; `--device-id` can
select a connected board instead. Console baud defaults to 115200, with `--baudrate` as an override; this is
independent of IDF's `-b` flash baud rate. `--monitor` follows the physical
console even before HELLO. Without it, Gateway still restores capture/RPC, subject
to the normal project session lifetime. `--reconnect-timeout` only bounds the
connection observation; it does not change the native flash result. After writing,
`--monitor` starts without waiting for an Iris handshake by default
(`--reconnect-timeout 0`; without `--monitor` the default is 10 seconds). A successful
write with a missing/mismatched Iris connection is reported separately. Inspect
`iris operation-status OPERATION_ID` after a timeout instead of blindly replaying
the write. Gateway resumes the console without issuing an additional reset.
The native tool owns startup timing, so early boot output may precede attachment.
An attach failure is reported independently of the successful native command.
After a Gateway interruption, `iris operation-reconcile OPERATION_ID` can
confirm a completed worker result separately from the current Iris connection;
it does not repeat the flash or reset.

The generic operation and writer live in ESP-Iris; Mosaico supplies the build
environment and project selection. No Recovery ABI or wire protocol
changes are involved. This path has host test coverage; hardware acceptance is
still required for each supported UART adapter / USB Serial/JTAG board.

System Update bundles use `esp-iris-system-update/0.2`. The old `/v1` and `/v2`
manifest names are rejected. Rebuild old applications and bundles with the
matching tools instead of relabeling their manifests.

`mosaico-tools/product_contract.json` owns host identity and fixed partition values.
The C ABI remains in `mosaico-tools/include/mosaico_recovery_contract.h`;
contract tests compare the product manifest, configuration and partition tables.

Host validation: run `pytest mosaico-tools/tests`.
Hardware acceptance remains separate from these host checks.
No consumer workspace source is needed. Old workspace paths have no forwarding
layer; consumers migrate to these public entry points and rebuild.

## User-owned Raylib Lite games

Develop a game in its own repository, then build an Iris installation bundle:

```sh
python mosaico.py game build /path/to/my_game --target iris
# A relative path or --project /path/to/my_game works too.
python mosaico.py game build sky_hop --target iris
```

Run `mosaico.py game prepare` for the pinned Host/example toolchain, or explicitly
configure `dependencies.raylib` when developing against a local Engine checkout. Named
examples and explicit project paths use the same wrapper. Explicit projects
need a top-level ESP-IDF `CMakeLists.txt` containing `project(...)` and a
`main/CMakeLists.txt` component. They do not need registration in Engine examples.
Use the Engine native game lifecycle and shared launcher, as demonstrated by its
games. This wrapper supplies `app_main` through that launcher. Applications with
their own `app_main` use the ordinary native build and application integration
path described above.

The wrapper references the original `main/` and optional `components/` children,
excluding the original `gen_bmgr_codes` Board configuration,
so component-relative resources and `idf_component.yml` dependencies stay with
user source. Source files, manifests and existing build/sdkconfig files are not
copied or edited. Generated projects and build output live under the configured
workspace run directory, with separate directories for equal game names at
different paths. Native and Iris builds therefore do not share sdkconfig.

Before application configuration, the CLI generates missing Board Manager code
using pinned generator `0.7.5` in an isolated bootstrap project. The blank template
uses the pinned Engine's `esp_mosaico` profile; Registry examples use their private
`shared/boards/esp-mosaico/bmgr` profile. The wrapper owns its generated component,
so a native Board selection cannot leak into the Iris build. Generation failures
leave the application's sdkconfig and source unchanged. Existing product configs
are validated and never overwritten; preserve an incomplete/mismatched component
outside `components/` before retrying. Native builds preserve existing selections.
No global `esp-bmgr-assist` installation or initial failed build is needed.
Default product game builds exclude the retained base bootloader from `ALL`;
they compile the application and resources consumed by System Update. Explicit
bootloader/flash targets keep IDF's existing dependencies and size checks.
No partition offsets, bootloader implementation or reviewed base binaries change.

The wrapper supplies the Engine Board and common native launcher, then invokes
existing Recovery-first packaging. It consumes user `sdkconfig.defaults` and
`sdkconfig.application.defaults`; Iris-specific defaults enable required application services
and select USB management. The product partition table comes from the shared
`blank_game` template. A project's own partition CSV and top-level CMake build
logic are not used by this wrapper; declare game resources and custom component
logic in component CMake files. Use ordinary native builds for other layouts.

An optional `version.txt` supplies the numeric CMake project/bundle version
(default `1.0.0`). The generated app version default matches it; a game's explicit
`CONFIG_APP_PROJECT_VER` still takes precedence. Installation is a separate
operation through Vibe Mode; the build command does not flash a device.

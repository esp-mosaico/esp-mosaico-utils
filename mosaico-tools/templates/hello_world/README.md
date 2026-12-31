# ESP-Mosaico Hello World

Created with `python mosaico.py project init my_app`.
The same GSP scene and portable C UI run on PC and ESP-Mosaico.

From the workspace root:

```sh
python mosaico.py project sim --project projects/my_app --interactive
python mosaico.py recover
python mosaico.py iris system-update --project projects/my_app
```

Run `recover` before the first install on a blank or unverified device.
Use `system-update` for new apps or changed resources/layouts. Use `app-update`
only for code changes with an identical full partition table and resources.

To add an Iris UART link, run from the generated project directory with ESP-IDF
activated:

```sh
idf.py -B build-uart -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.application.defaults;sdkconfig.uart.defaults" build
```

For USB Serial/JTAG, replace `uart` with `usj` in the build directory and overlay
filename. These optional overlays retain the default transports. UART uses the
UART0 console pins at 115200 baud. Separate build directories keep each generated
`sdkconfig` independent; changing defaults does not override an existing config.

Application components:

- `components/app_config`: device-side shared configuration reads from Vibe Mode.
- `components/app_hello`: portable UI behavior and private controller state.
- `components/app_display`: BSP-to-GSP display and optional touch policy.
- `main`: device startup and dependency composition only.
- `components/app_hello/host`: desktop adapter and its separate CMake build,
  reusing the same controller and public header; excluded from the ESP32 build.
- `components/app_hello/ui/main.json`: authored scene; generated bindings and bundles stay in the build.

`project sim` discovers a unique scene under `components/*/ui/main.json` (or the
older root `ui/main.json`). With multiple scenes, select one using `--scene PATH`,
relative to the project. This previews only that scene; omit `--scene` to run the
PC backend and its compiled application behavior.

Dependency direction is `main -> app_hello -> ESP-GSP`,
`main -> app_display -> BSP/ESP-GSP`, and
`main -> app_config -> esp_mosaico_app_recovery`. No application component depends on
`main` or on its sibling. Public headers live in `include/`; private state stays
in implementation files. Each component README includes its contract and usage.

Device startup reads the saved `wifi_ssid` and `wifi_password` through
`app_config_load_wifi()` and the public `mosaico_shared_get()` API. Configure Wi-Fi
in Vibe Mode; shared values live in `sysmeta/shared` and remain available when
switching to an application. Startup logs availability only and clears the
temporary credentials. Missing or invalid configuration leaves the UI running.
Hello World does not start a Wi-Fi connection; use the loaded snapshot when
adding a device networking component. An empty saved password means an open
network; a missing password key means configuration is incomplete.

For ordinary cross-app strings (such as an agreed `city` or display unit),
configure a custom key in Vibe Mode > Settings > Shared information and follow
the example in [`app_config`](components/app_config/README.md). Keep personal
API keys, service tokens and certificates out of shared information, source and
logs; store them through the application's own dedicated setup flow and private
storage, and preserve NVS on errors. The PC backend does not access device
configuration. [`AGENTS.md`](AGENTS.md) carries these conventions into generated
projects.

When adding behavior, keep `main` as a composition root. Add cohesive `app_*`
components only for independent responsibilities, declare public/private CMake
dependencies explicitly, and keep the graph acyclic. Avoid cross-module globals;
pass handles, context and value snapshots. Keep each public API comment within
three lines, describing its purpose and key preconditions/results. Put detailed
ownership, lifecycle, threading and timeout contracts in the component README;
document units and ranges beside fields.
Third-party dependencies retain upstream names. Pins and workspace overrides live
in `main/idf_component.yml` and the root CMake configuration. Apply local patches
in a dedicated dependency checkout and select it with `override_path`; never edit
`managed_components/` in place.

Projects created with older templates may need to register their local Iris
checkout explicitly so ESP-IDF trusts its `idf.py` extension. Before
`include("${MOSAICO_UTILS_ROOT}/mosaico-tools/cmake/mosaico_idf_project.cmake")`, add:

```cmake
set(MOSAICO_ESP_IRIS_ROOT "${MOSAICO_UTILS_ROOT}/ESP-Iris")
list(APPEND EXTRA_COMPONENT_DIRS "${MOSAICO_ESP_IRIS_ROOT}/components/esp_iris")
```

For a separate Iris checkout, set `MOSAICO_ESP_IRIS_ROOT` to its actual path,
matching `main/idf_component.yml`. Then run `idf.py reconfigure` in the activated
ESP-IDF environment and retry `mosaico.py iris system-update` from the workspace.

Git, editor and hook entry files stay at the root; format rules, project policy
and setup instructions live in `tools/quality/`. See its README to enable hooks.
The `tools/quality/policy.json` prefix rule checks local application component names.
Architecture and API semantics also require code review; formatter/static-analysis
success alone does not establish those contracts.

## Application setup rules

Define each field's purpose, owner, fallback and when changes take effect.
For private credentials use an app-specific enrollment flow and storage with
appropriate protection. A separate NVS namespace alone provides no encryption
or access control. Do not expose secrets in source, chat, logs or host fixtures.

Show only whether credentials are configured. Adding must not overwrite an
existing value. Replace only an existing entry, preserve blank fields and
confirm removal separately. Prefer hot reload, invalidate stale connections
and explain any required restart. Check persistence separately from service
access. After a failure keep the last working configuration and offer retry.

For custom fields, see the selected Tools checkout's optional
`esp_mosaico_settings` and `esp_mosaico_settings_web` components. The starter
does not run a portal. Read system language with
`mosaico_system_language_read()` on launch.

### Settings entry

During design keep any established entry. For a new utility prefer a gear
inside the top-right safe area. Put app language in Settings by default.
A language-only app can use a compact sheet. Verify Back restores the
previous state. Avoid empty menus and unneeded network setup.

### Device settings

Offer a single Scan to configure action on the settings home screen when
needed. The Wi-Fi page manages networks only. Follow system Wi-Fi, language,
volume, brightness, timeout and haptics. For explicit device-wide edits use
the typed API in `mosaico_system_settings.h` if supported, otherwise direct
users to Vibe Mode. Never keep per-app copies. Keep personal keys and business
preferences app-owned. See the selected Tools checkout's
`components/esp_mosaico_app_recovery/SYSTEM_SETTINGS.md`.

### Battery protection

The device starts the Tools battery guard. It shows a low-charge notice
and pauses interaction during the shutdown countdown. Follow system
language for these messages. The default PC preview has no battery.
See the selected Tools checkout's `components/esp_mosaico_battery_guard`
for coordination with persistent writes. The notice font is a modified
Droid Sans Fallback subset under Apache-2.0 (see NOTICE-Droid.txt).

For a native Host check run `MOSAICO_BATTERY_PREVIEW=zh:cycle python mosaico.py project sim --project projects/my_app --interactive` from the workspace (replace the project path).
Repeat with `en:cycle`. Tap during the warning, during countdown and after
simulated charging. Only the countdown should block taps. Use `zh:critical`
or `en:failed` to hold a screen. Scene-only previews do not run callbacks.

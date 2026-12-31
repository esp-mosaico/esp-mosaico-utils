# blank_game

A minimal Raylib Lite game: the first frame is an empty black canvas. No example
gameplay, atlas, sounds, asset generation pipeline or game resource partition is
included. The shared native launcher presents the RGB565 frame through the selected
ESP-Mosaico Board and supplies touch, Iris and first-frame health handling.

## Optional settings

For new controls prefer Pause → Settings or Main menu → Settings, including
app language. Preserve established navigation and restore progress on Back.

Keep offline play available without configuration. For an online leaderboard,
read Vibe Mode Wi-Fi through `mosaico_shared_get()` in a device adapter. Use
`WIFI_STORAGE_RAM` and handle missing credentials without erasing NVS. Only
ordinary agreed fields such as a city belong in custom shared information.
Keep API keys, tokens and certificates out of shared information. The template
does not provide a private setup service. Preserve USB ownership by ESP-Iris.

## Run the game

From the workspace root:

```sh
python mosaico.py game sim --project projects/my_game
python mosaico.py game sim --project projects/my_game --headless --frames 120
python mosaico.py game build --project projects/my_game
python mosaico.py iris system-update --project projects/my_game
```

Run `python mosaico.py recover` before first installation on a blank or unverified
device. New applications, changed layouts or external resources use
`iris system-update`. The immutable Vibe Mode partitions and OTA routing are
already configured; the engine starts Iris and accepts the image after its first
frame. USB High-Speed remains owned by Iris. Physical input/display behavior
still requires device validation after Host checks.

To add an Iris UART link, run from the generated project directory with ESP-IDF
activated:

```sh
idf.py -B build-uart -D SDKCONFIG_DEFAULTS=sdkconfig.uart.defaults build
```

For USB Serial/JTAG, replace `uart` with `usj` in the build directory and overlay
filename. The game CMake helper loads its base defaults before the selected
overlay. These optional overlays retain the default transports. UART uses the
UART0 console pins at 115200 baud. Separate build directories keep each generated
`sdkconfig` independent; changing defaults does not override an existing config.

- `components/app_game`: pure C state and gameplay rules, no graphics dependency.
- `components/app_game_runtime`: Engine input/lifecycle adapter, rendering and JSON.
- `components/app_game_runtime/private/game_config.h`: identity, pixel dimensions
  and tick frequency; never included by another component.
- `main/game_entry.c`: selects the adapter for the unchanged Engine module ABI.
- `game.sim.json`: explicit list of the same sources used by the Host module.

Dependencies flow `main -> app_game_runtime -> app_game`, with the Engine as a
platform dependency of the runtime. The model never depends on its caller or on
rendering. Public headers live under each component's `include/`; internal state
and configuration stay private. Component READMEs document contracts and usage.

Keep new application components cohesive and prefixed `app_`; keep dependencies
acyclic and entry points limited to composition/startup. Exchange handles and
value snapshots, never extern business globals or private structures. Keep public
API comments within three lines; put detailed contracts in the component README
and document units/ranges beside fields. Add an
abstraction only when a concrete independent responsibility requires it.
Third-party code retains upstream names. Pins and workspace overrides live in
`main/idf_component.yml` and the root CMake configuration. Apply local patches in
a dedicated dependency checkout selected by `override_path`; never edit
`managed_components/` in place. The prefix hook checks naming;
code review and behavior tests establish architectural and API correctness.

Git, editor and hook entry files stay at the root; format rules, project policy
and hook setup instructions live in `tools/quality/`.

Host state exposes `phase`, `tick`, `pointer_x`, `pointer_y`, `pointer_down` and
`state_hash` for automation. Touch/pointer input records coordinates without
drawing a cursor. Pause/resume/reset are wired for Host controls and replay;
there are no gameplay keyboard bindings yet. Add each new input behavior to the
shared model and map it from the device and Host adapters.

Host needs a C compiler and Pillow, and uses the same C renderer as firmware.
Firmware needs the pinned workspace ESP-IDF and initialized BSP and utils.
The CLI downloads the pinned Engine tools and Registry runtime on demand, and
prepares missing Board Manager code before compiling; no manual `idf.py bmgr`
step is needed. Existing product Board configurations are checked and preserved.
Before using any other Raylib API, check the engine's supported public headers.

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

For optional configuration, look for `esp_mosaico_settings` in the selected
Tools components. Its portable callbacks can be tested without the Engine.
Only opt into `esp_mosaico_settings_web` for a supported phone flow. Keep
the radio and persistence in the device adapter, outside the game loop.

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

For a native Host check set `MOSAICO_BATTERY_PREVIEW=zh:cycle` before
`python mosaico.py game sim` and repeat with `en:cycle`. Check that the
warning permits play, the countdown freezes game ticks and touch, and
simulated charging restores the prior pause state. Use `zh:critical` or
`en:failed` to hold a screen. This setting has no effect in firmware.

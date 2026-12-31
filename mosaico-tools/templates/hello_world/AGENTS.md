# Application development

Read the owning component and its README before editing. Keep `main` as the
device composition root and `app_hello` portable between device and PC.

## Verify changes on this project

From the Vibe root run
`python submodule/esp-mosaico-utils/mosaico-tools/tools/check_app.py --project projects/<name>`
after startup, display or power edits. Keep guard startup reachable exactly
once on success, display failure and bundle failure. Never put an early return
between the display attempt and guard startup. Keep the polling fallback.
For behavior edits add `--scenario projects/<name>/interaction.json` with real
callback names and observable changes. The unchanged starter example is
`[{"expect":{"count":"00"}},{"tap":"say_hello","expect":{"count":"01"}}]`.
Replace it with the requested behavior. For a timer assert initial, running,
paused, boundary and reset values via elapsed `ms`. Run even offline. A static
scene, unchanged starter counter or no-op handler is incomplete. Do not remove
the generated header paths or the battery notice/modal bindings.

For phone enrollment start with the selected Utils
`mosaico-tools/examples/phone_setup/README.md`. Exercise the device-side
decision and actual private save path separately from the phone form.

## Configuration

For Wi-Fi credentials and ordinary cross-app shared text, default to Vibe
Mode's shared information through the public `mosaico_shared_get()` API.
Use `app_config_load_wifi()` for the saved `wifi_ssid` / `wifi_password` pair;
see `components/app_config/README.md` for errors and custom-key examples.
Keep personal service API keys, tokens and certificates out of `shared`
(`sysmeta`); store them only through the application's dedicated setup flow and
private storage. Follow the application setup rules in the project README.

Applications must work with the public Tools components alone: never import
private Vibe Mode sources or read its private namespaces as a fallback.

Keep credentials out of source, sdkconfig defaults, logs and UI diagnostics.
Treat a missing key as unconfigured; an explicitly empty Wi-Fi password means
an open network. Preserve the UI and Recovery when shared configuration is
unavailable. Use Vibe Mode for missing system Wi-Fi, not for personal service keys. Do not erase NVS to recover
from a read failure, write back defaults or create a second persistent copy.
Clear temporary credential buffers after use. Store application-owned state
separately from shared configuration.

Hello World demonstrates reading configuration. Add connection lifecycle and
retry behavior in a device networking component when the application needs it;
use `WIFI_STORAGE_RAM` for credentials obtained from shared information. The PC
backend has no device NVS; supply explicit test values at the platform boundary
when adding host-side consumers.

Store files on the board NAND only through the BSP's `mosaico_nand_storage`
component: enable `CONFIG_MOSAICO_NAND_STORAGE_ENABLE`, mount `/nand` with
`mosaico_nand_storage_mount()` and resolve the component from the same BSP
checkout or revision as `esp-mosaico-bsp`. Its manifest selects the patched SPI
NAND, Dhara and LittleFS components; any other LittleFS use in the application
must take `joltwallet/littlefs` from that BSP revision. Vibe Mode shares this
volume; isolate application files under `/nand/<app_slug>/` so multiple Ideas
and Vibe Mode do not collide. Do not mount `bsp_nand_flash_init_blockdev()` or
registry `spi_nand_flash`/`littlefs` yourself: LittleFS rejects a block count that
differs from its superblock, while the FTL capacity varies with Vibe Mode's
bad-block reserve and the bad-block estimate, so such mounts fail on valid
volumes. Before unmounting, stop new file operations, wait for pending I/O to
finish and close all open files.

Never format NAND automatically, including through `format_if_mount_failed`.
When mounting fails, keep the UI and Recovery available. An application that
cannot run without NAND calls `iris_ota_support_enter_recovery()`; Vibe Mode then
explains the fault and formats only after the user confirms.

Declare CMake dependencies explicitly and run focused behavior checks. Device
operations use the consuming workspace's `mosaico.py`; preserve credentials,
identity and user data.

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

### Battery operation

Keep the device battery guard and its bilingual UI when replacing this
example. Pause new actions during critical shutdown. Reserve each persistent
write through the guard until commit or rollback completes. Follow the
selected Tools component's `esp_mosaico_battery_guard/README.md` for async
saves and cable cancellation. Exercise battery states on Host and record
physical power checks separately.

## Project presentation

When preparing project documentation, cross-link the English README.md and
Chinese README_CN.md. Embed native home and action screenshots in the matching
preview/en/ and preview/zh-CN/ directories. Match scene names across guides.
Caption the actual fallback UI if a language is unavailable. Verify with
`python mosaico.py project readme-check --project projects/<name> --json`.
Keep the website listing separate.

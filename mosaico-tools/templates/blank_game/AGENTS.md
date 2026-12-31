# Game settings

Read the project's README and the owning component contract before editing.
Keep `main` as the device composition root. Dependencies flow
`main -> app_game_runtime -> app_game`. Keep `app_game` as pure C state and
gameplay, portable between the host `game.sim.json` sources and the device,
with no graphics or ESP-IDF dependency. `app_game_runtime` owns Engine input,
lifecycle, rendering and JSON. `main` selects the adapter and does not hold
gameplay state. Use synthetic states in the host simulator. Leave offline games
independent of Wi-Fi and configuration servers.

Keep existing settings navigation. Otherwise put editable options and app
language under Pause → Settings or the main menu, away from gameplay inputs.
On Back keep the game paused and preserve progress. Omit empty menus.

For online features, use a device adapter to read Vibe Mode Wi-Fi through
`mosaico_shared_get()`. Use ordinary shared text only by explicit agreement.
Do not write system NVS directly or duplicate saved network credentials.
Keep personal API keys, tokens and certificates out of shared information,
game data, logs, screenshots and release assets. Follow the application
setup rules in the README. Preserve ESP-Iris ownership of High-Speed USB.

Store files on the board NAND only through the BSP's `mosaico_nand_storage`
component: enable `CONFIG_MOSAICO_NAND_STORAGE_ENABLE`, mount `/nand` with
`mosaico_nand_storage_mount()` and resolve the component from the same BSP
checkout or revision as `esp-mosaico-bsp`. Isolate application files under
`/nand/<app_slug>/` on the shared `/nand` volume so multiple Ideas and Vibe Mode
do not collide. Do not call `bsp_nand_flash_init_blockdev()` directly or mount
registry `spi_nand_flash`/`littlefs` yourself. Before unmounting, stop new file
operations, wait for pending I/O to finish and close all open files.

Never format NAND automatically, including through `format_if_mount_failed`. When mounting
fails, keep the UI and Recovery available. An application that cannot run
without NAND calls `iris_ota_support_enter_recovery()`; Vibe Mode then explains
the fault and formats only after the user confirms.

Declare CMake dependencies explicitly and run focused behavior checks. Device
operations use the consuming workspace's `mosaico.py`; preserve the immutable
Vibe Mode partition prefix, credentials, identity and user data.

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

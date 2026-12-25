# Application development

Read the owning component and its README before editing. Keep `main` as the
device composition root. Dependencies flow `main -> app_game_runtime -> app_game`.
Keep `app_game` as pure C state and gameplay, portable between the host
`game.sim.json` sources and the device, with no graphics or ESP-IDF dependency.
`app_game_runtime` owns Engine input, lifecycle, rendering and JSON. `main`
selects the adapter and does not hold gameplay state.

For Wi-Fi credentials and other user-provisioned shared configuration, default
to Vibe Mode's shared information through the public read-only
`mosaico_shared_get()` API. Applications must work with the public Tools
components alone: never import private Vibe Mode sources, read its private
namespaces as a fallback, or write or erase `sysmeta`. Keep credentials out of
source, sdkconfig defaults, logs and UI diagnostics. Treat a missing key as
unconfigured; an explicitly empty Wi-Fi password means an open network.
Preserve the UI and Recovery when shared configuration is
unavailable. Ask users to configure it in Vibe Mode. Do not erase NVS to recover
from a read failure, write back defaults or create a second persistent copy.
Clear temporary credential buffers after use. Store application-owned state
separately from shared configuration.

Add connection lifecycle and retry behavior in a device networking component
when the application needs it; use `WIFI_STORAGE_RAM` for credentials obtained
from shared information. The PC backend has no device NVS; supply explicit test
values at the platform boundary when adding host-side consumers.

Store files on the board NAND only through the BSP's `mosaico_nand_storage`
component: enable `CONFIG_MOSAICO_NAND_STORAGE_ENABLE`, mount `/nand` with
`mosaico_nand_storage_mount()` and resolve the component from the same BSP
checkout or revision as `esp-mosaico-bsp`. Isolate application files under
`/nand/<app_slug>/` on the shared `/nand` volume so multiple Ideas and Vibe Mode
do not collide. Do not call `bsp_nand_flash_init_blockdev()` directly or mount
registry `spi_nand_flash`/`littlefs` yourself. Call
`mosaico_nand_storage_reclaim()` after closing committed files. Never format
NAND automatically, including through `format_if_mount_failed`. When mounting
fails, keep the UI and Recovery available. An application that cannot run
without NAND calls `iris_ota_support_enter_recovery()`; Vibe Mode then explains
the fault and formats only after the user confirms.

Declare CMake dependencies explicitly and run focused behavior checks. Device
operations use the consuming workspace's `mosaico.py`; preserve the immutable
Vibe Mode partition prefix, credentials, identity and user data.

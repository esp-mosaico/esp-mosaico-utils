# app_config

Reads application configuration through `mosaico_system_wifi_read()`, which uses the public `mosaico_shared_get()` API. Use `mosaico_system_language_read()` for the current device language.
Vibe Mode and compatible Ideas share saved values in the
`sysmeta` NVS partition, `shared` namespace. This component depends on the public
Recovery adapter, ESP-IDF error types and Mbed TLS zeroization. It does not import
private Vibe Mode code, initialize Wi-Fi, write NVS, cache or log values.

`app_config_load_wifi()` reads `wifi_ssid` and `wifi_password` into a caller-owned
`app_config_wifi_t`. No initialization or teardown is required. Call from task
context with exclusive access to the output; concurrent calls with separate
outputs share no component state. Reads are synchronous and use the NVS API's
timing; there is no retry loop or application deadline. The pair uses two reads,
so callers must serialize any application-side shared-configuration writer.
Hello World only reads these settings. For user-initiated device-wide edits
in a derived app, follow `SYSTEM_SETTINGS.md` in the Recovery component.

On success, SSID is 1..32 bytes. Password is either an empty string for an open
network, 8..63 printable ASCII bytes, or a 64-digit hexadecimal PSK. Buffers include
the trailing NUL. Both keys must exist: a missing password is not an open network.
The loader does not truncate strings. It returns `ESP_ERR_NVS_NOT_FOUND` for a
missing namespace/key, `ESP_ERR_NVS_INVALID_LENGTH` for an oversized value,
`ESP_ERR_INVALID_ARG` for invalid credentials or NULL output, and propagates
other storage errors. Every failure clears a non-NULL output in full.
Successful reads describe saved configuration, not current network connectivity.

The device entry point demonstrates loading and checking the result after
Recovery starts. Missing or invalid configuration leaves Hello World's UI
available. It logs status only and clears its temporary snapshot with
`mbedtls_platform_zeroize()`. A future networking component can consume this
snapshot before it is cleared, copy the validated byte lengths into ESP-IDF's
32/64-byte station arrays, and handle connection/retry behavior separately.
Full-length station arrays do not need a trailing NUL; do not truncate them.
Use `WIFI_STORAGE_RAM` when applying shared credentials to avoid a second
persistent credential store.

For ordinary non-secret cross-app strings, use the same public API directly in
the consuming device component. For example, configure a custom `city` in
Vibe Mode > Settings > Shared information, then:

```c
#include "mosaico_shared.h"

static esp_err_t load_shared_city(char *out, size_t capacity)
{
    esp_err_t err = mosaico_shared_get("city", out, capacity);
    if (err == ESP_OK) {
        /* Validate the value for your application before using it. */
    }
    return err; /* Caller handles missing/invalid configuration without erasing NVS. */
}
```

Declare `esp_mosaico_app_recovery` as a private CMake dependency for that
example (and `mbedtls` when zeroizing temporary Wi-Fi or credential buffers).
Shared keys contain 1..15 lowercase ASCII letters, digits or underscores;
general values contain up to 256 UTF-8 bytes plus NUL. Custom keys have
application-defined meaning; validate their contents and coordinate names
because shared information is common to all Ideas. Factory reset clears it.
Keep personal API keys, service tokens and certificates out of `shared`—use the
application's own setup flow and private storage instead. Keep application-owned
runtime state separate. Never hardcode real credentials, log their values, erase
`sysmeta` on an initialization error, or silently fall back to a different
credential store.

The PC backend builds only the portable UI controller and its host adapter.
It does not read device NVS. Future host integrations should inject explicit test
configuration at their platform boundary.

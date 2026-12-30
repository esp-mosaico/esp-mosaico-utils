// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "esp_err.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
    char ssid[33];
    char password[65];
} mosaico_system_wifi_t;
typedef enum {
    MOSAICO_LANGUAGE_UNSET = 0, MOSAICO_LANGUAGE_EN = 1, MOSAICO_LANGUAGE_ZH = 2
} mosaico_language_t;
// Task context only. On failure the output is empty. Wipe credentials after use.
esp_err_t mosaico_system_wifi_read(mosaico_system_wifi_t *out);
esp_err_t mosaico_system_language_read(mosaico_language_t *out);
// Only explicit device-wide edits may call these APIs. Serialize in a worker.
typedef enum {
    MOSAICO_PREF_LANGUAGE, MOSAICO_PREF_VOLUME, MOSAICO_PREF_BRIGHTNESS,
    MOSAICO_PREF_TIMEOUT, MOSAICO_PREF_HAPTICS
} mosaico_preference_t;

esp_err_t mosaico_system_pref_read(mosaico_preference_t pref, uint32_t *value);
esp_err_t mosaico_system_pref_set(mosaico_preference_t pref, uint32_t value);

// The network owner supplies the actual associated SSID only after DHCP.
// A NULL network leaves Wi-Fi unchanged. UNSET leaves language unchanged.
// Optional final callback stores the private profile. Failure rolls system
// values back. Never submit private application data in system fields.
typedef esp_err_t (*mosaico_private_commit_t)(void *ctx);
esp_err_t mosaico_system_apply(const mosaico_system_wifi_t *network,
                               const char *connected_ssid, mosaico_language_t language,
                               mosaico_private_commit_t commit, void *ctx);
// Forget only the explicitly confirmed current SSID, including its remembered entry.
esp_err_t mosaico_system_wifi_forget(const char *expected_ssid);
// Shared POSIX TZ rule in sysmeta/shared "tz" (e.g. "CST-8" or "EST5EDT,M3.2.0,M11.1.0").
enum { MOSAICO_SYSTEM_TZ_MAX_LEN = 64 };
esp_err_t mosaico_system_tz_read(char *out, size_t size);
esp_err_t mosaico_system_tz_set(const char *posix_tz);
#ifdef __cplusplus
}
#endif

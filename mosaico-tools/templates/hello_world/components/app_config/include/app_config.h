// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "mosaico_system_settings.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef mosaico_system_wifi_t app_config_wifi_t;

/* Read saved Vibe Mode Wi-Fi credentials in task context; out must be non-NULL.
 * Returns ESP_OK only for a complete, valid pair; clears out on any failure.
 * The caller owns the snapshot and must clear it after use. */
esp_err_t app_config_load_wifi(app_config_wifi_t *out);

#ifdef __cplusplus
}
#endif

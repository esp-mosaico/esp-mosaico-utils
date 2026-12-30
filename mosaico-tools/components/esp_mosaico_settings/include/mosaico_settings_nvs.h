// SPDX-License-Identifier: Apache-2.0
#pragma once
// Optional adapter. The consuming IDF component declares nvs_flash and
// initializes its default partition. No system partition or erase operations.
#include "nvs.h"

static inline esp_err_t mosaico_settings_store_blob(const char *space, const char *key,
                                                    const void *profile, size_t size)
{
    if (!space || !key || !profile || !size) return ESP_ERR_INVALID_ARG;
    nvs_handle_t h;
    esp_err_t err = nvs_open(space, NVS_READWRITE, &h);
    if (err != ESP_OK) return err;
    err = nvs_set_blob(h, key, profile, size);
    if (err == ESP_OK) err = nvs_commit(h);
    nvs_close(h);
    return err;
}

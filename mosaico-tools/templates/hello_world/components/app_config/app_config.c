// SPDX-License-Identifier: Apache-2.0
#include "app_config.h"

esp_err_t app_config_load_wifi(app_config_wifi_t *out)
{
    return mosaico_system_wifi_read(out);
}

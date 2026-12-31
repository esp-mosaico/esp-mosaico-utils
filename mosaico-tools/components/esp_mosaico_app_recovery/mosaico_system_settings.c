// SPDX-License-Identifier: Apache-2.0
#include "mosaico_system_settings.h"
#include "mosaico_recovery_contract.h"
#include "nvs.h"
#include "nvs_flash.h"

#include <stdbool.h>
#include <string.h>

#include "mbedtls/platform_util.h"
#include "mosaico_shared.h"

#include "system_internal.h"

bool mosaico_system_password_valid(const char *password)
{
    const size_t length = strlen(password);
    if (length == 0) {
        return true; /* A saved empty password represents an open network. */
    }
    if (length < 8 || length > 64) {
        return false;
    }
    for (size_t i = 0; i < length; ++i) {
        const unsigned char c = (unsigned char)password[i];
        if (length == 64) {
            if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') ||
                    (c >= 'A' && c <= 'F'))) {
                return false;
            }
        } else if (c < 0x20 || c > 0x7e) {
            return false;
        }
    }
    return true;
}

esp_err_t mosaico_system_wifi_read(mosaico_system_wifi_t *out)
{
    if (!out) {
        return ESP_ERR_INVALID_ARG;
    }
    mbedtls_platform_zeroize(out, sizeof(*out));
    esp_err_t err = mosaico_shared_get("wifi_ssid", out->ssid, sizeof(out->ssid));
    if (err == ESP_OK) {
        err = mosaico_shared_get("wifi_password", out->password, sizeof(out->password));
    }
    if (err == ESP_OK && (!out->ssid[0] || !mosaico_system_password_valid(out->password))) {
        err = ESP_ERR_INVALID_ARG;
    }
    if (err != ESP_OK) {
        /* Never expose a partial pair or retain credentials from a prior read. */
        mbedtls_platform_zeroize(out, sizeof(*out));
    }
    return err;
}

esp_err_t mosaico_system_language_read(mosaico_language_t *out)
{
    if (!out) return ESP_ERR_INVALID_ARG;
    *out = MOSAICO_LANGUAGE_UNSET;
    esp_err_t err = nvs_flash_init_partition(MOSAICO_SYSMETA_PARTITION);
    if (err != ESP_OK) return err;
    nvs_handle_t h;
    err = nvs_open_from_partition(MOSAICO_SYSMETA_PARTITION, "vibe_prefs", NVS_READONLY, &h);
    if (err != ESP_OK) return err;
    uint32_t lang = 0;
    err = nvs_get_u32(h, "lang", &lang);
    nvs_close(h);
    if (err != ESP_OK) return err;
    if (lang != MOSAICO_LANGUAGE_EN && lang != MOSAICO_LANGUAGE_ZH) return ESP_ERR_INVALID_ARG;
    *out = (mosaico_language_t)lang;
    return ESP_OK;
}

static bool tz_alpha(char c)
{
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
}

static bool tz_digit(char c)
{
    return c >= '0' && c <= '9';
}

static bool tz_name(const char **cursor)
{
    const char *p = *cursor;
    bool quoted = *p == '<';
    if (quoted) ++p;
    const char *start = p;
    while (tz_alpha(*p) || (quoted && (tz_digit(*p) || *p == '+' || *p == '-'))) ++p;
    if (p - start < 3 || (quoted && *p != '>')) return false;
    *cursor = quoted ? p + 1 : p;
    return true;
}

static bool tz_number(const char **cursor, int digits, int min, int max)
{
    const char *p = *cursor;
    int value = 0;
    if (!tz_digit(*p)) return false;
    while (tz_digit(*p)) {
        if (!digits--) return false;
        value = value * 10 + (*p++ - '0');
    }
    if (value < min || value > max) return false;
    *cursor = p;
    return true;
}

static bool tz_time(const char **cursor, bool transition)
{
    const char *p = *cursor;
    if (*p == '+' || *p == '-') ++p;
    // Transition times can fall outside the day of the calendar rule.
    if (!tz_number(&p, transition ? 3 : 2, 0, transition ? 167 : 24)) return false;
    for (int field = 0; field < 2 && *p == ':'; ++field) {
        ++p;
        if (!tz_digit(*p) || !tz_digit(p[1]) || !tz_number(&p, 2, 0, 59)) return false;
    }
    *cursor = p;
    return true;
}

static bool tz_transition(const char **cursor)
{
    const char *p = *cursor;
    if (*p++ != ',') return false;
    if (*p == 'M') {
        ++p;
        if (!tz_number(&p, 2, 1, 12) || *p++ != '.' ||
            !tz_number(&p, 1, 1, 5) || *p++ != '.' ||
            !tz_number(&p, 1, 0, 6)) return false;
    } else if (*p == 'J') {
        ++p;
        if (!tz_number(&p, 3, 1, 365)) return false;
    } else if (!tz_number(&p, 3, 0, 365)) {
        return false;
    }
    if (*p == '/') {
        ++p;
        if (!tz_time(&p, true)) return false;
    }
    *cursor = p;
    return true;
}

bool mosaico_system_tz_valid(const char *posix_tz)
{
    if (!posix_tz || strlen(posix_tz) >= MOSAICO_SYSTEM_TZ_MAX_LEN) return false;
    const char *p = posix_tz;
    if (!tz_name(&p) || !tz_time(&p, false)) return false;
    if (!*p) return true;
    if (!tz_name(&p)) return false;
    if (*p && *p != ',' && !tz_time(&p, false)) return false;
    if (!*p) return true;
    return tz_transition(&p) && tz_transition(&p) && !*p;
}

esp_err_t mosaico_system_tz_read(char *out, size_t size)
{
    if (!out || size == 0) return ESP_ERR_INVALID_ARG;
    out[0] = 0;
    char buf[MOSAICO_SYSTEM_TZ_MAX_LEN] = {0};
    esp_err_t err = mosaico_shared_get("tz", buf, sizeof(buf));
    if (err != ESP_OK) return err;
    if (!mosaico_system_tz_valid(buf)) return ESP_ERR_INVALID_ARG;
    if (strlen(buf) >= size) return ESP_ERR_NVS_INVALID_LENGTH;
    strcpy(out, buf);
    return ESP_OK;
}

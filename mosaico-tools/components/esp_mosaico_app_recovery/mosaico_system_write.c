// SPDX-License-Identifier: Apache-2.0
#include "mosaico_system_settings.h"
#include "mosaico_recovery_contract.h"
#include "system_internal.h"
#include "mbedtls/platform_util.h"
#include "nvs.h"
#include "nvs_flash.h"
#include <string.h>
#include <stdio.h>

static const char *pref_key(mosaico_preference_t pref)
{
    switch (pref) {
    case MOSAICO_PREF_LANGUAGE: return "lang";
    case MOSAICO_PREF_VOLUME: return "volume";
    case MOSAICO_PREF_BRIGHTNESS: return "brightness";
    case MOSAICO_PREF_TIMEOUT: return "timeout";
    case MOSAICO_PREF_HAPTICS: return "haptics";
    default: return NULL;
    }
}

static bool allowed(mosaico_preference_t pref, uint32_t v)
{
    switch (pref) {
    case MOSAICO_PREF_LANGUAGE: return v == MOSAICO_LANGUAGE_EN || v == MOSAICO_LANGUAGE_ZH;
    case MOSAICO_PREF_VOLUME: return v <= 100;
    case MOSAICO_PREF_BRIGHTNESS: return v >= 20 && v <= 100 && v % 20 == 0;
    case MOSAICO_PREF_TIMEOUT: return !v || v == 60 || v == 120 || v == 300 || v == 600;
    case MOSAICO_PREF_HAPTICS: return v <= 1;
    default: return false;
    }
}

static esp_err_t open_system(const char *name, nvs_open_mode_t mode, nvs_handle_t *h)
{
    esp_err_t err = nvs_flash_init_partition(MOSAICO_SYSMETA_PARTITION);
    return err == ESP_OK ? nvs_open_from_partition(MOSAICO_SYSMETA_PARTITION, name, mode, h) : err;
}

esp_err_t mosaico_system_pref_read(mosaico_preference_t pref, uint32_t *value)
{
    if (!value || !pref_key(pref)) return ESP_ERR_INVALID_ARG;
    nvs_handle_t h;
    esp_err_t err = open_system("vibe_prefs", NVS_READONLY, &h);
    if (err != ESP_OK) return err;
    uint32_t v = 0;
    err = nvs_get_u32(h, pref_key(pref), &v);
    nvs_close(h);
    if (err != ESP_OK) return err;
    if (pref == MOSAICO_PREF_TIMEOUT && v == 180) v = 120;
    if (!allowed(pref, v)) return ESP_ERR_INVALID_ARG;
    *value = v;
    return ESP_OK;
}

static esp_err_t remove_key(nvs_handle_t h, const char *key)
{
    esp_err_t err = nvs_erase_key(h, key);
    return err == ESP_ERR_NVS_NOT_FOUND ? ESP_OK : err;
}

static esp_err_t write_pref(mosaico_preference_t pref, const uint32_t *value)
{
    nvs_handle_t h;
    esp_err_t err = open_system("vibe_prefs", NVS_READWRITE, &h);
    if (err != ESP_OK) return err;
    err = value ? nvs_set_u32(h, pref_key(pref), *value) : remove_key(h, pref_key(pref));
    if (err == ESP_OK) err = nvs_commit(h);
    nvs_close(h);
    return err;
}

esp_err_t mosaico_system_pref_set(mosaico_preference_t pref, uint32_t value)
{
    if (!allowed(pref, value)) return ESP_ERR_INVALID_ARG;
    return write_pref(pref, &value);
}

esp_err_t mosaico_system_tz_set(const char *posix_tz)
{
    if (!mosaico_system_tz_valid(posix_tz)) return ESP_ERR_INVALID_ARG;
    nvs_handle_t h;
    esp_err_t err = open_system("shared", NVS_READWRITE, &h);
    if (err != ESP_OK) return err;
    err = nvs_set_str(h, "tz", posix_tz);
    if (err == ESP_OK) err = nvs_commit(h);
    nvs_close(h);
    return err;
}

// Invalidate the old SSID before replacing the password. A torn pair must
// never associate an old password with a different SSID.
static esp_err_t write_pair(const mosaico_system_wifi_t *wifi)
{
    nvs_handle_t h;
    esp_err_t err = open_system("shared", NVS_READWRITE, &h);
    if (err != ESP_OK) return err;
    err = remove_key(h, "wifi_ssid");
    if (err == ESP_OK) err = wifi ? nvs_set_str(h, "wifi_password", wifi->password)
                                 : remove_key(h, "wifi_password");
    if (err == ESP_OK && wifi) err = nvs_set_str(h, "wifi_ssid", wifi->ssid);
    if (err == ESP_OK) err = nvs_commit(h);
    nvs_close(h);
    return err;
}

enum { MOSAICO_WIFI_HISTORY_SLOTS = 4 };

static bool missing_or_corrupt(esp_err_t err)
{
    return err == ESP_ERR_NVS_NOT_FOUND || err == ESP_ERR_INVALID_ARG ||
           err == ESP_ERR_NVS_INVALID_LENGTH || err == ESP_ERR_NVS_TYPE_MISMATCH;
}

esp_err_t mosaico_system_apply(const mosaico_system_wifi_t *network,
                               const char *connected_ssid, mosaico_language_t language,
                               mosaico_private_commit_t commit, void *ctx)
{
    if (network && (!connected_ssid || !network->ssid[0] ||
        !memchr(network->ssid, 0, sizeof network->ssid) ||
        !memchr(network->password, 0, sizeof network->password) ||
        strcmp(network->ssid, connected_ssid) ||
        !mosaico_system_password_valid(network->password))) return ESP_ERR_INVALID_ARG;
    if (language && !allowed(MOSAICO_PREF_LANGUAGE, language)) return ESP_ERR_INVALID_ARG;
    uint32_t lang = 0;
    esp_err_t err = ESP_OK;
    if (language) {
        err = mosaico_system_pref_read(MOSAICO_PREF_LANGUAGE, &lang);
        if (err != ESP_OK && !missing_or_corrupt(err)) return err;
    }
    mosaico_system_wifi_t old = {0};
    bool written = false, changed_lang = false;
    if (network) {
        err = mosaico_system_wifi_read(&old);
        if (err != ESP_OK && !missing_or_corrupt(err)) goto done;
        written = strcmp(old.ssid, network->ssid) || strcmp(old.password, network->password);
        if (written && (err = write_pair(network)) != ESP_OK) goto rollback;
    }
    if (language && lang != (uint32_t)language) {
        changed_lang = true;
        err = mosaico_system_pref_set(MOSAICO_PREF_LANGUAGE, language);
        if (err != ESP_OK) goto rollback;
    }
    err = commit ? commit(ctx) : ESP_OK;
    if (err == ESP_OK) goto done;
rollback:
    if (changed_lang && write_pref(MOSAICO_PREF_LANGUAGE, lang ? &lang : NULL) != ESP_OK)
        err = ESP_ERR_INVALID_STATE;
    if (written && write_pair(old.ssid[0] ? &old : NULL) != ESP_OK)
        err = ESP_ERR_INVALID_STATE;
done:
    mbedtls_platform_zeroize(&old, sizeof old);
    return err;
}

typedef struct {
    int slot;
    bool has_pwd;
    char ssid[33];
    char password[65];
} saved_wifi_entry_t;

static void wifi_slot_keys(int slot, char sk[16], char pk[16])
{
    if (slot < 0) {
        strcpy(sk, "ssid");
        strcpy(pk, "password");
    } else {
        snprintf(sk, 16, "ssid_%d", slot);
        snprintf(pk, 16, "pwd_%d", slot);
    }
}

static esp_err_t restore_wifi_history(const saved_wifi_entry_t *saved, size_t count)
{
    if (!count) return ESP_OK;
    nvs_handle_t h = 0;
    esp_err_t err = open_system("wifi", NVS_READWRITE, &h);
    if (err != ESP_OK) return err;
    for (size_t i = 0; i < count; ++i) {
        char sk[16], pk[16];
        wifi_slot_keys(saved[i].slot, sk, pk);
        err = nvs_set_str(h, sk, saved[i].ssid);
        if (err == ESP_OK && saved[i].has_pwd) err = nvs_set_str(h, pk, saved[i].password);
        if (err != ESP_OK) break;
    }
    if (err == ESP_OK) err = nvs_commit(h);
    nvs_close(h);
    return err;
}

esp_err_t mosaico_system_wifi_forget(const char *expected_ssid)
{
    if (!expected_ssid || !*expected_ssid) return ESP_ERR_INVALID_ARG;
    mosaico_system_wifi_t old = {0};
    saved_wifi_entry_t saved[MOSAICO_WIFI_HISTORY_SLOTS + 1];
    size_t saved_count = 0;
    memset(saved, 0, sizeof saved);
    esp_err_t err = mosaico_system_wifi_read(&old);
    if (err != ESP_OK) return err;
    if (strcmp(old.ssid, expected_ssid)) {
        err = ESP_ERR_INVALID_STATE;
        goto done;
    }
    // Vibe Mode can restore a remembered network after the active pair is
    // removed. Drop only matching former and indexed records, never erase NVS.
    // Snapshot removed entries so a subsequent active-pair failure can roll back.
    nvs_handle_t h = 0;
    bool history_committed = false;
    err = open_system("wifi", NVS_READONLY, &h);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        err = ESP_OK;
    } else if (err == ESP_OK) {
        // Collect every matching record before erasing anything. An unreadable
        // password cannot be restored if removal of the active pair fails.
        for (int i = -1; i < MOSAICO_WIFI_HISTORY_SLOTS; ++i) {
            char sk[16], pk[16], name[33] = {0};
            wifi_slot_keys(i, sk, pk);
            size_t n = sizeof name;
            err = nvs_get_str(h, sk, name, &n);
            if (err == ESP_ERR_NVS_NOT_FOUND || err == ESP_ERR_NVS_INVALID_LENGTH) {
                err = ESP_OK;
                continue;
            }
            if (err != ESP_OK) break;
            if (strcmp(name, expected_ssid)) continue;
            saved_wifi_entry_t *entry = &saved[saved_count];
            entry->slot = i;
            memcpy(entry->ssid, name, sizeof entry->ssid);
            size_t pn = sizeof entry->password;
            err = nvs_get_str(h, pk, entry->password, &pn);
            if (err == ESP_OK) {
                entry->has_pwd = true;
            } else if (err == ESP_ERR_NVS_NOT_FOUND) {
                err = ESP_OK;
            } else {
                break;
            }
            saved_count++;
        }
        nvs_close(h);
        if (err == ESP_OK && saved_count) {
            err = open_system("wifi", NVS_READWRITE, &h);
            if (err == ESP_OK) {
                for (size_t i = 0; i < saved_count; ++i) {
                    char sk[16], pk[16];
                    wifi_slot_keys(saved[i].slot, sk, pk);
                    err = remove_key(h, pk);
                    if (err == ESP_OK) err = remove_key(h, sk);
                    if (err != ESP_OK) break;
                }
                if (err == ESP_OK) {
                    err = nvs_commit(h);
                    history_committed = (err == ESP_OK);
                }
                nvs_close(h);
                if (err != ESP_OK && saved_count &&
                    restore_wifi_history(saved, saved_count) != ESP_OK) {
                    err = ESP_ERR_INVALID_STATE;
                }
            }
        }
    }
    if (err == ESP_OK) {
        err = write_pair(NULL);
        if (err != ESP_OK) {
            bool rollback_ok = (write_pair(&old) == ESP_OK);
            if (history_committed && saved_count &&
                restore_wifi_history(saved, saved_count) != ESP_OK) {
                rollback_ok = false;
            }
            if (!rollback_ok) err = ESP_ERR_INVALID_STATE;
        }
    }
done:
    mbedtls_platform_zeroize(saved, sizeof saved);
    mbedtls_platform_zeroize(&old, sizeof old);
    return err;
}

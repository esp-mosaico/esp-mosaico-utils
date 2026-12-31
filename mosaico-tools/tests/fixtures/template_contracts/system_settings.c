// Exercise both consumers against the same simulated sysmeta partition.
// Emulate immediate writes to catch partial failures before nvs_commit().
#include "config_sdk.h"
#include "mosaico_system_settings.h"
#include "app_config.h"
#include <string.h>

static char ssid[33], password[65], tz_val[64], remembered[33], remembered_pwd[66];
static char other_ssid[33] = "Keep-Me", other_pwd[65] = "synthetic-other";
static uint32_t lang, volume, brightness, timeout, haptics;
static int fail_next_ssid, fail_next_shared_erase, hide_wifi_history, commits;
enum { SHARED = 1, PREFS, HISTORY };

esp_err_t nvs_flash_init_partition(const char *s) {
    assert(!strcmp(s, "sysmeta"));
    return ESP_OK;
}
esp_err_t nvs_open_from_partition(const char *s, const char *space, nvs_open_mode_t mode, nvs_handle_t *h) {
    assert(!strcmp(s, "sysmeta"));
    if (hide_wifi_history && !strcmp(space, "wifi")) {
        assert(mode == NVS_READONLY);
        return ESP_ERR_NVS_NOT_FOUND;
    }
    *h = !strcmp(space, "shared") ? SHARED : !strcmp(space, "vibe_prefs") ? PREFS : HISTORY;
    assert(*h != HISTORY || !strcmp(space, "wifi"));
    return ESP_OK;
}
void nvs_close(nvs_handle_t h) { assert(h); }
esp_err_t nvs_commit(nvs_handle_t h) { assert(h); ++commits; return ESP_OK; }
void mbedtls_platform_zeroize(void *p, size_t n) { memset(p, 0, n); }
static char *field(int h, const char *key) {
    if (h == SHARED) {
        if (!strcmp(key, "wifi_ssid")) return ssid;
        if (!strcmp(key, "wifi_password")) return password;
        if (!strcmp(key, "tz")) return tz_val;
    }
    if (h == HISTORY && !strcmp(key, "ssid_0")) return other_ssid;
    if (h == HISTORY && !strcmp(key, "pwd_0")) return other_pwd;
    if (h == HISTORY && !strcmp(key, "ssid_1")) return remembered;
    if (h == HISTORY && !strcmp(key, "pwd_1")) return remembered_pwd;
    return NULL;
}
esp_err_t nvs_get_str(int h, const char *key, char *out, size_t *length) {
    char *v = field(h, key);
    if (!v || (!*v && v != password)) return ESP_ERR_NVS_NOT_FOUND;
    if (*length <= strlen(v)) return ESP_ERR_NVS_INVALID_LENGTH;
    strcpy(out, v);
    return ESP_OK;
}
esp_err_t nvs_set_str(int h, const char *key, const char *v) {
    assert((h == SHARED || h == HISTORY) && field(h, key));
    if (fail_next_ssid && h == SHARED && !strcmp(key, "wifi_ssid")) {
        fail_next_ssid = 0;
        return ESP_FAIL;
    }
    strcpy(field(h, key), v);
    return ESP_OK;
}
static uint32_t *number(int h, const char *key) {
    assert(h == PREFS);
    if (!strcmp(key,"lang")) return &lang;
    if (!strcmp(key,"volume")) return &volume;
    if (!strcmp(key,"brightness")) return &brightness;
    if (!strcmp(key,"timeout")) return &timeout;
    assert(!strcmp(key,"haptics"));
    return &haptics;
}
esp_err_t nvs_get_u32(int h, const char *key, uint32_t *v) {
    uint32_t *slot = number(h, key);
    if (!*slot && !strcmp(key, "lang")) return ESP_ERR_NVS_NOT_FOUND;
    *v = *slot;
    return ESP_OK;
}
esp_err_t nvs_set_u32(int h, const char *key, uint32_t v) {
    *number(h,key) = v;
    return ESP_OK;
}
esp_err_t nvs_erase_key(int h, const char *key) {
    if (h == PREFS) {
        *number(h, key) = 0;
        return ESP_OK;
    }
    if (fail_next_shared_erase && h == SHARED && !strcmp(key, "wifi_ssid")) {
        fail_next_shared_erase = 0;
        return ESP_FAIL;
    }
    char *v = field(h,key);
    if (!v) return ESP_ERR_NVS_NOT_FOUND;
    v[0] = 0;
    return ESP_OK;
}
static esp_err_t refuse(void *ctx) { (void)ctx; return ESP_FAIL; }

int main(void) {
    mosaico_system_wifi_t first = {"Test-A", "synthetic-a"}, next = {"Test-B", "synthetic-b"};
    app_config_wifi_t other;
    mosaico_language_t locale;
    uint32_t level;
    lang = 1;
    assert(mosaico_system_wifi_read(&other) == ESP_ERR_NVS_NOT_FOUND);
    assert(mosaico_system_apply(&first, "wrong", 0, NULL, NULL) == ESP_ERR_INVALID_ARG);
    assert(mosaico_system_pref_set(MOSAICO_PREF_VOLUME, 101) == ESP_ERR_INVALID_ARG);
    assert(mosaico_system_pref_set(MOSAICO_PREF_BRIGHTNESS, 21) == ESP_ERR_INVALID_ARG);
    assert(mosaico_system_pref_set(MOSAICO_PREF_HAPTICS, 2) == ESP_ERR_INVALID_ARG);
    assert(mosaico_system_pref_set(MOSAICO_PREF_TIMEOUT, 7) == ESP_ERR_INVALID_ARG);
    assert(commits == 0);
    assert(mosaico_system_apply(&first, "Test-A", MOSAICO_LANGUAGE_ZH, NULL, NULL) == ESP_OK);
    assert(mosaico_system_pref_set(MOSAICO_PREF_VOLUME, 30) == ESP_OK);
    assert(app_config_load_wifi(&other) == ESP_OK && !strcmp(other.ssid, first.ssid));
    assert(mosaico_system_language_read(&locale) == ESP_OK && locale == MOSAICO_LANGUAGE_ZH);
    assert(mosaico_system_pref_read(MOSAICO_PREF_VOLUME,&level) == ESP_OK && level == 30);
    fail_next_ssid = 1;
    assert(mosaico_system_apply(&next, "Test-B", 0, NULL, NULL) == ESP_FAIL);
    assert(!strcmp(ssid, first.ssid) && !strcmp(password, first.password));
    assert(mosaico_system_apply(&next, "Test-B", MOSAICO_LANGUAGE_EN, refuse, NULL) == ESP_FAIL);
    assert(!strcmp(ssid, first.ssid) && !strcmp(password, first.password) && lang == 2);
    strcpy(remembered, first.ssid);
    strcpy(remembered_pwd, first.password);
    assert(mosaico_system_wifi_forget(next.ssid) == ESP_ERR_INVALID_STATE);
    memset(remembered_pwd, 'x', 65);
    remembered_pwd[65] = 0;
    int before_forget = commits;
    assert(mosaico_system_wifi_forget(first.ssid) == ESP_ERR_NVS_INVALID_LENGTH);
    assert(commits == before_forget && strlen(remembered_pwd) == 65);
    assert(!strcmp(remembered, first.ssid) && !strcmp(ssid, first.ssid));
    assert(!strcmp(password, first.password));
    strcpy(remembered_pwd, first.password);
    fail_next_shared_erase = 1;
    assert(mosaico_system_wifi_forget(first.ssid) == ESP_FAIL);
    assert(!strcmp(ssid, first.ssid) && !strcmp(password, first.password));
    assert(!strcmp(remembered, first.ssid) && !strcmp(remembered_pwd, first.password));
    assert(!strcmp(other_ssid, "Keep-Me") && !strcmp(other_pwd, "synthetic-other"));
    assert(mosaico_system_wifi_forget(first.ssid) == ESP_OK);
    assert(!strcmp(other_ssid, "Keep-Me") && !strcmp(other_pwd, "synthetic-other"));
    assert(!*remembered && !*remembered_pwd && !*ssid && !*password && volume == 30);
    assert(app_config_load_wifi(&other) == ESP_ERR_NVS_NOT_FOUND && !*other.password);

    /* Corrupt prior values must not block repair, and rollback clears corrupt entries. */
    lang = 99;
    strcpy(ssid, "Broken");
    strcpy(password, "bad");
    assert(mosaico_system_apply(&next, "Test-B", MOSAICO_LANGUAGE_EN, refuse, NULL) == ESP_FAIL);
    assert(lang == 0 && !*ssid && !*password);
    lang = 99;
    strcpy(ssid, "Broken");
    strcpy(password, "bad");
    assert(mosaico_system_apply(&next, "Test-B", MOSAICO_LANGUAGE_EN, NULL, NULL) == ESP_OK);
    assert(mosaico_system_language_read(&locale) == ESP_OK && locale == MOSAICO_LANGUAGE_EN);
    assert(mosaico_system_wifi_read(&other) == ESP_OK && !strcmp(other.ssid, "Test-B"));

    /* Forgetting active Wi-Fi succeeds even when no 'wifi' history namespace exists. */
    hide_wifi_history = 1;
    assert(mosaico_system_wifi_forget("Test-B") == ESP_OK);
    assert(mosaico_system_wifi_read(&other) == ESP_ERR_NVS_NOT_FOUND);

    /* Shared POSIX TZ validation and cross-Idea readback. */
    char tz_buf[MOSAICO_SYSTEM_TZ_MAX_LEN];
    assert(mosaico_system_tz_read(tz_buf, sizeof tz_buf) == ESP_ERR_NVS_NOT_FOUND);
    assert(mosaico_system_tz_set("Asia/Shanghai") == ESP_ERR_INVALID_ARG);
    assert(mosaico_system_tz_set("CST-") == ESP_ERR_INVALID_ARG);
    assert(mosaico_system_tz_set("IST-5:30") == ESP_OK);
    assert(mosaico_system_tz_set("EST5EDT4,J60/1:30:00,J300/2") == ESP_OK);
    assert(mosaico_system_tz_set("UTC0DST,0,365") == ESP_OK);
    assert(mosaico_system_tz_set("UTC0") == ESP_OK);
    const char *invalid[] = {
        "UTC0,", "UTC0:", "UTC0:60", "UTC0:00:60", "UTC25", "UTC0?", "UTC0,0,365",
        "EST5EDT,M13.1.0,M11.1.0", "EST5EDT,M3.0.1,M11.1.0", "EST5EDT,M3.1.7,M11.1.0",
        "EST5EDT,M3.2.0", "EST5EDT,J0,J365", "EST5EDT,0,366", "EST5EDT,0,1/2junk",
        "EST5EDT,0/168,1", "EST5EDT,0,1/", "EST5EDT,0,1/2:3"
    };
    for (size_t i = 0; i < sizeof invalid / sizeof invalid[0]; ++i) {
        assert(mosaico_system_tz_set(invalid[i]) == ESP_ERR_INVALID_ARG);
        assert(!strcmp(tz_val, "UTC0"));
    }
    strcpy(tz_val, "UTC0,");
    assert(mosaico_system_tz_read(tz_buf, sizeof tz_buf) == ESP_ERR_INVALID_ARG);
    assert(mosaico_system_tz_set("CST-8") == ESP_OK);
    assert(mosaico_system_tz_read(tz_buf, 4) == ESP_ERR_NVS_INVALID_LENGTH);
    assert(mosaico_system_tz_read(tz_buf, sizeof tz_buf) == ESP_OK && !strcmp(tz_buf, "CST-8"));
    assert(mosaico_system_tz_set("<+08>-8") == ESP_OK);
    assert(mosaico_system_tz_read(tz_buf, sizeof tz_buf) == ESP_OK && !strcmp(tz_buf, "<+08>-8"));
    assert(mosaico_system_tz_set("EST5EDT,M3.2.0/2,M11.1.0/2") == ESP_OK);
    assert(mosaico_system_tz_read(tz_buf, sizeof tz_buf) == ESP_OK &&
           !strcmp(tz_buf, "EST5EDT,M3.2.0/2,M11.1.0/2"));
}

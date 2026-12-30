// SPDX-License-Identifier: Apache-2.0
#include "app_phone.h"
#include "device.hpp"
#include "mosaico_system_settings.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "src/libs/qrcode/qrcodegen.h"

#if !LV_USE_QRCODE
#error "Enable CONFIG_LV_USE_QRCODE for the phone setup component"
#endif

extern const char phone_page[] asm("_binary_phone_page_start");
namespace {
std::mutex view_lock;
phone_view_t view{};
uint8_t matrix[PHONE_BYTES]{};
enum Decision { None, Accept, Cancel };
Decision decision = None;
esp_netif_t *owned;
bool initialized, started;

void publish(phone_phase_t phase, const uint8_t *bits = nullptr, uint16_t suffix = 0)
{
    std::lock_guard<std::mutex> guard(view_lock);
    if (phase != PHONE_SCAN) mbedtls_platform_zeroize(matrix, sizeof matrix);
    if (bits) memcpy(matrix, bits, sizeof matrix);
    if (phase == PHONE_SCAN) view.suffix = suffix;
    view.phase = phase;
}

Decision next_decision()
{
    std::lock_guard<std::mutex> guard(view_lock);
    Decision result = decision;
    decision = None;
    return result;
}

bool cancelled()
{
    return next_decision() == Cancel || mosaico_battery_blocks_input(mosaico_battery_snapshot());
}

bool address(esp_netif_t *net, esp_netif_ip_info_t &info)
{
    wifi_ap_record_t ap{};
    return net && esp_wifi_sta_get_ap_info(&ap) == ESP_OK &&
           esp_netif_get_ip_info(net, &info) == ESP_OK && info.ip.addr;
}

// Never replace an existing network manager. Only configure the STA created here.
esp_netif_t *connect_station(esp_netif_ip_info_t &info)
{
    if (esp_netif_init() != ESP_OK) return nullptr;
    esp_err_t err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return nullptr;
    esp_netif_t *net = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    if (address(net, info)) return net;
    if (net && net != owned) return nullptr;
    if (!owned) {
        wifi_mode_t mode;
        if (esp_wifi_get_mode(&mode) != ESP_ERR_WIFI_NOT_INIT) return nullptr;
        owned = esp_netif_create_default_wifi_sta();
        if (!owned) return nullptr;
    }
    if (!initialized) {
        wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
        if (esp_wifi_init(&init) != ESP_OK) return nullptr;
        initialized = true;
    }
    struct Credentials {
        mosaico_system_wifi_t wifi;
        wifi_config_t config;
        ~Credentials() { mbedtls_platform_zeroize(this, sizeof *this); }
    } credentials{};
    if (mosaico_system_wifi_read(&credentials.wifi) != ESP_OK) return nullptr;
    auto &sta = credentials.config.sta;
    memcpy(sta.ssid, credentials.wifi.ssid, sizeof sta.ssid);
    memcpy(sta.password, credentials.wifi.password, sizeof sta.password);
    if (esp_wifi_set_storage(WIFI_STORAGE_RAM) != ESP_OK ||
        esp_wifi_set_mode(WIFI_MODE_STA) != ESP_OK ||
        esp_wifi_set_config(WIFI_IF_STA, &credentials.config) != ESP_OK) return nullptr;
    if (!started) {
        if (esp_wifi_start() != ESP_OK) return nullptr;
        started = true;
    }
    if (esp_wifi_connect() != ESP_OK) return nullptr;
    for (int i = 0; i < 150; ++i) {
        if (cancelled()) {
            esp_wifi_disconnect();
            return nullptr;
        }
        if (address(owned, info)) return owned;
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    esp_wifi_disconnect();
    return nullptr;
}

bool show_qr(esp_netif_ip_info_t info)
{
    const uint8_t ip[] = {esp_ip4_addr1(&info.ip), esp_ip4_addr2(&info.ip),
                          esp_ip4_addr3(&info.ip), esp_ip4_addr4(&info.ip)};
    uint8_t mac[6];
    if (esp_wifi_get_mac(WIFI_IF_STA, mac) != ESP_OK) return false;
    const uint16_t suffix = (mac[4] << 8) | mac[5];
    struct Buffers {
        char url[112];
        uint8_t temp[qrcodegen_BUFFER_LEN_FOR_VERSION(6)];
        uint8_t encoded[qrcodegen_BUFFER_LEN_FOR_VERSION(6)];
        uint8_t bits[PHONE_BYTES];
        ~Buffers() { mbedtls_platform_zeroize(this, sizeof *this); }
    } buf{};
    if (!phone_setup::open(phone_page, ip, suffix, buf.url) ||
        !qrcodegen_encodeText(buf.url, buf.temp, buf.encoded, qrcodegen_Ecc_MEDIUM,
                              6, 6, qrcodegen_Mask_AUTO, false)) return false;
    for (int y = 0; y < PHONE_SIDE; ++y) {
        for (int x = 0; x < PHONE_SIDE; ++x) {
            const int n = y * PHONE_SIDE + x;
            if (qrcodegen_getModule(buf.encoded, x, y)) buf.bits[n / 8] |= 1u << (n % 8);
        }
    }
    publish(PHONE_SCAN, buf.bits, suffix);
    return true;
}

phone_phase_t run()
{
    using Edit = Enrollment::Edit;
    esp_netif_ip_info_t initial{};
    esp_netif_t *net = connect_station(initial);
    if (!net || cancelled() || !show_qr(initial)) return PHONE_FAILED;
    phone_phase_t outcome = PHONE_FAILED;
    while (phone_setup::active()) {
        esp_netif_ip_info_t current{};
        if (!address(net, current) || current.ip.addr != initial.ip.addr ||
            mosaico_battery_blocks_input(mosaico_battery_snapshot())) return PHONE_FAILED;
        const Decision action = next_decision();
        if (action == Cancel) return PHONE_IDLE;
        const Edit edit = phone_setup::pending();
        if (edit != Edit::None) {
            publish(edit == Edit::Save ? PHONE_SAVE : PHONE_REMOVE);
            if (action == Accept) {
                if (!phone_setup::decide(edit, true)) return PHONE_FAILED;
                outcome = edit == Edit::Save ? PHONE_SAVED : PHONE_REMOVED;
                publish(outcome);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    return outcome;
}

void worker(void *)
{
    const auto outcome = run();
    publish(PHONE_CLOSING);
    // Do not destroy the key or allow a new session until HTTPD has stopped.
    while (!phone_setup::close()) vTaskDelay(pdMS_TO_TICKS(1000));
    publish(outcome);
    if (outcome != PHONE_IDLE) vTaskDelay(pdMS_TO_TICKS(2200));
    publish(PHONE_IDLE);
    vTaskDelete(nullptr);
}
} // namespace

bool app_phone_read_key(char out[PHONE_KEY_BYTES])
{
    if (!out) return false;
    std::lock_guard<std::mutex> guard(phone_setup::lock);
    mbedtls_platform_zeroize(out, PHONE_KEY_BYTES);
    nvs_handle_t h;
    if (nvs_open(phone_setup::space, NVS_READONLY, &h) != ESP_OK) return false;
    size_t size = PHONE_KEY_BYTES;
    esp_err_t err = nvs_get_str(h, "service_key", out, &size);
    nvs_close(h);
    if (err == ESP_OK && size > 1 && size <= PHONE_KEY_BYTES && out[size - 1] == 0) return true;
    mbedtls_platform_zeroize(out, PHONE_KEY_BYTES);
    return false;
}

bool app_phone_start(void)
{
    std::lock_guard<std::mutex> guard(view_lock);
    if (view.phase != PHONE_IDLE) return false;
    decision = None;
    view = {PHONE_CONNECTING, 0, view.generation + 1};
    if (xTaskCreate(worker, "phone_setup", 8192, nullptr, 3, nullptr) == pdPASS) return true;
    view.phase = PHONE_IDLE;
    return false;
}

phone_view_t app_phone_view(void)
{
    std::lock_guard<std::mutex> guard(view_lock);
    return view;
}

void app_phone_decide(phone_view_t reviewed, bool approve)
{
    std::lock_guard<std::mutex> guard(view_lock);
    if (reviewed.generation != view.generation || decision == Cancel) return;
    if (!approve) decision = Cancel;
    else if (view.phase == reviewed.phase && (view.phase == PHONE_SAVE || view.phase == PHONE_REMOVE))
        decision = Accept;
}

void app_phone_matrix(uint8_t out[PHONE_BYTES])
{
    std::lock_guard<std::mutex> guard(view_lock);
    memcpy(out, matrix, sizeof matrix);
}

// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cassert>
#include <cstring>
#include <cstdint>
#include <cstddef>

#define LV_USE_QRCODE 1
#define WIFI_INIT_CONFIG_DEFAULT() wifi_init_config_t{}
#define pdMS_TO_TICKS(ms) (ms)
#define esp_ip4_addr1(ip) ((void)(ip), 192)
#define esp_ip4_addr2(ip) 168
#define esp_ip4_addr3(ip) 1
#define esp_ip4_addr4(ip) 8
#define qrcodegen_BUFFER_LEN_FOR_VERSION(v) 256
enum { qrcodegen_Ecc_MEDIUM, qrcodegen_Mask_AUTO, pdPASS, WIFI_IF_STA, WIFI_MODE_STA,
       WIFI_STORAGE_RAM, ESP_ERR_WIFI_NOT_INIT, ESP_ERR_INVALID_STATE };

using wifi_mode_t = int;
struct wifi_init_config_t {};
struct wifi_ap_record_t {};
struct wifi_config_t { struct { uint8_t ssid[32], password[64]; } sta; };
struct esp_netif_t {};
struct esp_netif_ip_info_t { struct { unsigned addr; } ip; };
inline esp_netif_t station;
inline bool connected, has_sta, disconnect_on_save;
inline void (*run_worker)(void *);
inline int xTaskCreate(void (*task)(void *), const char *, int, void *, int, void *) {
  run_worker = task;
  return pdPASS;
}
void vTaskDelay(int);
inline void vTaskDelete(void *) {}
inline int esp_netif_init() { return 0; }
inline int esp_event_loop_create_default() { return ESP_ERR_INVALID_STATE; }
inline esp_netif_t *esp_netif_get_handle_from_ifkey(const char *) { return has_sta ? &station : nullptr; }
inline esp_netif_t *esp_netif_create_default_wifi_sta() { has_sta = true; return &station; }
inline int esp_netif_get_ip_info(esp_netif_t *, esp_netif_ip_info_t *info) { info->ip.addr = 1; return 0; }
inline int esp_wifi_get_mode(int *) { return ESP_ERR_WIFI_NOT_INIT; }
inline int esp_wifi_init(wifi_init_config_t *) { return 0; }
inline int esp_wifi_sta_get_ap_info(wifi_ap_record_t *) { return connected ? 0 : -1; }
inline int esp_wifi_set_storage(int s) { assert(s == WIFI_STORAGE_RAM); return 0; }
inline int esp_wifi_set_mode(int) { return 0; }
inline int esp_wifi_set_config(int, wifi_config_t *cfg) {
  assert(!strcmp(reinterpret_cast<const char *>(cfg->sta.ssid), "demo"));
  return 0;
}
inline int esp_wifi_start() { return 0; }
inline int esp_wifi_connect() { connected = true; return 0; }
inline int esp_wifi_disconnect() { connected = false; return 0; }
inline int esp_wifi_get_mac(int, uint8_t *mac) { memset(mac, 0xab, 6); return 0; }
inline bool qrcodegen_encodeText(const char *url, uint8_t *, uint8_t *, int, int, int, int, bool) {
  assert(!strncmp(url, "http://192.168.1.8:8766/#", strlen("http://192.168.1.8:8766/#")));
  assert(strlen(strchr(url, '#')) == 66);
  return true;
}
inline bool qrcodegen_getModule(const uint8_t *, int x, int y) { return x == y; }

// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>

using esp_err_t = int;
constexpr esp_err_t ESP_OK = 0;
constexpr esp_err_t ESP_FAIL = -1;

enum wifi_mode_t { WIFI_MODE_NULL = 0, WIFI_MODE_STA = 1, WIFI_MODE_AP = 2 };
enum wifi_interface_t { WIFI_IF_STA = 0, WIFI_IF_AP = 1 };
enum wifi_auth_mode_t { WIFI_AUTH_OPEN = 0, WIFI_AUTH_WPA2_PSK = 3 };
enum wifi_ps_type_t { WIFI_PS_NONE = 0, WIFI_PS_MIN_MODEM = 1, WIFI_PS_MAX_MODEM = 2 };
enum esp_mac_type_t { ESP_MAC_WIFI_STA = 0 };

struct wifi_ap_config_t {
  uint8_t ssid[32];
  uint8_t password[64];
  uint8_t channel;
  wifi_auth_mode_t authmode;
  uint8_t max_connection;
  struct { bool capable; } pmf_cfg;
};
union wifi_config_t { wifi_ap_config_t ap; };

struct esp_netif_t { int dummy; };
struct esp_netif_ip_info_t { struct { uint32_t addr; } ip; };

esp_netif_t *esp_netif_get_handle_from_ifkey(const char *key);
esp_netif_t *esp_netif_create_default_wifi_ap();
esp_err_t esp_netif_get_ip_info(esp_netif_t *ap, esp_netif_ip_info_t *info);
esp_err_t esp_wifi_get_mode(wifi_mode_t *mode);
esp_err_t esp_wifi_set_mode(wifi_mode_t mode);
esp_err_t esp_wifi_set_config(wifi_interface_t iface, wifi_config_t *cfg);
esp_err_t esp_wifi_start();
esp_err_t esp_wifi_stop();
esp_err_t esp_wifi_get_ps(wifi_ps_type_t *ps);
esp_err_t esp_wifi_set_ps(wifi_ps_type_t ps);
esp_err_t esp_read_mac(uint8_t *mac, esp_mac_type_t type);
void esp_fill_random(void *buf, size_t len);
void mbedtls_platform_zeroize(void *buf, size_t len);

#define ESP_LOGI(tag, fmt, ...) ((void)0)
#define ESP_LOGW(tag, fmt, ...) ((void)0)

constexpr int AF_INET = 2;
constexpr int SOCK_DGRAM = 2;
constexpr int IPPROTO_UDP = 17;
constexpr int MSG_DONTWAIT = 0x40;
using socklen_t = unsigned;
struct in_addr { uint32_t s_addr; };
struct sockaddr { uint16_t sa_family; char sa_data[14]; };
struct sockaddr_in { uint16_t sin_family; uint16_t sin_port; in_addr sin_addr; char pad[8]; };

uint32_t inet_addr(const char *cp);
uint16_t htons(uint16_t v);
int socket(int domain, int type, int proto);
int bind(int fd, const sockaddr *addr, socklen_t len);
int recvfrom(int fd, void *buf, size_t len, int flags, sockaddr *addr, socklen_t *alen);
int sendto(int fd, const void *buf, size_t len, int flags, const sockaddr *addr, socklen_t alen);
int close(int fd);

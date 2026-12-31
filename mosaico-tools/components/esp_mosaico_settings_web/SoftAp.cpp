// SPDX-License-Identifier: Apache-2.0
#include "SoftAp_shared.hpp"
#include "PortalDns_shared.hpp"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_wifi.h"
#include "lwip/sockets.h"
#include "mbedtls/platform_util.h"
#include <cstdio>

namespace mosaico_web {
bool SoftAp::start(char (&qr)[96], char (&name)[33]) {
  qr[0] = 0;
  name[0] = 0;
  if (pending != Restore::Idle || dns >= 0)
    return false;
  wifi_mode_t mode{};
  wifi_ps_type_t ps{};
  if (esp_wifi_get_mode(&mode) != ESP_OK || mode != WIFI_MODE_STA ||
      esp_wifi_get_ps(&ps) != ESP_OK)
    return false;
  uint8_t mac[6];
  if (esp_read_mac(mac, ESP_MAC_WIFI_STA) != ESP_OK)
    return false;
  // Never attach a second owner to an existing AP interface.
  static esp_netif_t *ap = nullptr;
  if (!ap) {
    if (esp_netif_get_handle_from_ifkey("WIFI_AP_DEF"))
      return false;
    ap = esp_netif_create_default_wifi_ap();
    if (!ap)
      return false;
  }
  snprintf(name, sizeof name, "Mosaico-%02X%02X", mac[4], mac[5]);
  wifi_config_t config{};
  snprintf(reinterpret_cast<char *>(config.ap.ssid), sizeof config.ap.ssid,
           "%s", name);
  auto *password = reinterpret_cast<char *>(config.ap.password);
  // Generate while the radio is still on. Never reuse the HTTP session ticket.
  uint8_t random[12];
  esp_fill_random(random, sizeof random);
  for (unsigned i = 0; i < sizeof random; ++i)
    snprintf(password + 2 * i, 3, "%02x", unsigned(random[i]));
  mbedtls_platform_zeroize(random, sizeof random);
  config.ap.authmode = WIFI_AUTH_WPA2_PSK;
  config.ap.channel = 6;
  config.ap.max_connection = 1;
  config.ap.pmf_cfg.capable = true;
  if (esp_wifi_stop() != ESP_OK) {
    mbedtls_platform_zeroize(&config, sizeof config);
    name[0] = 0;
    return false;
  }
  saved_ps = static_cast<int>(ps);
  pending = Restore::SetStation;
  // Configure before start so the default open AP is never advertised.
  const bool started = esp_wifi_set_mode(WIFI_MODE_AP) == ESP_OK &&
                       esp_wifi_set_config(WIFI_IF_AP, &config) == ESP_OK &&
                       esp_wifi_start() == ESP_OK;
  if (started)
    pending = Restore::StopAp;
  esp_netif_ip_info_t info{};
  const bool ok = started && esp_netif_get_ip_info(ap, &info) == ESP_OK &&
                  info.ip.addr == inet_addr("192.168.4.1");
  if (ok)
    snprintf(qr, sizeof qr, "WIFI:T:WPA;S:%s;P:%s;;", name, password);
  mbedtls_platform_zeroize(&config, sizeof config);
  if (!ok) {
    name[0] = 0;
    if (!restore())
      ESP_LOGW("MosaicoAP", "Station restore pending after hotspot startup failed");
    return false;
  }
  ip = info.ip.addr;
  sockaddr_in local{};
  local.sin_family = AF_INET;
  local.sin_addr.s_addr = ip;
  local.sin_port = htons(53);
  dns = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  if (dns < 0 ||
      bind(dns, reinterpret_cast<sockaddr *>(&local), sizeof local) < 0) {
    ESP_LOGW("MosaicoAP", "DNS unavailable, use the setup address");
    if (dns >= 0)
      close(dns);
    dns = -1;
  }
  ESP_LOGI("MosaicoAP", "started wpa2=1 clients_max=1 dns=%d", dns >= 0);
  return true;
}

void SoftAp::poll_dns() {
  if (dns < 0)
    return;
  for (int i = 0; i < 6; ++i) {
    uint8_t data[512];
    sockaddr_in peer{};
    socklen_t len = sizeof peer;
    auto *addr = reinterpret_cast<sockaddr *>(&peer);
    int n = recvfrom(dns, data, sizeof data, MSG_DONTWAIT, addr, &len);
    if (n <= 0)
      break;
    size_t count = dns_reply(data, n, sizeof data, ip);
    if (count)
      sendto(dns, data, count, 0, addr, len);
  }
}

bool SoftAp::restore() {
  if (dns >= 0) {
    close(dns);
    dns = -1;
  }
  ip = 0;
  // Advance only after success. Retrying power save must not restart a
  // station that has already started, or close the DNS socket twice.
  if (pending == Restore::StopAp) {
    if (esp_wifi_stop() != ESP_OK) return false;
    pending = Restore::SetStation;
  }
  if (pending == Restore::SetStation) {
    if (esp_wifi_set_mode(WIFI_MODE_STA) != ESP_OK) return false;
    pending = Restore::StartStation;
  }
  if (pending == Restore::StartStation) {
    if (esp_wifi_start() != ESP_OK) return false;
    pending = Restore::PowerSave;
  }
  if (pending == Restore::PowerSave) {
    if (esp_wifi_set_ps(static_cast<wifi_ps_type_t>(saved_ps)) != ESP_OK) return false;
    pending = Restore::Idle;
  }
  return true;
}
} // namespace mosaico_web

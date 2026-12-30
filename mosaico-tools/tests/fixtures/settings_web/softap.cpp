// SPDX-License-Identifier: Apache-2.0
#include "SoftAp_shared.hpp"
#include "sdk.hpp"
#include <cassert>

static wifi_mode_t cur_mode = WIFI_MODE_AP;
static wifi_ps_type_t cur_ps = WIFI_PS_MAX_MODEM;
static esp_netif_t netif_obj{1};
static int created_netifs = 0;
static uint32_t current_ap_ip = 0x0104a8c0u;
static int open_fds = 0;
static int close_calls = 0;
static bool radio_started = true;
static const char *failure = "";
static int station_starts = 0;
static bool fails(const char *step) { return strcmp(failure, step) == 0; }

esp_netif_t *esp_netif_get_handle_from_ifkey(const char *) { return nullptr; }
esp_netif_t *esp_netif_create_default_wifi_ap() { ++created_netifs; return &netif_obj; }
esp_err_t esp_netif_get_ip_info(esp_netif_t *, esp_netif_ip_info_t *info) {
  info->ip.addr = current_ap_ip;
  return ESP_OK;
}
esp_err_t esp_wifi_get_mode(wifi_mode_t *m) { *m = cur_mode; return ESP_OK; }
esp_err_t esp_wifi_set_mode(wifi_mode_t mode) {
  assert(!radio_started);
  if (mode == WIFI_MODE_STA && fails("mode_sta")) return ESP_FAIL;
  cur_mode = mode;
  return ESP_OK;
}
esp_err_t esp_wifi_set_config(wifi_interface_t, wifi_config_t *) { return ESP_OK; }
esp_err_t esp_wifi_start() {
  assert(!radio_started);
  if (cur_mode == WIFI_MODE_STA) {
    if (fails("start_sta")) return ESP_FAIL;
    ++station_starts;
  }
  radio_started = true;
  return ESP_OK;
}
esp_err_t esp_wifi_stop() {
  assert(radio_started);
  if (cur_mode == WIFI_MODE_AP && fails("stop_ap")) return ESP_FAIL;
  radio_started = false;
  return ESP_OK;
}
esp_err_t esp_wifi_get_ps(wifi_ps_type_t *ps) {
  if (fails("read_ps")) return ESP_FAIL;
  *ps = cur_ps;
  return ESP_OK;
}
esp_err_t esp_wifi_set_ps(wifi_ps_type_t ps) {
  assert(radio_started && cur_mode == WIFI_MODE_STA);
  if (fails("restore_ps")) return ESP_FAIL;
  cur_ps = ps;
  return ESP_OK;
}
esp_err_t esp_read_mac(uint8_t *mac, esp_mac_type_t) {
  const uint8_t m[6] = {0x10, 0x20, 0x30, 0x40, 0xab, 0xcd};
  memcpy(mac, m, 6);
  return ESP_OK;
}
void esp_fill_random(void *buf, size_t len) { memset(buf, 0x5a, len); }
void mbedtls_platform_zeroize(void *buf, size_t len) { memset(buf, 0, len); }
uint32_t inet_addr(const char *) { return 0x0104a8c0u; }
uint16_t htons(uint16_t v) { return static_cast<uint16_t>((v << 8) | (v >> 8)); }
int socket(int, int, int) { ++open_fds; return 42; }
int bind(int, const sockaddr *, socklen_t) { return fails("dns_bind") ? -1 : 0; }
int recvfrom(int, void *, size_t, int, sockaddr *, socklen_t *) { return -1; }
int sendto(int, const void *, size_t, int, const sockaddr *, socklen_t) { return 0; }
int close(int fd) {
  assert(fd == 42 && open_fds == 1);
  --open_fds;
  ++close_calls;
  return 0;
}

int main(int argc, char **argv) {
  assert(argc == 2);
  const char *scenario = argv[1];
  mosaico_web::SoftAp ap;
  char qr[96] = "dirty", name[33] = "dirty";

  // Never take ownership of an existing hotspot.
  assert(!ap.start(qr, name));
  assert(created_netifs == 0 && !qr[0] && !name[0]);
  cur_mode = WIFI_MODE_STA;
  if (!strcmp(scenario, "read_ps")) {
    failure = scenario;
    assert(!ap.start(qr, name) && !qr[0] && !name[0]);
    assert(cur_mode == WIFI_MODE_STA && radio_started && station_starts == 0);
    return 0;
  }

  if (!strcmp(scenario, "invalid_ap_ip") || !strcmp(scenario, "startup_rollback")) {
    // An unexpected IP must suppress the QR even when the first rollback fails.
    current_ap_ip = 0x0204a8c0u;
    if (!strcmp(scenario, "startup_rollback")) failure = "start_sta";
    assert(!ap.start(qr, name) && !qr[0] && !name[0]);
    if (fails("start_sta")) assert(!radio_started && !ap.restore());
    else assert(radio_started && cur_mode == WIFI_MODE_STA);
    failure = "";
    assert(ap.restore() && radio_started && cur_mode == WIFI_MODE_STA);
    assert(cur_ps == WIFI_PS_MAX_MODEM && station_starts == 1 && !open_fds);
    return 0;
  }

  cur_ps = WIFI_PS_MIN_MODEM;
  failure = scenario;
  assert(ap.start(qr, name));
  assert(!strcmp(name, "Mosaico-ABCD"));
  assert(strstr(qr, "WIFI:T:WPA;S:Mosaico-ABCD;P:") == qr);
  assert(radio_started && cur_mode == WIFI_MODE_AP);
  assert(open_fds == (fails("dns_bind") ? 0 : 1));
  ap.poll_dns();
  cur_ps = WIFI_PS_NONE;

  if (!fails("normal") && !fails("dns_bind")) {
    assert(!ap.restore() && !open_fds && close_calls == 1);
    assert(!ap.restore() && !ap.start(qr, name) && !qr[0]);
    if (fails("stop_ap")) assert(cur_mode == WIFI_MODE_AP && radio_started);
    if (fails("mode_sta")) assert(cur_mode == WIFI_MODE_AP && !radio_started);
    if (fails("start_sta")) assert(cur_mode == WIFI_MODE_STA && !radio_started);
    if (fails("restore_ps")) assert(radio_started && cur_ps == WIFI_PS_NONE);
  }
  failure = "";
  assert(ap.restore() && ap.restore());
  assert(radio_started && cur_mode == WIFI_MODE_STA && station_starts == 1);
  assert(cur_ps == WIFI_PS_MIN_MODEM && close_calls == 1 && !open_fds);

  // A subsequent session must capture the new policy, not the old one.
  cur_ps = WIFI_PS_MAX_MODEM;
  assert(ap.start(qr, name));
  cur_ps = WIFI_PS_NONE;
  assert(ap.restore() && radio_started && cur_ps == WIFI_PS_MAX_MODEM);
  assert(created_netifs == 1 && close_calls == 2 && station_starts == 2);
}

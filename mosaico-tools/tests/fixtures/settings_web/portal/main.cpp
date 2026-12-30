// SPDX-License-Identifier: Apache-2.0
#include "mosaico_portal.hpp"
#include "mosaico_session.hpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

static httpd_uri_t g_get{}, g_post{};
bool httpd_uri_match_wildcard(const char *, const char *, size_t) { return true; }
esp_err_t httpd_start(httpd_handle_t *s, const httpd_config_t *) {
  *s = reinterpret_cast<void *>(1);
  return ESP_OK;
}
esp_err_t httpd_stop(httpd_handle_t) { return ESP_OK; }
esp_err_t httpd_register_uri_handler(httpd_handle_t, const httpd_uri_t *u) {
  if (u->method == HTTP_GET) g_get = *u;
  if (u->method == HTTP_POST) g_post = *u;
  return ESP_OK;
}
esp_err_t httpd_resp_set_status(httpd_req_t *, const char *) { return ESP_OK; }
esp_err_t httpd_resp_set_type(httpd_req_t *, const char *) { return ESP_OK; }
esp_err_t httpd_resp_set_hdr(httpd_req_t *r, const char *k, const char *v) {
  if (!strcmp(k, "Location")) r->location = v;
  return ESP_OK;
}
esp_err_t httpd_resp_sendstr(httpd_req_t *r, const char *b) { r->resp_body = b; return ESP_OK; }
esp_err_t httpd_resp_send_err(httpd_req_t *r, httpd_err_code_t c, const char *m) {
  r->resp_err = c;
  r->resp_body = m;
  return ESP_OK;
}
esp_err_t httpd_req_get_hdr_value_str(httpd_req_t *r, const char *k, char *out, size_t len) {
  const char *src = !strcmp(k, "Host") ? r->host : (!strcmp(k, "X-Mosaico-Session") ? r->session_hdr : nullptr);
  if (!src || strlen(src) >= len) return ESP_FAIL;
  strcpy(out, src);
  return ESP_OK;
}
int httpd_req_recv(httpd_req_t *r, char *buf, size_t len) {
  size_t rem = r->content_len - r->offset;
  size_t n = rem < len ? rem : len;
  if (n > 17) n = 17;
  memcpy(buf, r->payload + r->offset, n);
  r->offset += n;
  return static_cast<int>(n);
}

static mosaico_web::SessionWindow g_win;
static std::string g_staged;
static void get_ticket(char (&out)[33]) {
  if (g_win.active(1000)) memcpy(out, g_win.ticket, 33);
}
static bool allow_cmd(const char *body) { return strncmp(body, "save\n", 5) == 0; }
static esp_err_t on_post(httpd_req_t *req, const char *ticket, const char *body) {
  assert(g_win.accepts(ticket, 1000));
  g_staged = body;
  return httpd_resp_sendstr(req, "staged");
}

static std::vector<uint8_t> next_packet() {
  char hex[9000]{};
  assert(scanf("%8999s", hex) == 1);
  size_t n = strlen(hex);
  assert(n && n % 2 == 0);
  std::vector<uint8_t> out;
  for (size_t i = 0; i < n; i += 2) {
    unsigned byte = 0;
    assert(sscanf(hex + i, "%2x", &byte) == 1);
    out.push_back(static_cast<uint8_t>(byte));
  }
  return out;
}

int main() {
  const char ticket[] = "0123456789abcdef0123456789abcdef";
  g_win.issue(ticket, 500);

  mosaico_web::LanKey lan_key;
  char key_hex[33]{};
  assert(lan_key.generate(key_hex));
  assert(!lan_key.generate(key_hex)); // Single-use per instance.

  mosaico_web::Portal portal{false, "<html/>", get_ticket, on_post, allow_cmd, &lan_key};
  httpd_handle_t srv = nullptr;
  assert(portal.start(&srv) && srv != nullptr);

  // Only test data crosses these pipes. No shell, key arguments or files.
  puts(key_hex);
  fflush(stdout);
  // 1. Valid sealed LAN submission decrypts and passes allowlist.
  auto ok_pkt = next_packet();
  httpd_req_t req{&portal, HTTP_POST, "/session", ok_pkt.size(), "device.local",
                   ticket, ok_pkt.data(), 0, 0, "", ""};
  assert(g_post.handler(&req) == ESP_OK && req.resp_err == 0 && req.resp_body == "staged");
  assert(g_staged == "save\napi_key=sk-live-demo");

  // 2. Plaintext body on sealed LAN is rejected before allowlist/handler.
  const char plain[] = "save\nplain_text_attempt_32bytes!";
  httpd_req_t plain_req{&portal, HTTP_POST, "/session", strlen(plain), "device.local",
                         ticket, reinterpret_cast<const uint8_t *>(plain), 0, 0, "", ""};
  assert(g_post.handler(&plain_req) == ESP_OK && plain_req.resp_err == 403 && plain_req.resp_body == "invalid");

  // 3. Tampered ciphertext tag is rejected.
  auto bad_pkt = ok_pkt;
  bad_pkt.back() ^= 0x01;
  httpd_req_t tamper_req{&portal, HTTP_POST, "/session", bad_pkt.size(), "device.local",
                          ticket, bad_pkt.data(), 0, 0, "", ""};
  assert(g_post.handler(&tamper_req) == ESP_OK && tamper_req.resp_err == 403 && tamper_req.resp_body == "invalid");

  // 4. Packet sealed under a different ticket AAD fails even if session switches to that ticket.
  auto wrong_aad = next_packet();
  httpd_req_t aad_req{&portal, HTTP_POST, "/session", wrong_aad.size(), "device.local",
                       ticket, wrong_aad.data(), 0, 0, "", ""};
  assert(g_post.handler(&aad_req) == ESP_OK && aad_req.resp_err == 403 && aad_req.resp_body == "invalid");

  // 5. Disallowed command inside valid ciphertext is rejected with unsupported command.
  auto drop_pkt = next_packet();
  httpd_req_t cmd_req{&portal, HTTP_POST, "/session", drop_pkt.size(), "device.local",
                       ticket, drop_pkt.data(), 0, 0, "", ""};
  assert(g_post.handler(&cmd_req) == ESP_OK && cmd_req.resp_err == 403 &&
         cmd_req.resp_body == "unsupported command");

  // 6. Default 512B Portal rejects a ~1.8 KB sealed profile, while a bounded 2048B Portal accepts it.
  auto large_pkt = next_packet();
  httpd_req_t too_big{&portal, HTTP_POST, "/session", large_pkt.size(), "device.local",
                      ticket, large_pkt.data(), 0, 0, "", ""};
  assert(g_post.handler(&too_big) == ESP_OK && too_big.resp_err == 400 &&
         too_big.resp_body == "invalid");

  mosaico_web::Portal invalid_portal{false, "<html/>", get_ticket, on_post, allow_cmd, &lan_key, 4097};
  assert(!invalid_portal.start(&srv));

  mosaico_web::Portal large_portal{false, "<html/>", get_ticket, on_post, allow_cmd, &lan_key, 2048};
  assert(large_portal.start(&srv));
  httpd_req_t large_ok{&large_portal, HTTP_POST, "/session", large_pkt.size(), "device.local",
                       ticket, large_pkt.data(), 0, 0, "", ""};
  assert(g_post.handler(&large_ok) == ESP_OK && large_ok.resp_err == 0 &&
         large_ok.resp_body == "staged" && g_staged.size() == 1805);

  // Unsealed LAN still enforces the 8-byte command cap even if max_body_bytes is raised.
  mosaico_web::Portal unsealed_lan{false, "<html/>", get_ticket, on_post, allow_cmd, nullptr, 2048};
  assert(unsealed_lan.start(&srv));
  const char nine_bytes[] = "save\n1234";
  httpd_req_t lan_over{&unsealed_lan, HTTP_POST, "/session", strlen(nine_bytes), "device.local",
                       ticket, reinterpret_cast<const uint8_t *>(nine_bytes), 0, 0, "", ""};
  assert(g_post.handler(&lan_over) == ESP_OK && lan_over.resp_err == 400 &&
         lan_over.resp_body == "invalid");

  // 7. Hotspot captive-portal GET redirects probe origins first, then issues #ticket on /generate_204.
  mosaico_web::Portal ap_portal{true, "<html/>", get_ticket, on_post};
  assert(ap_portal.start(&srv));
  httpd_req_t probe{&ap_portal, HTTP_GET, "/generate_204", 0, "connectivitycheck.gstatic.com",
                     nullptr, nullptr, 0, 0, "", ""};
  assert(g_get.handler(&probe) == ESP_OK && probe.location == "http://192.168.4.1/");
  httpd_req_t local_probe{&ap_portal, HTTP_GET, "/generate_204", 0, "192.168.4.1",
                           nullptr, nullptr, 0, 0, "", ""};
  assert(g_get.handler(&local_probe) == ESP_OK &&
         local_probe.location == std::string("/setup#") + ticket);
  return 0;
}

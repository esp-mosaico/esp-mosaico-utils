// SPDX-License-Identifier: Apache-2.0
#include "mosaico_portal.hpp"
#include "mbedtls/platform_util.h"
#include <cstdio>
#include <cstring>
#include <new>
namespace mosaico_web {
namespace {
constexpr const char *portal = "http://192.168.4.1/";

esp_err_t redirect(httpd_req_t *req, const char *location) {
  httpd_resp_set_status(req, "302 Found");
  httpd_resp_set_hdr(req, "Location", location);
  return httpd_resp_sendstr(req, "Open Mosaico setup");
}

bool local_host(httpd_req_t *req) {
  char host[24]{};
  return httpd_req_get_hdr_value_str(req, "Host", host, sizeof host) ==
             ESP_OK &&
         (!strcmp(host, "192.168.4.1") || !strcmp(host, "192.168.4.1:80"));
}

bool match_ticket(const char (&expected)[33], const char (&token)[33]) {
  if (strlen(expected) != 32 || strlen(token) != 32)
    return false;
  unsigned char diff = 0;
  for (size_t i = 0; i < 32; ++i)
    diff |= static_cast<unsigned char>(expected[i] ^ token[i]);
  return diff == 0;
}

esp_err_t handle(httpd_req_t *req) {
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  httpd_resp_set_hdr(req, "Referrer-Policy", "no-referrer");
  httpd_resp_set_hdr(
      req, "Content-Security-Policy",
      "default-src 'none'; script-src 'unsafe-inline'; style-src "
      "'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri "
      "'none'; form-action 'none'");
  auto &self = *static_cast<Portal *>(req->user_ctx);
  const bool ap = self.hotspot;
  if (req->method == HTTP_GET) {
    if (ap) {
      // Redirect connectivity probes to our own origin before issuing a ticket.
      if (!local_host(req))
        return redirect(req, portal);
      if (strcmp(req->uri, "/setup")) {
        struct Redirect {
          char ticket[33]{};
          char path[48]{};
          ~Redirect() { mbedtls_platform_zeroize(this, sizeof *this); }
        } loc;
        self.ticket(loc.ticket);
        if (!loc.ticket[0])
          return ESP_FAIL;
        snprintf(loc.path, sizeof loc.path, "/setup#%s", loc.ticket);
        return redirect(req, loc.path);
      }
    }
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_sendstr(req, self.page);
  }
  if (!self.max_body_bytes || self.max_body_bytes > LanKey::max_body_limit)
    return ESP_FAIL;
  struct Tokens {
    char token[33]{};
    char expected[33]{};
    ~Tokens() { mbedtls_platform_zeroize(this, sizeof *this); }
  } tok;
  const bool sealed = !ap && self.lan_key;
  const size_t max_wire = sealed ? self.max_body_bytes + LanKey::overhead
                                 : (ap ? self.max_body_bytes : 8);
  if ((ap && !local_host(req)) ||
      httpd_req_get_hdr_value_str(req, "X-Mosaico-Session", tok.token,
                                  sizeof tok.token) != ESP_OK ||
      !req->content_len || req->content_len > max_wire ||
      (sealed && req->content_len <= LanKey::overhead))
    return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "invalid");
  self.ticket(tok.expected);
  if (!match_ticket(tok.expected, tok.token))
    return httpd_resp_send_err(req, HTTPD_403_FORBIDDEN, "expired");
  struct ZeroedBuf {
    char *data = nullptr;
    size_t size = 0;
    explicit ZeroedBuf(size_t n) : data(n ? new (std::nothrow) char[n]{} : nullptr), size(n) {}
    ~ZeroedBuf() {
      if (data) {
        mbedtls_platform_zeroize(data, size);
        delete[] data;
      }
    }
  };
  const size_t body_cap = (sealed ? req->content_len - LanKey::overhead : req->content_len) + 1;
  ZeroedBuf body(body_cap);
  ZeroedBuf packet(sealed ? req->content_len : 0);
  if (!body.data || (sealed && !packet.data))
    return ESP_FAIL;
  char *wire = sealed ? packet.data : body.data;
  for (size_t n = 0; n < req->content_len;) {
    int received = httpd_req_recv(req, wire + n, req->content_len - n);
    if (received <= 0)
      return ESP_FAIL;
    n += received;
  }
  if (sealed) {
    if (!self.lan_key->decrypt(tok.token, reinterpret_cast<const uint8_t *>(packet.data),
                               req->content_len, body.data, body.size))
      return httpd_resp_send_err(req, HTTPD_403_FORBIDDEN, "invalid");
  } else if (strlen(body.data) != req->content_len)
    return ESP_FAIL;
  if (!ap && (!self.allow_lan || !self.allow_lan(body.data)))
    return httpd_resp_send_err(req, HTTPD_403_FORBIDDEN, "unsupported command");
  return self.request(req, tok.token, body.data);
}
}
bool Portal::start(httpd_handle_t *server) {
  if (!page || !ticket || !request || !server ||
      !max_body_bytes || max_body_bytes > LanKey::max_body_limit) return false;
  const bool ap = hotspot;
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  cfg.server_port = ap ? 80 : 8766;
  cfg.stack_size = lan_key ? 10240 : 6144;
  cfg.max_open_sockets = 3;
  cfg.lru_purge_enable = true;
  cfg.recv_wait_timeout = cfg.send_wait_timeout = 2;
  cfg.max_uri_handlers = 2;
  if (ap)
    cfg.uri_match_fn = httpd_uri_match_wildcard;
  httpd_uri_t page{}, api{};
  page.uri = ap ? "/*" : "/";
  page.method = HTTP_GET;
  page.handler = handle;
  api.uri = "/session";
  api.method = HTTP_POST;
  api.handler = handle;
  page.user_ctx = api.user_ctx = this;
  if (httpd_start(server, &cfg) != ESP_OK) return false;
  if (httpd_register_uri_handler(*server, &api) == ESP_OK &&
      httpd_register_uri_handler(*server, &page) == ESP_OK) return true;
  httpd_stop(*server);
  *server = nullptr;
  return false;
}
}

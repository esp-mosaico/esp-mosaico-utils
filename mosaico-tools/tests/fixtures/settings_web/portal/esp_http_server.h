// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

using esp_err_t = int;
constexpr esp_err_t ESP_OK = 0;
constexpr esp_err_t ESP_FAIL = -1;
using httpd_handle_t = void *;
enum httpd_method_t { HTTP_GET = 1, HTTP_POST = 3 };
enum httpd_err_code_t { HTTPD_400_BAD_REQUEST = 400, HTTPD_403_FORBIDDEN = 403 };

struct httpd_req_t {
  void *user_ctx;
  httpd_method_t method;
  const char *uri;
  size_t content_len;
  const char *host;
  const char *session_hdr;
  const uint8_t *payload;
  size_t offset;
  int resp_err;
  std::string resp_body;
  std::string location;
};
struct httpd_uri_t {
  const char *uri;
  httpd_method_t method;
  esp_err_t (*handler)(httpd_req_t *);
  void *user_ctx;
};
struct httpd_config_t {
  uint16_t server_port;
  size_t stack_size;
  unsigned max_open_sockets;
  bool lru_purge_enable;
  unsigned recv_wait_timeout;
  unsigned send_wait_timeout;
  unsigned max_uri_handlers;
  bool (*uri_match_fn)(const char *, const char *, size_t);
};
#define HTTPD_DEFAULT_CONFIG() httpd_config_t{}
bool httpd_uri_match_wildcard(const char *, const char *, size_t);
esp_err_t httpd_start(httpd_handle_t *s, const httpd_config_t *c);
esp_err_t httpd_stop(httpd_handle_t s);
esp_err_t httpd_register_uri_handler(httpd_handle_t s, const httpd_uri_t *u);
esp_err_t httpd_resp_set_status(httpd_req_t *r, const char *s);
esp_err_t httpd_resp_set_type(httpd_req_t *r, const char *t);
esp_err_t httpd_resp_set_hdr(httpd_req_t *r, const char *k, const char *v);
esp_err_t httpd_resp_sendstr(httpd_req_t *r, const char *b);
esp_err_t httpd_resp_send_err(httpd_req_t *r, httpd_err_code_t code, const char *msg);
esp_err_t httpd_req_get_hdr_value_str(httpd_req_t *r, const char *k, char *out, size_t len);
int httpd_req_recv(httpd_req_t *r, char *buf, size_t len);

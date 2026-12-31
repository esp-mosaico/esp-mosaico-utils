// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "enrollment.hpp"
#include "mosaico_portal.hpp"
#include "mosaico_battery_guard.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "mbedtls/platform_util.h"
#include "nvs.h"
#include <cstdio>
#include <mutex>
#include <optional>

// Include in the application's C++17 network worker. One portal per app.
// Serialize open/close on that worker; never wait for HTTPD while holding lock.
namespace phone_setup {
inline std::mutex lock;
inline Enrollment session;
inline std::optional<mosaico_web::LanKey> key;
inline httpd_handle_t server;
inline char identity[13];
inline constexpr char space[] = "daily_line";

inline bool store(const char *value) {
  if (!mosaico_battery_write_begin()) return false;
  nvs_handle_t h;
  esp_err_t err = nvs_open(space, NVS_READWRITE, &h);
  if (err == ESP_OK) {
    err = value ? nvs_set_str(h, "service_key", value) : nvs_erase_key(h, "service_key");
    if (err == ESP_OK) err = nvs_commit(h);
    nvs_close(h);
  }
  mosaico_battery_write_end();
  return err == ESP_OK;
}

inline void ticket(char (&out)[33]) {
  std::lock_guard<std::mutex> guard(lock);
  memcpy(out, session.ticket(esp_timer_get_time()), sizeof out);
}

inline esp_err_t receive(httpd_req_t *req, const char *code, const char *body) {
  const char *reply;
  {
    std::lock_guard<std::mutex> guard(lock);
    reply = session.request(code, body, esp_timer_get_time(), identity);
  }
  if (!reply) return httpd_resp_send_err(req, HTTPD_403_FORBIDDEN, "invalid");
  return httpd_resp_sendstr(req, reply);
}

inline bool close() {
  {
    std::lock_guard<std::mutex> guard(lock);
    session.cancel();
  }
  if (server && httpd_stop(server) != ESP_OK) return false;
  server = nullptr;
  key.reset();
  return true;
}

// Pass the active STA IPv4 address as four octets and an app-visible device suffix.
// The caller owns the QR buffer, including its erasure on exit or expiry.
inline bool open(const char *page, const uint8_t (&ip)[4], uint16_t suffix, char (&qr)[112]) {
  if (server || !page) return false;
  mbedtls_platform_zeroize(qr, sizeof qr);
  nvs_handle_t h;
  size_t length = 0;
  esp_err_t err = nvs_open(space, NVS_READONLY, &h);
  if (err == ESP_OK) {
    err = nvs_get_str(h, "service_key", nullptr, &length);
    nvs_close(h);
  }
  if (err != ESP_OK && err != ESP_ERR_NVS_NOT_FOUND) return false;

  struct Secrets {
    char hex[33], code[33];
    uint8_t bytes[16];
    ~Secrets() { mbedtls_platform_zeroize(this, sizeof *this); }
  } local{};
  if (!key.emplace().generate(local.hex)) {
    key.reset();
    return false;
  }
  esp_fill_random(local.bytes, sizeof local.bytes);
  for (size_t i = 0; i < sizeof local.bytes; ++i)
    snprintf(local.code + 2*i, 3, "%02x", unsigned(local.bytes[i]));
  snprintf(identity, sizeof identity, "Mosaico-%04X", unsigned(suffix));
  {
    std::lock_guard<std::mutex> guard(lock);
    session.begin(local.code, esp_timer_get_time(), err == ESP_OK && length > 1);
  }
  static mosaico_web::Portal portal{};
  portal = {false, page, ticket, receive, Enrollment::allowed, &*key};
  if (!portal.start(&server)) {
    close();
    return false;
  }
  snprintf(qr, sizeof qr, "http://%u.%u.%u.%u:8766/#%s.%s", unsigned(ip[0]), unsigned(ip[1]),
           unsigned(ip[2]), unsigned(ip[3]), local.code, local.hex);
  return true;
}

inline Enrollment::Edit pending() {
  std::lock_guard<std::mutex> guard(lock);
  return session.pending(esp_timer_get_time());
}

// Dispatch a local button decision to the owning worker, never an HTTP action.
inline bool decide(Enrollment::Edit reviewed, bool approve) {
  std::lock_guard<std::mutex> guard(lock);
  const auto now = esp_timer_get_time();
  return reviewed != Enrollment::Edit::None && session.pending(now) == reviewed &&
         session.decide(approve, now, store);
}

inline bool active() {
  std::lock_guard<std::mutex> guard(lock);
  return session.ticket(esp_timer_get_time())[0] != 0;
}
}  // namespace phone_setup

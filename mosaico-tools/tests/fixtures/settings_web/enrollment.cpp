// SPDX-License-Identifier: Apache-2.0
#include "device.hpp"
#include <cassert>
#include <string>
using namespace phone_setup;
int64_t now;
static bool writing, busy, fail_commit;
int writes, stops;
static std::string persisted, staged;
mosaico_web::Portal *listener;

int64_t esp_timer_get_time() { return now; }
void esp_fill_random(void *p, size_t n) { memset(p, 42, n); }
bool mosaico_battery_write_begin() {
  assert(!writing);
  writing = !busy; return writing;
}
void mosaico_battery_write_end() { assert(writing); writing = false; }
esp_err_t nvs_open(const char *ns, int, int *h) {
  assert(!strcmp(ns, "daily_line"));
  *h = 1;
  return ESP_OK;
}
void nvs_close(int) {}
esp_err_t nvs_get_str(int, const char *, char *out, size_t *length) {
  if (out) {
    assert(*length > persisted.size());
    memcpy(out, persisted.c_str(), persisted.size() + 1);
  }
  *length = persisted.size() + 1;
  return persisted.empty() ? ESP_ERR_NVS_NOT_FOUND : ESP_OK;
}
esp_err_t nvs_set_str(int, const char *name, const char *value) {
  assert(writing && !strcmp(name, "service_key"));
  staged = value;
  return ESP_OK;
}
esp_err_t nvs_erase_key(int h, const char *name) { return nvs_set_str(h, name, ""); }
esp_err_t nvs_commit(int) {
  assert(writing);
  if (fail_commit) return ESP_FAIL;
  ++writes;
  persisted = staged;
  return ESP_OK;
}

mosaico_web::LanKey::~LanKey() = default;
bool mosaico_web::LanKey::generate(char (&hex)[33]) {
  memset(hex, 'a', 32);
  hex[32] = 0;
  return true;
}
bool mosaico_web::Portal::start(httpd_handle_t *server) {
  assert(!hotspot && lan_key && allow_lan && page);
  *server = listener = this;
  return true;
}
esp_err_t httpd_stop(httpd_handle_t) { ++stops; return ESP_OK; }
esp_err_t httpd_resp_sendstr(httpd_req_t *r, const char *text) {
  r->resp_body = text;
  return ESP_OK;
}
esp_err_t httpd_resp_send_err(httpd_req_t *, httpd_err_code_t, const char *) { return ESP_FAIL; }

#ifndef WORKER_TEST
static char code[33];
static void start() {
  const uint8_t ip[] = {192, 168, 1, 8};
  char qr[112];
  assert(phone_setup::open("page", ip, 0xCAFE, qr));
  listener->ticket(code);
  assert(std::string(qr) == std::string("http://192.168.1.8:8766/#") + code + "." + std::string(32, 'a'));
}
static std::string post(const char *body) {
  httpd_req_t req{};
  if (!listener->allow_lan(body) || listener->request(&req, code, body) != ESP_OK) return "denied";
  return req.resp_body;
}
int main() {
  using Edit = Enrollment::Edit;
  start();
  assert(post("identity") == "Mosaico-CAFE" && post("status") == "empty");
  assert(post("save\n") == "denied" && post("save\na b") == "denied");
  assert(post(("save\n" + std::string(257, 'x')).c_str()) == "denied");
  assert(post("save\nsample") == "pending" && post("confirm") == "denied");
  assert(post("save\nsecond") == "denied" && pending() == Edit::Save && !writes);
  assert(!decide(Edit::Remove, true));
  assert(decide(Edit::Save, true) && !writing && writes == 1 && persisted == "sample");
  assert(post("status") == "saved" && post("remove") == "denied");
  now += 5000000;
  assert(!active() && post("status") == "denied");
  assert(phone_setup::close());
  for (int i = 0; i < 4; ++i) {
    start();
    assert(post("status") == "present" && post("save\nnext") == "pending");
    if (i == 0) now += 120000000;
    busy = i == 1;
    fail_commit = i == 2;
    assert(!decide(Edit::Save, i != 3) && persisted == "sample" && !writing);
    assert(phone_setup::close() && pending() == Edit::None);
  }
  start();
  assert(post("save\nnext") == "pending" && decide(Edit::Save, true));
  assert(post("status") == "updated" && persisted == "next");
  assert(phone_setup::close());
  start();
  assert(post("remove") == "pending" && pending() == Edit::Remove && !persisted.empty());
  assert(decide(Edit::Remove, true) && post("status") == "removed" && persisted.empty());
  assert(phone_setup::close() && stops == 7);
}
#endif

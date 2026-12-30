// SPDX-License-Identifier: Apache-2.0
#include "worker_sdk.hpp"
#include "app_phone.h"
#include "mosaico_system_settings.h"
#include "mosaico_battery_guard.h"
#include "mosaico_portal.hpp"

extern const char page[] asm("_binary_phone_page_start") = "form";
extern mosaico_web::Portal *listener;
extern int writes, stops;
extern int64_t now;
static phone_view_t old_review;
static bool saw_qr, saw_review, saw_saved;

esp_err_t mosaico_system_wifi_read(mosaico_system_wifi_t *out) {
  strcpy(out->ssid, "demo");
  return ESP_OK;
}
mosaico_battery_snapshot_t mosaico_battery_snapshot() { return {}; }

void vTaskDelay(int ms) {
  now += ms * 1000;
  phone_view_t view = app_phone_view();
  uint8_t bits[PHONE_BYTES];
  app_phone_matrix(bits);
  if (view.phase == PHONE_SCAN) {
    assert(bits[0] == 1 && view.suffix == 0xabab);
    saw_qr = true;
    char code[33];
    listener->ticket(code);
    httpd_req_t req{};
    assert(listener->request(&req, code, "save\ndemo-1234") == ESP_OK);
    assert(req.resp_body == "pending");
    app_phone_decide(view, true); // A stale scan tap must not authorize a write.
  } else {
    for (auto byte : bits) assert(!byte);
  }
  if (view.phase == PHONE_SAVE) {
    assert(writes == 0);
    saw_review = true;
    if (disconnect_on_save) {
      connected = false;
      old_review = view;
      app_phone_decide(view, true);
    } else if (old_review.generation) {
      app_phone_decide(old_review, true);
      old_review = {};
    } else {
      app_phone_decide(view, true);
    }
  }
  if (view.phase == PHONE_SAVED) saw_saved = true;
  assert(now < 30000000);
}

int main() {
  char key_buffer[PHONE_KEY_BYTES] = "old";
  assert(!app_phone_read_key(key_buffer) && !*key_buffer);
  disconnect_on_save = true;
  assert(app_phone_start() && !app_phone_start());
  run_worker(nullptr);
  assert(saw_qr && saw_review && !saw_saved && !writes && stops == 1);
  assert(app_phone_view().phase == PHONE_IDLE);
  disconnect_on_save = false;
  assert(app_phone_start());
  run_worker(nullptr);
  assert(saw_saved && writes == 1 && stops == 2);
  assert(app_phone_read_key(key_buffer) && !strcmp(key_buffer, "demo-1234"));
  assert(app_phone_view().phase == PHONE_IDLE);
}

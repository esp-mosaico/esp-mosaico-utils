// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "esp_http_server.h"
#include "mosaico_lan_key.hpp"

namespace mosaico_web {
// Keep the callbacks and page alive until httpd_stop has completed.
struct Portal {
  bool hotspot;
  const char *page;
  void (*ticket)(char (&out)[33]);
  esp_err_t (*request)(httpd_req_t *, const char *ticket, const char *body);
  // Deny LAN writes unless the application explicitly recognizes a safe
  // command. A LAN key makes authenticated envelopes mandatory for every POST.
  bool (*allow_lan)(const char *body) = nullptr;
  const LanKey *lan_key = nullptr;
  // Bounded UTF-8 plaintext limit (1..4096 bytes) for hotspot and sealed LAN.
  // Unsealed LAN requests remain restricted to 8-byte commands.
  size_t max_body_bytes = LanKey::default_max_body;
  bool start(httpd_handle_t *server);
};
}

// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstdint>

namespace mosaico_web {
// Owned exclusively by the Wi-Fi worker. The LAN interface stays down until
// the HTTP and DNS listeners are closed.
class SoftAp {
  int dns = -1;
  uint32_t ip = 0;
  enum class Restore { Idle, StopAp, SetStation, StartStation, PowerSave };
  Restore pending = Restore::Idle;
  int saved_ps = 0;

public:
  bool start(char (&qr)[96], char (&name)[33]);
  void poll_dns();
  // Retry on the same instance after failure. Success restores the radio
  // and power policy. The owner still needs to reconnect and verify an IP.
  bool restore();
};
} // namespace mosaico_web

// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstdint>
#include <cstring>

namespace mosaico_web {
// Caller owns synchronization, random ticket generation and application data.
struct SessionWindow {
  static constexpr int64_t lifetime = 120000000;
  char ticket[33]{};
  int64_t deadline = 0;
  ~SessionWindow() { clear(); }
  void clear() {
    volatile char *out = ticket;
    for (size_t i = 0; i < sizeof ticket; ++i)
      out[i] = 0;
    deadline = 0;
  }
  void issue(const char *code, int64_t now) {
    clear();
    if (!code || strlen(code) != 32 || strspn(code, "0123456789abcdef") != 32) return;
    memcpy(ticket, code, sizeof ticket);
    deadline = now + lifetime;
  }
  bool active(int64_t now) const { return deadline > now && ticket[0]; }
  bool accepts(const char *code, int64_t now) const {
    if (!active(now) || !code || strlen(code) != 32)
      return false;
    unsigned char diff = 0;
    for (size_t i = 0; i < 32; ++i)
      diff |= static_cast<unsigned char>(ticket[i] ^ code[i]);
    return diff == 0;
  }
  void receipt(int64_t now) {
    if (!active(now)) {
      clear();
      return;
    }
    // A receipt can shorten the window, never renew it.
    if (deadline - now > 5000000) deadline = now + 5000000;
  }
};
}

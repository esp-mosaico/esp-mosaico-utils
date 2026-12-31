// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstddef>
#include <cstdint>

namespace mosaico_web {
// One key per QR/session. Keep it alive until the HTTP server has stopped.
class LanKey {
 public:
  LanKey() = default;
  LanKey(const LanKey &) = delete;
  LanKey &operator=(const LanKey &) = delete;
  ~LanKey();
  bool generate(char (&hex)[33]);
  bool decrypt(const char (&ticket)[33], const uint8_t *packet, size_t size,
               char *out, size_t out_capacity) const;
  template <size_t N>
  bool decrypt(const char (&ticket)[33], const uint8_t *packet, size_t size,
               char (&out)[N]) const {
    return decrypt(ticket, packet, size, out, N);
  }
  static constexpr size_t overhead = 12 + 16; // GCM nonce and tag
  static constexpr size_t default_max_body = 512;
  static constexpr size_t max_body_limit = 4096;
 private:
  uint8_t key[16]{};
  bool ready = false;
};
}

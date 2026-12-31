// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace mosaico_web {
// A captive-portal responder for one uncompressed IN question. Ignore EDNS
// extensions, never forward queries, and use a zero TTL on the temporary AP.
inline size_t dns_reply(uint8_t *data, size_t n, size_t capacity, uint32_t ip) {
  if (n < 17 || n > capacity || (data[2] & 0xf8) || data[4] || data[5] != 1)
    return 0;
  size_t end = 12;
  while (end < n && data[end]) {
    if (data[end] > 63)
      return 0;
    end += 1 + data[end];
  }
  end += 5;
  if (end > n || end > 271 || data[end - 2] || data[end - 1] != 1)
    return 0;
  const bool address = data[end - 4] == 0 && data[end - 3] == 1;
  data[2] = 0x84 | (data[2] & 1);
  data[3] = 0;
  memset(data + 6, 0, 6);
  if (!address)
    return end;
  const uint8_t answer[] = {0xc0, 12, 0, 1, 0, 1, 0, 0, 0, 0, 0, 4};
  if (end + sizeof answer + 4 > capacity)
    return 0;
  data[7] = 1;
  memcpy(data + end, answer, sizeof answer);
  memcpy(data + end + sizeof answer, &ip, 4);
  return end + sizeof answer + 4;
}
} // namespace mosaico_web

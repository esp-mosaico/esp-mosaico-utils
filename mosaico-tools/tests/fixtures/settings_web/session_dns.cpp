// SPDX-License-Identifier: Apache-2.0
#include "PortalDns_shared.hpp"
#include "mosaico_session.hpp"
#include <cassert>
#include <cstring>

using namespace mosaico_web;

int main() {
  SessionWindow win;
  const char valid[] = "0123456789abcdef0123456789abcdef";
  const char wrong[] = "0123456789abcdef0123456789abcdee";

  win.issue("BAD_UPPERCASE_0123456789ABCDEF00", 100);
  assert(!win.active(100));

  win.issue(valid, 1000);
  assert(win.active(1000));
  assert(win.accepts(valid, 1000));
  assert(!win.accepts(wrong, 1000));
  assert(!win.accepts(valid, 1000 + SessionWindow::lifetime));

  // Receipt shortens active window to 5s grace and never revives expired sessions.
  win.receipt(2000000);
  win.receipt(6000000);
  assert(win.accepts(valid, 6999999));
  assert(!win.accepts(valid, 7000000));
  win.receipt(7000001);
  assert(!win.active(7000002));
  assert(!win.accepts(valid, 7000002));
  assert(win.ticket[0] == 0);

  win.issue(valid, 0);
  win.receipt(119000000);
  assert(win.accepts(valid, 119999999));
  assert(!win.accepts(valid, 120000000));

  // Valid uncompressed IN A query gets a zero-TTL 192.168.4.1 answer.
  uint8_t query[64] = {
      0x12, 0x34, 0x01, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01,
      0x07, 'e',  'x',  'a',  'm',  'p',  'l',  'e',  0x03, 'c',  'o',  'm',
      0x00, 0x00, 0x01, 0x00, 0x01,
      // Trailing EDNS OPT pseudo-record ignored by responder:
      0x00, 0x00, 0x29, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
  const uint32_t ap_ip = 0x0104a8c0u;
  size_t out = dns_reply(query, 40, sizeof query, ap_ip);
  assert(out == 29 + 16);
  assert(query[2] == 0x85 && query[7] == 1 && query[11] == 0);
  assert(memcmp(query + out - 4, &ap_ip, 4) == 0);

  // Non-A (AAAA = 28) IN query returns authoritative empty NODATA response.
  uint8_t aaaa[32] = {
      0xaa, 0xbb, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
      0x04, 't',  'e',  's',  't',  0x00, 0x00, 0x1c, 0x00, 0x01};
  assert(dns_reply(aaaa, 22, sizeof aaaa, ap_ip) == 22);
  assert(aaaa[7] == 0);

  // Compressed or truncated questions are rejected.
  uint8_t compressed[20] = {
      0x00, 0x01, 0x01, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00,
      0x00, 0x00, 0xc0, 0x0c, 0x00, 0x01, 0x00, 0x01};
  assert(dns_reply(compressed, 18, sizeof compressed, ap_ip) == 0);
  assert(dns_reply(aaaa, 16, sizeof aaaa, ap_ip) == 0);
  return 0;
}

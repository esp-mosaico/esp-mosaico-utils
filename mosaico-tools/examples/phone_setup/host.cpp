// SPDX-License-Identifier: Apache-2.0
// One simulated device per process. Only a synthetic token is accepted.
#include "enrollment.hpp"

static Enrollment device;
static bool configured;

extern "C" void begin(const char *ticket, int64_t now) {
  device.begin(ticket, now, configured);
}
extern "C" void cancel() { device.cancel(); }
extern "C" int pending(int64_t now) { return static_cast<int>(device.pending(now)); }
extern "C" const char *request(const char *ticket, const char *body, int64_t now) {
  if (!strncmp(body, "save\n", 5) && strcmp(body, "save\ndemo-1234")) return nullptr;
  return device.request(ticket, body, now, "Mosaico-D00D");
}
extern "C" bool decide(bool approve, int64_t now) {
  return device.decide(approve, now, [](const char *value) {
    configured = value != nullptr;
    return true;
  });
}

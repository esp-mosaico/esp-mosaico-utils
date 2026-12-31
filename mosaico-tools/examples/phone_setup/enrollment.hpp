// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "mosaico_session.hpp"

// Serialize all calls on the application owner or with a single lock.
// Only the device UI can call decide(). No HTTP command grants consent.
class Enrollment {
 public:
  enum class Edit { None, Save, Remove };

  Enrollment() = default;
  Enrollment(const Enrollment &) = delete;
  Enrollment &operator=(const Enrollment &) = delete;
  ~Enrollment() { cancel(); }

  void begin(const char *ticket, int64_t now, bool configured) {
    cancel();
    window.issue(ticket, now);
    present = configured;
  }

  void cancel() {
    wipe();
    window.clear();
    result = nullptr;
  }

  const char *ticket(int64_t now) {
    if (!window.active(now)) cancel();
    return window.ticket;
  }

  Edit pending(int64_t now) {
    ticket(now);
    return edit;
  }

  static bool allowed(const char *body) {
    return !strcmp(body, "identity") || !strcmp(body, "status") ||
           !strcmp(body, "remove") || !strncmp(body, "save\n", 5);
  }

  const char *request(const char *code, const char *body, int64_t now, const char *identity) {
    if (!ticket(now)[0] || !window.accepts(code, now)) return nullptr;
    if (!strcmp(body, "identity")) return identity;
    if (!strcmp(body, "status")) {
      if (result) return result;
      if (edit != Edit::None) return "pending";
      return present ? "present" : "empty";
    }
    if (result || edit != Edit::None) return nullptr;
    if (present && !strcmp(body, "remove")) {
      edit = Edit::Remove;
    } else if (!strncmp(body, "save\n", 5)) {
      const char *value = body + 5;
      const size_t size = strlen(value);
      if (!size || size >= sizeof staged) return nullptr;
      for (size_t i = 0; i < size; ++i)
        if (value[i] < '!' || value[i] > '~') return nullptr;
      memcpy(staged, value, size + 1);
      edit = Edit::Save;
    } else {
      return nullptr;
    }
    return "pending";
  }

  // The store callback must commit synchronously and never retain the pointer.
  template<class Store>
  bool decide(bool approve, int64_t now, Store store) {
    if (pending(now) == Edit::None) return false;
    const bool remove = edit == Edit::Remove;
    const bool ok = approve && store(remove ? nullptr : staged);
    result = !ok ? "failed" : remove ? "removed" : present ? "updated" : "saved";
    wipe();
    window.receipt(now);
    return ok;
  }

 private:
  void wipe() {
    volatile char *p = staged;
    for (size_t i = 0; i < sizeof staged; ++i) p[i] = 0;
    edit = Edit::None;
  }

  mosaico_web::SessionWindow window;
  bool present = false;
  Edit edit = Edit::None;
  const char *result = nullptr;
  char staged[257]{};
};

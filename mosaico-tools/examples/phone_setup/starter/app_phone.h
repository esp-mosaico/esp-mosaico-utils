// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif
typedef enum {
    PHONE_IDLE, PHONE_CONNECTING, PHONE_SCAN, PHONE_SAVE, PHONE_REMOVE,
    PHONE_SAVED, PHONE_REMOVED, PHONE_FAILED, PHONE_CLOSING
} phone_phase_t;

typedef struct {
    phone_phase_t phase;
    uint16_t suffix;
    uint32_t generation;
} phone_view_t;

enum { PHONE_KEY_BYTES = 257, PHONE_SIDE = 41, PHONE_BYTES = (PHONE_SIDE * PHONE_SIDE + 7) / 8 };

// Call from the service worker. Supply PHONE_KEY_BYTES and wipe after use.
// False means missing or unreadable. Never log the result buffer.
bool app_phone_read_key(char out[PHONE_KEY_BYTES]);

// One owner. Only the local UI can start a session or approve an edit.
bool app_phone_start(void);
phone_view_t app_phone_view(void);
void app_phone_decide(phone_view_t reviewed, bool approve);
void app_phone_matrix(uint8_t out[PHONE_BYTES]);
#ifdef __cplusplus
}
#endif

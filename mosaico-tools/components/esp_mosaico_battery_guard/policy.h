// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "mosaico_battery_guard.h"

typedef struct {
    bool notified;
    bool prepared;
    bool confirming;
    bool asserted;
    bool failed;
    int64_t warning_until;
    int64_t deadline;
} battery_policy_t;

typedef struct {
    bool (*reserve)(void);
    void (*release)(void);
    esp_err_t (*shutdown)(bool);
    esp_err_t (*quiesce)(void);
} battery_actions_t;

// Single worker. Each call requires a new sample, including expiry.
void battery_step(battery_policy_t *state, const battery_actions_t *actions,
                  int64_t now_ms, mosaico_battery_snapshot_t *sample);

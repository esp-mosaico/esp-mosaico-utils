// SPDX-License-Identifier: Apache-2.0
#include "policy.h"

enum { WARN_PERCENT = 20, OFF_PERCENT = 5, WARNING_MS = 5000, COUNTDOWN_MS = 3000 };

void battery_step(battery_policy_t *s, const battery_actions_t *actions,
                  int64_t now, mosaico_battery_snapshot_t *v)
{
    const bool valid = v->percent >= 0 && v->percent <= 100;
    const bool low = valid && !v->powered && v->percent <= WARN_PERCENT;
    v->seconds = 0;
    v->phase = MOSAICO_BATTERY_NORMAL;
    if (!low || v->percent > OFF_PERCENT) {
        // The MCU can survive a late USB connection. Release PWR_SW first.
        if (s->asserted && actions->shutdown(false) != ESP_OK) {
            v->phase = MOSAICO_BATTERY_OFF_FAILED;
            return;
        }
        if (s->prepared) actions->release();
        s->prepared = s->asserted = s->failed = false;
        s->deadline = 0;
        s->confirming = false;
        if (v->powered || (valid && !low)) s->notified = false;
        if (!low) {
            s->warning_until = 0;
            return;
        }
        if (!s->notified) {
            s->notified = true;
            s->warning_until = now + WARNING_MS;
        }
        if (now < s->warning_until) v->phase = MOSAICO_BATTERY_WARNING;
        return;
    }

    s->warning_until = 0;
    s->notified = true;
    if (s->failed) {
        v->phase = MOSAICO_BATTERY_OFF_FAILED;
        return;
    }
    if (s->asserted) {
        v->phase = MOSAICO_BATTERY_OFF_REQUESTED;
        return;
    }
    if (!s->deadline) {
        s->prepared = true;
        if (!actions->reserve()) {
            v->phase = MOSAICO_BATTERY_DRAINING;
            return;
        }
        s->deadline = now + COUNTDOWN_MS;
    }
    if (now < s->deadline) {
        v->phase = MOSAICO_BATTERY_COUNTDOWN;
        v->seconds = (unsigned)((s->deadline - now + 999) / 1000);
        return;
    }
    // An observation that straddles expiry may predate a cable insertion.
    // Keep the write barrier and require a complete subsequent sample.
    if (!s->confirming) {
        if (actions->quiesce() != ESP_OK) {
            s->failed = true;
            v->phase = MOSAICO_BATTERY_OFF_FAILED;
            return;
        }
        s->confirming = true;
        v->phase = MOSAICO_BATTERY_DRAINING;
        return;
    }
    if (actions->shutdown(true) == ESP_OK) {
        s->asserted = true;
        v->phase = MOSAICO_BATTERY_OFF_REQUESTED;
    } else {
        s->failed = true;
        // Keep the app quiescent while the failure modal blocks interaction.
        // Only cancellation above releases both the UI and application work.
        v->phase = MOSAICO_BATTERY_OFF_FAILED;
    }
}

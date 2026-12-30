// SPDX-License-Identifier: Apache-2.0
#pragma once
#ifdef ESP_PLATFORM
#error "Battery preview data is restricted to Host builds"
#endif
#include "mosaico_battery_view.h"
#include <stdlib.h>
#include <string.h>

typedef struct {
    const char *scenario;
    bool chinese;
} mosaico_battery_preview_t;

static inline mosaico_battery_preview_t mosaico_battery_preview(void)
{
    const char *name = getenv("MOSAICO_BATTERY_PREVIEW");
    const bool zh = name && !strncmp(name, "zh:", 3);
    if (zh || (name && !strncmp(name, "en:", 3))) name += 3;
    if (!name || (strcmp(name, "warning") && strcmp(name, "critical") &&
                  strcmp(name, "failed") && strcmp(name, "cycle"))) name = NULL;
    return (mosaico_battery_preview_t){name, zh};
}

// Use simulation ticks, independent of wall time, including while play is paused.
static inline mosaico_battery_snapshot_t mosaico_battery_preview_at(
    mosaico_battery_preview_t preview, unsigned elapsed_ms)
{
    mosaico_battery_snapshot_t v = {.percent = -1};
    const char *name = preview.scenario;
    if (!name) return v;
    const bool cycle = !strcmp(name, "cycle");
    if (!strcmp(name, "warning") || (cycle && elapsed_ms < 5000)) {
        v.phase = MOSAICO_BATTERY_WARNING;
        v.percent = 20;
    } else if (cycle && elapsed_ms >= 7500) {
        v.powered = true;
        v.percent = 5;
    } else if (!strcmp(name, "failed")) {
        v.phase = MOSAICO_BATTERY_OFF_FAILED;
        v.percent = 0;
    } else {
        v.phase = MOSAICO_BATTERY_COUNTDOWN;
        v.percent = 5;
        v.seconds = cycle ? 3 - (elapsed_ms - 5000) / 1000 : 3;
    }
    return v;
}

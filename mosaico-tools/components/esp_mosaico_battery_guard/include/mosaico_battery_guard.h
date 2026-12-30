// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "mosaico_battery_view.h"
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    // Called on the monitor task before countdown. Return false while busy.
    // Poll only, dispatch longer work to its owner. No UI calls here.
    bool (*prepare)(void *context);
    // Undo preparation on cancellation, including partial preparation.
    // A failed power request remains locked until the critical condition clears.
    void (*resume)(void *context);
    void *context;
} mosaico_battery_config_t;

// Call once from the device startup path. Config is copied, context must
// live until reboot. NULL is sufficient for an app with no work to drain.
esp_err_t mosaico_battery_start(const mosaico_battery_config_t *config);
mosaico_battery_snapshot_t mosaico_battery_snapshot(void);

// Wrap persistent writes across all tasks. Skip/defer if refused. Pair each
// successful begin with one end on every exit path, including failures.
bool mosaico_battery_write_begin(void);
void mosaico_battery_write_end(void);

#ifdef __cplusplus
}
#endif

// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

typedef enum {
    MOSAICO_BATTERY_NORMAL,
    MOSAICO_BATTERY_WARNING,
    MOSAICO_BATTERY_DRAINING,
    MOSAICO_BATTERY_COUNTDOWN,
    MOSAICO_BATTERY_OFF_REQUESTED,
    MOSAICO_BATTERY_OFF_FAILED,
} mosaico_battery_phase_t;

typedef struct {
    mosaico_battery_phase_t phase;
    int percent;  // -1 when the gauge reading is unavailable
    int millivolts;
    int temperature_dK;  // optional gauge telemetry, zero when unavailable
    bool powered;
    unsigned seconds;
} mosaico_battery_snapshot_t;

static inline bool mosaico_battery_blocks_input(mosaico_battery_snapshot_t v)
{
    return v.phase != MOSAICO_BATTERY_NORMAL && v.phase != MOSAICO_BATTERY_WARNING;
}

// UTF-8 default UI copy. The caller owns the buffer.
enum { MOSAICO_BATTERY_TEXT_SIZE = 80 };
static inline void mosaico_battery_text(mosaico_battery_snapshot_t v, bool chinese,
                          char out[MOSAICO_BATTERY_TEXT_SIZE])
{
    const char *text = "";
    switch (v.phase) {
    case MOSAICO_BATTERY_NORMAL: break;
    case MOSAICO_BATTERY_WARNING:
        snprintf(out, MOSAICO_BATTERY_TEXT_SIZE, chinese ? "电量低 %d%% 请充电" : "Low battery %d%% - Charge now", v.percent);
        return;
    case MOSAICO_BATTERY_DRAINING:
        text = chinese ? "电量不足 正在保存" : "Low battery - Finishing up";
        break;
    case MOSAICO_BATTERY_COUNTDOWN:
        snprintf(out, MOSAICO_BATTERY_TEXT_SIZE, chinese ? "请充电 %u 秒后关机" : "Charge now - Off in %u s", v.seconds);
        return;
    case MOSAICO_BATTERY_OFF_REQUESTED:
        text = chinese ? "正在关机" : "Powering off";
        break;
    case MOSAICO_BATTERY_OFF_FAILED:
        text = chinese ? "关机失败 请充电" : "Power off failed - Charge now";
        break;
    }
    snprintf(out, MOSAICO_BATTERY_TEXT_SIZE, "%s", text);
}

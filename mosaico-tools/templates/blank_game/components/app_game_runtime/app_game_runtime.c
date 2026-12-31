// SPDX-License-Identifier: Apache-2.0
#include <stdio.h>
#include "include/app_game_runtime.h"
/* Engine Host accepts source lists, not component include paths. Reference only
 * the model's public header so these translation units work on both targets. */
#include "../app_game/include/app_game.h"
#include "private/game_config.h"
#include "raylib_lite_raylib.h"

#ifdef ESP_PLATFORM
#include "mosaico_battery_guard.h"
#include "bsp/esp_mosaico.h"
#include "esp_board_periph.h"
#include "mosaico_system_settings.h"
#else
#include "../../../../components/esp_mosaico_battery_guard/include/mosaico_battery_preview.h"
#endif
#include "private/battery_font.h"
#include <string.h>

// Raylib's built-in font covers ASCII. Draw only the fixed Chinese subset
// here, coalescing adjacent pixels into horizontal runs.
static void battery_hud(bool chinese, mosaico_battery_snapshot_t v)
{
    if (v.phase == MOSAICO_BATTERY_NORMAL) {
        return;
    }
    char text[MOSAICO_BATTERY_TEXT_SIZE];
    mosaico_battery_text(v, chinese, text);
    const int y = v.phase == MOSAICO_BATTERY_WARNING ? 32 : GAME_HEIGHT / 2 - 26;
    DrawRectangle(24, y, GAME_WIDTH - 48, 52, (Color) {
        97, 36, 14, 255
    });
    if (!chinese) {
        DrawText(text, (GAME_WIDTH - MeasureText(text, 20)) / 2, y + 16, 20, WHITE);
        return;
    }
    int width = 0;
    for (const char *p = text; *p; ++p) {
        if ((unsigned char) * p < 128) {
            width += 14;
        } else if (((unsigned char) * p & 0xc0) != 0x80) {
            width += 22;
        }
    }
    int x = (GAME_WIDTH - width) / 2;
    for (const char *p = text; *p;) {
        if ((unsigned char) * p < 128) {
            char digit[] = {*p++, 0};
            DrawText(digit, x, y + 16, 20, WHITE);
            x += 14;
            continue;
        }
        for (size_t i = 0; i < sizeof(battery_font) / sizeof(battery_font[0]); ++i) {
            if (strncmp(p, battery_font[i].code, 3)) {
                continue;
            }
            for (int row = 0; row < 20; ++row) {
                unsigned bits = battery_font[i].rows[row];
                for (int col = 0; col < 20;) {
                    if (!(bits & (1u << col))) {
                        ++col;
                        continue;
                    }
                    int start = col++;
                    while (col < 20 && (bits & (1u << col))) {
                        ++col;
                    }
                    DrawRectangle(x + start, y + 16 + row, col - start, 1, WHITE);
                }
            }
            break;
        }
        do {
            ++p;
        } while (((unsigned char) * p & 0xc0) == 0x80);
        x += 22;
    }
}

typedef struct {
    bool chinese;
#ifndef ESP_PLATFORM
    mosaico_battery_preview_t preview;
    unsigned preview_ticks;
#endif
    app_game_handle_t game;
} host_state_t;

static mosaico_battery_snapshot_t battery(const host_state_t *state)
{
#ifdef ESP_PLATFORM
    (void)state;
    return mosaico_battery_snapshot();
#else
    return mosaico_battery_preview_at(state->preview, state->preview_ticks * 1000 / GAME_TICK_HZ);
#endif
}

static int initialize(void *value, const char *asset_root)
{
    (void)asset_root;
    host_state_t *state = value;
    const app_game_config_t config = {GAME_WIDTH, GAME_HEIGHT};
    if (app_game_create(&config, &state->game) != APP_GAME_OK) {
        return -1;
    }
#ifdef ESP_PLATFORM
    mosaico_language_t language;
    state->chinese = mosaico_system_language_read(&language) == ESP_OK && language == MOSAICO_LANGUAGE_ZH;
    // Hold the Board Manager bus for the lifetime of the monitor, including
    // engine shutdown. A later module instance reuses the same monitor.
    static bool monitoring;
    if (!monitoring) {
        void *bus = NULL;
        esp_err_t err = esp_board_periph_ref_handle("i2c_master", &bus);
        if (err == ESP_OK) {
            err = bsp_i2c_attach(bus);
            if (err == ESP_OK) {
                err = mosaico_battery_start(NULL);
            }
            if (err != ESP_OK) {
                ESP_ERROR_CHECK_WITHOUT_ABORT(esp_board_periph_unref_handle("i2c_master"));
            }
        }
        monitoring = err == ESP_OK;
        if (!monitoring) {
            ESP_ERROR_CHECK_WITHOUT_ABORT(err);
            app_game_destroy(&state->game);
            return -1;
        }
    }
#else
    state->preview = mosaico_battery_preview();
    state->preview_ticks = 0;
    state->chinese = state->preview.chinese;
#endif
    InitWindow(GAME_WIDTH, GAME_HEIGHT, GAME_NAME);
    SetTargetFPS(GAME_TICK_HZ);
    return 0;
}

static void shutdown(void *value)
{
    host_state_t *state = value;
    app_game_destroy(&state->game);
}

static void input(void *value, const raylib_lite_game_input_v1_t *event)
{
    host_state_t *state = value;
    if (mosaico_battery_blocks_input(battery(state))) {
        return;
    }
    if (!event) {
        return;
    }
    if (event->type == RAYLIB_LITE_GAME_INPUT_POINTER && event->track_id == 0) {
        app_game_set_pointer(state->game, event->x, event->y, event->pressed);
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_CONTROL) {
        switch (event->code) {
        case RAYLIB_LITE_GAME_CONTROL_PAUSE: app_game_set_paused(state->game, true); break;
        case RAYLIB_LITE_GAME_CONTROL_RESUME: app_game_set_paused(state->game, false); break;
        case RAYLIB_LITE_GAME_CONTROL_RESET: app_game_reset(state->game); break;
        default: break;
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_ACTION && event->pressed) {
        if (event->code == GAME_ACTION_RESET) {
            app_game_reset(state->game);
        }
        if (event->code == GAME_ACTION_PAUSE) {
            app_game_set_paused(state->game, !app_game_read(state->game).paused);
        }
    }
}

static void update(void *value)
{
    host_state_t *state = value;
#ifndef ESP_PLATFORM
    if (state->preview_ticks < GAME_TICK_HZ * 8) {
        ++state->preview_ticks;
    }
#endif
    // Keep the simulator clock advancing, but preserve the player's pause state.
    if (mosaico_battery_blocks_input(battery(state))) {
        app_game_snapshot_t s = app_game_read(state->game);
        if (s.pointer_down) {
            app_game_set_pointer(state->game, s.pointer_x, s.pointer_y, false);
        }
        return;
    }
    app_game_update(state->game);
}

static int render(void *value)
{
    if (!((host_state_t *)value)->game) {
        return -1;
    }
    BeginDrawing();
    if (!raylib_lite_raylib_frame_available()) {
        EndDrawing();
        return -1;
    }
    ClearBackground(BLACK);
    /* Read a model snapshot here when adding gameplay rendering. Keep hardware
     * and drawing calls out of app_game so its rules remain independently testable. */
    const host_state_t *state = value;
    battery_hud(state->chinese, battery(state));
    EndDrawing();
    return 0;
}

static uint32_t state_hash(const void *value)
{
    const app_game_snapshot_t state = app_game_read(((const host_state_t *)value)->game);
    /* Hash named fields, avoiding platform-dependent struct padding. */
    uint32_t hash = state.tick;
    hash = hash * 31U + (uint32_t)state.pointer_x;
    hash = hash * 31U + (uint32_t)state.pointer_y;
    hash = hash * 31U + state.pointer_down;
    return hash * 31U + state.paused;
}

static int state_json(const void *value, char *output, size_t capacity)
{
    if (!output || !capacity) {
        return -1;
    }
    const app_game_snapshot_t state = app_game_read(((const host_state_t *)value)->game);
    int size = snprintf(output, capacity,
                        "{\"phase\":\"%s\",\"tick\":%lu,\"pointer_x\":%ld,\"pointer_y\":%ld,"
                        "\"pointer_down\":%s,\"state_hash\":\"%08lx\"}",
                        state.paused ? "paused" : "running", (unsigned long)state.tick,
                        (long)state.pointer_x, (long)state.pointer_y,
                        state.pointer_down ? "true" : "false", (unsigned long)state_hash(value));
    return size < 0 || (size_t)size >= capacity ? -1 : size;
}

static const raylib_lite_game_module_v1_t s_module = {
    .descriptor = {
        RAYLIB_LITE_GAME_MODULE_ABI_V1, GAME_NAME, GAME_NAME,
        GAME_WIDTH, GAME_HEIGHT, GAME_TICK_HZ, 1
    },
    .state_size = sizeof(host_state_t),
    .initialize = initialize, .shutdown = shutdown, .input = input,
    .update = update, .render = render,
    .state_hash = state_hash, .state_json = state_json,
};

const raylib_lite_game_module_v1_t *app_game_runtime_module(void)
{
    return &s_module;
}

// SPDX-License-Identifier: Apache-2.0

#include "app_hello.h"

#include <stdlib.h>

#include <stdio.h>

#include "bundle_gsp.h"
#ifdef ESP_PLATFORM
#include "mosaico_battery_guard.h"
#include "mosaico_system_settings.h"
#else
#include "../../../../components/esp_mosaico_battery_guard/include/mosaico_battery_preview.h"
#endif

#if __has_include("phone_ui.h")
#include "phone_ui.h"
#define HAS_PHONE_SETUP 1
#endif

/* Only this implementation can observe or mutate timer/animation state. */
struct app_hello {
    esp_gsp_handle_t ui;
#ifdef HAS_PHONE_SETUP
    phone_ui_t phone;
#endif
    uint32_t count;
    void *timer;
#ifndef ESP_PLATFORM
    mosaico_battery_preview_t preview;
    unsigned elapsed_ms;
#endif
    void *battery_timer;
    bool chinese;
    mosaico_battery_snapshot_t battery;
    unsigned celebration_tick;
    unsigned confetti_frame;
    esp_gsp_err_t last_error;
};

#define CELEBRATION_TICK_MS 100
#define CELEBRATION_TICKS 30
#define CONFETTI_FRAMES 6

/* Visibility frames keep the animation portable across device and sim_bridge. */
static esp_gsp_err_t (*const confetti_visible[])(esp_gsp_handle_t, bool) = {
    gsp_hello_confetti_0_set_visible, gsp_hello_confetti_1_set_visible,
    gsp_hello_confetti_2_set_visible, gsp_hello_confetti_3_set_visible,
    gsp_hello_confetti_4_set_visible, gsp_hello_confetti_5_set_visible,
};

static void remember_error(struct app_hello *state, esp_gsp_err_t err)
{
    if (err != ESP_GSP_OK) {
        state->last_error = err;
    }
}

static bool blocked(struct app_hello *state)
{
#ifdef ESP_PLATFORM
    (void)state;
    return mosaico_battery_blocks_input(mosaico_battery_snapshot());
#else
    return mosaico_battery_blocks_input(mosaico_battery_preview_at(state->preview, state->elapsed_ms));
#endif
}

static esp_gsp_err_t show_battery(struct app_hello *state)
{
#ifdef ESP_PLATFORM
    const mosaico_battery_snapshot_t v = mosaico_battery_snapshot();
#else
    const mosaico_battery_snapshot_t v = mosaico_battery_preview_at(state->preview, state->elapsed_ms);
#endif
    if (v.phase == state->battery.phase && v.seconds == state->battery.seconds &&
            v.percent == state->battery.percent) {
        return ESP_GSP_OK;
    }
    const bool modal = mosaico_battery_blocks_input(v);
    esp_gsp_handle_t ui = state->ui;
    esp_gsp_err_t err = ESP_GSP_OK;
    if (v.phase != MOSAICO_BATTERY_NORMAL) {
        char text[MOSAICO_BATTERY_TEXT_SIZE];
        mosaico_battery_text(v, state->chinese, text);
        err = modal ? gsp_hello_battery_critical_text_set_text(ui, text)
              : gsp_hello_battery_text_set_text(ui, text);
    }
    if (err == ESP_GSP_OK) {
        err = gsp_hello_battery_notice_set_visible(ui, v.phase == MOSAICO_BATTERY_WARNING);
    }
    if (err == ESP_GSP_OK) {
        err = gsp_hello_battery_modal_set_visible(ui, modal);
    }
    if (err == ESP_GSP_OK) {
        state->battery = v;
    }
    return err;
}

static void battery_tick(esp_gsp_handle_t ui, void *ctx)
{
    (void)ui;
    struct app_hello *state = ctx;
#ifndef ESP_PLATFORM
    if (state->elapsed_ms < 8000) {
        state->elapsed_ms += 200;
    }
#endif
#ifdef HAS_PHONE_SETUP
    phone_poll(ui, &state->phone, state->chinese);
#endif
    remember_error(state, show_battery(state));
}

bool app_hello_poll_battery(app_hello_handle_t handle)
{
#ifdef ESP_PLATFORM
    if (handle && !handle->battery_timer) {
        // Only the fallback task accesses the cached snapshot. GSP queues
        // setters for its renderer. Retry a rejected update on the next poll.
        (void)show_battery(handle);
        return true;
    }
#else
    (void)handle;
#endif
    return false;
}

static void celebrate_tick(esp_gsp_handle_t ui, void *ctx)
{
    struct app_hello *state = ctx;
    if (blocked(state)) {
        return;
    }
    if (++state->celebration_tick >= CELEBRATION_TICKS) {
        const esp_gsp_err_t err = esp_gsp_timer_delete(ui, state->timer);
        remember_error(state, err);
        if (err != ESP_GSP_OK) {
            /* Retain a coherent celebration until a later tick can stop it. */
            return;
        }
        state->timer = NULL;
        remember_error(state, gsp_hello_count_set_text(ui, "00"));
        remember_error(state, gsp_hello_celebration_set_visible(ui, false));
        state->count = 0;
        return;
    }
    remember_error(state, confetti_visible[state->confetti_frame](ui, false));
    state->confetti_frame = (state->confetti_frame + 1) % CONFETTI_FRAMES;
    remember_error(state, confetti_visible[state->confetti_frame](ui, true));
}

static void say_hello(esp_gsp_handle_t ui, const esp_gsp_event_t *event,
                      void *ctx)
{
    struct app_hello *state = ctx;
    if (blocked(state)) {
        return;
    }
#ifdef HAS_PHONE_SETUP
#ifdef ESP_PLATFORM
    // Without a UI timer the setup screen cannot safely poll on the render thread.
    if (!state->battery_timer && gsp_hello_event_is_setup_open(event)) {
        return;
    }
#endif
    if (phone_event(ui, event, &state->phone, state->chinese)) {
        return;
    }
#endif
    if (!gsp_hello_event_is_say_hello(event) || state->timer) {
        return;
    }
    if (state->count == 99) {
        state->celebration_tick = 0;
        /* Allocate before showing the overlay: no stuck celebration on failure. */
        state->timer = esp_gsp_timer_create(ui, CELEBRATION_TICK_MS,
                                            celebrate_tick, state);
        if (!state->timer) {
            remember_error(state, ESP_GSP_ERR_NO_MEM);
            return;
        }
        remember_error(state, gsp_hello_celebration_set_visible(ui, true));
        state->count = 100;
        return;
    }
    char text[3];
    const uint32_t next = state->count + 1;
    snprintf(text, sizeof(text), "%02u", (unsigned)next);
    const esp_gsp_err_t err = gsp_hello_count_set_text(ui, text);
    remember_error(state, err);
    if (err == ESP_GSP_OK) {
        state->count = next;
    }
}

esp_gsp_err_t app_hello_create(esp_gsp_handle_t ui, app_hello_handle_t *out_handle)
{
    if (!out_handle) {
        return ESP_GSP_ERR_INVALID_ARG;
    }
    *out_handle = NULL;
    if (!ui) {
        return ESP_GSP_ERR_INVALID_ARG;
    }
    struct app_hello *state = calloc(1, sizeof(*state));
    if (!state) {
        return ESP_GSP_ERR_NO_MEM;
    }
    state->ui = ui;
#ifdef ESP_PLATFORM
    mosaico_language_t language;
    state->chinese = mosaico_system_language_read(&language) == ESP_OK && language == MOSAICO_LANGUAGE_ZH;
#else
    state->preview = mosaico_battery_preview();
    state->chinese = state->preview.chinese;
#endif
    remember_error(state, gsp_hello_count_set_text(ui, "00"));
    remember_error(state, gsp_hello_celebration_set_visible(ui, false));
    for (unsigned i = 0; i < CONFETTI_FRAMES; ++i) {
        remember_error(state, confetti_visible[i](ui, i == 0));
    }
#ifdef HAS_PHONE_SETUP
    remember_error(state, gsp_hello_setup_entry_set_text(ui, state->chinese ? "设置" : "Setup"));
    remember_error(state, gsp_hello_setup_panel_set_visible(ui, false));
#ifdef ESP_PLATFORM
    remember_error(state, gsp_hello_setup_qr_canvas_set_draw_cb(ui, phone_draw, NULL));
#endif
#endif
    esp_gsp_err_t err = state->last_error;
    if (err == ESP_GSP_OK) {
        /* Publish only a fully initialized context; dispatch may start now. */
        err = esp_gsp_on_event(ui, say_hello, state);
    }
    if (err != ESP_GSP_OK) {
        free(state);
        return err;
    }
#ifndef ESP_PLATFORM
    if (state->preview.scenario)
#endif
        state->battery_timer = esp_gsp_timer_create(ui, 200, battery_tick, state);
    *out_handle = state;
    return ESP_GSP_OK;
}

esp_gsp_err_t app_hello_read(app_hello_handle_t handle, app_hello_snapshot_t *out_snapshot)
{
    if (!handle || !out_snapshot) {
        return ESP_GSP_ERR_INVALID_ARG;
    }
    *out_snapshot = (app_hello_snapshot_t) {
        .count = handle->count,
        .celebrating = handle->timer != NULL,
        .last_error = handle->last_error,
    };
    return ESP_GSP_OK;
}

esp_gsp_err_t app_hello_destroy(app_hello_handle_t *handle)
{
    if (!handle) {
        return ESP_GSP_ERR_INVALID_ARG;
    }
    struct app_hello *state = *handle;
    if (!state) {
        return ESP_GSP_OK;
    }
    esp_gsp_err_t err = esp_gsp_on_event(state->ui, NULL, NULL);
    if (err != ESP_GSP_OK) {
        return err;
    }
    if (state->battery_timer) {
        err = esp_gsp_timer_delete(state->ui, state->battery_timer);
        if (err != ESP_GSP_OK) {
            return err;
        }
        state->battery_timer = NULL;
    }
    if (state->timer) {
        err = esp_gsp_timer_delete(state->ui, state->timer);
        if (err != ESP_GSP_OK) {
            return err;
        }
    }
    free(state);
    *handle = NULL;
    return ESP_GSP_OK;
}

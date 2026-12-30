// SPDX-License-Identifier: Apache-2.0
// Deterministic event loop. The application supplies the actual controller.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app_hello.h"
#include "bundle_gsp.h"

struct fake_ui {
    esp_gsp_event_cb_t handler;
    void *ctx;
};
typedef struct {
    unsigned period, remaining;
    esp_gsp_timer_cb_t callback;
    void *ctx;
} test_timer_t;
static test_timer_t timers[16];
static const char *event_name;
static char values[BINDING_COUNT][512];
static bool observed[BINDING_COUNT];

static esp_gsp_err_t record(unsigned index, const char *text)
{
    assert(text && strlen(text) < sizeof values[index]);
    observed[index] = true;
    strcpy(values[index], text);
    return ESP_GSP_OK;
}

esp_gsp_err_t esp_gsp_on_event(esp_gsp_handle_t ui, esp_gsp_event_cb_t callback, void *ctx)
{
    ui->handler = callback;
    ui->ctx = ctx;
    return ESP_GSP_OK;
}

void *esp_gsp_timer_create(esp_gsp_handle_t ui, uint32_t ms, esp_gsp_timer_cb_t callback, void *ctx)
{
    assert(ui && ms && callback);
    for (unsigned i = 0; i < sizeof timers / sizeof timers[0]; i++) {
        if (!timers[i].callback) {
            timers[i] = (test_timer_t){ms, ms, callback, ctx};
            return &timers[i];
        }
    }
    return NULL;
}

esp_gsp_err_t esp_gsp_timer_delete(esp_gsp_handle_t ui, void *timer)
{
    assert(ui && timer);
    *(test_timer_t *)timer = (test_timer_t){0};
    return ESP_GSP_OK;
}

static void advance(esp_gsp_handle_t ui, unsigned ms)
{
    while (ms--) {
        for (unsigned i = 0; i < sizeof timers / sizeof timers[0]; i++) {
            test_timer_t *t = &timers[i];
            if (t->callback && --t->remaining == 0) {
                t->remaining = t->period;
                t->callback(ui, t->ctx);
            }
        }
    }
}

void tap(esp_gsp_handle_t ui, const char *name)
{
    const esp_gsp_event_t event = {0};
    assert(ui->handler);
    event_name = name;
    ui->handler(ui, &event, ui->ctx);
    event_name = NULL;
}

static void expect(unsigned index, const char *name, const char *expected)
{
    if (!observed[index] || strcmp(values[index], expected)) {
        fprintf(stderr, "Binding %s did not reach its expected state\n", name);
        exit(1);
    }
}

#include "scenario.inc"

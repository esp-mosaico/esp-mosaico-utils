// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "app_phone.h"
#include <string.h>

#ifdef ESP_PLATFORM
static void phone_draw(const esp_gsp_canvas_surface_t *surface, void *context)
{
    (void)context;
    uint8_t bits[PHONE_BYTES];
    app_phone_matrix(bits);
    const unsigned bytes = surface->pixel_format == ESP_GSP_CANVAS_PIXEL_RGB565 ? 2 : 3;
    for (int row = 0; row < surface->height; ++row) {
        uint8_t *dst = (uint8_t *)surface->pixels + row * surface->stride_bytes;
        const int y = (surface->y + row) / 6 - 4;
        for (int col = 0; col < surface->width; ++col) {
            const int x = (surface->x + col) / 6 - 4;
            const int n = y * PHONE_SIDE + x;
            bool dark = x >= 0 && x < PHONE_SIDE && y >= 0 && y < PHONE_SIDE &&
                        (bits[n / 8] & (1u << (n % 8)));
            memset(dst + bytes * col, dark ? 0 : 255, bytes);
        }
    }
    volatile uint8_t *wipe = bits;
    for (unsigned i = 0; i < sizeof bits; ++i) wipe[i] = 0;
}
#endif

typedef struct {
    bool open;
    bool started;
    phone_view_t shown;
} phone_ui_t;

static esp_gsp_err_t phone_render(esp_gsp_handle_t ui, phone_ui_t *p, bool zh, phone_view_t v)
{
    const char *title = zh ? "手机设置" : "Phone setup";
    const char *hint = zh ? "仅在可信局域网继续" : "Continue only on trusted Wi-Fi";
    const char *accept = zh ? "继续" : "Continue";
    char device[48];
    switch (v.phase) {
    case PHONE_CONNECTING:
        hint = zh ? "连接中" : "Connecting";
        break;
    case PHONE_SCAN:
        snprintf(device, sizeof device, "Mosaico-%04X", (unsigned)v.suffix);
        title = device;
        hint = zh ? "扫码后在此确认" : "Scan then confirm here";
        break;
    case PHONE_SAVE:
    case PHONE_REMOVE:
        title = v.phase == PHONE_SAVE ? (zh ? "保存或替换密钥" : "Save or replace key?")
                                      : (zh ? "删除本应用密钥" : "Remove app key?");
        hint = zh ? "只确认自己发起的操作" : "Only approve your own request";
        accept = zh ? "确认" : "Confirm";
        break;
    case PHONE_SAVED: hint = zh ? "已保存" : "Saved"; break;
    case PHONE_REMOVED: hint = zh ? "已删除" : "Removed"; break;
    case PHONE_FAILED: hint = zh ? "失败 请检查网络或重试" : "Failed. Check Wi-Fi and retry"; break;
    case PHONE_CLOSING: hint = zh ? "关闭中" : "Closing"; break;
    default: break;
    }
#ifndef ESP_PLATFORM
    if (v.phase == PHONE_FAILED) hint = "Host demo: no live QR";
#endif
    const bool actionable = v.phase == PHONE_IDLE || v.phase == PHONE_SAVE || v.phase == PHONE_REMOVE;
    esp_gsp_err_t err = gsp_hello_setup_title_set_text(ui, title);
    if (!err) err = gsp_hello_setup_hint_set_text(ui, hint);
    if (!err) err = gsp_hello_setup_accept_label_set_text(ui, actionable ? accept : " ");
    if (!err) err = gsp_hello_setup_cancel_label_set_text(ui, zh ? "返回" : "Back");
    if (!err) err = gsp_hello_setup_step_0_set_text(ui, zh ? "1. 连接可信网络" : "1. Connect to trusted Wi-Fi");
    if (!err) err = gsp_hello_setup_step_1_set_text(ui, zh ? "2. 用手机扫码" : "2. Scan with your phone");
    if (!err) err = gsp_hello_setup_step_2_set_text(ui, zh ? "3. 在此确认或返回" : "3. Confirm here or go back");
    if (!err) err = gsp_hello_setup_code_set_visible(ui, v.phase == PHONE_SCAN);
    if (!err) err = gsp_hello_setup_guide_set_visible(ui, v.phase != PHONE_SCAN);
    if (!err) err = gsp_hello_setup_accept_set_visible(ui, actionable);
    if (!err) err = gsp_hello_setup_panel_set_visible(ui, p->open);
#ifdef ESP_PLATFORM
    if (!err && (v.phase == PHONE_SCAN || p->shown.phase == PHONE_SCAN))
        err = gsp_hello_setup_qr_canvas_invalidate(ui);
#endif
    if (!err) p->shown = v;
    return err;
}

static void phone_poll(esp_gsp_handle_t ui, phone_ui_t *p, bool zh)
{
#ifdef ESP_PLATFORM
    if (!p->open || !p->started) return;
    phone_view_t v = app_phone_view();
    if (v.phase == PHONE_IDLE) p->open = p->started = false;
    if (v.phase != p->shown.phase || !p->open) (void)phone_render(ui, p, zh, v);
#else
    (void)ui; (void)p; (void)zh;
#endif
}

static bool phone_event(esp_gsp_handle_t ui, const esp_gsp_event_t *ev, phone_ui_t *p, bool zh)
{
    if (!p->open) {
        if (!gsp_hello_event_is_setup_open(ev)) return false;
        p->open = true;
        (void)phone_render(ui, p, zh, (phone_view_t){0});
    } else if (gsp_hello_event_is_setup_cancel(ev)) {
#ifdef ESP_PLATFORM
        if (p->started) app_phone_decide(app_phone_view(), false);
#endif
        p->open = p->started = false;
        (void)phone_render(ui, p, zh, (phone_view_t){0});
    } else if (gsp_hello_event_is_setup_accept(ev)) {
#ifdef ESP_PLATFORM
        if (!p->started && p->shown.phase == PHONE_IDLE) {
            p->started = app_phone_start();
            if (p->started) phone_poll(ui, p, zh);
            else (void)phone_render(ui, p, zh, (phone_view_t){.phase = PHONE_FAILED});
        } else if (p->started) {
            app_phone_decide(p->shown, true);
        }
#else
        (void)phone_render(ui, p, zh, (phone_view_t){.phase = PHONE_FAILED});
#endif
    }
    return true;
}

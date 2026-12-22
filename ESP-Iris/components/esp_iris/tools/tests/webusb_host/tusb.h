#pragma once
#include <assert.h>
#define CFG_TUD_VENDOR 1
#define CFG_TUD_VENDOR_EPSIZE 512
#define CFG_TUD_VENDOR_RX_BUFSIZE 4096
#define CFG_TUD_VENDOR_TX_BUFSIZE 4096
#define TUD_BOS_DESCRIPTOR(...) 0
#define TUD_BOS_WEBUSB_DESCRIPTOR(...) 0
#define TUD_BOS_MS_OS_20_DESCRIPTOR(...) 0
#define TUSB_REQ_RCPT_DEVICE 0
#define TUSB_REQ_RCPT_INTERFACE 1
#define TUSB_REQ_TYPE_VENDOR 2
#define TUSB_DIR_OUT 0
#define TUSB_DIR_IN 1
#define CONTROL_STAGE_SETUP 1
typedef struct {
    struct { unsigned direction, type, recipient; } bmRequestType_bit;
    unsigned bRequest, wIndex, wValue, wLength;
} tusb_control_request_t;
static bool tud_control_xfer(uint8_t port, const tusb_control_request_t *req, void *buf, size_t len)
{
    if (req->wIndex == 7) {
        assert(len == 178 && ((uint8_t *)buf)[22] == 4);
    } else {
        assert(len == 1);
    }
    return true;
}
static bool tud_control_status(uint8_t port, const tusb_control_request_t *req) { return true; }
static bool tud_ready(void) { return true; }
static bool tud_vendor_mounted(void) { return true; }
static unsigned flushes;
static void tud_vendor_read_flush(void) { ++flushes; }
static bool tud_vendor_write_clear(void) { return true; }
static uint32_t tud_vendor_read(uint8_t *buf, size_t n) { return n; }
static uint32_t tud_vendor_write(const uint8_t *buf, size_t n) { return n; }
static uint32_t tud_vendor_write_flush(void) { return 0; }

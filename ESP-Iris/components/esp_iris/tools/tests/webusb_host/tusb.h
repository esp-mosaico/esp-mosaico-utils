#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define CFG_TUD_VENDOR 1
#define CFG_TUD_VENDOR_EPSIZE 512
#define CFG_TUD_VENDOR_RX_BUFSIZE 4096
#define CFG_TUD_VENDOR_TX_BUFSIZE 4096

#define TUSB_REQ_RCPT_DEVICE 0
#define TUSB_REQ_RCPT_INTERFACE 1
#define TUSB_REQ_TYPE_VENDOR 2
#define TUSB_DIR_OUT 0
#define TUSB_DIR_IN 1
#define CONTROL_STAGE_SETUP 1
#define CONTROL_STAGE_DATA 2
#define CONTROL_STAGE_ACK 3

#define TUD_BOS_WEBUSB_DESC_LEN 24
#define TUD_BOS_MICROSOFT_OS_DESC_LEN 28
#define TUD_BOS_DESC_LEN 5
#define TUD_BOS_DESCRIPTOR(total, caps) 5, 15, (total) & 0xff, (total) >> 8, (caps)
#define TUD_BOS_WEBUSB_DESCRIPTOR(code, page) \
    24, 16, 5, 0, \
    0x38, 0xB6, 0x08, 0x34, 0xA9, 0x09, 0xA0, 0x47, \
    0x8B, 0xFD, 0xA0, 0x76, 0x88, 0x15, 0xB6, 0x65, \
    0x00, 0x01, (code), (page)
#define TUD_BOS_MS_OS_20_DESCRIPTOR(set_len, code) \
    28, 16, 5, 0, \
    0xDF, 0x60, 0xDD, 0xD8, 0x89, 0x45, 0xC7, 0x4C, \
    0x9C, 0xD2, 0x65, 0x9D, 0x9E, 0x64, 0x8A, 0x9F, \
    0x00, 0x00, 0x03, 0x06, (set_len) & 0xff, (set_len) >> 8, (code), 0

typedef struct {
    struct { unsigned direction, type, recipient; } bmRequestType_bit;
    uint8_t bRequest;
    uint16_t wValue, wIndex, wLength;
} tusb_control_request_t;

static uint8_t iris_test_control_data[512];
static size_t iris_test_control_length;
static unsigned iris_test_control_xfers;
static unsigned iris_test_control_statuses;

static bool tud_control_xfer(uint8_t port, const tusb_control_request_t *req,
                             void *buf, uint16_t len)
{
    (void)port;
    size_t count = len < req->wLength ? len : req->wLength;
    if (count > sizeof(iris_test_control_data)) return false;
    memcpy(iris_test_control_data, buf, count);
    iris_test_control_length = count;
    ++iris_test_control_xfers;
    return true;
}

static bool tud_control_status(uint8_t port, const tusb_control_request_t *req)
{
    (void)port;
    (void)req;
    ++iris_test_control_statuses;
    return true;
}

static bool tud_ready(void) { return true; }
static bool tud_vendor_mounted(void) { return true; }
static uint8_t iris_test_vendor_rx[512];
static uint8_t iris_test_vendor_tx[512];
static size_t iris_test_vendor_rx_length;
static size_t iris_test_vendor_tx_length;
static inline bool tud_vendor_available(void) { return iris_test_vendor_rx_length != 0; }
static inline uint32_t tud_vendor_write_available(void)
{
    return sizeof(iris_test_vendor_tx) - iris_test_vendor_tx_length;
}
static uint32_t tud_vendor_read(uint8_t *buf, size_t len)
{
    size_t count = len < iris_test_vendor_rx_length ? len : iris_test_vendor_rx_length;
    memcpy(buf, iris_test_vendor_rx, count);
    memmove(iris_test_vendor_rx, iris_test_vendor_rx + count,
            iris_test_vendor_rx_length - count);
    iris_test_vendor_rx_length -= count;
    return (uint32_t)count;
}
static uint32_t tud_vendor_write(const uint8_t *buf, size_t len)
{
    size_t room = sizeof(iris_test_vendor_tx) - iris_test_vendor_tx_length;
    size_t count = len < room ? len : room;
    memcpy(iris_test_vendor_tx + iris_test_vendor_tx_length, buf, count);
    iris_test_vendor_tx_length += count;
    return (uint32_t)count;
}
static uint32_t tud_vendor_write_flush(void) { return 0; }
static void tud_vendor_read_flush(void) { iris_test_vendor_rx_length = 0; }
static bool tud_vendor_write_clear(void) { iris_test_vendor_tx_length = 0; return true; }

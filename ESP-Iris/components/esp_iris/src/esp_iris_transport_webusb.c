#include "esp_iris_internal.h"

#include <errno.h>
#include "esp_timer.h"
#include "tusb.h"
#include "esp_iris_webusb_descriptors.h"

_Static_assert(CFG_TUD_VENDOR == 1, "WebUSB requires CONFIG_TINYUSB_VENDOR_COUNT=1");
_Static_assert(CFG_TUD_VENDOR_RX_BUFSIZE >= CFG_TUD_VENDOR_EPSIZE &&
               CFG_TUD_VENDOR_TX_BUFSIZE >= CFG_TUD_VENDOR_EPSIZE,
               "WebUSB requires buffered vendor RX and TX");

enum { WEBUSB_OPEN = 0x40, WEBUSB_STATUS, WEBUSB_CLOSE };
enum { IDLE, READY, BUSY, PENDING };
#define WEBUSB_IDLE_US (15LL * 1000000)

/* Only the Iris worker touches transport state and the bulk FIFOs. TinyUSB
 * publishes EP0 requests atomically, including while another link owns data.
 * A new OPEN always crosses a disconnect boundary before the next HELLO. */
static atomic_uint s_status = BUSY;
static uint8_t s_reply;
static bool s_open_rejected;

void iris_webusb_bus_reset(void)
{
    unsigned current = atomic_load(&s_status);
    while (current != BUSY && !atomic_compare_exchange_weak(&s_status, &current, IDLE)) {}
}

bool tud_vendor_control_xfer_cb(uint8_t rhport, uint8_t stage,
                                tusb_control_request_t const *request)
{
    if (request->bmRequestType_bit.recipient == TUSB_REQ_RCPT_DEVICE)
        return iris_webusb_descriptor_request(rhport, stage, request);
    if (request->bmRequestType_bit.recipient != TUSB_REQ_RCPT_INTERFACE ||
        request->bmRequestType_bit.type != TUSB_REQ_TYPE_VENDOR ||
        request->wIndex != IRIS_WEBUSB_INTERFACE || request->wValue != 0) return false;
    if (stage != CONTROL_STAGE_SETUP) return true;
    if (request->bRequest == WEBUSB_STATUS) {
        if (request->bmRequestType_bit.direction != TUSB_DIR_IN || request->wLength != 1)
            return false;
        s_reply = s_open_rejected ? BUSY : atomic_load(&s_status);
        return tud_control_xfer(rhport, request, &s_reply, 1);
    }
    if (request->bmRequestType_bit.direction != TUSB_DIR_OUT || request->wLength != 0)
        return false;
    if (request->bRequest == WEBUSB_OPEN) {
        unsigned expected = IDLE;
        s_open_rejected = !atomic_compare_exchange_strong(&s_status, &expected, PENDING);
    } else if (request->bRequest == WEBUSB_CLOSE) {
        iris_webusb_bus_reset();
    } else {
        return false;
    }
    return tud_control_status(rhport, request);
}

#if CFG_TUD_API_V0_19_COMPAT
void tud_vendor_rx_cb(uint8_t idx, const uint8_t *buffer, uint16_t size)
#else
void tud_vendor_rx_cb(uint8_t idx, const uint8_t *buffer, uint32_t size)
#endif
{
    (void)idx;
    (void)buffer;
    (void)size;
    if (atomic_load(&s_status) == READY) iris_notify_worker(&g_iris_data);
}

static esp_err_t webusb_start(iris_runtime_t *runtime, iris_transport_state_t *state)
{
    if (state->driver_started) return ESP_OK;
    esp_err_t err = iris_usb_device_acquire(runtime);
    if (err != ESP_OK) return err;
    state->driver_started = true;
    state->link_up = false;
    atomic_store(&s_status, IDLE);
    return ESP_OK;
}

static void webusb_stop(iris_runtime_t *runtime, iris_transport_state_t *state)
{
    (void)runtime;
    if (!state->driver_started) return;
    atomic_store(&s_status, BUSY);
    state->driver_started = state->link_up = false;
    iris_usb_device_release();
}

static void webusb_disconnect(iris_runtime_t *runtime, iris_transport_state_t *state)
{
    (void)runtime;
    (void)state;
    unsigned expected = READY;
    atomic_compare_exchange_strong(&s_status, &expected, IDLE);
}

static iris_link_event_t webusb_poll(iris_runtime_t *runtime, iris_transport_state_t *state)
{
    if (!state->driver_started) return IRIS_LINK_EVENT_NONE;
#if CONFIG_ESP_IRIS_TEST_WEBUSB_ECHO
    /* The minimal test app alone enables raw loopback without an Iris session. */
    if (tud_ready() && tud_vendor_mounted()) {
        uint8_t bytes[512];
        uint32_t room = tud_vendor_write_available();
        if (room > sizeof(bytes)) room = sizeof(bytes);
        if (room && tud_vendor_available()) {
            uint32_t count = tud_vendor_read(bytes, room);
            tud_vendor_write(bytes, count);
            tud_vendor_write_flush();
        }
    }
    return IRIS_LINK_EVENT_NONE;
#endif
    const int64_t now = esp_timer_get_time();
    if (state->link_up) {
        if (now - runtime->transport.webusb_last_rx_us >= WEBUSB_IDLE_US)
            webusb_disconnect(runtime, state);
        if (atomic_load(&s_status) == READY) return IRIS_LINK_EVENT_NONE;
        state->link_up = false;
        return IRIS_LINK_EVENT_DISCONNECTED;
    }
    if (atomic_load(&s_status) != PENDING || !tud_ready() || !tud_vendor_mounted())
        return IRIS_LINK_EVENT_NONE;
    tud_vendor_read_flush();
    (void)tud_vendor_write_clear();
    unsigned expected = PENDING;
    if (!atomic_compare_exchange_strong(&s_status, &expected, READY))
        return IRIS_LINK_EVENT_NONE;
    state->link_up = true;
    runtime->transport.webusb_last_rx_us = now;
    return IRIS_LINK_EVENT_CONNECTED;
}

static int webusb_read(iris_runtime_t *runtime, iris_transport_state_t *state,
                       uint8_t *buffer, size_t capacity)
{
    (void)runtime;
    if (!state->link_up || atomic_load(&s_status) != READY) return -ENOTCONN;
    int n = (int)tud_vendor_read(buffer, capacity);
    return atomic_load(&s_status) == READY ? n : -ENOTCONN;
}

static int webusb_write(iris_runtime_t *runtime, iris_transport_state_t *state,
                        const uint8_t *buffer, size_t length)
{
    (void)runtime;
    if (!state->link_up || atomic_load(&s_status) != READY) return -ENOTCONN;
    int n = (int)tud_vendor_write(buffer, length);
    if (n) (void)tud_vendor_write_flush();
    return atomic_load(&s_status) == READY ? n : -ENOTCONN;
}

const iris_transport_ops_t g_iris_webusb_transport_ops = {
    .kind = ESP_IRIS_TRANSPORT_KIND_USB, .name = "webusb",
    .start = webusb_start, .stop = webusb_stop, .poll = webusb_poll,
    .disconnect = webusb_disconnect, .read = webusb_read, .write = webusb_write,
};

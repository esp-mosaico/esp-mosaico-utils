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
enum { IDLE, READY, BUSY, PENDING, OPEN_REJECTED = 4 };
#define WEBUSB_IDLE_US (15LL * 1000000)

/* Only the Iris worker touches transport state and the bulk FIFOs. TinyUSB
 * publishes EP0 requests atomically, including while another link owns data.
 * A new OPEN always crosses a disconnect boundary before the next HELLO. */
static atomic_uint s_status = BUSY;
static uint8_t s_reply;

uint8_t const *tud_descriptor_bos_cb(void)
{
    return iris_webusb_bos_descriptor;
}

/* A duplicate OPEN must report BUSY without disconnecting the existing
 * session. Keep the rejection bit and the session in one atomic word so
 * a reset, timeout or release always clears both in the same transition. */
static unsigned webusb_state(void)
{
    return atomic_load(&s_status) & ~OPEN_REJECTED;
}

static bool webusb_transition(unsigned from, unsigned to)
{
    unsigned current = atomic_load(&s_status);
    while ((current & ~OPEN_REJECTED) == from) {
        const unsigned next = to == IDLE ? IDLE : to | (current & OPEN_REJECTED);
        if (atomic_compare_exchange_weak(&s_status, &current, next)) return true;
    }
    return false;
}

void iris_webusb_bus_reset(void)
{
    unsigned current = atomic_load(&s_status);
    while (current != BUSY && !atomic_compare_exchange_weak(&s_status, &current, IDLE)) {}
}

bool tud_vendor_control_xfer_cb(uint8_t rhport, uint8_t stage,
                                tusb_control_request_t const *request)
{
    if (request == NULL) return false;
    if (request->bmRequestType_bit.recipient == TUSB_REQ_RCPT_DEVICE)
        return iris_webusb_descriptor_request(rhport, stage, request);
    if (request->bmRequestType_bit.recipient != TUSB_REQ_RCPT_INTERFACE ||
        request->bmRequestType_bit.type != TUSB_REQ_TYPE_VENDOR ||
        request->wIndex != IRIS_WEBUSB_INTERFACE || request->wValue != 0) return false;
    if (request->bRequest == WEBUSB_STATUS) {
        if (request->bmRequestType_bit.direction != TUSB_DIR_IN || request->wLength != 1)
            return false;
        if (stage != CONTROL_STAGE_SETUP) return true;
        const unsigned status = atomic_load(&s_status);
        s_reply = (status & OPEN_REJECTED) ? BUSY : status;
        return tud_control_xfer(rhport, request, &s_reply, 1);
    }
    if (request->bmRequestType_bit.direction != TUSB_DIR_OUT || request->wLength != 0 ||
        (request->bRequest != WEBUSB_OPEN && request->bRequest != WEBUSB_CLOSE)) return false;
    if (stage != CONTROL_STAGE_SETUP) return true;
    if (request->bRequest == WEBUSB_OPEN) {
        unsigned current = atomic_load(&s_status);
        while (current != BUSY) {
            const unsigned next = current == IDLE ? PENDING : current | OPEN_REJECTED;
            if (atomic_compare_exchange_weak(&s_status, &current, next)) break;
        }
    } else {
        iris_webusb_bus_reset();
    }
    iris_notify_worker(&g_iris_data);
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
#if CONFIG_ESP_IRIS_TEST_WEBUSB_ECHO
    iris_notify_worker(&g_iris_data);
#else
    if (webusb_state() == READY) iris_notify_worker(&g_iris_data);
#endif
}

#if CONFIG_ESP_IRIS_TEST_WEBUSB_ECHO
/* A full TX FIFO can stall loopback even after the last OUT packet. */
void tud_vendor_tx_cb(uint8_t idx, uint32_t sent_bytes)
{
    (void)idx;
    (void)sent_bytes;
    iris_notify_worker(&g_iris_data);
}
#endif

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
    (void)webusb_transition(READY, IDLE);
}

static iris_link_event_t webusb_poll(iris_runtime_t *runtime, iris_transport_state_t *state)
{
    if (!state->driver_started) return IRIS_LINK_EVENT_NONE;
#if CONFIG_ESP_IRIS_TEST_WEBUSB_ECHO
    /* The minimal test app alone enables raw loopback without an Iris session. */
    if (tud_ready() && tud_vendor_mounted()) {
        static uint8_t bytes[512];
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
        if (webusb_state() == READY) return IRIS_LINK_EVENT_NONE;
        state->link_up = false;
        return IRIS_LINK_EVENT_DISCONNECTED;
    }
    if (webusb_state() != PENDING || !tud_ready() || !tud_vendor_mounted())
        return IRIS_LINK_EVENT_NONE;
    tud_vendor_read_flush();
    (void)tud_vendor_write_clear();
    if (!webusb_transition(PENDING, READY))
        return IRIS_LINK_EVENT_NONE;
    state->link_up = true;
    runtime->transport.webusb_last_rx_us = now;
    return IRIS_LINK_EVENT_CONNECTED;
}

static int webusb_read(iris_runtime_t *runtime, iris_transport_state_t *state,
                       uint8_t *buffer, size_t capacity)
{
    (void)runtime;
    if (!state->link_up || webusb_state() != READY) return -ENOTCONN;
    int n = (int)tud_vendor_read(buffer, capacity);
    return webusb_state() == READY ? n : -ENOTCONN;
}

static int webusb_write(iris_runtime_t *runtime, iris_transport_state_t *state,
                        const uint8_t *buffer, size_t length)
{
    (void)runtime;
    if (!state->link_up || webusb_state() != READY) return -ENOTCONN;
    int n = (int)tud_vendor_write(buffer, length);
    if (n) (void)tud_vendor_write_flush();
    return webusb_state() == READY ? n : -ENOTCONN;
}

const iris_transport_ops_t g_iris_webusb_transport_ops = {
    .kind = ESP_IRIS_TRANSPORT_KIND_USB, .name = "webusb",
    .start = webusb_start, .stop = webusb_stop, .poll = webusb_poll,
    .disconnect = webusb_disconnect, .read = webusb_read, .write = webusb_write,
};

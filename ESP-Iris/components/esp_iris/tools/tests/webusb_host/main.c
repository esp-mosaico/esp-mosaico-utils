#include <assert.h>
#include "esp_iris_transport.c"
#include "esp_iris_transport_webusb.c"

iris_runtime_t g_iris, g_iris_data = {.data_link = true};
static int64_t now;
static unsigned users, notifications;
static iris_transport_state_t *candidate;
int64_t esp_timer_get_time(void) { return now; }
void iris_notify_worker(iris_runtime_t *runtime) { assert(runtime == &g_iris_data); ++notifications; }
esp_err_t iris_usb_device_acquire(iris_runtime_t *runtime) { ++users; return ESP_OK; }
void iris_usb_device_release(void) { assert(users); --users; }

static esp_err_t start(iris_runtime_t *rt, iris_transport_state_t *s)
{
    s->driver_started = true;
    return ESP_OK;
}

static void stop(iris_runtime_t *rt, iris_transport_state_t *s) { s->driver_started = false; }
static iris_link_event_t poll_link(iris_runtime_t *rt, iris_transport_state_t *s)
{
    return s == candidate ? IRIS_LINK_EVENT_CONNECTED : IRIS_LINK_EVENT_NONE;
}
const iris_transport_ops_t g_iris_usb_transport_ops = {
    .kind = ESP_IRIS_TRANSPORT_KIND_USB, .start = start, .stop = stop, .poll = poll_link,
};
const iris_transport_ops_t g_iris_tcp_transport_ops = {
    .kind = ESP_IRIS_TRANSPORT_KIND_TCP, .start = start, .stop = stop, .poll = poll_link,
};

#if !CONFIG_ESP_IRIS_TEST_WEBUSB_ECHO
static void control(unsigned op)
{
    tusb_control_request_t req = {
        .bmRequestType_bit = {op == WEBUSB_STATUS, TUSB_REQ_TYPE_VENDOR, TUSB_REQ_RCPT_INTERFACE},
        .bRequest = op, .wIndex = 4, .wLength = op == WEBUSB_STATUS,
    };
    const unsigned before = notifications;
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &req));
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_ACK, &req));
    assert(notifications == before + (op != WEBUSB_STATUS));
    req.wIndex = 2;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &req));
}

static void expect_status(uint8_t expected)
{
    control(WEBUSB_STATUS);
    assert(iris_test_control_length == 1 && iris_test_control_data[0] == expected);
}
#endif

int main(void)
{
    iris_runtime_t *rt = &g_iris_data;
    assert(iris_transport_start(&g_iris) == ESP_OK && users == 0);
    assert(iris_transport_start(rt) == ESP_OK && users == 1);
#if CONFIG_ESP_IRIS_TEST_WEBUSB_ECHO
    /* Fill TX to block the first loopback. Completing IN must wake the worker
     * even if no more OUT packets arrive and OPEN was never requested. */
    for (unsigned i = 0; i < sizeof(iris_test_vendor_rx); ++i)
        iris_test_vendor_rx[i] = (uint8_t)i;
    iris_test_vendor_rx_length = sizeof(iris_test_vendor_rx);
    iris_test_vendor_tx_length = sizeof(iris_test_vendor_tx);
    tud_vendor_rx_cb(0, NULL, 0);
    assert(notifications == 1);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_NONE);
    assert(iris_test_vendor_rx_length == sizeof(iris_test_vendor_rx));
    iris_test_vendor_tx_length = 0;
    tud_vendor_tx_cb(0, 512);
    assert(notifications == 2);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_NONE);
    assert(!iris_test_vendor_rx_length && iris_test_vendor_tx_length == 512);
    for (unsigned i = 0; i < iris_test_vendor_tx_length; ++i)
        assert(iris_test_vendor_tx[i] == (uint8_t)i);
#else
    control(WEBUSB_OPEN);
    expect_status(PENDING);
    iris_test_vendor_rx_length = iris_test_vendor_tx_length = 3;
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED);
    assert(!iris_test_vendor_rx_length && !iris_test_vendor_tx_length);
    assert(rt->transport.active_state == &rt->transport.webusb);
    assert(!iris_transport_allows_pairing(rt));
    expect_status(READY);
    iris_transport_commit(rt);
    assert(!rt->transport.usb.driver_started && g_iris.transport.usb.driver_started);
    uint8_t bytes[8] = {0};
    assert(iris_transport_write(rt, bytes, 8) == 8);
    iris_test_vendor_rx_length = sizeof(bytes);
    assert(iris_transport_read(rt, bytes, 8) == 8);
    control(WEBUSB_OPEN);
    expect_status(BUSY);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_NONE);
    assert(iris_transport_write(rt, bytes, 8) == 8);
    control(WEBUSB_CLOSE);
    expect_status(IDLE);
    control(WEBUSB_OPEN);
    assert(iris_transport_read(rt, bytes, 8) == -ENOTCONN);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_DISCONNECTED);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED);
    assert(!iris_test_vendor_tx_length);
    iris_transport_commit(rt);
    control(WEBUSB_OPEN);
    expect_status(BUSY);
    now += WEBUSB_IDLE_US;
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_DISCONNECTED);
    expect_status(IDLE);
    control(WEBUSB_OPEN);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED);
    control(WEBUSB_OPEN);
    expect_status(BUSY);
    iris_webusb_bus_reset();
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_DISCONNECTED);
    expect_status(IDLE);
    control(WEBUSB_OPEN);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED);
    now += IRIS_CLAIM_TIMEOUT_US;
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_DISCONNECTED);
    for (unsigned tcp = 0; tcp < 2; ++tcp) {
        candidate = tcp ? &rt->transport.tcp : &rt->transport.usb;
        assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED);
        assert(iris_transport_allows_pairing(rt) == !tcp);
        iris_transport_commit(rt);
        control(WEBUSB_OPEN);
        expect_status(BUSY);
        assert(!users);
        iris_transport_stop(rt);
        assert(iris_transport_start(rt) == ESP_OK);
        expect_status(IDLE);
    }
#endif
    iris_transport_stop(rt);
    iris_transport_stop(&g_iris);
    assert(users == 0);
}

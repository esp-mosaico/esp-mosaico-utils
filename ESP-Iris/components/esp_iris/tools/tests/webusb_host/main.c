#include "esp_iris_transport.c"
#include "esp_iris_transport_webusb.c"

iris_runtime_t g_iris, g_iris_data = {.data_link = true};
static int64_t now;
static unsigned users;
static iris_transport_state_t *candidate;
int64_t esp_timer_get_time(void) { return now; }
void iris_notify_worker(iris_runtime_t *runtime) { assert(runtime == &g_iris_data); }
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

static void control(unsigned op)
{
    tusb_control_request_t req = {
        .bmRequestType_bit = {op == WEBUSB_STATUS, TUSB_REQ_TYPE_VENDOR, TUSB_REQ_RCPT_INTERFACE},
        .bRequest = op, .wIndex = 4, .wLength = op == WEBUSB_STATUS,
    };
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &req));
    req.wIndex = 2;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &req));
}

int main(void)
{
    iris_runtime_t *rt = &g_iris_data;
    assert(iris_transport_start(&g_iris) == ESP_OK && users == 0);
    assert(iris_transport_start(rt) == ESP_OK && users == 1);
    tusb_control_request_t ms = {
        .bmRequestType_bit = {1, TUSB_REQ_TYPE_VENDOR, TUSB_REQ_RCPT_DEVICE},
        .bRequest = 2, .wIndex = 7, .wLength = 178,
    };
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &ms));
    control(WEBUSB_OPEN);
    control(WEBUSB_STATUS);
    assert(s_reply == PENDING);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED);
    assert(rt->transport.active_state == &rt->transport.webusb);
    assert(!iris_transport_allows_pairing(rt));
    control(WEBUSB_STATUS);
    assert(s_reply == READY && flushes == 1);
    iris_transport_commit(rt);
    assert(!rt->transport.usb.driver_started && g_iris.transport.usb.driver_started);
    uint8_t bytes[8] = {0};
    assert(iris_transport_write(rt, bytes, 8) == 8);
    assert(iris_transport_read(rt, bytes, 8) == 8);
    control(WEBUSB_CLOSE);
    control(WEBUSB_OPEN);
    assert(iris_transport_read(rt, bytes, 8) == -ENOTCONN);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_DISCONNECTED);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED && flushes == 2);
    iris_transport_commit(rt);
    now += WEBUSB_IDLE_US;
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_DISCONNECTED);
    control(WEBUSB_OPEN);
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_CONNECTED);
    iris_webusb_bus_reset();
    assert(iris_transport_poll(rt) == IRIS_LINK_EVENT_DISCONNECTED);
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
        control(WEBUSB_STATUS);
        assert(s_reply == BUSY && !users);
        iris_transport_stop(rt);
        assert(iris_transport_start(rt) == ESP_OK);
    }
    iris_transport_stop(rt);
    iris_transport_stop(&g_iris);
    assert(users == 0);
}

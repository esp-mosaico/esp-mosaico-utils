#include <assert.h>
#include <stdint.h>
#include <string.h>

#include "esp_iris_transport_webusb.c"

iris_runtime_t g_iris, g_iris_data = {.data_link = true};
/* Descriptor requests must work before the protocol worker is started. */
int64_t esp_timer_get_time(void) { assert(false); return 0; }
esp_err_t iris_usb_device_acquire(iris_runtime_t *runtime) { assert(false); return ESP_FAIL; }
void iris_usb_device_release(void) { assert(false); }

static unsigned worker_notifications;
void iris_notify_worker(iris_runtime_t *runtime)
{
    (void)runtime;
    ++worker_notifications;
}

static tusb_control_request_t descriptor_request(void)
{
    return (tusb_control_request_t){
        .bmRequestType_bit = {TUSB_DIR_IN, TUSB_REQ_TYPE_VENDOR, TUSB_REQ_RCPT_DEVICE},
        .bRequest = IRIS_MS_OS_20_VENDOR_CODE,
        .wValue = 0,
        .wIndex = 7,
        .wLength = IRIS_MS_OS_20_DESCRIPTOR_SET_LEN,
    };
}

static void test_bos(void)
{
    const uint8_t *bos = tud_descriptor_bos_cb();
    assert(bos[0] == 5 && bos[1] == 15 && bos[2] == 57 && bos[3] == 0 && bos[4] == 2);
    assert(bos[5] == 24 && bos[6] == 16 && bos[7] == 5);
    assert(bos[27] == IRIS_WEBUSB_VENDOR_CODE && bos[28] == 0);
    assert(bos[29] == 28 && bos[30] == 16 && bos[31] == 5);
    assert(bos[53] == 178 && bos[54] == 0);
    assert(bos[55] == IRIS_MS_OS_20_VENDOR_CODE && bos[56] == 0);
}

static void test_ms_os_descriptor_bytes(void)
{
    tusb_control_request_t request = descriptor_request();
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &request));
    const uint8_t *set = iris_test_control_data;
    assert(iris_test_control_length == 178 && iris_test_control_xfers == 1);
    assert(set[0] == 10 && set[1] == 0 && set[6] == 3 && set[7] == 6);
    assert(set[8] == 178 && set[9] == 0);
    assert(set[10] == 8 && set[12] == 1 && set[14] == 0);
    assert(set[16] == 168 && set[17] == 0);
    assert(set[18] == 8 && set[20] == 2 && set[22] == 4);
    assert(set[24] == 160 && set[25] == 0);
    assert(set[26] == 20 && set[28] == 3);
    assert(memcmp(set + 30, "WINUSB", 6) == 0);
    assert(set[46] == 132 && set[48] == 4 && set[50] == 7 && set[52] == 42);
    const uint8_t name[] = {
        'D', 0, 'e', 0, 'v', 0, 'i', 0, 'c', 0, 'e', 0, 'I', 0, 'n', 0,
        't', 0, 'e', 0, 'r', 0, 'f', 0, 'a', 0, 'c', 0, 'e', 0, 'G', 0,
        'U', 0, 'I', 0, 'D', 0, 's', 0, 0, 0,
    };
    assert(memcmp(set + 54, name, sizeof(name)) == 0);
    assert(set[96] == 80 && set[97] == 0);
    const uint8_t guid[] = {
        0x7B, 0, 0x37, 0, 0x45, 0, 0x38, 0, 0x41, 0, 0x31, 0, 0x44, 0,
        0x36, 0, 0x32, 0, 0x2D, 0, 0x34, 0, 0x31, 0, 0x42, 0, 0x35, 0,
        0x2D, 0, 0x34, 0, 0x43, 0, 0x37, 0, 0x36, 0, 0x2D, 0, 0x39, 0,
        0x46, 0, 0x33, 0, 0x30, 0, 0x2D, 0, 0x33, 0, 0x42, 0, 0x32, 0,
        0x41, 0, 0x36, 0, 0x43, 0, 0x38, 0, 0x44, 0, 0x35, 0, 0x45, 0,
        0x31, 0, 0x34, 0, 0x7D, 0, 0, 0, 0, 0,
    };
    assert(sizeof(guid) == 80 && memcmp(set + 98, guid, sizeof(guid)) == 0);
}

static void test_request_validation_and_stages(void)
{
    tusb_control_request_t request = descriptor_request();
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_DATA, &request));
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_ACK, &request));
    assert(iris_test_control_xfers == 0 && iris_test_control_statuses == 0);

    request.wLength = 23;
    assert(tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &request));
    assert(iris_test_control_length == 23 && iris_test_control_xfers == 1);

    const tusb_control_request_t valid = descriptor_request();
    tusb_control_request_t bad = valid;
    bad.wLength = 0;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    bad = valid; bad.wIndex = 0;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    bad = valid; bad.wValue = 1;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    bad = valid; bad.bRequest = IRIS_WEBUSB_VENDOR_CODE;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    bad = valid; bad.bmRequestType_bit.type = 0;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    bad = valid; bad.bmRequestType_bit.direction = TUSB_DIR_OUT;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    bad = valid; bad.bmRequestType_bit.recipient = TUSB_REQ_RCPT_INTERFACE;
    assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    assert(iris_test_control_xfers == 1 && iris_test_control_statuses == 0);

    bad = valid; bad.wIndex = 8;
    assert(!iris_webusb_descriptor_request(0, CONTROL_STAGE_DATA, &bad));
}

static void test_invalid_session_requests(void)
{
    for (unsigned op = 0x40; op <= 0x42; ++op) {
        const tusb_control_request_t req = {
            .bmRequestType_bit = {op == 0x41, TUSB_REQ_TYPE_VENDOR, TUSB_REQ_RCPT_INTERFACE},
            .bRequest = op, .wIndex = 4, .wLength = op == 0x41,
        };
        tusb_control_request_t bad = req;
        bad.wValue = 1;
        assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
        bad = req;
        bad.wLength ^= 1;
        assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
        bad = req;
        bad.bmRequestType_bit.direction ^= 1;
        assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
        bad = req;
        bad.wIndex = 2;
        assert(!tud_vendor_control_xfer_cb(0, CONTROL_STAGE_SETUP, &bad));
    }
    assert(iris_test_control_statuses == 0);
}

int main(void)
{
    test_bos();
    test_ms_os_descriptor_bytes();
    iris_test_control_xfers = 0;
    test_request_validation_and_stages();
    test_invalid_session_requests();
    assert(worker_notifications == 0);
    return 0;
}

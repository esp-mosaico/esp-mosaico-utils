#ifndef ESP_IRIS_WEBUSB_DESCRIPTORS_H
#define ESP_IRIS_WEBUSB_DESCRIPTORS_H

#include "tusb.h"

// Vendor codes advertised in the BOS platform capabilities.
#define IRIS_WEBUSB_VENDOR_CODE 0x01u
#define IRIS_MS_OS_20_VENDOR_CODE 0x02u

// MS OS 2.0 set: set/configuration/function headers, WINUSB compatible ID,
// and DeviceInterfaceGUIDs REG_MULTI_SZ property.
#define IRIS_MS_OS_20_DESCRIPTOR_SET_LEN 178u

static uint8_t const iris_webusb_bos_descriptor[] = {
    TUD_BOS_DESCRIPTOR(5 + TUD_BOS_WEBUSB_DESC_LEN + TUD_BOS_MICROSOFT_OS_DESC_LEN, 2),
    // iLandingPage = 0: WebUSB is advertised without a landing page.
    TUD_BOS_WEBUSB_DESCRIPTOR(IRIS_WEBUSB_VENDOR_CODE, 0),
    TUD_BOS_MS_OS_20_DESCRIPTOR(IRIS_MS_OS_20_DESCRIPTOR_SET_LEN, IRIS_MS_OS_20_VENDOR_CODE),
};

// Configuration 1, interface 4 only. ESP32-S31's active configuration gives
// interface 4 to the Iris vendor transport. Its stable Windows device
// interface class GUID is {7E8A1D62-41B5-4C76-9F30-3B2A6C8D5E14}.
static uint8_t const iris_ms_os_20_descriptor_set[] = {
    // MS OS 2.0 set header (wLength 10, wDescriptorType 0, Windows 8.1).
    0x0A, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03, 0x06, 0xB2, 0x00,
    // Configuration subset header: configuration value 1, subset length 168.
    0x08, 0x00, 0x01, 0x00, 0x01, 0x00, 0xA8, 0x00,
    // Function subset header: first interface 4, subset length 160.
    0x08, 0x00, 0x02, 0x00, 0x04, 0x00, 0xA0, 0x00,
    // Compatible ID feature: WINUSB, no sub-compatible ID.
    0x14, 0x00, 0x03, 0x00,
    'W', 'I', 'N', 'U', 'S', 'B', 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    // REG_MULTI_SZ DeviceInterfaceGUIDs property: 132 bytes total.
    0x84, 0x00, 0x04, 0x00, 0x07, 0x00, 0x2A, 0x00,
    'D', 0, 'e', 0, 'v', 0, 'i', 0, 'c', 0, 'e', 0, 'I', 0, 'n', 0,
    't', 0, 'e', 0, 'r', 0, 'f', 0, 'a', 0, 'c', 0, 'e', 0, 'G', 0,
    'U', 0, 'I', 0, 'D', 0, 's', 0, 0, 0,
    0x50, 0x00,
    0x7B, 0x00, 0x37, 0x00, 0x45, 0x00, 0x38, 0x00, 0x41, 0x00,
    0x31, 0x00, 0x44, 0x00, 0x36, 0x00, 0x32, 0x00, 0x2D, 0x00,
    0x34, 0x00, 0x31, 0x00, 0x42, 0x00, 0x35, 0x00, 0x2D, 0x00,
    0x34, 0x00, 0x43, 0x00, 0x37, 0x00, 0x36, 0x00, 0x2D, 0x00,
    0x39, 0x00, 0x46, 0x00, 0x33, 0x00, 0x30, 0x00, 0x2D, 0x00,
    0x33, 0x00, 0x42, 0x00, 0x32, 0x00, 0x41, 0x00, 0x36, 0x00,
    0x43, 0x00, 0x38, 0x00, 0x44, 0x00, 0x35, 0x00, 0x45, 0x00,
    0x31, 0x00, 0x34, 0x00, 0x7D, 0x00, 0x00, 0x00, 0x00, 0x00,
};

_Static_assert(sizeof(iris_ms_os_20_descriptor_set) == IRIS_MS_OS_20_DESCRIPTOR_SET_LEN,
               "MS OS descriptor length must match BOS");

uint8_t const *tud_descriptor_bos_cb(void)
{
    return iris_webusb_bos_descriptor;
}

// Handles only the two device-recipient vendor requests advertised by the
// BOS descriptor. WebUSB has no landing page, so its GET_URL request stalls.
static bool iris_webusb_descriptor_request(uint8_t rhport, uint8_t stage,
                                           tusb_control_request_t const *request)
{
    if (request == NULL || request->bmRequestType_bit.direction != TUSB_DIR_IN ||
        request->bmRequestType_bit.type != TUSB_REQ_TYPE_VENDOR ||
        request->bmRequestType_bit.recipient != TUSB_REQ_RCPT_DEVICE) {
        return false;
    }

    if (request->bRequest == IRIS_WEBUSB_VENDOR_CODE) {
        return false;
    }

    if (request->bRequest != IRIS_MS_OS_20_VENDOR_CODE) {
        return false;
    }

    if (stage != CONTROL_STAGE_SETUP) {
        return true;
    }

    if (request->wIndex != 0x0007u || request->wValue != 0) {
        return false;
    }

    return tud_control_xfer(rhport, request, (void *)iris_ms_os_20_descriptor_set,
                            sizeof(iris_ms_os_20_descriptor_set));
}

#endif  // ESP_IRIS_WEBUSB_DESCRIPTORS_H

"""Host-side checks for the Iris WebUSB and WinUSB descriptor bytes."""

from pathlib import Path
import re

HEADER = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "esp_iris_webusb_descriptors.h"
)


def _initializer(name: str) -> str:
    source = HEADER.read_text(encoding="utf-8")
    match = re.search(
        rf"{re.escape(name)}\[\]\s*=\s*\{{(.*?)\}};", source, re.DOTALL
    )
    assert match, f"missing {name} initializer"
    return re.sub(r"//.*", "", match.group(1))


def _bytes(name: str) -> bytes:
    tokens = re.findall(r"0x[0-9A-Fa-f]+|\b\d+\b|'(?:\\.|[^'\\])*'", _initializer(name))
    values = []
    for token in tokens:
        if token.startswith("'"):
            values.append(ord(token[1:-1]))
        elif token.startswith("0x"):
            values.append(int(token, 16))
        else:
            values.append(int(token, 10))
    return bytes(values)


def test_ms_os_20_set_targets_only_interface_4_with_winusb() -> None:
    descriptor = _bytes("iris_ms_os_20_descriptor_set")

    assert len(descriptor) == 178
    assert descriptor[:10] == bytes.fromhex("0a 00 00 00 00 00 03 06 b2 00")
    assert descriptor[10:18] == bytes.fromhex("08 00 01 00 01 00 a8 00")
    assert descriptor[18:26] == bytes.fromhex("08 00 02 00 04 00 a0 00")
    assert descriptor[26:30] == bytes.fromhex("14 00 03 00")
    assert descriptor[30:38] == b"WINUSB\0\0"
    assert descriptor[46:54] == bytes.fromhex("84 00 04 00 07 00 2a 00")
    assert descriptor[54:96].decode("utf-16le") == "DeviceInterfaceGUIDs\0"
    assert descriptor[96:98] == bytes.fromhex("50 00")
    assert descriptor[98:].decode("utf-16le") == "{7E8A1D62-41B5-4C76-9F30-3B2A6C8D5E14}\0\0"


def test_bos_advertises_webusb_without_landing_page_and_ms_os_20() -> None:
    source = HEADER.read_text(encoding="utf-8")
    assert "TUD_BOS_DESCRIPTOR(5 + TUD_BOS_WEBUSB_DESC_LEN + TUD_BOS_MICROSOFT_OS_DESC_LEN, 2)" in source
    assert "TUD_BOS_WEBUSB_DESCRIPTOR(IRIS_WEBUSB_VENDOR_CODE, 0)" in source
    assert "TUD_BOS_MS_OS_20_DESCRIPTOR(IRIS_MS_OS_20_DESCRIPTOR_SET_LEN, IRIS_MS_OS_20_VENDOR_CODE)" in source
    assert "#define IRIS_WEBUSB_VENDOR_CODE 0x01u" in source
    assert "#define IRIS_MS_OS_20_VENDOR_CODE 0x02u" in source


def test_vendor_request_dispatch_is_device_recipient_and_ms_os_index_7() -> None:
    source = HEADER.read_text(encoding="utf-8")
    assert "request->bmRequestType_bit.recipient != TUSB_REQ_RCPT_DEVICE" in source
    assert "request->wIndex != 0x0007u || request->wValue != 0" in source
    assert "request->bRequest == IRIS_WEBUSB_VENDOR_CODE" in source

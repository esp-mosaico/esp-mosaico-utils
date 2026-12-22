# WebUSB on ESP32-S31 and ESP32-P4

Enable WebUSB alongside both CDC functions in an application USB build.
The [minimal example](../examples/minimal/README.md) includes an overlay for this profile.
On ESP32-P4, connect the USB 2.0 high-speed OTG port; the full-speed OTG
controller does not have enough IN endpoints for both CDC functions and WebUSB.
The P4 profile supports ESP-IDF 5.5 and later. Automatic ROM download entry through
CDC0 is currently available only on ESP32-S31.

```ini
CONFIG_ESP_IRIS_TRANSPORT_USB=y
CONFIG_ESP_IRIS_DATA_LINK=y
CONFIG_TINYUSB_CDC_COUNT=2
CONFIG_ESP_IRIS_TRANSPORT_WEBUSB=y
CONFIG_TINYUSB_VENDOR_COUNT=1
CONFIG_TINYUSB_VENDOR_RX_BUFSIZE=4096
CONFIG_TINYUSB_VENDOR_TX_BUFSIZE=4096
CONFIG_TINYUSB_VENDOR_EPSIZE=512
```

Check the effective sdkconfig when reusing a build directory. An existing
zero vendor count overrides defaults. The WebUSB option defaults to off.
When disabling it, restore the vendor count to zero to reclaim the FIFOs.

## Host setup

Use a browser with WebUSB support over HTTPS or localhost. In the user click
handler request the device using the configured VID/PID (default 303a:4002)
and vendor class 0xff. Open the device and claim the vendor interface with
one bulk IN and one bulk OUT endpoint. Leave an active configuration in place.
CDC0 (interfaces 0/1) and CDC1 (2/3) keep their existing drivers. Interface 4
uses endpoints 0x05 and 0x85. Do not reset the device to release a session.

Windows uses the Microsoft OS 2.0 function subset for interface 4 to select
WinUSB. Check for two COM ports and a WinUSB child. On macOS close any other
application holding the vendor interface. On Linux the browser also needs
read/write access to the USB device node. Serial-port permissions alone
do not provide this access. For a local desktop session, a udev rule in
`/etc/udev/rules.d/70-iris-webusb.rules` can grant access to the active user.

```udev
SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="303a", ATTR{idProduct}=="4002", TAG+="uaccess"
```

Narrow the rule further with an ATTR{serial} match on shared systems.
Reload rules with `sudo udevadm control --reload-rules` and reconnect the device.
A temporary ACL on a single device node expires on re-enumeration.

## Session lifecycle

Use vendor control transfers with interface recipient, wIndex equal to
the claimed interface and wValue zero. Device-recipient requests 1 and 2
are reserved for the BOS platform capabilities.

| Request | Direction | Payload |
| --- | --- | --- |
| OPEN (0x40) | OUT | Empty |
| STATUS (0x41) | IN | One byte, 0 idle, 1 ready, 2 busy, 3 pending |
| CLOSE (0x42) | OUT | Empty |

Send OPEN once, then poll STATUS. On busy release the interface without
sending CLOSE. Stop the existing data client or wait for a stale session to
expire. On ready start the ordinary Iris 0.2 binary data handshake. OPEN
does not claim the owner. A valid HELLO_ACK commits the data link. CDC1,
TCP data and WebUSB share that link. A plain CDC0 terminal can stay open.
A control session with another owner still prevents a claim.

Use the normal Iris frame decoder across bulk transfer boundaries. Send
log credits to receive live binary logs independently of the console.
WebUSB cannot retrieve a TCP pairing token. Send PING every two seconds
while idle. The device releases the link after 15 seconds without valid
session traffic. Send CLOSE before releasing the interface on normal exit.

After reset or suspend, reopen and check the device ID and new boot ID.
Re-enumeration may need new browser authorization. A firmware image without
the vendor function needs a different transport for boot verification.
Never retry an uncertain firmware write solely because the device disconnected.

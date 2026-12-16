# Connecting devices to the ESP-Iris Gateway

This guide covers device discovery, explicit USB/Serial-JTAG/TCP/UART
connection modes, console command input, device state transitions, local ROM
operations, and native IDF flashing through the
[ESP-Iris Developer Gateway](../tools/README.md).

USB and TCP options are repeatable and may be combined. For example, one
Gateway process can supervise an application CDC device, a USB Serial/JTAG
device, and two network devices at the same time:

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web \
  --usb /dev/serial/by-id/usb-Espressif_ESP-Iris_A... \
  --usb-serial-jtag /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_B... \
  --tcp 192.0.2.21:19772 \
  --tcp 192.0.2.22:19772
```

Automatic application CDC and mDNS discovery are enabled when no endpoints are
specified. With explicit USB or TCP endpoints, enable additional discovery with
`--discover-usb` and/or `--discover-mdns`. A device may wait on several
configured transports, but a validated `HELLO_ACK` selects exactly one active
session; it never maintains simultaneous USB and TCP sessions.

## Automatic TCP discovery with mDNS

The default process browses `_esp-iris._tcp.local.` on multicast-capable local
networks and supervises every valid advertised endpoint. Disable this when the
host should connect only to explicit endpoints:

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web --no-discover-mdns
```

Discovered services must advertise protocol version 2, a 32-character device
ID, TCP port, firmware mode, and `none` or `hmac` pairing metadata. The `HELLO`
identity must match the advertised device ID. Pairing tokens are never read
from mDNS; the Gateway resolves saved credentials by the live `HELLO` Device ID,
including after an IP address changes. An explicit token remains available for
older firmware. mDNS does not cross routed subnets unless the network provides
an mDNS reflector.

## Automatic application USB discovery

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web
```

The default process discovers all visible ESP-Iris application CDC devices,
listens on `127.0.0.1:8443`, and serves the API and Workbench.

## Select an application USB port

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web \
  --usb /dev/serial/by-id/usb-Espressif_ESP-Iris_...
```

An explicit USB port may be absent at startup. The API and Workbench still
start, and the port is retried until it can be resolved and exclusively owned.
`GET /v2/endpoints` reports waiting, ambiguous, or owned-elsewhere conditions.
Aliases and automatic discovery share one physical endpoint lock and session.

Explicit `--usb` selection supports custom application VID/PID/product strings;
automatic discovery retains its ESP-Iris descriptor filter. Every connection
must complete the ESP-Iris handshake. Espressif `303A:1001` still requires the
Serial/JTAG opt-in below, and `303A:0020` ROM download ports remain reserved for
the local ROM operation executor.

## Console commands from the Workbench

The log view hides whitespace-only records by default. Console protocol responses
start with CR/LF to separate their marker from unfinished application output;
these separators are retained in capture/history but should not fill the view
with empty `raw` rows. **Show blank lines** restores them in the view.
Whitespace inside a nonempty message is unchanged.

The device log panel includes a command input. Enter submits one text line;
Up/Down recalls the last 32 commands in that device view. `iris help` and
`iris status` work with the built-in 0.2 console; application commands depend
on the product's existing console/REPL. The **Enter command** button focuses
this input. Offline, Observe-mode, and data-only devices cannot send text.

`POST /v2/devices/{device_id}/console` accepts `{"line":"iris status"}` and
writes UTF-8 text plus LF through the active console control link, sharing the
Iris record write lock. It no longer invokes a `console.execute` RPC or returns
a Job ID. `console.sent=true` and `completion="unconfirmed"` mean the host write
completed; firmware output remains in the ordinary log stream, without a
synthetic command-success result. The operation's success describes sending,
not command execution. `X-Operation-ID` deduplicates repeated submissions.
Failed/partial writes are never automatically replayed onto a new session.

Lines are limited to 255 UTF-8 bytes and exclude control characters and line
separators. Machine records (`iris @…`) and `iris hello` remain owned by Gateway
so manual input cannot replace its protocol/session negotiation. No extra RPC
handler or second serial reader is needed. Products using an external ESP-IDF
REPL should use the current `esp_iris_console_register_commands()` callback:
it yields for up to one second when the single-line queue is occupied, instead
of rejecting a command racing a status poll. The custom
`esp_iris_console_submit()` API remains nonblocking; its input owner must handle
`ESP_ERR_TIMEOUT`. This is line input, not a terminal emulator or a channel for
Ctrl-C/debugger control sequences.

## Device state and local ROM operations

Device and endpoint inventories expose one `state`: `offline`, `discovered`,
`connecting`, `idle`, `busy`, or `needs_recovery`. `owner_session_id` and
`firmware_mode` (`normal`, `recovery`, `rom`, `unknown`) are independent fields.
`busy_reasons` identifies active operations, jobs, and mirrors. Log viewers and
client leases alone do not make a device busy. An active operation remains busy
across its expected USB disconnect/re-enumeration; only live ROM descriptors
justify a `needs_recovery` diagnosis, not an HTTP timeout or a failed operation
record.

`discovered` means the port is present but has no live Iris session. Only an
active handshake/connection attempt is `connecting`; cached control/data link
fields are cleared on disconnection. Historical firmware and metrics remain
marked as cached, never as evidence of a live connection.

The device page's **Connect devices** picker passively lists High-Speed USB,
USB Serial/JTAG, and USB UART adapters. Select **Connect to this project**, with
the firmware's console baud rate for UART (default 115200; custom rates such as
74880 are supported). Manual serial paths and `tcp:host:port` with an optional
pairing token are also supported. USB console/data roles remain explicit; data
interfaces are independently verified and grouped by live identity.
**Disconnect selected device** releases all of that device's links and stops
its reconnect supervisors, preserving history. Busy devices must finish or stop
their active operation before release. Discovery alone never acquires a port.

Host-side ROM probes and Recovery installation use the ordinary operation
queue/history (`host.probe`, `host.recovery`). The local CLI publishes a private,
one-use request file and submits its ID to `POST /v2/host-operations`.
Executable commands and environment values are never accepted in the HTTP body or
saved in public operation parameters. Browser-origin and remote submissions are
rejected. Results are read through the existing operation status endpoint.

The operation blocks new work on all involved device/endpoint resources,
preserves available crash evidence, detaches the Iris connection, and starts a
separate worker. That worker owns the physical USB locks for the entire
foreground command lifetime. Closing the CLI or losing the Gateway does not
kill the writer or release its locks. A CLI wait timeout reports the operation
ID; it does not interrupt flash. Commands must wait for all their writers to
exit, rather than launching detached background work.

After writing, the Gateway reattaches and verifies the selected device, a new
Boot ID, Recovery mode, expected version/MAC, and OTA capability. A failed
write or verification stays in operation history. Completed processes leave no
renewable reservation or token requiring manual cleanup. On Gateway restart,
interrupted writes are recorded as `outcome_unknown`, never replayed;
still-live workers remain visible as busy and keep their process-owned physical
locks.

The former maintenance lease API, CLI commands, and persisted lease table are
removed. All participating host tools must use this implementation; mixed
versions and resuming old lease workflows are not supported.

## Native IDF flash

UART and USB Serial/JTAG endpoints can run native IDF `flash` or `app-flash`
through the local Gateway. Build the application first, then submit the prepared
build directory:

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" ctl flash \
  --build-dir /path/to/app/build --endpoint /dev/ttyUSB0 \
  --idf-python /path/to/idf/python
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" ctl operation-watch OPERATION_ID
```

Use `--device DEVICE_ID` for an owned board or `app-flash` for the native
application-only target. The caller supplies the IDF environment; `--idf-path`
overrides the checkout recorded in the build. Application USB and TCP endpoints
are not accepted for native flashing.

The worker exclusively owns the serial endpoint during the native tool run.
After a successful write, Gateway reopens the console, starts capture, performs
one run reset, and resumes Iris discovery. The result records
`evidence.write_completed` separately from the connection state, so a successful
write does not become a failed flash merely because the new application does not
reconnect. A Gateway interruption leaves an unknown outcome and never replays a
write. Use `ctl operation-reconcile OPERATION_ID` to append current connection
evidence without another reset or write.

Application CDC0 carries text logs and printable control records. CDC1 carries
bulk data. Stock monitor needs no Iris extension; release Gateway's console
ownership before attaching monitor. Flash/reset behavior follows the hardware
interface and the application's bootloader configuration.

## Select USB Serial/JTAG

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web \
  --usb-serial-jtag /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_...
```

Automatic USB Serial/JTAG probing is intentionally disabled because its fixed
descriptor does not identify the running firmware. Use the explicit option
above or opt in with `--discover-usb-serial-jtag`. Stop the Gateway before
flashing or monitoring through the same endpoint.

## Connect raw TCP explicitly

The device application must first create its network interface. Then select its
TCP endpoint in the Gateway/Workbench. Start with the
[`tcp_wifi`](../examples/tcp_wifi/README.md) or
[`tcp_pairing`](../examples/tcp_pairing/README.md) example.

For firmware advertising `usb_pairing`, connect its application USB control and
data interfaces, then choose **通过 USB 配对** in the connection dialog, or run:

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" ctl pair <device-id>
```

Pairing reads the credential over the bound binary USB data interface. It is
never returned in HTTP responses or copied to console logs, audit, or exports.
The local Gateway saves a private per-device credential file (0700 directory,
0600 file on POSIX), shared by project Gateways on this host. Future TCP
connections use that credential; control and data links still authenticate
independently. UART and USB Serial/JTAG cannot perform this USB pairing step.

Older firmware supports manual tokens: enter one in the discovered TCP row or
manual connection form. A successful project connection remembers it; a failed
connection cannot replace a saved credential. Use **忘记配对** or
`ctl forget-pairing <device-id>` to remove the host record. This does not revoke
the device key or close an existing connection. Explicit command-line or
environment tokens remain independent of the saved record.

TCP requires working device networking and reachable control/data ports. It
does not provide ROM recovery or hardware JTAG. Pairing authenticates the
connection; raw TCP is not encrypted. Missing or rejected credentials and
unreachable data ports are reported separately in the connection dialog.

## Select UART and reset explicitly

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web \
  --uart /dev/serial/by-id/<adapter> --uart-baudrate 115200
```

Match the product's `CONFIG_ESP_CONSOLE_UART_BAUDRATE` (for example 74880 on
ESP32-C2 with a 26 MHz crystal). UART and Serial/JTAG support RPC, jobs, input,
and bounded screenshots; continuous media, files, and firmware require data.
Gateway opens and reconnects without resetting. Its hardware-reset command/API
starts capture before applying DTR/RTS or Serial/JTAG run/ROM sequences. Raw
bytes before `HELLO` retain capture offsets and an unknown boot identity; later
association does not relabel old bytes as belonging to a new boot.

# Device operations and Gateway lifecycle

This guide covers shared Gateway sessions, automatic device selection, TCP
pairing, device takeover, firmware updates (`app-update`, `system-update`,
`flash`, `app-flash`, `run-app`), Vibe Mode test helpers, and live diagnostics.

For base firmware recovery via ROM Download Mode, see
[Base firmware recovery](recovery.md). For CMake and native build setup, see
[Application integration](application-integration.md).

## Shared Gateway lifecycle

Local Gateways are shared per-project services. Device commands start or reuse
their project Gateway and hold a renewable client lease for their duration:

- Every `python mosaico.py iris run --project <application>` holds an
  independent foreground client, even when the Gateway is already running.
  Pressing Ctrl-C releases only that client.
- The printed URL opens the Web Workbench, whose event stream also retains a
  client lease.
- CLI clients renew every 5 seconds and expire after 20 seconds without renewal.
  With no clients and no active work, the Gateway exits after **10 idle
  seconds** (client expiry is separate from the subsequent idle countdown).
  There is no stop command, and the Web Workbench cannot wake an exited Gateway.
- `iris status` passively inspects the selected project (clients, keepalive
  reasons, idle countdown). `iris status --all` reads the shared same-user
  registry and probes live local Gateways across workspaces. Neither starts a
  Gateway, prepares a host runtime, or acquires a client lease. With `--json`,
  an absent Gateway returns `{"running": false, "session": null}`; orphaned
  ownership is reported separately. `--all` and `--project` are mutually
  exclusive.
- 0.2 Gateways require API major 2 and shared-lifetime support. Ownership
  databases and private state are isolated from 0.1; stop old Gateways through
  their original tools before migrating (see the
  [0.2 migration guide](migration-0.2.md)). External `--gateway-profile`
  sessions keep their externally managed lifetimes and only select devices
  already connected to that Gateway.

## Device selection and TCP pairing

`iris list` and `iris status` never open unclaimed devices. Device commands that
omit `--device-id` and `--endpoint` select automatically in this order:

1. The sole connected device.
2. The sole existing ownership (waiting for that identity if offline).
3. The sole available USB device from live enumeration.
4. The sole live mDNS device with a saved pairing credential.

Multiple candidates report a selection error. Unpaired TCP/mDNS endpoints,
cached history, ROM interfaces, and USB Serial/JTAG interfaces are never
automatic candidates. Explicit targets never fall back to another device, and
reservations held by other sessions are never automatically reclaimed.

- `iris run` attempts automatic connection once at startup, but remains running
  without a device or if selection fails. It does not automatically re-claim a
  released device.
- In a shared session, `iris claim` can omit the target; `iris release` selects
  the sole owned device, even when offline. Multiple verified transports for the
  same device count as one device.
- Reboots retain current ownership; a new project session does not inherit old
  connection history. Same-user SQLite records and OS locks coordinate ownership
  without a global service.

Pair a current Vibe Mode device once over application USB, then connect over TCP
without copying a 64-character token:

```sh
python mosaico.py iris pair --endpoint usb:location=<location>
python mosaico.py iris claim --device-id <device-id> --endpoint tcp:<address>:19772
python mosaico.py iris forget-pairing --device-id <device-id>
```

The Web Workbench provides the same USB pairing and forget actions. Credentials
are stored privately on this host by verified Device ID, survive Gateway
restarts, and are shared across projects. Older firmware can still use
`--pairing-token-file` (saved only after a successful connection). Forgetting
affects future lookups only, not active connections or explicit token files.

Current Vibe Mode firmware permits network-status RPC `0x1202/2` and
`iris run-app` over an authenticated TCP control session. Wi-Fi provisioning
and self-update controls remain restricted to USB. TCP firmware transfer also
requires the separate data link (port 19773 by default).

## Device takeover

Device handoff is initiated only by the receiving project using
`iris takeover start`, which requires an explicit `--device-id` or `--endpoint`:

```sh
python mosaico.py iris takeover start --project projects/my_app --endpoint /dev/ttyACM0
python mosaico.py iris takeover start --project projects/my_app --device-id <DEVICE_ID> --force --timeout 120
```

- By default, takeover requires an idle device. `--force` stops admission of new
  work, cancels queued operations, waits for active writes to finish, then stops
  mirrors and cooperatively cancels background jobs.
- A timeout keeps the original owner and never kills an active write. A log
  monitor or `iris run` client alone never blocks handoff.
- Save the reported `--takeover-id` when querying or retrying an interrupted
  request:

```sh
python mosaico.py iris takeover status --project projects/my_app --takeover-id <ID>
python mosaico.py iris takeover resume --project projects/my_app --takeover-id <ID>
```

- `status` is passive and never starts a Gateway.
- `resume` continues identity validation in the original receiving session; if
  no reservation was created, retry `start` with the original `--takeover-id`.
- `abort` runs in the original owning project and never rolls back a completed
  takeover or reclaims an accepting live receiver.
- `reconcile` is available to a participant project only after both original
  sessions have exited and physical locks are free.

## Updating and flashing devices

| Situation | Command | Transport / Notes |
| --- | --- | --- |
| Code-only app update (identical partition table) | `iris app-update` | High-speed USB or TCP data link |
| New app, partition layout change, or updated resources | `iris system-update` | High-speed USB or TCP data link |
| Local native IDF build/flash with Gateway resume | `iris flash` / `iris app-flash` | UART / USB Serial/JTAG; adds `--run-app` option |
| Retry installed app from Vibe Mode | `iris run-app` | UART, local link, or paired TCP |
| Blank board, missing/incompatible Vibe Mode, or third-party firmware | [`recover`](recovery.md) | ROM Download Mode |

### Application and system updates

- `iris app-update` updates only the application OTA partition and rejects
  partition-table mismatches with `partition_layout_mismatch`, reporting both
  table hashes and a `system-update` command. It never rewrites a project's
  layout or silently expands OTA write scope.
- `iris system-update` builds and submits the workspace's atomic application,
  partition table, and declared resource bundle by default; pass `--skip-build`
  or `--bundle PATH` to reuse artifacts. Bundles are inspected before device
  admission (recording offsets, sizes, and hashes).
- When only a control link is connected, local System Update waits up to 5
  seconds for its data link to complete its identity handshake before
  submission; a missing data link or changed Boot ID aborts preparation with a
  diagnostic.
- Built normal applications must declare product role, board, layout, and
  Recovery ABI in effective `build/config/sdkconfig.json` (including reused
  artifacts). Both update paths require Gateway capability
  `update-acceptance/v1` and validate the final role and product contract after
  a healthy boot and image identity check.

### UART maintenance and running the installed app

Vibe Mode builds with UART maintenance support retain USB High-Speed and can
retry the installed application without a screen or application USB cable:

```sh
python mosaico.py iris run-app --endpoint /dev/ttyUSB0 --baudrate 115200
python mosaico.py iris app-flash --endpoint /dev/ttyUSB0 --baudrate 115200 --run-app
```

- Vibe Mode defaults to UART0, TX GPIO58 / RX GPIO59 at 115200 baud; both
  firmware images and the host must use matching pins and baud rate.
- `--run-app` also works with `iris flash` and is opt-in (normal native flashing
  keeps its existing behavior). If the application is already running after
  flashing, no extra restart is sent. Otherwise, the CLI invokes Vibe product
  RPC `0x1202/8` to verify/select `ota_0`, reset crash-loop quarantine, and
  restart, then verifies the same device's new Boot ID and selected ELF SHA
  through Iris. Timeouts or a return to Vibe Mode never trigger an automatic
  retry; applications without Iris cannot provide this verification.
- Using UART control requires updating the retained Vibe Mode image with UART
  support first; an application's UART configuration cannot enable it in an older
  Vibe Mode image.
- The UART control entry does not carry bulk updates: native UART flashing uses
  ROM Download Mode, while USB CDC1 and TCP retain Iris bulk transfer support.

### Vibe Mode test helpers

| Command | Preconditions and behavior |
| --- | --- |
| `iris test enter-recovery` | Asks a reachable application to boot retained Vibe Mode without building or flashing, then waits for the same Device ID with a new Boot ID (30s default `--timeout`; use `--device-id` if multiple devices are connected). If already in Vibe Mode, returns current status. |
| `iris test recovery-wifi` | Requires Vibe Mode over USB; submits SSID and password and waits for Wi-Fi connectivity. |

> [!TIP]
> Bridge push-based downloads and `iris test bridge-code` have been removed.
> Use the six-digit application ID on the device download page to pull Ideas.

## Diagnostics and live evidence

- `iris device-status --json`: acquires the project's device if needed and
  verifies Device ID, Boot ID, and `stale=false`. Add `--inventory` to include
  live bootloader and partition-table hashes (rejects evidence if the device
  reboots during the read).
- `iris screenshot device.png --json`: saves the device image directly with
  image metadata, operation ID, and verified device/boot identity (fails if a
  reboot occurs during capture). Inspect the saved image itself rather than a
  screenshot of the Web Workbench.
- `iris logs`: retains history and follows new logs by default (pass
  `--snapshot` for retained logs only).
- `iris memory`: reads internal RAM, SPIRAM, and task stack high-water marks
  (pass `--follow` for continuous sampling).
- `iris crash` / `iris rpc` / `iris restart`: inspect retained crash evidence,
  invoke raw application RPCs, or restart and verify a new Boot ID.
- `iris operation-status <operation-id> --json` and
  `iris operation-reconcile <operation-id>`: inspect an existing Gateway
  operation without replaying it or acquiring a device (`operation-status`
  preserves failed or unknown outcomes in `operation.status`).
- JSON responses include both numeric Boot IDs and exact `boot_id_text` strings
  so 64-bit identities remain lossless for JavaScript consumers.

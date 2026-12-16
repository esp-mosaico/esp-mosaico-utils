# ESP-Iris

Reusable ESP-IDF device link, Python Developer Gateway, and React Web Workbench
for structured logging, RPC/jobs, media/files, diagnostics, and firmware updates
(API major 2, protocol version 2).

## Documentation

| Document | Scope |
| --- | --- |
| [Component guide](components/esp_iris/README.md) | Installation, transport selection, minimal firmware startup, and launcher usage |
| [Architecture overview](docs/esp-iris-architecture.md) | Runtime boundaries, console/data links, write paths, operations, and storage |
| [Gateway and Workbench guide](components/esp_iris/tools/README.md) | Requirements, Gateway setup, authentication, Workbench pages, and tests |
| [Connecting devices](components/esp_iris/docs/gateway-connections.md) | mDNS, USB, Serial/JTAG, TCP pairing, UART/reset, ROM ops, and native IDF flash |
| [Compatibility and integration](components/esp_iris/docs/compatibility.md) | Validated SDK/target matrix, dependency profiles, and version boundaries |
| [Wire protocol specification](components/esp_iris/protocol/spec.md) | Frame format, handshake, and service contracts |
| [0.1 to 0.2 migration](components/esp_iris/protocol/migration-0.2.md) | Breaking protocol, API, and state migration checklist |
| [Examples](components/esp_iris/examples/README.md) | Standalone ESP-IDF examples for transports, RPC, OTA, and crash recovery |

## Quick check

From `ESP-Iris/components/esp_iris/tools`:

```sh
python3 -m pytest -q --ignore=tests/e2e
```

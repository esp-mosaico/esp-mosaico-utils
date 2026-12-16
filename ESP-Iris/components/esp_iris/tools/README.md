# ESP-Iris Developer Gateway and Web Workbench

The Developer Gateway is the PC-side fleet hub for ESP-Iris. It supervises
multiple USB and TCP device endpoints concurrently, identifies devices by
stable `device_id`, exposes REST/WebSocket APIs, stores durable engineering
records, and serves the React Web Workbench. The `ctl` command-line client and
external agents use the same API concurrently with the Workbench.

Each physical device has one Gateway owner, with independently bound control
and data sessions. One Gateway can own many devices. Every Workbench, CLI follow
command, or external agent WebSocket receives an independent event stream.
Device-changing operations are serialized per device; observers do not compete
for events. The Gateway is source-distributed with the ESP-IDF component rather
than installed as a standalone Python package.

## Documentation

| Document | Scope |
| --- | --- |
| [Connecting devices](../docs/gateway-connections.md) | mDNS, USB, Serial/JTAG, TCP pairing, UART/reset, Workbench console, ROM operations, and native IDF flash |
| [File API and CLI reference](../docs/gateway-cli-api.md) | File volume HTTP endpoints, `ctl` commands, OTA validation modes, signed/unsigned System Update bundles, tokens, and profiles |
| [Runtime, storage, and troubleshooting](../docs/gateway-storage-troubleshooting.md) | `.gateway/` layout, relocation/schema upgrades, retention policies, and troubleshooting |
| [Public host integration](../docs/host-integration.md) | `iris_gateway.client`, project sessions, device handoff (`takeover`), and background evidence exports |
| [Compatibility and integration](../docs/compatibility.md) | Supported SDK/target matrix, dependency profiles, and version boundaries |
| [ESP-Iris component guide](../README.md) | Component installation, transport selection, and firmware startup |
| [Wire protocol specification](../protocol/spec.md) | Frame format, handshake, and service contracts |

## Requirements

- Python 3.10 or newer
- Linux, macOS, or Windows; real-board validation currently focuses on Linux
- Node.js and npm when rebuilding the Workbench from source
- Exclusive console access while Gateway is attached; stock monitor works independently

Set one path for the commands in this guide:

```bash
# From the esp-mosaico-utils repository root
ESP_IRIS_COMPONENT_DIR=ESP-Iris/components/esp_iris

# Component Manager installation
# ESP_IRIS_COMPONENT_DIR=managed_components/espressif__esp_iris
```

PowerShell users can set `$env:ESP_IRIS_COMPONENT_DIR` and use `python` when it
is the Python 3 launcher.

## Install the Gateway

Create an isolated environment and install the runtime dependencies:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r "$ESP_IRIS_COMPONENT_DIR/tools/requirements.lock"
```

`requirements.lock` is shared across supported Python 3.10+ releases via PEP 508
markers. This Gateway interpreter is independent of the interpreter used by
ESP-IDF.

The component includes a prebuilt Workbench in `tools/frontend/dist`, which
the Gateway serves directly without Node.js or npm. To rebuild after changing
frontend source or its dependency lock:

```bash
cd "$ESP_IRIS_COMPONENT_DIR/tools/frontend"
npm ci
npm run build
cd -
```

Commit the regenerated `dist` files together with frontend source changes. CI
rebuilds from `package-lock.json` and verifies that the committed distribution
matches. The Gateway displays a fallback page when `dist/index.html` is absent.

## Evaluate without hardware

Demo mode creates virtual normal and recovery devices to exercise logs,
RPC/jobs, screen/input, media, OTA, restart, disconnect, crash evidence, and
the file browser:

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web --demo
```

Open `http://127.0.0.1:8443/`. To connect real USB, Serial/JTAG, TCP, or UART
devices, see [Connecting devices](../docs/gateway-connections.md).

## Access and authentication

Loopback clients are authentication-free by default. Use
`--require-local-auth` to exercise the login flow locally:

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web --require-local-auth
```

A new Gateway initializes the developer password to `espressif`. Override that
first-run value with `ESP_IRIS_DEVELOPER_PASSWORD` or `--password-file`, then
change it from System Settings. Do not expose the default password outside an
isolated development environment.

To serve a trusted development LAN explicitly:

```bash
python "$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py" web \
  --listen 0.0.0.0 --port 8443
```

Plain HTTP does not protect passwords, Agent Tokens, logs, media, or commands.
Enable `--tls` for a generated local certificate, or provide `--tls-cert` and
`--tls-key`. The Gateway prints the generated certificate SHA-256 fingerprint.
Do not rely on `X-Forwarded-For` to turn a remote client into a loopback client;
the Gateway authorizes the actual TCP peer.

## Workbench pages

| Page | Purpose |
| --- | --- |
| Overview | Device identity, connection, firmware, health, and current status |
| Logs | Live and retained device logs |
| Workspace | RPC, console, screen/input, media, firmware, OTA, and restart actions |
| Files | Product-registered logical volumes, paginated directories, streamed upload/download, rename, mkdir, and safe delete |
| Operations | Durable long-running operation state and progress |
| Records | Sessions, evidence, artifacts, and retained history |
| Settings | Access mode, credentials, tokens, TLS, and system configuration |

The interactive OpenAPI view is available at `/docs`; the machine-readable
contract is `/v2/openapi.json`; metrics are exposed at `/v2/metrics`.

## Development and tests

From the `ESP-Iris/` directory:

```bash
python3 -m pip install -r components/esp_iris/tools/requirements-dev.txt
cd components/esp_iris/tools
python3 -m ruff check iris_gateway tests
python3 -m pytest

cd frontend
npm ci
npm run test:unit
npm run build
```

Firmware examples are under [`../examples`](../examples/README.md). Build them
from the `ESP-Iris/` directory with paths such as:

```bash
idf.py -C components/esp_iris/examples/minimal -B build-ci-tcp build
idf.py -C components/esp_iris/examples/rpc_jobs -B build-ci build
```

See the [component README](../README.md) and [wire protocol](../protocol/spec.md)
for the device-side integration contract.

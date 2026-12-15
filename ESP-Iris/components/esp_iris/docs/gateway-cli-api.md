# Gateway File API and CLI reference

This guide documents the Gateway File API endpoints, the `esp_iris.py ctl`
command-line client, OTA validation modes, signed/unsigned System Update
bundles, Agent Tokens, and remote Gateway profiles. For installation and
authentication setup, see the [Gateway guide](../tools/README.md).

## File API

The file endpoints address only product-registered logical volumes:

| Method and path | Behavior |
| --- | --- |
| `GET /v2/devices/{id}/files/volumes` | Volume capabilities and transfer limits |
| `GET /v2/devices/{id}/files` | Paginated directory list |
| `GET /v2/devices/{id}/files/stat` | File or directory metadata and opaque ETag |
| `GET /v2/devices/{id}/file` | Stream download, including HTTP Range |
| `PUT /v2/devices/{id}/file` | Stream create or atomic replacement |
| `POST /v2/devices/{id}/directories` | Create one directory |
| `POST /v2/devices/{id}/file-rename` | Same-volume rename without overwrite |
| `DELETE /v2/devices/{id}/file` | Delete a file or empty directory |

Upload requires `Content-Length` and is limited to 32 MiB by the Gateway. Use
`overwrite=true` with `If-Match` for replacement. The Gateway forwards request
chunks directly to the device, records only path/size/hash/result metadata,
and serializes every mutation with other writes to that device. Agent Tokens
need `files.read`, `files.write`, or `files.delete` as appropriate; new tokens
default to `files.read`.

## Command-line client

The `ctl` client talks to the same Gateway API as the Workbench. It can run at
the same time as one or more Workbench and agent clients:

```bash
IRIS="$ESP_IRIS_COMPONENT_DIR/tools/esp_iris.py"

python "$IRIS" ctl devices
python "$IRIS" ctl status DEVICE_ID
python "$IRIS" ctl logs --device DEVICE_ID --follow
python "$IRIS" ctl rpc DEVICE_ID system.info --params '{}'
python "$IRIS" ctl jobs DEVICE_ID JOB_ID
python "$IRIS" ctl cancel DEVICE_ID JOB_ID
python "$IRIS" ctl screenshot DEVICE_ID device.png
python "$IRIS" ctl mirror DEVICE_ID start --fps 5
python "$IRIS" ctl mirror DEVICE_ID stop
python "$IRIS" ctl restart DEVICE_ID
python "$IRIS" ctl firmware-add build/app.bin
python "$IRIS" ctl ota DEVICE_ID build/app.bin
python "$IRIS" ctl ota DEVICE_ID build/app.bin --validation-mode version
python "$IRIS" ctl system-update DEVICE_ID release.irisfw --wait
python "$IRIS" ctl operation-status OPERATION_ID
python "$IRIS" ctl operation-watch OPERATION_ID
python "$IRIS" ctl mode observe
```

### OTA validation mode

OTA validates the firmware identity again after the device reconnects. The
default `elf_sha256` mode compares the ELF SHA-256 embedded in the uploaded BIN
with the running device's reported firmware SHA-256. Use
`--validation-mode version` only for compatibility with workflows that must
compare the project version string instead. The Workbench OTA dialog and the
REST request field `validation_mode` expose the same choice; supported values
are `elf_sha256` and `version`.

### System Update bundles

System Update supports signed and explicitly unsigned bundles. For an unsigned
development bundle, omit the manifest `signature` object and all key options:

```bash
python "$IRIS" bundle build manifest-template.json \
  --component-root build/system-update \
  --output release.irisfw
python "$IRIS" bundle inspect release.irisfw
python "$IRIS" web
```

For a signed deployment, start the Gateway with a pinned ECDSA P-256 trust key.
The private signing key is used only by the offline bundle command and is never
passed to the Gateway or device:

```bash
python "$IRIS" bundle build manifest-template.json \
  --component-root build/system-update \
  --signing-key /private/release-signing-key.pem \
  --signing-key-password-file /private/release-signing-key.password \
  --output release.irisfw
python "$IRIS" bundle inspect release.irisfw \
  --trust-key release-public-key.pem
python "$IRIS" web --system-update-trust-key release-public-key.pem
```

The Gateway archives the exact `.irisfw`, preserves a valid coredump before
recovery entry, verifies the source layout through device inventory, streams
the components in manifest order, and accepts success only after a new healthy
boot reports matching application, bootloader, partition-table, and operation
identities. When a trust key is configured, unsigned bundles are rejected.
Without a trust key, signed bundles are rejected and only explicitly unsigned
bundles are accepted.

Encrypted signing keys are supported through the optional password-file flag;
the password is never accepted as a command-line value. Keep the private key
and its password outside the Gateway host in the release-signing environment.

The bundle builder pads the partition-table image to its full 4 KiB sector.
When a bootloader is present it must be accompanied by the target partition
table, and the builder pads it with `0xff` through the byte before that table.
The product inventory provider must hash those same logical protected ranges;
on products with Flash encryption it is responsible for choosing the matching
plaintext/readback semantics. Normal firmware exposes only read-only inventory,
while recovery additionally registers the product write backend.

### Authentication tokens and profiles

Use `ctl --json` for stable machine-readable output. A remote Gateway or local
Gateway started with `--require-local-auth` requires a login or named Agent
Token. Pass Agent Tokens through a protected file rather than a command-line
argument:

```bash
export ESP_IRIS_AGENT_TOKEN_FILE=/private/path/agent.token
python "$IRIS" ctl --json devices
```

Profiles store the Gateway URL, browser-style session, optional CA path, and
optional certificate fingerprint. Configure a profile with:

```bash
python "$IRIS" ctl --profile lab-a \
  --url https://192.0.2.10:8443 --ca gateway.crt profile --make-default
```

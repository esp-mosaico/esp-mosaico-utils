# Public host integration

Use `iris_gateway.client` (API major 1) for local project coordination, passive
registry snapshots, and terminal operation evidence. Its standard-library-only
API owns state layout and schema checks. Consumer products must not import
`link`, `ownership`, or `store` internals. See
[Compatibility and integration](compatibility.md#public-host-integration) for
compatibility, source fingerprints, shared lifecycle, and product Recovery
preconditions.

## Project session lifecycle

When launched with project session options, discovery is passive, acquisition
is explicit, and only the current owner reconnects a device. Local `/v2/project`
APIs report ownership and perform reserved, idempotent device transfers. Shared
project Gateways use independent client leases: CLI clients renew while their
command runs, each foreground client retains its own client, and each Web
Workbench event connection retains a client. With no clients and no active work,
the service shuts down after 10 idle seconds.

An explicit acquisition by another project can hand off an idle owner's device
during that grace period without waiting for process shutdown. The owner checks
its client leases and work again before reserving the transfer; active clients,
writes, RPCs, jobs, and streams prevent automatic handoff. HTTP status queries
do not retain clients, and there is no stop endpoint. The owner-pipe lifecycle
is available for a directly supervised process. Each project keeps separate
records; API/capability compatibility governs reuse, while exact source matching
is optional. Standalone `esp_iris.py web` commands retain their automatic
connection behavior and do not participate in project ownership coordination.

## Receiver-initiated device handoff

`/v2/project/acquire` automatically requests an idle handoff from a live local
owner supporting `idle-device-handoff/v1`. It preserves the selected endpoint
in the durable reservation and validates Device ID there before completing.
Previously verified endpoint identities are selection hints; they never replace
the receiving `HELLO`. Failed validation retains the reservation and takeover ID
for inspection or resume. Active owners and orphaned claims are not stolen.

Explicitly selecting another known endpoint of an owned device first checks
for active work and stops the previous supervisors. On firmware advertising
`SESSION_REOPEN`, an authenticated `NEW_SESSION` returns the old console to
negotiation; leaving its new `HELLO` unanswered lets the firmware's bounded claim
expire even when UART or Serial/JTAG does not detect host port closure. No reset
or wire change is required. Firmware without that capability still needs its
transport to report disconnect before a different control interface can bind.

Raw console capture can outlive an Iris session. Two unanswered clock probes
without other protocol traffic invalidate an idle console binding while keeping
its reader open. A verified new Boot ID retires the previous boot's bindings and
fails outstanding requests; queued mutations never carry into a new binding.

`POST /v2/project/takeovers` runs on the receiving project Gateway. Select
exactly one `device_id` or `endpoint`; optionally pass a UUID `takeover_id`,
`force`, and `timeout` (default 120 seconds, maximum 3600). It resolves the
current live local owner and asks that owner to use the existing reserved
transfer and validated acceptance protocol. An unowned device uses
`/v2/project/acquire` instead.

Without `force`, a busy device returns its operation, mirror, and Job reasons.
With `force`, the owner closes admission only for this device, cancels queued
work, lets executing writes finish, stops all mirror channels, and waits for
cooperative Job cancellation. Browser log streams and client keepalives do not
block handoff. A drain timeout retains ownership and reopens admission; already
stopped work is not restarted, and a writer is never killed. Transfers use
per-device control locks, so unrelated devices can continue and receivers can
accept incoming work while coordinating an outbound request. Peer failures
preserve the takeover ID; query its durable state before retrying with the same
ID.

The public record routes are `GET /v2/project/takeovers/{takeover_id}` and
`POST /v2/project/takeovers/{takeover_id}/{resume|abort|reconcile}`. Responses
contain a `takeover` record with `takeover_id`. `resume` runs in the original
receiver, `abort` in the original owner; completed takeovers cannot be rolled
back. `reconcile` requires both original sessions to have exited and a
participant project to prove all physical locks are free.

The receiving request retains its Gateway until validation finishes. It calls
`/v2/project/handoff/prepare` on the owner, which validates the receiver and its
pairing setup before releasing any endpoint. The receiver then validates the
reserved identity locally. This peer endpoint is an implementation detail;
there is no owner-initiated public transfer API, callback accept API, or legacy
route alias. The durable registry transaction still uses the internal transfer
schema and retains reservations across interrupted HTTP requests.

## Background evidence exports

`POST /v2/export` returns HTTP 202 with a job ID, `status_url`, and
`download_url`. Poll `GET /v2/exports/{job_id}` (or list `/v2/exports`), then
stream the completed ZIP from its download URL. Workbench Settings provides
range fields, progress, cancellation, download, and deletion. Downloads stream
directly to the browser instead of buffering a ZIP in browser memory.

Clients that previously downloaded the `POST` response as a ZIP must adopt the
job/poll/download sequence. Detect `background-export/v1` in `/v2/health`
when selecting this behavior; deploy Gateway and its bundled Workbench together.
The synchronous offline Python export API remains available as described below.

The optional JSON body accepts `device_id`, `operation_id`, inclusive
`since_ns` and `until_ns`, and `retain` (default false). The project is the
current Gateway's storage root. Operation scope includes its durable evidence
plus that device's logs within the operation interval. Device exports omit
project-wide audit entries that cannot be attributed to the device. A manifest
records the effective scope, event watermark, and pruning boundary;
`history-gaps.jsonl` and gap events explain missing history. `events.jsonl`
contains resolved device/capture identity and replaces duplicate raw gzip files
and segment databases in the bundle. Credentials, tokens, and the internal state
database are never packaged.

One export runs at a time, with default limits of 1 GiB for snapshot plus ZIP
and input bytes, 2 GiB for all exports, 32 retained jobs, 4096 files, and 300
seconds. `web --export-policy policy.json` saves overrides as `exports.policy` in
Gateway state and `/v2/health` reports the limits and job counts. The policy
accepts `job_bytes`, `total_bytes`, `jobs`, `ttl_seconds`, and `timeout_seconds`.
Ordinary downloads expire after one hour; `retain: true` keeps a bundle until
explicitly deleted and still counts toward quotas.
`POST /v2/exports/{job_id}/cancel` cancels work, while
`DELETE /v2/exports/{job_id}` removes a terminal job. Failed or cancelled jobs
remove partial data; startup marks interrupted jobs and removes abandoned
snapshots. A disconnected download can be retried before expiry. ZIP and member
SHA-256 checksums support validation after download.

Snapshots cover committed history at their recorded watermark; event ingress
continues while an export is accepted. Snapshots briefly seal and hard-link
closed segments on the same filesystem, then back up a SQLite read snapshot and
release it before packing. Retention can continue deleting original segment
names while the export reads its bounded snapshot. The filesystem must support
hard links; an unsupported filesystem produces a failed job with its OS error.
Explicit synchronous Python `store.export_zip(target)` remains available for
offline callers, using the same bounded streaming writer; such caller-owned
archives are outside HTTP job expiry.

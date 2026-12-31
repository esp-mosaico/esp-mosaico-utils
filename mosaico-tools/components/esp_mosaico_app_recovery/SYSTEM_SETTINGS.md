# Device preferences across Ideas

Use the public include `mosaico_system_settings.h`. Wi-Fi, UI language,
volume, brightness, display timeout and haptic preference belong to the
device. A running Idea can display its own controls. Never write raw system
keys or cache these values in application storage. Read on each launch.

| API | Use |
| --- | --- |
| `mosaico_system_wifi_read` | Complete pair or error. Wipe the snapshot after use. |
| `mosaico_system_language_read` | English 1 or Simplified Chinese 2. |
| `mosaico_system_pref_read`, `mosaico_system_pref_set` | Typed preferences only. Use an in-memory fallback on missing values. |
| `mosaico_system_apply` | Confirm on the device. For network edits, first connect in RAM and obtain an IP. Supply the actual associated SSID. Optional callback commits app data after the system changes. |
| `mosaico_system_wifi_forget` | Explicitly confirm the current SSID. Remove the matching active and remembered entries, preserving unrelated networks and application keys. |
| `mosaico_system_tz_read`, `mosaico_system_tz_set` | Shared POSIX TZ string in `shared/tz` (`< 64` bytes, e.g. `CST-8`, `UTC0`, `EST5EDT,M3.2.0,M11.1.0`); apply with `setenv("TZ", tz, 1); tzset()`. IANA names without offsets (such as `Asia/Shanghai`) are rejected. |

Reads and edits must be serialized by one application worker. Do not call from
render callbacks, interrupt context or Wi-Fi event handlers. Volume uses
`vibe_prefs/volume` (u32 0–100, fallback 50). Brightness steps are 20–100 by
20. Timeout is 0, 60, 120, 300 or 600 seconds. Legacy 180 reads as 120.
Haptics is 0 or 1. Save only deliberate user changes. Missing settings do not
authorize writes. On older firmware without the matching API use Vibe Mode.

The caller owns confirmation, ensuring connectivity, traffic protection and
runtime application. Service keys stay in the app's storage. Do not pass them
as shared fields. Never publish an old app network without user approval.
NVS does not make several keys or partitions one atomic transaction. This
adapter rolls back ordinary failures and removes the SSID before changing a
password. Treat interrupted operations and rollback errors as uncertain.
Re-read actual values before retrying. Device reset and network removal are
separate from revoking external service access.

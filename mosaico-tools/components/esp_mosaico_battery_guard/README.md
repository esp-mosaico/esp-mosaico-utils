# ESP-Mosaico battery guard

Register this component in EXTRA_COMPONENT_DIRS and add
`esp_mosaico_battery_guard` to the device component's PRIV_REQUIRES.
Call `mosaico_battery_start(NULL)` once after board bus setup. Check the
result. The monitor owns its read-only I²C handle until reboot and shares
the BSP bus and BQ27220 profile. Leave the bus and gauge initialized.
Use `mosaico_battery_snapshot()` in the UI task instead of polling the
gauge again. No rendering engine, private firmware or settings store is needed.

| Snapshot | Device UI |
| --- | --- |
| NORMAL | Hide notices. A negative percent means unavailable. |
| WARNING | Show SOC and a charge prompt for five seconds, once per discharge cycle below or at 20%. |
| DRAINING | At or below 5%, pause input, wake the display and finish writes. |
| COUNTDOWN | Keep the modal visible and show the remaining seconds. |
| OFF_REQUESTED | Power switch asserted. Keep the app quiescent. |
| OFF_FAILED | Keep work paused and request external power until recovery. |

The worker waits 500 ms between samples. It requires valid voltage, SOC
and battery presence. USB data, positive charging current and a full cell
without discharge veto shutdown. Bridge one ambiguous sample after confirmed
supply. Zero current alone is common at idle and does not indicate a charger.
A small positive current vetoes cutoff even if the discharge bit lags.
Connecting power, invalid readings or recovery above 5% cancel the countdown.
After three seconds it stops a running ESP-Iris service when linked, then
holds the write barrier until the **next**
complete observation. Current is read last and USB checked immediately
afterward. Software cannot detect an insertion after the last observation.
USB transport teardown can prevent new enumeration, so a charge-only
connection must be detected by the gauge. Restart previously running Iris
on cancellation. A failed drain or power request stays latched without repeated GPIO writes. On recovery,
release any asserted switch before resuming the application. Keep this worker running during display dimming.
Deep sleep needs its own wake and power strategy.

Wrap **each persistent operation** (including rollback, flush and close)
in `mosaico_battery_write_begin()` and `mosaico_battery_write_end()`. Defer
or reject writes if begin returns false. Never wait while retaining a lease.
For async saves, audio or camera work, pass prepare/resume callbacks to
start. Signal the owner to stop accepting work, return false while draining,
and return true when idle. Callbacks must be bounded, thread safe and
idempotent. A stuck writer delays power-off. The supplied templates use
USB and route firmware updates through Vibe Mode. Integrations with their
own OTA or file services must also reserve those writers.

The guard is software policy. Test cable insertion, the switch and battery
behavior on the target PCB separately from host tests.

## Host previews

The portable view header owns the same messages and input policy for Host
and firmware. Set `MOSAICO_BATTERY_PREVIEW=zh:cycle` or `en:cycle` before
launching a native template preview. This shows 20% for five seconds,
counts down at 5%, then simulates charging before cutoff. For stable
screens use `warning`, `critical` or `failed` after the language prefix.
No battery state is injected into device firmware.

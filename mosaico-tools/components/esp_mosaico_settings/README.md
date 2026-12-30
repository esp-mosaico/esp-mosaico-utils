# Application settings

Optional header-only C11 API, also usable from C++. Add the component directory
to the project's component search path and declare `esp_mosaico_settings` as a
dependency. The core has no radio, display or transport dependency.

- Use `mosaico_field_t` for a stable field ID, byte limit, sensitivity and
  application validator. Never include secrets in field descriptions or outputs.
- Stage edits in a private candidate. Call `mosaico_edit_valid` for each field
  against current presence under the same lock used to serialize the commit.
  KEEP accepts no replacement data. CLEAR requires its own confirmation.
- Check the target and confirm on the device. For combined network edits the
  network owner must try the candidate and get an IP before committing. On
  failure restore the previous connection. Do not store a copy of system Wi-Fi.
- Call `mosaico_settings_commit` with application callbacks. The caller owns
  serialization, buffer cleanup and retries. Store one versioned profile with
  the appropriate protection. The optional `mosaico_settings_nvs.h` helper
  writes one blob to an application namespace in default NVS. It requires
  `nvs_flash` and does not provide encryption, isolation or schema migration.
- Invalidate cached service clients when changing credentials. Activation can
  fail after persistence. Inspect the returned status before retrying. A
  successful save does not imply remote authorization. Keep paid services off
  until the user explicitly requests them.

For a standalone host example see [weather settings](../../examples/settings_weather/main.c).
Build from the Tools root with
`cc -std=c11 -Icomponents/esp_mosaico_settings/include examples/settings_weather/main.c -o /tmp/weather-settings`.

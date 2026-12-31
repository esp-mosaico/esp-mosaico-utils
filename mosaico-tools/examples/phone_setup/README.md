# Trusted LAN phone setup

Start with a connected station and an explicit setup action. This example pairs
the shared bilingual phone page with a single pending service key edit. It does
not start Wi-Fi, authenticate HTTP pages, or contact a provider.

## New applications

For a new Hello-derived GSP application, from the selected Vibe checkout run
`python mosaico.py project init daily_line --phone-setup`. This includes a
dedicated connection worker, Setup control, trusted LAN consent, local QR
canvas and a separate on-device save/remove decision. Reuse the generated
component instead of following the manual port instructions below. See
`components/app_phone/README.md` in the generated app. This opt-in starter
does not register the remote screen mirror. The ordinary starter is unchanged.

Run the generated navigation scenario with the selected Utils
`tools/check_app.py --project projects/daily_line --scenario projects/daily_line/phone_check.json`
from Vibe, prefixing the script path with `submodule/esp-mosaico-utils/mosaico-tools/`.
The host deliberately has no live device QR. Check the phone protocol separately below.

## Offline exercise

From mosaico-tools on Linux, use Python 3.10+, cryptography, CMake 3.17+, a
C++17 compiler and Node 18+. No IDF, Internet connection or real key is needed.

```sh
python3 examples/phone_setup/demo.py --self-test
```

For an interactive rehearsal install libqrencode and run
`python3 examples/phone_setup/demo.py --trusted-lan YOUR_LOCAL_IPV4` on a
trusted private Wi-Fi network. Use the computer's specific LAN address.
Scan the temporary QR directly from the terminal, enter only **demo-1234**,
send, then approve with y on the computer within 120 seconds. Do not record
or share the live QR. The host deliberately stores only a configured flag in
memory. The self-test uses loopback, the browser sealing bundle and the same
C++ enrollment state machine. If the host denies loopback sockets, it checks the same encrypted messages in
memory and reports HTTP as unverified. It cannot verify a phone camera or an ESP build.

## Connect an application

Use the selected Utils checkout. Add its components/esp_mosaico_settings
and components/esp_mosaico_settings_web to EXTRA_COMPONENT_DIRS alongside
the existing battery guard. Copy profile.js, enrollment.hpp and device.hpp to
the application's networking component. Use a unique app-private NVS namespace
in device.hpp. Require esp_mosaico_settings_web, esp_mosaico_battery_guard,
esp_hw_support, esp_timer, nvs_flash and mbedtls. After idf_component_register:

```cmake
if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    idf_component_get_property(web_dir esp_mosaico_settings_web COMPONENT_DIR)
    include("${web_dir}/page.cmake")
    mosaico_setup_page(${COMPONENT_LIB} "${CMAKE_CURRENT_LIST_DIR}/profile.js" lan_page)
endif()
```

In the C++ network worker include device.hpp and declare
`extern const char page[] asm("_binary_lan_page_start");`.
After NVS and Wi-Fi initialization, on an explicit device action:

1. Call `phone_setup::open(page, ip, suffix, qr)` with the active STA's four
   IPv4 octets, a visible 16-bit device suffix and a 112-byte char array.
   Render the returned URL locally as a QR and show the matching Mosaico-XXXX
   identity. Never send it to a QR service, logs, diagnostics or screenshots.
   Decline setup off a trusted network. Use a separate direct setup flow if
   isolated. Do not fall back to an unprotected LAN form.
2. Poll `pending()` and `active()` on the owner. Hide and zero the QR when
   pending. Show save/replace or remove without the key. On a physical
   decision call `decide(reviewed_edit, approve)` for that same session.
   Discard queued decisions on exit. Never authorize from a phone request.
   Re-read the private value after success before refreshing the client.
   A failed commit requires checking actual state. Do not erase the partition.
3. Keep polling for the five-second receipt window. On expiry, cancellation,
   address change or shutdown, remove the QR, wipe the buffer and call
   `close()`. Retry failed shutdown before opening another session. Never
   block the render thread on HTTPD or NVS. Use a fresh session for each edit.

The example uses printable non-space ASCII service tokens, 1–256 bytes.
Adapt validation on both ends. Removing the local token does not revoke
provider access. App-private NVS does not imply encryption at rest. Verify
storage protection, authenticated page delivery and provider policy before
using real secrets. Remove rehearsal text in a product profile.

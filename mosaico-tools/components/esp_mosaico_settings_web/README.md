# Optional phone setup

Add both settings components to the project search path. This C++ adapter
uses ESP-IDF HTTPD. It does not start on boot or claim USB. The application
owns its board UI, business rules, storage and the only Wi-Fi worker.

1. From that worker only, borrow an idle, initialized STA for one session.
   `mosaico_web::SoftAp` in `SoftAp_shared.hpp` is the optional reference
   adapter for the default ESP-IDF AP interface and 192.168.4.1. It pauses
   STA, creates a fresh WPA2 password and permits one client. Do not use
   it alongside a product AP manager. Poll DNS during the session and call
   `restore()` on every exit including startup failure. On failure keep the
   same instance and retry the pending step before another hotspot session.
   Bound retries and surface persistent failures. Success means the STA radio
   and its power policy are restored. Reconnect and verify IP separately.
2. Create a `SessionWindow` with 16 random bytes encoded as 32 lowercase
   hexadecimal digits and monotonic microseconds. Serialize ticket access.
   Start a `Portal` with a page, ticket getter and request callback. The getter
   returns an empty string when expired. Check `accepts` again before staging.
   Keep the instance alive until httpd_stop. Cancel on exit, network change
   or timeout. Purge pending secrets and QR buffers. Protect screenshots.
3. Use the standard page below for a new phone form. Keep the low-level
   template path for custom clients that already own their markup.
4. Require explicit device confirmation. The default LAN adapter only allows
   explicitly listed non-sensitive commands up to 8 bytes. Hotspot bodies
   and authenticated LAN plaintexts default to 512 UTF-8 bytes and may be
   configured via `Portal::max_body_bytes` (and `maxBytes` in `mosaicoSetup`)
   up to 4096 bytes for structured text or JSON profiles (never file or media
   uploads; summarize multi-item changes on the 480x480 confirmation screen).
   This reference uses HTTP and cannot authenticate the page or
   replace end-to-end protection. Use only in trusted environments. Never
   log tickets, passwords or application secrets. Use a dedicated enrollment
   design for certificates and private keys.

## Standard phone page

Include this component's `page.cmake` after registering the consuming component.
Keep the application profile under source control as public code. Never put a
live credential, device identifier, session value or default secret in it.

```cmake
if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    include("${settings_web_dir}/page.cmake")
    mosaico_setup_page(${COMPONENT_LIB} "${CMAKE_CURRENT_LIST_DIR}/../setup/profile.js" lan_page)
endif()
```

The generated symbol is `_binary_lan_page_start`. Pass the embedded page to
`Portal`. This includes the protected LAN browser bundle. Set up the matching
server-side `LanKey` and allowlist as described below. The component supplies
the bilingual title, connection mode, device ID, app card, optional Wi-Fi and
system language controls, privacy notice, confirmation and result polling.

```js
mosaicoSetup({
  name: ['天气', 'Weather'],
  fields: [
    {id: 'city', label: ['城市', 'City'], trim: true},
    {id: 'weather_token', label: ['令牌', 'Token'], sensitive: true,
     validate: value => new TextEncoder().encode(value).length <= 64,
     error: ['令牌过长', 'Token too long']}
  ],
  encode: ({values}) => JSON.stringify(values)
});
```

- The profile is trusted JavaScript compiled into the page. Text accepts a
  string or a pair ordered Simplified Chinese, English. Use distinct lowercase
  field IDs, beginning with a letter, and avoid IDs used by the page.
  Optional `title`, `hint`, `privacy`, `details`, `placeholder` and `replace`
  describe the app or its inputs. Explain storage protection and service costs.
- Set `wifi: true` and/or `language: true` only for supported system controls.
  The encoder receives `{values, present, ssid, password, language}`. An empty
  SSID or `keep` language preserves that setting. For a specified SSID an
  empty password means an open network. Encode the command expected by your
  firmware, up to `maxBytes` (default 512, at most 4096 UTF-8 bytes, matching
  `Portal::max_body_bytes`). Validate again on device. The example
  assumes a matching JSON handler, which the component does not install.
- Reply to `status` with `empty` or `present` for the app form as a whole.
  Return `Mosaico-XXXX` (four uppercase hex digits) for `identity`. Wi-Fi
  support adds `wifi-state` (configured/missing) and `networks` (one SSID
  per line with trailing newline). Never return stored secrets.
- Optional `remove: {prompt, detail, body}` enables a separately confirmed
  removal when configured. Keep removal independent of other edits.
  Reply `pending` until physical confirmation. Results are `saved`, `updated`,
  `removed`, `joining` or `failed`. The profile may supply `updated` and
  `removed` messages. A network change still needs a final result on device.
- Use CMake 3.17+ to generate the identical offline page for host testing.
  Serve it with a simulated session. Use synthetic test inputs only.

```sh
cmake -DPROFILE=/path/to/profile.js -DOUTPUT=/tmp/setup.html -P /path/to/esp_mosaico_settings_web/page.cmake
```

For a fully custom HTML template, `mosaico_settings_page(target input symbol)`
still expands `@MOSAICO_SETTINGS_CSS@` and `@MOSAICO_SETTINGS_JS@`.
`mosaicoFields(parent, fields)` creates controls and `mosaicoSession()` consumes
the URL fragment. Opt in to protected LAN requests explicitly for custom pages.

## Automatic routing

Use `choose_route(Mode::Auto, has_sta_ip)` from `mosaico_setup_route.hpp` at
session start. Prefer the existing STA when it has an address. For isolation,
offer a device-side direct connection action. Cancel the old ticket, stop
the listener and start a new session with a new QR before accepting edits.
Do not drop a working network on a timer or on a remote request. A missing
address alone must not launch a portal outside a user-requested setup flow.
Keep a single form for both routes if protected LAN submission is enabled.
Limit hotspot fallback to offline devices and failed LAN access.

## Optional protected submission on trusted LANs

- For custom HTML only, opt in with `mosaico_settings_page(target input symbol SEALED_LAN)` and
  place `@MOSAICO_LAN_JS@` inside the script before calling
  `mosaicoSession(MosaicoLan.seal)` on LAN. Keep `mosaicoSession()` for AP.
- Generate a separate `LanKey` per session, pass its address as the final
  Portal field, and supply an explicit `allow_lan` command allowlist. Keep
  the key alive until the server stops. The LAN QR fragment is
  `#<ticket>.<key>` with two independently generated 16-byte hex values.
  Never expose it via GET, diagnostics, screenshots or external QR services.
- The browser sends a fresh 12-byte nonce and AES-128-GCM ciphertext with
  a 16-byte tag. The ticket header is additional authenticated data. Reject
  plaintext and invalid packets before parsing. Stage at most one change and
  require physical confirmation before committing. Discard on expiry or exit.
- This protects request bodies from passive observers. The page and responses
  are still HTTP. An active attacker can replace the page. Require trusted
  networks, avoid sensitive responses and use authenticated delivery for
  hostile networks. The embedded browser dependency is documented in vendor/.

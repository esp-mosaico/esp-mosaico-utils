# Phone setup enabled

Tap Setup and Continue only on trusted Wi-Fi. The worker reuses an already
connected station or connects using Vibe Mode's saved Wi-Fi (RAM configuration).
Scan the on-device code, match the Mosaico ID and send a service key.
Only a second local decision saves/replaces/removes it. Back cancels.
The session expires after two minutes. Keep the device and QR private.
HTTP does not authenticate the page. NVS isolation does not encrypt flash.

The app owns its STA when it creates one and keeps the connection for later
service use. Do not add a second network manager. Customize profile.js and
validate against the provider before deployment. Call app_phone_read_key with a PHONE_KEY_BYTES buffer on the service
worker after PHONE_SAVED or on launch. Discard cached credentials on
PHONE_REMOVED. Wipe the local copy after use. Revoke tokens at the provider separately.
No external API calls are included. This starter disables Iris screenshots to
avoid exposing a session. The PC controller exercises only the setup navigation;
run examples/phone_setup/demo.py in Utils to rehearse encrypted submission.

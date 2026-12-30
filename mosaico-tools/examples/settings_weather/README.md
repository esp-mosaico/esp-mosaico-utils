# Weather settings contract

Run the C example from the Tools directory with the compiler command in
[the core README](../../components/esp_mosaico_settings/README.md), then run
`/tmp/weather-settings`. This host consumer exercises two custom fields, an
in-memory storage adapter, busy handling, persistence failure, activation
failure and removal. It does not require ESP-IDF, an account or a device.

The optional phone preview is a template with the shared CSS and JavaScript
markers. Run `python3 examples/settings_weather/preview.py` and open the printed
file URL. Use only synthetic input. There is no HTTP service or real weather API.

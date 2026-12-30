// SPDX-License-Identifier: Apache-2.0
#include "policy.h"
#include "bsp/esp_mosaico.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#if __has_include("tusb.h")
#include "tusb.h"
#elif CONFIG_ESP_IRIS_TRANSPORT_USB
#error "The USB application profile needs TinyUSB for battery supply detection"
#endif

#if CONFIG_ESP_IRIS_ENABLE && __has_include("esp_iris.h")
#include "esp_iris.h"
#define GUARD_HAS_IRIS 1
static unsigned iris_starts_left;
#endif

#define TAG "battery_guard"
enum { PERIOD_MS = 500, I2C_TIMEOUT_MS = 100, STACK_BYTES = 6144 };
static portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
static mosaico_battery_snapshot_t latest = { .percent = -1 };
static mosaico_battery_config_t callbacks;
static unsigned writers;
static bool running, frozen;

mosaico_battery_snapshot_t mosaico_battery_snapshot(void)
{
    taskENTER_CRITICAL(&lock);
    mosaico_battery_snapshot_t result = latest;
    taskEXIT_CRITICAL(&lock);
    return result;
}

bool mosaico_battery_write_begin(void)
{
    taskENTER_CRITICAL(&lock);
    bool allowed = !frozen;
    if (allowed) writers++;
    taskEXIT_CRITICAL(&lock);
    return allowed;
}

void mosaico_battery_write_end(void)
{
    taskENTER_CRITICAL(&lock);
    configASSERT(writers);
    if (writers) writers--;
    taskEXIT_CRITICAL(&lock);
}

static bool reserve(void)
{
    if (callbacks.prepare && !callbacks.prepare(callbacks.context)) return false;
    taskENTER_CRITICAL(&lock);
    frozen = true;
    bool idle = !writers;
    taskEXIT_CRITICAL(&lock);
    return idle;
}

// Only the monitor owns this transition. Stop after the visible countdown
// so the final gauge sample is newer than any blocking Iris teardown.
static esp_err_t quiesce(void)
{
#ifdef GUARD_HAS_IRIS
    if (esp_iris_is_started()) {
        iris_starts_left = 3;
        return esp_iris_stop();
    }
#endif
    return ESP_OK;
}

// Attempt once per monitor tick, only after cancellation. Keep retries
// independent of the application's one-shot resume callback.
static void resume_iris(void)
{
#ifdef GUARD_HAS_IRIS
    if (!iris_starts_left) return;
    esp_err_t err = esp_iris_is_started() ? ESP_OK : esp_iris_start();
    if (err == ESP_OK) {
        iris_starts_left = 0;
    } else {
        --iris_starts_left;
        ESP_LOGW(TAG, "Iris resume failed: %s (%u retries left)", esp_err_to_name(err), iris_starts_left);
    }
#endif
}

static void release(void)
{
    resume_iris();
    taskENTER_CRITICAL(&lock);
    frozen = false;
    taskEXIT_CRITICAL(&lock);
    if (callbacks.resume) callbacks.resume(callbacks.context);
}

static bool usb_active(void)
{
#if __has_include("tusb.h")
    return tud_mounted() && !tud_suspended();
#else
    return false;
#endif
}

// The BSP owns the bus and gauge profile. Its legacy scalar getters cannot
// distinguish a failed SOC transaction from zero. Check each BQ27220 word.
static esp_err_t attach(i2c_master_dev_handle_t *device)
{
    esp_err_t err = bsp_battery_init();
    if (err != ESP_OK) return err;
    i2c_master_bus_handle_t bus = bsp_i2c_get_handle();
    if (!bus) return ESP_ERR_INVALID_STATE;
    const i2c_device_config_t config = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = BSP_BATTERY_I2C_ADDR,
        .scl_speed_hz = BSP_BATTERY_I2C_SPEED_HZ,
    };
    return i2c_master_bus_add_device(bus, &config, device);
}

typedef struct {
    bool bridge_supply;
} supply_tracker_t;

// Keep the last confirmed supply for one ambiguous sample, as in Vibe Mode.
// An idle cell can measure zero current. Zero alone cannot establish a cable.
static bool external_power(supply_tracker_t *tracker, uint16_t flags, int16_t ma)
{
    enum { DISCHARGING = 1 << 0, FULL = 1 << 9 };
    const bool discharge = (flags & DISCHARGING) != 0;
    const bool supply = (!discharge && ((flags & FULL) || ma > 0)) || ma > 2;
    const bool bridge = tracker->bridge_supply && !(discharge && ma < -2);
    tracker->bridge_supply = supply;
    // A small positive current with a lagging DSG bit also vetoes cutoff.
    return supply || bridge || ma > 0;
}

static esp_err_t read_gauge(i2c_master_dev_handle_t device, supply_tracker_t *tracker,
                            mosaico_battery_snapshot_t *out)
{
    // Read optional telemetry first. Nothing slow belongs between the final
    // current observation, USB check and power request.
    const uint8_t temperature = 0x06;
    uint8_t bytes[2];
    if (i2c_master_transmit_receive(device, &temperature, 1, bytes, 2, I2C_TIMEOUT_MS) == ESP_OK)
        out->temperature_dK = bytes[0] | ((uint16_t)bytes[1] << 8);

    enum { VOLTAGE, SOC, STATUS, CURRENT, WORDS };
    static const uint8_t command[WORDS] = {0x08, 0x2c, 0x0a, 0x0c};
    uint16_t word[WORDS];
    for (int i = 0; i < WORDS; ++i) {
        esp_err_t err = i2c_master_transmit_receive(device, &command[i], 1, bytes, 2, I2C_TIMEOUT_MS);
        if (err != ESP_OK) return err;
        word[i] = bytes[0] | ((uint16_t)bytes[1] << 8);
    }
    enum { PRESENT = 1 << 3 };
    if (!(word[STATUS] & PRESENT) || word[VOLTAGE] < 2500 || word[VOLTAGE] > 4500 ||
        word[SOC] > 100) return ESP_ERR_INVALID_RESPONSE;
    out->percent = word[SOC];
    out->millivolts = word[VOLTAGE];
    out->powered = external_power(tracker, word[STATUS], (int16_t)word[CURRENT]);
    return ESP_OK;
}

static void monitor(void *arg)
{
    (void)arg;
    static const battery_actions_t actions = {reserve, release, bsp_power_set_shutdown, quiesce};
    battery_policy_t state = {0};
    supply_tracker_t tracker = {0};
    i2c_master_dev_handle_t gauge = NULL;
    esp_err_t previous = ESP_OK;
    for (;;) {
        mosaico_battery_snapshot_t v = { .percent = -1 };
        esp_err_t err = gauge ? ESP_OK : attach(&gauge);
        if (err == ESP_OK) err = read_gauge(gauge, &tracker, &v);
        if (err != ESP_OK) tracker.bridge_supply = false;
        if (err != ESP_OK && err != previous)
            ESP_LOGW(TAG, "Battery unavailable: %s", esp_err_to_name(err));
        previous = err;
        v.powered |= usb_active();
        bool was_prepared = state.prepared;
        battery_step(&state, &actions, esp_timer_get_time() / 1000, &v);
        if (!was_prepared && !state.prepared) resume_iris();
        taskENTER_CRITICAL(&lock);
        mosaico_battery_snapshot_t old = latest;
        latest = v;
        taskEXIT_CRITICAL(&lock);
        if (old.phase != v.phase || old.powered != v.powered || (old.percent < 0) != (v.percent < 0))
            ESP_LOGI(TAG, "SOC=%d%% powered=%d phase=%d", v.percent, v.powered, v.phase);
        vTaskDelay(pdMS_TO_TICKS(PERIOD_MS));
    }
}

esp_err_t mosaico_battery_start(const mosaico_battery_config_t *config)
{
    taskENTER_CRITICAL(&lock);
    if (running) {
        taskEXIT_CRITICAL(&lock);
        return ESP_ERR_INVALID_STATE;
    }
    running = true;
    callbacks = config ? *config : (mosaico_battery_config_t){0};
    taskEXIT_CRITICAL(&lock);
    if (xTaskCreate(monitor, TAG, STACK_BYTES, NULL, 3, NULL) == pdPASS) return ESP_OK;
    taskENTER_CRITICAL(&lock);
    running = false;
    taskEXIT_CRITICAL(&lock);
    return ESP_ERR_NO_MEM;
}

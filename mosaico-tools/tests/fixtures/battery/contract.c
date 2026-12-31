// SPDX-License-Identifier: Apache-2.0
#include <string.h>
#include <assert.h>
#include <setjmp.h>
#include <stddef.h>
#include "mosaico_battery_guard.h"

typedef void *i2c_master_dev_handle_t;
typedef void *i2c_master_bus_handle_t;
typedef struct { int dev_addr_length, device_address, scl_speed_hz; } i2c_device_config_t;
typedef int portMUX_TYPE;
enum { I2C_ADDR_BIT_LEN_7, BSP_BATTERY_I2C_ADDR, BSP_BATTERY_I2C_SPEED_HZ, pdPASS = 1 };
#define portMUX_INITIALIZER_UNLOCKED 0
#define taskENTER_CRITICAL(l) assert(++*(l) == 1)
#define taskEXIT_CRITICAL(l) assert(--*(l) == 0)
#define configASSERT assert
#define pdMS_TO_TICKS(ms) (ms)
#define ESP_LOGW(...) ((void)0)
#define ESP_LOGI(...) ((void)0)
#define xTaskCreate(fn, name, stack, ctx, priority, out) (worker = fn, can_start)

static void (*worker)(void *);
static int can_start, fail_word, soc = 20, voltage = 3800, flags = 9, current = -50;
static int off, release_count, resumes, failure;
static int64_t now;
static bool usb, busy, insert_after_current;
static jmp_buf done;
static bool tud_mounted(void) { return usb; }
static bool tud_suspended(void) { return false; }
static int64_t esp_timer_get_time(void) { return now * 1000; }
static int bsp_battery_init(void) { return ESP_OK; }
static void *bsp_i2c_get_handle(void) { return &usb; }
static int i2c_master_bus_add_device(void *bus, const i2c_device_config_t *cfg, void **out)
{
    assert(cfg && bus);
    *out = bus;
    return ESP_OK;
}
static int i2c_master_transmit_receive(void *dev, const uint8_t *reg, int n,
                                      uint8_t *out, int len, int timeout)
{
    assert(dev && n == 1 && len == 2 && timeout > 0);
    if (*reg == fail_word) return ESP_FAIL;
    uint16_t data = *reg == 8 ? voltage : *reg == 10 ? flags : *reg == 12 ? current :
                    *reg == 44 ? soc : 2980;
    out[0] = data;
    out[1] = data >> 8;
    if (*reg == 12 && insert_after_current) {
        current = 42;
        flags = 8;
        insert_after_current = false;
    }
    return ESP_OK;
}
static int bsp_power_set_shutdown(bool value)
{
    if (value) off++;
    else release_count++;
    return failure;
}
static bool prepare(void *ctx) { return !*(bool *)ctx; }
static void resume(void *ctx) { assert(ctx == &busy); resumes++; }
static void vTaskDelay(int ms);
#define CONFIG_ESP_IRIS_ENABLE 1
static bool iris, stop_error;
static unsigned starts, stops;
static bool esp_iris_is_started(void) { return iris; }
static unsigned start_failures;
static int esp_iris_start(void)
{
    ++starts;
    if (start_failures) {
        --start_failures;
        return ESP_FAIL;
    }
    iris = true;
    return ESP_OK;
}
static int esp_iris_stop(void)
{
    ++stops;
    if (stop_error) return ESP_FAIL;
    iris = false;
    return ESP_OK;
}
#include "battery_guard.c"

static void vTaskDelay(int ms)
{
    mosaico_battery_snapshot_t v = mosaico_battery_snapshot();
    assert(ms == 500);
    char text[MOSAICO_BATTERY_TEXT_SIZE];
    mosaico_battery_text(v, true, text);
    if (now == 0) assert(strstr(text, "20%") && strstr(text, "请充电"));
    if (now == 8500) assert(strstr(text, "3 秒后关机"));
    mosaico_battery_text(v, false, text);
    if (now == 8500) assert(strstr(text, "3 s"));
    switch (now) {
    case 0: assert(v.phase == MOSAICO_BATTERY_WARNING && v.percent == 20); break;
    case 4500: assert(v.phase == MOSAICO_BATTERY_WARNING); break;
    case 5000: assert(v.phase == MOSAICO_BATTERY_NORMAL); fail_word = 44; break;
    case 5500: assert(v.percent == -1); fail_word = 0; break;
    case 6000: assert(v.phase == MOSAICO_BATTERY_NORMAL); soc = 21; break;
    case 6500: soc = 6; break;
    case 7000: assert(v.phase == MOSAICO_BATTERY_WARNING); soc = 5; busy = true; break;
    case 7500: assert(v.phase == MOSAICO_BATTERY_DRAINING); assert(mosaico_battery_write_begin()); busy = false; break;
    case 8000: assert(v.phase == MOSAICO_BATTERY_DRAINING); assert(!mosaico_battery_write_begin()); mosaico_battery_write_end(); break;
    case 8500: assert(v.seconds == 3); break;
    case 11000: assert(v.seconds == 1); usb = true; break;
    case 11500: assert(v.powered && resumes == 1 && !off); usb = false; soc = 0; break;
    case 12000: assert(v.seconds == 3); break;
    case 14500: fail_word = 44; break;
    case 15000: assert(!off && v.percent == -1 && resumes == 2); fail_word = 0; flags = 1; break;
    case 15500: assert(v.percent == -1); flags = 9; voltage = 900; break;
    case 16000: assert(v.percent == -1); voltage = 3500; soc = 256; break;
    case 16500: assert(v.percent == -1); soc = 0; current = 5; break;
    case 17000: assert(v.powered && !off); current = -20; break;
    case 17500: assert(v.seconds == 3); break;
    case 20500: assert(v.phase == MOSAICO_BATTERY_DRAINING && !off); break;
    case 21000: assert(v.phase == MOSAICO_BATTERY_OFF_REQUESTED && off == 1); usb = true; break;
    case 21500: assert(release_count == 1 && resumes == 3); usb = false; failure = ESP_FAIL; break;
    case 25500: assert(v.phase == MOSAICO_BATTERY_OFF_FAILED && off == 2 && resumes == 3);
                assert(!mosaico_battery_write_begin()); break;
    case 26500: assert(off == 2 && resumes == 3); soc = 6; starts = 0; start_failures = 1; break;
    case 27000: assert(resumes == 4 && v.phase == MOSAICO_BATTERY_NORMAL);
                assert(!iris && starts == 1);
                assert(mosaico_battery_write_begin()); mosaico_battery_write_end(); break;
    case 27500: assert(iris && starts == 2 && resumes == 4); break;
    case 28000: assert(starts == 2 && resumes == 4); soc = 5; break;
    case 31500: assert(!iris); starts = 0; start_failures = 10; usb = true; break;
    case 34000: assert(!iris && starts == 3 && resumes == 5 && !frozen); longjmp(done, 1);
    }
    now += ms;
}

static void check_supply(void)
{
    supply_tracker_t track = {0};
    assert(external_power(&track, 8 | (1 << 9), 0));
    assert(external_power(&track, 9, -1)); // bridge once
    assert(!external_power(&track, 9, -1));
    assert(external_power(&track, 8, 15));
    assert(!external_power(&track, 9, -3));
    assert(external_power(&track, 9, 1)); // lagging status
    assert(!external_power(&track, 8, -50));
    assert(!external_power(&track, 9, 0));
}

static void check_sequence(int percent, bool insert, bool fail_stop)
{
    battery_policy_t state = {0};
    supply_tracker_t tracker = {0};
    const battery_actions_t actions = {reserve, release, bsp_power_set_shutdown, quiesce};
    unsigned warnings = 0;
    bool visible = false;
    iris = true;
    stop_error = fail_stop;
    starts = stops = 0;
    soc = percent;
    flags = 9;
    off = 0;
    for (int ms = 0; ms <= 10000; ms += 500) {
        if (!insert || ms <= 3000) current = ms % 1500 == 1000 ? 0 : -50;
        insert_after_current = insert && ms == 3000;
        mosaico_battery_snapshot_t v = {.percent = -1};
        assert(read_gauge(&usb, &tracker, &v) == ESP_OK);
        battery_step(&state, &actions, ms, &v);
        bool showing = v.phase == MOSAICO_BATTERY_WARNING;
        if (showing && !visible) ++warnings;
        visible = showing;
    }
    assert(warnings == (percent == 15 ? 1u : 0u));
    assert(off == (percent == 5 && !insert && !fail_stop ? 1 : 0));
    assert(stops == (percent == 5 ? 1u : 0u));
    if (fail_stop) assert(state.failed && frozen);
    mosaico_battery_snapshot_t recovered = {.powered = true};
    battery_step(&state, &actions, 10500, &recovered);
    assert(!frozen && iris && starts == (fail_stop ? 0 : stops));
}

int main(void)
{
    check_supply();
    check_sequence(15, false, false);
    check_sequence(5, false, false);
    check_sequence(5, false, true);
    check_sequence(5, true, false);
    off = release_count = 0;
    current = -50;
    flags = 9;
    soc = 20;
    const mosaico_battery_config_t config = {prepare, resume, &busy};
    assert(mosaico_battery_snapshot().percent == -1);
    assert(mosaico_battery_start(NULL) == ESP_ERR_NO_MEM);
    can_start = 1;
    assert(mosaico_battery_start(&config) == ESP_OK);
    assert(mosaico_battery_start(NULL) == ESP_ERR_INVALID_STATE);
    if (!setjmp(done)) worker(NULL);
    return 0;
}

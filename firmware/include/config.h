// Hardware pin map, timing and default thresholds.
// Credentials live in secrets.h (generated from .env, git-ignored).
#pragma once
#include <Arduino.h>

// ---------------------------------------------------------------- pins
constexpr uint8_t PIN_FLOW_SENSOR = 27;  // YF-S201 signal (interrupt, falling edge)
constexpr uint8_t PIN_RELAY       = 26;  // HIGH = relay energised = valve CLOSED
constexpr uint8_t PIN_BUZZER      = 25;
constexpr uint8_t PIN_LED_GREEN   = 18;  // idle
constexpr uint8_t PIN_LED_YELLOW  = 19;  // water in use
constexpr uint8_t PIN_LED_RED     = 23;  // alarm (blinks)
constexpr uint8_t PIN_BUTTON      = 14;  // to GND, internal pull-up
constexpr uint8_t PIN_I2C_SDA     = 21;
constexpr uint8_t PIN_I2C_SCL     = 22;
constexpr uint8_t LCD_I2C_ADDR    = 0x27;

// ---------------------------------------------------------------- sensor
constexpr float PULSES_PER_LITRE  = 450.0f;  // YF-S201: F(Hz) = 7.5 * Q(L/min)
constexpr float PULSE_HZ_PER_LPM  = 7.5f;
constexpr float MAX_PLAUSIBLE_LPM = 60.0f;   // YF-S201 range is 1-30 L/min; above this = sensor fault

// ---------------------------------------------------------------- timing
constexpr uint32_t SAMPLE_PERIOD_MS     = 1000;   // flow computed once per second
constexpr uint32_t NO_FLOW_GRACE_S      = 3;      // seconds of zero flow that end a "usage event"
constexpr uint32_t VALVE_FAIL_S         = 5;      // flow while the valve is closed for this long = valve failure
constexpr uint32_t VALVE_PULSE_S        = 1;      // retry: relay released (valve open) this long, then closed again
constexpr uint32_t VALVE_CHECK_S        = 6;      // retry: watch the flow this long after each attempt
constexpr uint32_t VALVE_RETRY_MAX      = 3;      // attempts before the valve is declared stuck
constexpr uint32_t VALVE_RECOVER_S      = 3;      // seconds without flow that end a valve fault
constexpr uint32_t VALVE_RETRY_AGAIN_S  = 300;    // while stuck: try again (and alert again) this often
constexpr uint32_t DISPLAY_PERIOD_MS    = 500;
constexpr uint32_t PERSIST_PERIOD_MS    = 60000;  // save totals to flash at most once a minute
constexpr uint32_t WATCHDOG_TIMEOUT_MS  = 10000;
constexpr uint32_t BUTTON_DEBOUNCE_MS   = 40;
constexpr uint32_t BUTTON_LONG_PRESS_MS = 2000;   // long press = mute buzzer

// ---------------------------------------------------------------- network
constexpr uint32_t MQTT_KEEPALIVE_S       = 15;   // broker publishes the Last Will ~1.5x after this
constexpr uint32_t MQTT_RECONNECT_MS      = 2000;
constexpr size_t   OFFLINE_TELEMETRY_SLOTS = 300; // ~10 min of telemetry at 2 s
constexpr size_t   OFFLINE_ALERT_SLOTS     = 16;
constexpr size_t   FLUSH_PER_LOOP          = 10;  // buffered messages re-sent per loop() pass
constexpr const char *NTP_SERVER = "pool.ntp.org";
constexpr const char *TZ_INFO    = "<+03>-3";     // POSIX TZ for UTC+3 (Jordan). Palestine: "EET-2EEST,M3.5.5/0,M10.5.5/1"

// ---------------------------------------------------------------- default thresholds
// Demo-friendly values; real deployment would use e.g. contLimitS = 1800 (30 min).
// All of them can be changed at runtime from the dashboard (retained MQTT "config" topic).
constexpr float    DEFAULT_MAX_FLOW_LPM   = 20.0f;  // burst-pipe threshold
constexpr uint32_t DEFAULT_BURST_TIME_S   = 10;
constexpr float    DEFAULT_LEAK_MIN_LPM   = 0.2f;   // anything above this counts as "water moving"
constexpr uint32_t DEFAULT_CONT_LIMIT_S   = 60;     // continuous flow longer than this = leak
constexpr float    DEFAULT_MAX_EVENT_L    = 100.0f; // one uninterrupted usage above this = leak
constexpr uint32_t DEFAULT_TELEMETRY_S    = 2;

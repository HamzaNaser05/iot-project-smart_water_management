/*
 * Smart Water Management - ESP32 edge node
 * Hamza Nasser, Osaid Motawi - IoT course project (Dr. Moamin Abu Ghazaleh)
 *
 * Perception : YF-S201 flow sensor (pulses), relay + shut-off valve, buzzer, LEDs, LCD, button
 * Edge       : flow / volume computation, leak state machine, automatic shut-off,
 *              offline buffering, NVS persistence, watchdog
 * Network    : Wi-Fi -> MQTT (private Mosquitto via the Wokwi gateway)
 *
 * Module map
 *   flow_sensor   pulse counting ISR -> L/min, litres
 *   leak_detector IDLE / IN_USE / ALARM state machine + leak rules
 *   valve_guard   checks that the closed valve stops the water; frees or reports a stuck valve
 *   actuators     valve relay, LEDs, buzzer
 *   display       16x2 LCD
 *   button        debounced short/long press
 *   mqtt_link     Wi-Fi, MQTT, NTP, offline ring buffers
 *   storage       NVS (meter total, thresholds, alarm/valve state)
 */
#include <Arduino.h>
#include <ArduinoJson.h>
#include <WiFi.h>
#include <esp_task_wdt.h>

#include "actuators.h"
#include "button.h"
#include "config.h"
#include "display.h"
#include "flow_sensor.h"
#include "leak_detector.h"
#include "mqtt_link.h"
#include "storage.h"
#include "valve_guard.h"

static FlowSensor flowSensor;
static LeakDetector detector;
static ValveGuard valveGuard;
static Actuators actuators;
static Display display;
static Button button;
static MqttLink net;  // ("link" would clash with POSIX link())

static uint32_t telemetrySeq = 0;
static uint32_t alertSeq = 0;
static uint32_t samplesSinceTelemetry = 0;
static uint32_t lastPersistMs = 0;
static double lastSavedTotal = 0;
static SystemState lastState = SystemState::IDLE;
static bool lastValveOpen = true;
static ValveFault lastFault = ValveFault::NONE;
static storage::SafetyState savedSafety;
static bool forceTelemetry = false;

// ------------------------------------------------------------------ helpers

static void sendTelemetry() {
  TelemetryRecord t{};
  t.seq = ++telemetrySeq;
  t.ts = net.epochNow();
  t.uptimeS = millis() / 1000;
  t.flowLpm = flowSensor.flowLpm();
  t.totalL = flowSensor.totalLitres();
  t.eventL = detector.eventLitres();
  t.state = detector.state();
  t.valveOpen = actuators.valveOpen();
  t.valveFault = valveGuard.fault();
  t.rssi = WiFi.status() == WL_CONNECTED ? WiFi.RSSI() : 0;
  net.sendTelemetry(t);
  Serial.printf("[DATA] #%lu flow=%.2f L/min total=%.2f L event=%.2f L state=%s valve=%s fault=%s %s\n",
                (unsigned long)t.seq, t.flowLpm, t.totalL, t.eventL, stateName(t.state),
                t.valveOpen ? "open" : "closed", faultName(t.valveFault), net.online() ? "" : "(buffered)");
}

static void raiseAlert(AlertRecord a) {
  a.seq = ++alertSeq;
  a.ts = net.epochNow();
  a.uptimeS = millis() / 1000;
  Serial.printf("[ALERT] %s flow=%.2f L/min duration=%lus event=%.2f L action=%s\n", alertName(a.type), a.flowLpm,
                (unsigned long)a.durationS, a.eventL, a.action ? a.action : "NONE");
  net.sendAlert(a);
}

// Remember alarm + valve position in flash (written only when they change)
static void persistSafety() {
  storage::SafetyState s;
  s.alarm = detector.state() == SystemState::ALARM;
  s.valveClosed = !actuators.valveOpen();
  if (s.alarm == savedSafety.alarm && s.valveClosed == savedSafety.valveClosed) return;
  storage::saveSafety(s);
  savedSafety = s;
}

// Leave the alarm state: valve open again, buzzer off, log who did it.
static void clearAlarm(const char *source) {
  if (detector.state() == SystemState::ALARM) {
    AlertRecord a{};
    a.type = AlertType::ALARM_CLEARED;
    strlcpy(a.source, source, sizeof a.source);
    raiseAlert(a);
  }
  detector.reset();
  actuators.setAlarm(false);
  actuators.setValve(true);
  forceTelemetry = true;
}

// ------------------------------------------------------------------ downlink

static void ack(const char *cmd, const char *result, const char *id = "") {
  net.sendAck(cmd, result, id, detector.state(), actuators.valveOpen());
  Serial.printf("[CMD] %s -> %s\n", cmd, result);
}

static void handleCommand(const char *payload) {
  JsonDocument doc;
  if (deserializeJson(doc, payload)) return ack("parse", "invalid_json");
  char id[24];
  strlcpy(id, doc["id"] | "", sizeof id);

  if (doc["valve"].is<const char *>()) {
    const char *v = doc["valve"];
    if (strcmp(v, "close") == 0) {
      actuators.setValve(false);
      ack("valve", "closed", id);
    } else if (strcmp(v, "open") == 0) {
      if (detector.state() == SystemState::ALARM) clearAlarm("remote");
      else actuators.setValve(true);
      ack("valve", "opened", id);
    } else {
      ack("valve", "invalid_value", id);
    }
  }
  if (doc["reset"] | false) {
    clearAlarm("remote");
    ack("reset", "done", id);
  }
  if (doc["mute"] | false) {
    actuators.mute();
    ack("mute", "done", id);
  }
  if (doc["ping"] | false) ack("ping", "pong", id);
  forceTelemetry = true;
}

static void handleConfig(const char *payload) {
  JsonDocument doc;
  if (deserializeJson(doc, payload)) return ack("config", "invalid_json");

  Thresholds t = detector.thresholds();
  t.maxFlowLpm = doc["maxFlow"] | t.maxFlowLpm;
  t.burstTimeS = doc["burstTimeS"] | t.burstTimeS;
  t.leakMinLpm = doc["leakMinFlow"] | t.leakMinLpm;
  t.contLimitS = doc["contLimitS"] | t.contLimitS;
  t.maxEventL = doc["maxEventL"] | t.maxEventL;
  t.telemetryS = doc["telemetryS"] | t.telemetryS;

  bool valid = t.maxFlowLpm >= 1 && t.maxFlowLpm <= MAX_PLAUSIBLE_LPM && t.burstTimeS >= 1 && t.burstTimeS <= 600 &&
               t.leakMinLpm >= 0.05f && t.leakMinLpm <= 5 && t.contLimitS >= 10 && t.contLimitS <= 86400 &&
               t.maxEventL >= 1 && t.maxEventL <= 10000 && t.telemetryS >= 1 && t.telemetryS <= 60;
  if (!valid) return ack("config", "rejected_out_of_range");

  detector.setThresholds(t);
  storage::saveThresholds(t);
  Serial.printf("[CFG] maxFlow=%.1f burst=%lus leakMin=%.2f cont=%lus maxEvent=%.0fL telemetry=%lus\n", t.maxFlowLpm,
                (unsigned long)t.burstTimeS, t.leakMinLpm, (unsigned long)t.contLimitS, t.maxEventL,
                (unsigned long)t.telemetryS);
  ack("config", "applied");
}

// ------------------------------------------------------------------ setup / loop

void setup() {
  Serial.begin(115200);
  Serial.printf("\n=== Smart Water Management node (reset reason %d) ===\n", (int)esp_reset_reason());

  storage::begin();
  savedSafety = storage::loadSafety();
  actuators.begin(!(savedSafety.alarm || savedSafety.valveClosed));  // first: never reopen on a leak
  lastValveOpen = actuators.valveOpen();
  if (savedSafety.alarm) {
    detector.latchAlarm();
    actuators.setAlarm(true);
    Serial.println("[BOOT] alarm was active before the reboot: valve stays closed until it is reset");
  }
  display.begin();
  display.splash("Smart Water Mgmt", "starting...");
  button.begin(PIN_BUTTON);

  detector.setThresholds(storage::loadThresholds());
  lastSavedTotal = storage::loadTotal();
  flowSensor.begin(PIN_FLOW_SENSOR, lastSavedTotal);
  Serial.printf("[BOOT] meter total restored: %.2f L\n", lastSavedTotal);

  net.begin();

  // Task watchdog: if loop() ever hangs for 10 s the chip reboots
  esp_task_wdt_config_t wdt = {};
  wdt.timeout_ms = WATCHDOG_TIMEOUT_MS;
  wdt.trigger_panic = true;
  if (esp_task_wdt_reconfigure(&wdt) != ESP_OK) esp_task_wdt_init(&wdt);
  esp_task_wdt_add(nullptr);
}

void loop() {
  esp_task_wdt_reset();
  net.loop();

  // Downlink messages queued by the MQTT task
  InboundMessage msg;
  while (net.nextInbound(msg)) {
    if (MqttLink::isCommandTopic(msg.topic)) handleCommand(msg.payload);
    else if (MqttLink::isConfigTopic(msg.topic)) handleConfig(msg.payload);
  }

  // Local button: short = reset alarm / toggle valve, long = mute buzzer
  switch (button.update()) {
    case ButtonEvent::SHORT_PRESS:
      if (detector.state() == SystemState::ALARM) clearAlarm("button");
      else actuators.setValve(!actuators.valveOpen());
      forceTelemetry = true;
      break;
    case ButtonEvent::LONG_PRESS:
      actuators.mute();
      break;
    default:
      break;
  }

  // Once per second: new flow sample -> leak rules -> telemetry
  if (flowSensor.update()) {
    AlertRecord alert;
    if (detector.evaluate(flowSensor.flowLpm(), flowSensor.litresLastSample(), actuators.valveOpen(), alert)) {
      if (alert.closeValve) {
        actuators.setValve(false);  // automatic shut-off, works offline
        actuators.setAlarm(true);
      }
      raiseAlert(alert);
    }

    // Does the closed valve really stop the water? If not: alarm, try to free it, then ask for help
    if (valveGuard.tick(flowSensor.flowLpm(), detector.thresholds().leakMinLpm, !actuators.valveOpen(), alert)) {
      alert.eventL = detector.eventLitres();
      if (alert.type != AlertType::FLOW_STOPPED) {
        detector.latchAlarm();
        actuators.setAlarm(true);  // sounds again even if it was muted
      }
      raiseAlert(alert);
    }
    actuators.releaseRelay(valveGuard.relayReleased());

    bool changed = detector.state() != lastState || actuators.valveOpen() != lastValveOpen ||
                   valveGuard.fault() != lastFault;
    lastState = detector.state();
    lastValveOpen = actuators.valveOpen();
    lastFault = valveGuard.fault();
    if (changed || forceTelemetry || ++samplesSinceTelemetry >= detector.thresholds().telemetryS) {
      sendTelemetry();
      samplesSinceTelemetry = 0;
      forceTelemetry = false;
    }

    // Persist the meter so a power cut does not lose the total
    if (millis() - lastPersistMs >= PERSIST_PERIOD_MS && flowSensor.totalLitres() != lastSavedTotal) {
      storage::saveTotal(flowSensor.totalLitres());
      lastSavedTotal = flowSensor.totalLitres();
      lastPersistMs = millis();
    }
  }

  persistSafety();
  actuators.showState(detector.state());
  actuators.loop();
  display.show(flowSensor.flowLpm(), flowSensor.totalLitres(), actuators.valveOpen(), detector.state(),
               valveGuard.fault(), net.online());
}

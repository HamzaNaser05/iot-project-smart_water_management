// Data types shared between the firmware modules.
#pragma once
#include <Arduino.h>
#include "config.h"

enum class SystemState : uint8_t { IDLE, IN_USE, ALARM };

enum class AlertType : uint8_t {
  BURST,            // flow above maxFlow for burstTimeS
  CONTINUOUS_FLOW,  // water never stopped for contLimitS
  EXCESS_VOLUME,    // one usage event above maxEventL
  VALVE_FAILURE,    // valve commanded closed but water still flows: retrying
  VALVE_STUCK,      // every retry failed: the main valve must be closed by hand
  FLOW_STOPPED,     // the water stopped again after a valve fault
  SENSOR_FAULT,     // physically impossible reading
  ALARM_CLEARED,    // informational: alarm reset by user
};

// Result of checking that the closed valve really stops the water (see valve_guard.h)
enum class ValveFault : uint8_t { NONE, RETRYING, STUCK };

const char *faultName(ValveFault f);
const char *stateName(SystemState s);
const char *alertName(AlertType t);

// Runtime-tunable thresholds (defaults in config.h, updated via MQTT "config")
struct Thresholds {
  float maxFlowLpm = DEFAULT_MAX_FLOW_LPM;
  uint32_t burstTimeS = DEFAULT_BURST_TIME_S;
  float leakMinLpm = DEFAULT_LEAK_MIN_LPM;
  uint32_t contLimitS = DEFAULT_CONT_LIMIT_S;
  float maxEventL = DEFAULT_MAX_EVENT_L;
  uint32_t telemetryS = DEFAULT_TELEMETRY_S;
};

// One telemetry sample (kept small: up to 300 are buffered while offline)
struct TelemetryRecord {
  uint32_t seq;
  uint32_t ts;       // epoch seconds, 0 if NTP time not yet known
  uint32_t uptimeS;
  float flowLpm;
  float totalL;
  float eventL;      // litres in the current uninterrupted usage event
  SystemState state;
  bool valveOpen;    // commanded position
  ValveFault valveFault;
  int8_t rssi;
};

struct AlertRecord {
  uint32_t seq;
  uint32_t ts;
  uint32_t uptimeS;
  AlertType type;
  float flowLpm;
  uint32_t durationS;
  float eventL;
  bool closeValve;     // the edge decided to shut the valve
  const char *action;  // string literal: what the device did / what the user must do
  char source[12];     // for ALARM_CLEARED: "button" / "remote"
};

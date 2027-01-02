// Edge leak detection: a small state machine evaluated once per second.
//
//   IDLE --(water moving)--> IN_USE --(no flow for NO_FLOW_GRACE_S)--> IDLE
//     \___________________________|
//                  | any leak rule fires
//                  v
//                ALARM (valve closed, sticky) --(reset: button / dashboard)--> IDLE
//
// It runs on the device so protection keeps working with no network.
#pragma once
#include "app_types.h"

class LeakDetector {
 public:
  void setThresholds(const Thresholds &t) { th_ = t; }
  const Thresholds &thresholds() const { return th_; }

  // Feed one sample. Returns true and fills `alert` when a new alert must be raised.
  bool evaluate(float flowLpm, float litres, bool valveOpen, AlertRecord &alert);

  // Enter the alarm state for a reason found elsewhere (valve fault, alarm restored after a reboot)
  void latchAlarm() { state_ = SystemState::ALARM; }

  // User acknowledged the alarm (button or dashboard)
  void reset();

  SystemState state() const { return state_; }
  float eventLitres() const { return eventActive_ ? eventL_ : 0.0f; }
  uint32_t eventSeconds() const { return eventActive_ ? eventS_ : 0; }

 private:
  void raise(AlertType type, float flow, uint32_t duration, bool closeValve, AlertRecord &a);

  Thresholds th_;
  SystemState state_ = SystemState::IDLE;
  bool eventActive_ = false;
  uint32_t eventS_ = 0;           // seconds since water started moving
  float eventL_ = 0;              // litres since water started moving
  uint32_t zeroRunS_ = 0;         // consecutive seconds without flow
  uint32_t burstRunS_ = 0;        // consecutive seconds above maxFlow
  bool sensorFaultReported_ = false;
};

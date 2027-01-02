#include "leak_detector.h"

void LeakDetector::raise(AlertType type, float flow, uint32_t duration, bool closeValve, AlertRecord &a) {
  memset(&a, 0, sizeof a);
  a.type = type;
  a.flowLpm = flow;
  a.durationS = duration;
  a.eventL = eventL_;
  a.closeValve = closeValve;
  a.action = closeValve ? "VALVE_CLOSED" : "NONE";
  if (closeValve) state_ = SystemState::ALARM;
}

bool LeakDetector::evaluate(float flow, float litres, bool valveOpen, AlertRecord &alert) {
  const bool moving = flow >= th_.leakMinLpm;

  // ---- sensor plausibility (reported once until it recovers)
  if (flow > MAX_PLAUSIBLE_LPM) {
    if (!sensorFaultReported_) {
      sensorFaultReported_ = true;
      raise(AlertType::SENSOR_FAULT, flow, 0, false, alert);
      return true;
    }
    return false;  // ignore impossible samples for the leak rules
  }
  sensorFaultReported_ = false;

  // ---- usage-event tracking (an "event" = water moving without a real pause)
  zeroRunS_ = moving ? 0 : zeroRunS_ + 1;
  if (moving && !eventActive_) {
    eventActive_ = true;
    eventS_ = 0;
    eventL_ = 0;
  }
  if (eventActive_) {
    eventS_++;
    eventL_ += litres;
    if (zeroRunS_ >= NO_FLOW_GRACE_S) eventActive_ = false;  // short pauses don't end an event
  }
  burstRunS_ = (flow > th_.maxFlowLpm) ? burstRunS_ + 1 : 0;

  // ---- leak rules (only while not already in alarm and the valve is open)
  if (state_ != SystemState::ALARM && valveOpen) {
    if (burstRunS_ >= th_.burstTimeS) {
      raise(AlertType::BURST, flow, burstRunS_, true, alert);
      return true;
    }
    if (eventActive_ && eventS_ >= th_.contLimitS) {
      raise(AlertType::CONTINUOUS_FLOW, flow, eventS_, true, alert);
      return true;
    }
    if (eventActive_ && eventL_ >= th_.maxEventL) {
      raise(AlertType::EXCESS_VOLUME, flow, eventS_, true, alert);
      return true;
    }
  }

  if (state_ != SystemState::ALARM) {
    state_ = eventActive_ ? SystemState::IN_USE : SystemState::IDLE;
  }
  return false;
}

void LeakDetector::reset() {
  state_ = SystemState::IDLE;
  eventActive_ = false;
  eventS_ = 0;
  eventL_ = 0;
  zeroRunS_ = 0;
  burstRunS_ = 0;
}

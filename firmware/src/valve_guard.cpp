#include "valve_guard.h"

void ValveGuard::fill(AlertType type, float flow, const char *action, AlertRecord &a) const {
  memset(&a, 0, sizeof a);
  a.type = type;
  a.flowLpm = flow;
  a.durationS = faultS_;
  a.action = action;
}

void ValveGuard::startAttempt() {
  attempt_++;
  phaseS_ = 0;
  pulsing_ = true;
  fault_ = ValveFault::RETRYING;
}

void ValveGuard::clear() {
  fault_ = ValveFault::NONE;
  pulsing_ = false;
  attempt_ = phaseS_ = flowRunS_ = zeroRunS_ = faultS_ = 0;
}

bool ValveGuard::tick(float flow, float leakMinLpm, bool commandedClosed, AlertRecord &event) {
  if (!commandedClosed) {  // somebody opened the valve: flow is expected
    clear();
    wasClosed_ = false;
    return false;
  }
  if (!wasClosed_) {  // this sample was (partly) measured before the valve closed
    wasClosed_ = true;
    return false;
  }
  const bool moving = flow >= leakMinLpm;

  if (fault_ == ValveFault::NONE) {
    flowRunS_ = moving ? flowRunS_ + 1 : 0;
    if (flowRunS_ < VALVE_FAIL_S) return false;
    faultS_ = flowRunS_;
    startAttempt();
    fill(AlertType::VALVE_FAILURE, flow, "RETRYING", event);
    return true;
  }

  faultS_++;
  phaseS_++;

  if (pulsing_) {  // the relay is released on purpose: flow says nothing now
    if (phaseS_ >= VALVE_PULSE_S) {
      pulsing_ = false;
      phaseS_ = 0;
      zeroRunS_ = 0;
    }
    return false;
  }

  zeroRunS_ = moving ? 0 : zeroRunS_ + 1;
  if (zeroRunS_ >= VALVE_RECOVER_S) {
    fill(AlertType::FLOW_STOPPED, flow, "VALVE_CLOSED", event);
    clear();
    return true;
  }

  if (fault_ == ValveFault::STUCK) {
    if (phaseS_ >= VALVE_RETRY_AGAIN_S) {
      attempt_ = 0;
      startAttempt();
    }
    return false;
  }

  if (phaseS_ < VALVE_CHECK_S || !moving) return false;  // still checking this attempt
  if (attempt_ < VALVE_RETRY_MAX) {
    startAttempt();
    return false;
  }
  fault_ = ValveFault::STUCK;
  phaseS_ = 0;
  fill(AlertType::VALVE_STUCK, flow, "CLOSE_MAIN_VALVE", event);
  return true;
}

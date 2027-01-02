// Stuck-valve handling: checks that closing the valve really stops the water.
//
//   OK --(closed, but flow for VALVE_FAIL_S)--> RETRYING --(all attempts failed)--> STUCK
//    ^                                             |                                  |
//    +-----------------(no flow for VALVE_RECOVER_S: FLOW_STOPPED)--------------------+
//
// A solenoid valve often sticks because of grit, so the device first tries to free it: it releases the
// relay for a moment and closes it again, up to VALVE_RETRY_MAX times, and checks the flow after each try.
// If that fails only a person can stop the water, so it escalates (VALVE_STUCK: close the main valve by
// hand). While stuck it tries again every VALVE_RETRY_AGAIN_S, which also repeats the alert.
//
// Pure logic (no hardware access), evaluated once per second, unit-tested on the PC.
#pragma once
#include "app_types.h"

class ValveGuard {
 public:
  // commandedClosed: what we ASKED the valve to do. Returns true and fills `event` when an alert must be raised.
  bool tick(float flowLpm, float leakMinLpm, bool commandedClosed, AlertRecord &event);

  ValveFault fault() const { return fault_; }
  bool relayReleased() const { return pulsing_; }  // true during the short "open" part of a retry

 private:
  void startAttempt();
  void clear();
  void fill(AlertType type, float flow, const char *action, AlertRecord &a) const;

  ValveFault fault_ = ValveFault::NONE;
  bool wasClosed_ = false;
  bool pulsing_ = false;
  uint32_t attempt_ = 0;
  uint32_t phaseS_ = 0;      // seconds in the current phase (pulse / check / stuck)
  uint32_t flowRunS_ = 0;    // consecutive seconds of flow while closed
  uint32_t zeroRunS_ = 0;    // consecutive seconds without flow while closed
  uint32_t faultS_ = 0;      // seconds of flow since the valve was told to close
};

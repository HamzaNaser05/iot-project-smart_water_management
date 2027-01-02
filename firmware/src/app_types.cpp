#include "app_types.h"

const char *stateName(SystemState s) {
  switch (s) {
    case SystemState::IDLE:   return "IDLE";
    case SystemState::IN_USE: return "IN_USE";
    case SystemState::ALARM:  return "ALARM";
  }
  return "?";
}

const char *faultName(ValveFault f) {
  switch (f) {
    case ValveFault::NONE:     return "none";
    case ValveFault::RETRYING: return "retrying";
    case ValveFault::STUCK:    return "stuck";
  }
  return "?";
}

const char *alertName(AlertType t) {
  switch (t) {
    case AlertType::BURST:           return "BURST";
    case AlertType::CONTINUOUS_FLOW: return "CONTINUOUS_FLOW";
    case AlertType::EXCESS_VOLUME:   return "EXCESS_VOLUME";
    case AlertType::VALVE_FAILURE:   return "VALVE_FAILURE";
    case AlertType::VALVE_STUCK:     return "VALVE_STUCK";
    case AlertType::FLOW_STOPPED:    return "FLOW_STOPPED";
    case AlertType::SENSOR_FAULT:    return "SENSOR_FAULT";
    case AlertType::ALARM_CLEARED:   return "ALARM_CLEARED";
  }
  return "?";
}

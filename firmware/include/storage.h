// Non-volatile storage (ESP32 NVS flash): the water meter total, the thresholds and the alarm/valve state
// survive power loss / reboots, so the device behaves correctly even before the
// backend is reachable again.
#pragma once
#include "app_types.h"

namespace storage {
void begin();
double loadTotal();
void saveTotal(double litres);
Thresholds loadThresholds();
void saveThresholds(const Thresholds &t);

// Safety state: a reboot during a leak must not reopen the valve
struct SafetyState {
  bool alarm = false;
  bool valveClosed = false;
};
SafetyState loadSafety();
void saveSafety(const SafetyState &s);
}  // namespace storage

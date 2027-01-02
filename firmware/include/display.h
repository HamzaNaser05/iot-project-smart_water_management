// 16x2 I2C LCD: local read-out that works without the dashboard.
//   row 0: " 6.4L/m V:OPEN *"   (flow, valve, '*' = online, '!' = offline)
//   row 1: "T:  152.3L IDLE "   (total litres, state; V:FAIL + RETRY/STUCK on a valve fault)
#pragma once
#include "app_types.h"

class Display {
 public:
  void begin();
  void show(float flowLpm, double totalL, bool valveOpen, SystemState s, ValveFault fault, bool online);
  void splash(const char *line1, const char *line2);

 private:
  uint32_t lastMs_ = 0;
};

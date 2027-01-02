// YF-S201 hall-effect flow sensor: interrupt-driven pulse counting.
#pragma once
#include <Arduino.h>

class FlowSensor {
 public:
  // initialTotalL: litres restored from flash so the meter survives reboots
  void begin(uint8_t pin, double initialTotalL);

  // Call often. Returns true once per SAMPLE_PERIOD_MS with a fresh sample.
  bool update();

  float flowLpm() const { return flowLpm_; }          // flow over the last sample period
  float litresLastSample() const { return litresLast_; }
  double totalLitres() const { return totalL_; }
  uint32_t pulsesLastSample() const { return pulsesLast_; }

 private:
  static void IRAM_ATTR onPulse();
  static volatile uint32_t pulseCount_;
  static portMUX_TYPE mux_;

  uint32_t lastSampleMs_ = 0;
  uint32_t pulsesLast_ = 0;
  float flowLpm_ = 0;
  float litresLast_ = 0;
  double totalL_ = 0;
};

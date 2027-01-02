#include "flow_sensor.h"
#include "config.h"

volatile uint32_t FlowSensor::pulseCount_ = 0;
portMUX_TYPE FlowSensor::mux_ = portMUX_INITIALIZER_UNLOCKED;

// ISR: keep it minimal - just count the edge.
void IRAM_ATTR FlowSensor::onPulse() {
  portENTER_CRITICAL_ISR(&mux_);
  pulseCount_ = pulseCount_ + 1;
  portEXIT_CRITICAL_ISR(&mux_);
}

void FlowSensor::begin(uint8_t pin, double initialTotalL) {
  totalL_ = initialTotalL;
  pinMode(pin, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(pin), onPulse, FALLING);
  lastSampleMs_ = millis();
}

bool FlowSensor::update() {
  uint32_t now = millis();
  uint32_t elapsed = now - lastSampleMs_;
  if (elapsed < SAMPLE_PERIOD_MS) return false;
  lastSampleMs_ = now;

  // Atomically take and clear the pulse count
  portENTER_CRITICAL(&mux_);
  uint32_t pulses = pulseCount_;
  pulseCount_ = 0;
  portEXIT_CRITICAL(&mux_);

  float seconds = elapsed / 1000.0f;
  pulsesLast_ = pulses;
  flowLpm_ = (pulses / seconds) / PULSE_HZ_PER_LPM;  // Hz / 7.5 = L/min
  litresLast_ = pulses / PULSES_PER_LITRE;
  totalL_ += litresLast_;
  return true;
}

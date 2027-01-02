#include "actuators.h"

constexpr uint32_t ALARM_TOGGLE_MS = 300;
constexpr uint32_t BUZZER_HZ = 2000;

void Actuators::begin(bool valveOpen) {
  pinMode(PIN_RELAY, OUTPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_YELLOW, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  setValve(valveOpen);
}

// Normally-open valve: relay de-energised = valve open, so a controller
// failure never leaves the house without water; the edge closes it on a leak.
void Actuators::setValve(bool open) {
  valveOpen_ = open;
  released_ = false;
  digitalWrite(PIN_RELAY, open ? LOW : HIGH);
}

void Actuators::releaseRelay(bool release) {
  if (valveOpen_ || release == released_) return;
  released_ = release;
  digitalWrite(PIN_RELAY, release ? LOW : HIGH);
}

void Actuators::setAlarm(bool on) {
  alarm_ = on;
  if (on) muted_ = false;  // a new alarm always sounds
  else noTone(PIN_BUZZER);
}

void Actuators::loop() {
  digitalWrite(PIN_LED_GREEN, state_ == SystemState::IDLE);
  digitalWrite(PIN_LED_YELLOW, state_ == SystemState::IN_USE);

  if (!alarm_) {
    digitalWrite(PIN_LED_RED, LOW);
    return;
  }
  uint32_t now = millis();
  if (now - lastToggleMs_ < ALARM_TOGGLE_MS) return;
  lastToggleMs_ = now;
  phase_ = !phase_;
  digitalWrite(PIN_LED_RED, phase_);
  if (phase_ && !muted_) tone(PIN_BUZZER, BUZZER_HZ);
  else noTone(PIN_BUZZER);
}

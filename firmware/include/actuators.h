// Shut-off valve (relay), status LEDs and alarm buzzer. All non-blocking.
#pragma once
#include "app_types.h"

class Actuators {
 public:
  void begin(bool valveOpen);  // start position (closed if an alarm was active before a reboot)
  void setValve(bool open);
  bool valveOpen() const { return valveOpen_; }  // commanded position
  void releaseRelay(bool release);               // short pulse to free a stuck valve; the command stays "closed"

  void setAlarm(bool on);   // buzzer beeping + red LED blinking
  void mute() { muted_ = true; }
  void showState(SystemState s) { state_ = s; }

  void loop();              // drives blink/beep patterns

 private:
  bool valveOpen_ = true;
  bool released_ = false;
  bool alarm_ = false;
  bool muted_ = false;
  SystemState state_ = SystemState::IDLE;
  bool phase_ = false;
  uint32_t lastToggleMs_ = 0;
};

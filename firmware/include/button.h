// Debounced push button with short / long press detection.
#pragma once
#include <Arduino.h>

enum class ButtonEvent : uint8_t { NONE, SHORT_PRESS, LONG_PRESS };

class Button {
 public:
  void begin(uint8_t pin) {
    pin_ = pin;
    pinMode(pin_, INPUT_PULLUP);
  }

  ButtonEvent update();

 private:
  uint8_t pin_ = 0;
  bool stable_ = HIGH, lastRead_ = HIGH, longFired_ = false;
  uint32_t changedMs_ = 0, pressedMs_ = 0;
};

#include "button.h"
#include "config.h"

ButtonEvent Button::update() {
  uint32_t now = millis();
  bool reading = digitalRead(pin_);
  if (reading != lastRead_) {
    lastRead_ = reading;
    changedMs_ = now;
  }
  if (now - changedMs_ < BUTTON_DEBOUNCE_MS) return ButtonEvent::NONE;

  if (reading != stable_) {
    stable_ = reading;
    if (stable_ == LOW) {          // pressed
      pressedMs_ = now;
      longFired_ = false;
    } else if (!longFired_) {      // released before the long-press time
      return ButtonEvent::SHORT_PRESS;
    }
  }
  if (stable_ == LOW && !longFired_ && now - pressedMs_ >= BUTTON_LONG_PRESS_MS) {
    longFired_ = true;
    return ButtonEvent::LONG_PRESS;
  }
  return ButtonEvent::NONE;
}

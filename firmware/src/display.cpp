#include "display.h"
#include <LiquidCrystal_I2C.h>
#include <Wire.h>

static LiquidCrystal_I2C lcd(LCD_I2C_ADDR, 16, 2);

void Display::begin() {
  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  lcd.init();
  lcd.backlight();
}

void Display::splash(const char *line1, const char *line2) {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(line1);
  lcd.setCursor(0, 1);
  lcd.print(line2);
}

void Display::show(float flowLpm, double totalL, bool valveOpen, SystemState s, ValveFault fault,
                   bool online) {
  uint32_t now = millis();
  if (now - lastMs_ < DISPLAY_PERIOD_MS) return;
  lastMs_ = now;

  const char *stateShort = s == SystemState::ALARM ? "LEAK!" : s == SystemState::IN_USE ? "USE  " : "IDLE ";
  const char *valve = valveOpen ? "OPEN" : "SHUT";
  if (fault != ValveFault::NONE) {
    valve = "FAIL";
    stateShort = fault == ValveFault::STUCK ? "STUCK" : "RETRY";
  }
  char row0[17], row1[17];
  snprintf(row0, sizeof row0, "%5.1fL/m V:%s%c", flowLpm, valve, online ? '*' : '!');
  snprintf(row1, sizeof row1, "T:%7.1fL %-5s", totalL, stateShort);
  lcd.setCursor(0, 0);
  lcd.print(row0);
  lcd.setCursor(0, 1);
  lcd.print(row1);
}

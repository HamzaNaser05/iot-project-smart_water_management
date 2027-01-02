#include "storage.h"
#include <Preferences.h>

static Preferences prefs;

namespace storage {

void begin() { prefs.begin("swm", false); }

double loadTotal() { return prefs.getDouble("total", 0.0); }

void saveTotal(double litres) { prefs.putDouble("total", litres); }

Thresholds loadThresholds() {
  Thresholds t;  // defaults from config.h
  if (prefs.getBytesLength("thr") == sizeof(Thresholds)) prefs.getBytes("thr", &t, sizeof t);
  return t;
}

void saveThresholds(const Thresholds &t) { prefs.putBytes("thr", &t, sizeof t); }

SafetyState loadSafety() {
  uint8_t v = prefs.getUChar("safety", 0);
  SafetyState s;
  s.alarm = v & 1;
  s.valveClosed = v & 2;
  return s;
}

void saveSafety(const SafetyState &s) { prefs.putUChar("safety", (s.alarm ? 1 : 0) | (s.valveClosed ? 2 : 0)); }

}  // namespace storage

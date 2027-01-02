// Tests of the REAL firmware logic (leak_detector.cpp, valve_guard.cpp) on the PC, one tick = one second.
// Run with: bash scripts/run_tests.sh   (needs only g++)
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
#include "leak_detector.h"
#include "valve_guard.h"

#define CHECK(c) do { if (!(c)) { printf("  FAILED %s:%d  %s\n", __FILE__, __LINE__, #c); exit(1); } } while (0)

// The device as main.cpp wires it: detector + valve guard + a pipe whose valve can be stuck open
struct Rig {
  LeakDetector det;
  ValveGuard guard;
  bool open = true, stuck = false;
  int t = 0;
  std::vector<std::pair<int, std::string>> events;
  AlertRecord last{};

  void run(float demand, int seconds) {
    while (seconds--) {
      t++;
      const float flow = (open || stuck || guard.relayReleased()) ? demand : 0;
      AlertRecord a;
      if (det.evaluate(flow, flow / 60, open, a)) { if (a.closeValve) open = false; note(a); }
      if (guard.tick(flow, det.thresholds().leakMinLpm, !open, a)) {
        if (a.type != AlertType::FLOW_STOPPED) det.latchAlarm();
        note(a);
      }
    }
  }
  void note(const AlertRecord &a) { last = a; events.push_back({t, alertName(a.type)}); }
  void reset() { det.reset(); open = true; }
  bool only(int at, const char *type) const { return events.size() == 1 && events[0].first == at && events[0].second == type; }
  int count(const char *type) const { int n = 0; for (auto &e : events) n += e.second == type; return n; }
};

static int passed = 0;
static void test(const char *name, void (*body)()) { body(); passed++; printf("  ✔ %s\n", name); }

int main() {
  test("normal use: IN_USE, then IDLE 3 s after the flow stops, no alert", [] {
    Rig r; r.run(6, 30); CHECK(r.det.state() == SystemState::IN_USE);
    r.run(0, 2); CHECK(r.det.state() == SystemState::IN_USE);
    r.run(0, 1); CHECK(r.det.state() == SystemState::IDLE && r.events.empty()); });
  test("burst: alarm and valve closed after 10 s above 20 L/min", [] {
    Rig r; r.run(25, 9); CHECK(r.events.empty() && r.open);
    r.run(25, 1); CHECK(r.only(10, "BURST") && !r.open && r.det.state() == SystemState::ALARM); });
  test("burst: a short peak does not trigger", [] {
    Rig r; r.run(25, 9); r.run(6, 1); r.run(25, 9); CHECK(r.events.empty()); });
  test("continuous flow: alarm after 60 s of a small leak", [] {
    Rig r; r.run(0.5f, 59); CHECK(r.events.empty()); r.run(0.5f, 1); CHECK(r.only(60, "CONTINUOUS_FLOW") && !r.open); });
  test("continuous flow: a 2 s pause does not end the event, a 3 s pause does", [] {
    Rig a; a.run(6, 40); a.run(0, 2); a.run(6, 18); CHECK(a.only(60, "CONTINUOUS_FLOW"));
    Rig b; b.run(6, 40); b.run(0, 3); b.run(6, 59); CHECK(b.events.empty()); });
  test("flow below leakMinFlow is ignored", [] { Rig r; r.run(0.13f, 600); CHECK(r.events.empty()); });
  test("excess volume: alarm at 100 L in one use", [] {
    Rig r; Thresholds th; th.contLimitS = 3600; r.det.setThresholds(th);
    r.run(15, 390); CHECK(r.events.empty()); r.run(15, 20);
    CHECK(r.events.size() == 1 && r.last.type == AlertType::EXCESS_VOLUME && r.last.eventL >= 100 && !r.open); });
  test("sensor fault: reported once, never closes the valve", [] {
    Rig r; r.run(80, 30); CHECK(r.only(1, "SENSOR_FAULT") && r.open); });
  test("reset reopens and the rules work again", [] {
    Rig r; r.run(25, 10); r.reset(); CHECK(r.det.state() == SystemState::IDLE);
    r.run(25, 10); CHECK(r.count("BURST") == 2); });
  test("healthy valve: no valve fault after a shut-off", [] {
    Rig r; r.run(25, 120); CHECK(r.only(10, "BURST") && r.guard.fault() == ValveFault::NONE); });
  test("stuck valve: failure after 5 s, 3 tries, then VALVE_STUCK", [] {
    Rig r; r.stuck = true; r.run(25, 15); CHECK(r.count("VALVE_FAILURE") == 1 && r.guard.fault() == ValveFault::RETRYING);
    int pulses = 0; bool was = r.guard.relayReleased(); pulses += was;
    for (int i = 0; i < 40; i++) { r.run(25, 1); bool p = r.guard.relayReleased(); pulses += p && !was; was = p; }
    CHECK(pulses == 3 && r.count("VALVE_STUCK") == 1 && r.guard.fault() == ValveFault::STUCK);
    CHECK(std::string(r.last.action) == "CLOSE_MAIN_VALVE" && !r.guard.relayReleased() && !r.open); });
  test("valve freed by a retry: FLOW_STOPPED, alarm stays on, valve stays closed", [] {
    Rig r; r.stuck = true; r.run(25, 18); r.stuck = false; r.run(25, 15);
    CHECK(r.count("FLOW_STOPPED") == 1 && r.count("VALVE_STUCK") == 0 && r.guard.fault() == ValveFault::NONE);
    CHECK(r.det.state() == SystemState::ALARM && !r.open); });
  test("main valve closed by hand after VALVE_STUCK: FLOW_STOPPED", [] {
    Rig r; r.stuck = true; r.run(25, 60); r.run(0, 3); CHECK(r.count("FLOW_STOPPED") == 1); });
  test("still stuck: tries again and repeats the alert after 5 min", [] {
    Rig r; r.stuck = true; r.run(25, 400); CHECK(r.count("VALVE_STUCK") == 2 && r.count("VALVE_FAILURE") == 1); });
  test("valve closed by the user but stuck: alarm too", [] {
    Rig r; r.stuck = true; r.run(6, 5); r.open = false; r.run(6, 6);
    CHECK(r.only(11, "VALVE_FAILURE") && r.det.state() == SystemState::ALARM); });
  test("opening the valve ends a fault", [] {
    Rig r; r.stuck = true; r.run(25, 60); r.reset(); r.run(0, 1); CHECK(r.guard.fault() == ValveFault::NONE); });
  test("alarm restored after a reboot: valve stays closed until reset", [] {
    Rig r; r.det.latchAlarm(); r.open = false; r.run(25, 120);
    CHECK(r.det.state() == SystemState::ALARM && !r.open && r.events.empty());
    r.reset(); CHECK(r.open && r.det.state() == SystemState::IDLE); });
  printf("\n%d tests passed\n", passed);
}

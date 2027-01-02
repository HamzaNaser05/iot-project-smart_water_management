---
title: "Smart Water Management"
subtitle: "An IoT system for real-time water monitoring and leak detection"
---

<div class="cover">

| | |
|---|---|
| **Course** | Internet of Things (IoT)|
| **Instructor** | Dr. Moamin Abu Ghazaleh |
| **Academic semester** | Fall 2026 |
| **Group members / IDs** | Hamza Nasser (ID 12324183) · Osaid Motawi (ID 12341143) |
| **Submission date** | Jan, 2, 2027 |

</div>

# 1. Project overview

**Smart Water Management** monitors the water entering a house or building in real time. An ESP32 reads a
hall-effect flow sensor, calculates the flow rate (L/min) and the water used (litres), and **decides locally** whether
the flow looks like a leak or a burst pipe. If it does, it closes a solenoid shut-off valve, sounds an alarm and reports the
event. All readings go over Wi-Fi and MQTT to a **Node-RED** platform. Node-RED stores the history in SQLite, runs extra
analytics, raises alerts and offers a web dashboard for monitoring and remote control (valve, alarm reset and thresholds).

The complete chain (sensing → local processing → communication → IoT platform → monitoring and control) works
end to end. The device is simulated in **Wokwi** and the platform is a real, running Node-RED installation with a private
Mosquitto broker.

# 2. Problem and motivation

Hidden leaks waste a lot of water: a running toilet, a dripping tap, a cracked pipe in a wall or a garden. Normally they
are noticed only when the monthly bill arrives, weeks later. Burst pipes are worse: they can release tens of litres per
minute and cause flooding and damage within minutes, often when nobody is home. Water is scarce and expensive in our
region, so finding waste early matters for both cost and sustainability.

A water meter only shows a total. It cannot tell *how* the water was used, and it cannot act. What is missing is
**continuous measurement plus automatic action**: a system that knows the normal pattern (short usage events with
pauses), recognises abnormal patterns (water that never stops, or flow far above normal) and shuts the water off
before the damage grows.

# 3. Use case and users

The sensor and valve are installed on the **main inlet pipe**, right after the utility meter.

| User | Benefit |
|---------|--------------|
| Homeowners / families | leak alarm and automatic shut-off while away; daily consumption to reduce the bill |
| Building / facility managers (apartments, offices) | one dashboard for consumption and alerts; remote valve control; history for reports |
| Schools, mosques, public washrooms | detect taps or cisterns left running after hours (night-flow analytic) |
| Small farms / greenhouses | daily quota warning; detection of broken irrigation lines (burst rule) |

**Functional requirements**

1. Measure flow rate and accumulated volume at least once per second.
2. Detect a burst (very high flow), continuous flow (a hidden leak) and excessive volume in one usage event.
3. Close the valve automatically on a confirmed leak, **even without network**.
4. Send readings and alerts to an IoT platform; show live values, history and alerts on a dashboard.
5. Allow remote control: open/close valve, reset alarm, change thresholds.
6. Keep working sensibly on failures: network or broker loss, backend restart, device crash, bad data, stuck valve.

**Non-functional requirements:** private (no public broker), authenticated and least-privilege messaging, no data loss
on short outages, reproducible setup, automated tests.

# 4. Proposed solution

The ESP32 counts the sensor's pulses in an interrupt and computes flow and litres every second. A **state machine**
(`IDLE → IN_USE → ALARM`) groups flow into *usage events*: water that moves without a pause of at least 3 s. The
leak rules run on the device:

| Rule | Condition (default) | Action |
|-------|----------------|----------------|
| Burst pipe | flow > `maxFlow` (20 L/min) for `burstTimeS` (10 s) | close valve, alarm, alert `BURST` |
| Continuous flow (hidden leak) | one usage event longer than `contLimitS` (60 s in the demo; ~30 min in a real home) | close valve, alarm, alert `CONTINUOUS_FLOW` |
| Excess volume | one usage event > `maxEventL` (100 L) | close valve, alarm, alert `EXCESS_VOLUME` |
| Valve failure | valve closed but flow ≥ `leakMinFlow` for 5 s | alarm, alert `VALVE_FAILURE`; cycle the valve up to 3 times to free it |
| Valve stuck | water still flows after the 3 attempts | alert `VALVE_STUCK`: close the main valve by hand; try again every 5 min |
| Sensor fault | reading > 60 L/min (physically impossible for this sensor) | alert `SENSOR_FAULT`, sample ignored |

**Stuck valve.** Closing the relay does not prove that the water stopped, so the device checks it with the flow sensor. A
solenoid valve often sticks because of grit, and moving it can free it. The device therefore releases the relay for 1 s, closes
it again and watches the flow for 6 s, up to three times. If water still flows, software cannot stop it: the
device keeps the alarm on, shows `V:FAIL` and `STUCK` on the LCD, and the dashboard tells the user to close the main valve by hand.
When the flow stops, the alert `FLOW_STOPPED` is sent, and the alarm stays on until someone resets it.

The alarm stays latched until someone resets it with the dashboard or the device's push button. It is saved in flash with the
valve position, so a reboot during a leak does not reopen the valve. Every threshold
can be changed from the dashboard; the device validates it, saves it in flash and acknowledges it.

The **Node-RED platform** adds what a single device cannot do: it validates every message, stores long-term history,
runs time-based analytics (water moving at night = probable drip leak, daily quota exceeded, device silent), shows a
four-page dashboard and exposes the data as CSV downloads and a JSON API.

# 5. System architecture

![Figure 1: 4-layer architecture with data (blue) and control (orange) paths](architecture.png){width=100%}

| Layer | Components | Responsibility |
|------|------------|------------|
| **1. Perception & actuation** | YF-S201 flow sensor, relay + solenoid valve, LEDs, buzzer, LCD, push button | turn water flow into pulses; act on the pipe; local feedback |
| **2. Edge / device** | ESP32 (firmware in C++) | measure, detect leaks, decide and act locally, buffer data while offline |
| **3. Network** | Wi-Fi, Wokwi private gateway, MQTT 3.1.1, Mosquitto broker | authenticated, reliable message transport in both directions |
| **4. Application** | Node-RED, SQLite, Dashboard 2.0, HTTP API | validation, storage, analytics, visualisation, remote control |

**Data flow (uplink).** Sensor pulses → ESP32 interrupt counter → flow and litres every 1 s → leak rules → a JSON
telemetry message every 2 s and on every state change (`swm/dev01/telemetry`, QoS 1) → Mosquitto → Node-RED. Node-RED
validates it, drops duplicates, corrects the timestamp and computes the litres since the previous sample, then writes
it to SQLite → dashboard (gauge, live chart, cards). Alerts follow the same path on `swm/dev01/alert`.

**Control flow (downlink).** Dashboard button → Node-RED → `swm/dev01/cmd` (QoS 1) → ESP32 drives the relay →
`swm/dev01/ack` → toast and command log on the dashboard. Thresholds go on `swm/dev01/config` as a *retained* message,
so a device that restarts gets them again immediately. The **local control path** (leak rule → relay) works without
any network, which is why the leak decision lives on the edge.

# 6. Hardware requirements and justification

| Part | Role | Why this choice |
|-------|-----|----------------------|
| **ESP32 DevKit-C** | controller | built-in Wi-Fi; dual core with FreeRTOS (the MQTT client runs in its own task); hardware interrupts for pulse counting; flash (NVS) for settings; cheap and well supported in Wokwi |
| **YF-S201 hall-effect flow sensor** | water flow | the standard low-cost sensor for ½" pipes (1–30 L/min); digital pulse output (F = 7.5 × Q Hz, ~450 pulses/L), so no ADC is needed; 5 V tolerant open-collector output |
| **Relay module + 12 V normally-open solenoid valve** | shut-off actuator | the relay isolates the ESP32 from the valve's coil current; the relay's NC contact keeps the water **on** if the controller loses power, so a controller failure never cuts the supply |
| Red / yellow / green LEDs, buzzer | local alarm | visible and audible even when the network or dashboard is down |
| LCD 1602 (I²C) | local display | shows flow, valve, total and state using only 2 pins |
| Push button | local control | reset the alarm, open/close the valve and mute without a phone |

**Simulating the sensor.** Wokwi has no water-flow sensor, so we wrote a **custom Wokwi chip** in C
(`firmware/chips/yf-s201/yf-s201.chip.c`), compiled to WebAssembly with Docker. It produces a square wave using the real
YF-S201 formula. It has a *tap demand* slider (0–30 L/min) and a *valve stuck open* fault slider. It also has a `VALVE`
input wired to the relay contact, so **closing the valve really stops the simulated flow**. That makes the actuator's
effect measurable, which a plain LED could not show.

# 7. Software and technologies

| Area | Technology | Notes |
|----|-----------|-----------------|
| Simulation | **Wokwi for VS Code** (v5, Community licence) | runs locally; its *private gateway* lets the simulated ESP32 reach `host.wokwi.internal` = our computer |
| Firmware | C++, **PlatformIO**, Arduino-ESP32 core 4.0 | libraries: ArduinoJson 7, LiquidCrystal_I2C; ESP-IDF `esp-mqtt` client |
| Messaging | **MQTT 3.1.1** over TCP, **Mosquitto 2** | light, publish/subscribe, built-in QoS, retained messages and Last Will, which suit telemetry and alarms better than HTTP polling |
| IoT platform | **Node-RED 5**, `@flowfuse/node-red-dashboard` 1.x (Dashboard 2.0), `node-red-node-sqlite` | flows generated from code (`node-red/build_flows.py`) and deployed via the Admin API |
| Storage | **SQLite** | tables `telemetry`, `alerts`, `commands`; 90-day retention |
| Testing | C++ host tests (g++); pytest + paho-mqtt; Node.js `assert` | 60 automated checks |

**Why a private broker and Node-RED rather than a public cloud service.** The rubric accepts "an equivalent MQTT/HTTP-based
service". A local Mosquitto with passwords and ACLs keeps household water data private, has no rate limits (ThingSpeak's
free tier allows one update per 15 s) and lets us demonstrate real broker features: Last Will, retained messages and
persistent sessions. Node-RED gives us full control over validation, storage and analytics.

**Security.** Each client has its own user. The broker ACL gives least privilege: the device can only *publish* its own
telemetry, alerts, status and acks and *read* its own commands and config, so a compromised device cannot send commands or
pretend to be another device (both verified by automated tests). Anonymous access is disabled. The broker and the Node-RED
editor listen on `127.0.0.1` only. Passwords live in a git-ignored `.env` and are injected at build or deploy time,
never stored in the code or in `flows.json`.

# 8. System workflow

1. **Sensing.** The flow sensor emits pulses; the ESP32 counts falling edges in an `IRAM_ATTR` interrupt
   protected by a spinlock.
2. **Local processing (every 1 s).** Pulses become L/min and litres; the leak detector updates the usage event and checks
   the rules; actuators, LEDs, buzzer and LCD follow the state. The meter total is saved to flash every 60 s.
3. **Transmission.** Telemetry every 2 s and immediately on a state change; alerts immediately; all at QoS 1. If the
   broker is unreachable, telemetry (300 samples) and alerts (16) wait in RAM ring buffers and are re-sent in order,
   flagged `buffered`, after reconnection.
4. **Platform processing.** Node-RED validates (range, types), drops QoS 1 duplicates by (`boot`, `seq`), stamps live
   samples with arrival time and corrects buffered ones with the measured device clock offset, computes litres per sample,
   and checks: night flow (01:00–05:00), daily quota (500 L), data stale for more than 30 s, and device online/offline (Last Will).
5. **Monitoring and control.** The dashboard has four pages. *Live*: gauge, device card, consumption card and a 10-minute chart.
   *History*: range selector with summary, flow chart and daily bars. *Alerts*: table of alerts. *Control*: valve and alarm
   buttons, thresholds and a command log. Exports: `/swm/export/{telemetry|alerts|commands}?days=N` (CSV) and `/swm/api/status` (JSON).

# 9. Implementation

## 9.1 Firmware structure

The firmware is split into small modules with one job each (`firmware/src`): `flow_sensor` (ISR + flow maths),
`leak_detector` (rules + state machine), `valve_guard` (stuck-valve check and retries), `actuators` (relay, LEDs, buzzer), `display`, `button` (debounce, short and long
press), `storage` (NVS), `mqtt_link` (Wi-Fi, MQTT, NTP, offline buffers) and `main.cpp`, which ties them together and
handles commands. Pins, timings and defaults are in `include/config.h`. A 10 s task watchdog reboots the board if the loop hangs.

The two safety-critical parts are shown here; more code is in Appendix B. Leak rules (`leak_detector.cpp`, abridged):

```cpp
burstRunS_ = (flow > th_.maxFlowLpm) ? burstRunS_ + 1 : 0;
if (state_ != SystemState::ALARM && valveOpen) {
  if (burstRunS_ >= th_.burstTimeS)                    { raise(BURST, ..., /*closeValve=*/true); }
  if (eventActive_ && eventS_ >= th_.contLimitS)       { raise(CONTINUOUS_FLOW, ..., true); }
  if (eventActive_ && eventL_ >= th_.maxEventL)        { raise(EXCESS_VOLUME, ..., true); }
}
```

Stuck-valve check (`valve_guard.cpp`, abridged), evaluated every second while the valve is commanded closed:

```cpp
if (fault_ == NONE && flowRunS_ >= VALVE_FAIL_S)  { startAttempt(); /* release the relay for 1 s */ raise VALVE_FAILURE; }
if (zeroRunS_ >= VALVE_RECOVER_S)                 { clear();        raise FLOW_STOPPED; }
if (phaseS_ >= VALVE_CHECK_S && moving) {
  if (attempt_ < VALVE_RETRY_MAX) startAttempt();
  else { fault_ = STUCK;                          raise VALVE_STUCK; /* close the main valve by hand */ }
}
```

## 9.2 Platform configuration

Mosquitto listens on `127.0.0.1` only, refuses anonymous clients and applies the topic ACL (Appendix B).

The Node-RED backend (128 nodes, two tabs: *Backend* and *Dashboard*) is **generated by a Python script**, so it is
reviewable as code and reproducible. `deploy.py` injects the MQTT password and the database path at deploy time.
The MQTT connection uses a **persistent session** (clean session off, fixed client id), so the broker queues QoS 1
messages while Node-RED is restarting.

Figure 2 shows how the MQTT layer is designed: who publishes and subscribes to each topic, the QoS used, which topics are
retained, and the Last Will that lets the backend detect a dead device.

![Figure 2: MQTT design: topics, QoS 1 on every topic, retained status and config, Last Will, and the data (blue) and control (orange) paths](mqtt_design.png){width=100%}

## 9.3 Dashboard and simulation screenshots

The Alerts, Control and offline pages are in Appendix C.

![Figure 3: Live page during test T9: burst with a stuck valve, so the banner asks the user to close the main valve by hand](screenshots/dashboard_live.png){width=100%}

![Figure 4: History page with range summary, flow history and daily consumption](screenshots/dashboard_history.png){width=100%}

![Figure 5: Wokwi simulation with ESP32, flow-sensor chip, relay valve, LCD, LEDs, buzzer and button](screenshots/wokwi_circuit.png){width=100%}

# 10. Testing and validation

## 10.1 Test scenarios (expected vs actual)

All scenarios were run on the complete system: the Wokwi simulation, the real broker and the real Node-RED. The
inputs are the chip's sliders. "Actual" values come from the broker log and the SQLite database. T1–T8 were run on
18 December 2026. T9–T12 were run on 27 December, and T1–T3 were repeated then with the same results. T13 was run on 1 January 2027 after command tracking was added, and the T8 commands were repeated then.


| # | Scenario and input | Expected | Actual | Result |
|--|--------------------|----------------------|--------------------------|----|
| T1 | Normal use: 6 L/min for 30 s, then 0 | 0.1 L/s added, IDLE after 3 s, no alert | 6.0 L/min, 0.1 L/s, IDLE after 3 s, no alert | **Pass** |
| T2 | Burst (threshold violation): 22–26 L/min | `BURST` after 10 s, valve closes | `BURST` after 10 s, next sample 0 L/min | **Pass** |
| T3 | Hidden leak: 0.5 L/min | `CONTINUOUS_FLOW` after 60 s, valve closes | alert after 60 s (measured 0.53 L/min), valve closed | **Pass** |
| T4 | Return to normal: reset by button and dashboard | alarm cleared, valve opens, ack | IDLE and valve open after 1 s, ack `done` | **Pass** |
| T5 | Broker stopped for 60 s | keeps protecting, no data lost | first run lost data (10.3); after the fix all 11 samples stored | **Pass** (after fix) |
| T6 | Device lost: simulation stopped | `DEVICE_OFFLINE` in ~23 s | after ~22 s | **Pass** |
| T7 | Node-RED restarted | no data lost | seq 1–135 complete, 0 duplicates | **Pass** |
| T8 | Remote commands and thresholds | ack within ~1 s, bad values refused | ack in ≤ 1 s, bad value refused | **Pass** |
| T9 | Stuck valve: fault slider = 1, 25 L/min | alarm, 3 attempts, `VALVE_STUCK` | `VALVE_FAILURE` at 5 s, `VALVE_STUCK` at 26 s (Figure 3) | **Pass** |
| T10 | Stuck valve freed during an attempt | flow stops, alarm stays on | `FLOW_STOPPED` 10 s after closing | **Pass** |
| T11 | Excess volume: limit set to 5 L, 15 L/min | `EXCESS_VOLUME`, valve closes | alert at 5.17 L, valve closed | **Pass** |
| T12 | Reboot during a leak | valve stays closed until reset | ALARM and valve closed after the reboot | **Pass** |
| T13 | Commands while the ESP32 is off | user is told; only "close" is sent later | alert after 5 s; valve closed ~1 s after reconnect | **Pass** |

Appendix D has the full inputs and measurements.

## 10.2 Automated checks (60)

Run with `bash scripts/run_tests.sh`. All 60 pass: 17 tests of the real firmware rules compiled for the PC (including the
stuck valve and the reboot), 7 of broker security and message delivery, 10 end-to-end (MQTT → Node-RED → SQLite/HTTP) and 26 of the
Node-RED functions. Appendix D lists them.

## 10.3 What testing found and how it was fixed

The failure tests found real design problems, which shows why they matter:

1. **T5 run 1: data lost after a broker restart.** The device correctly re-sent its 15 buffered samples the moment the
   broker returned. But Node-RED's MQTT client reconnected 14 s later, and telemetry was QoS 0 on a clean session, so the
   broker had nobody to deliver them to. **Fix:** telemetry moved to QoS 1, and Node-RED uses a *persistent session*,
   so the broker now queues messages for the backend. T7 confirms the same mechanism across a Node-RED restart.
2. **T5 run 2: duplicates and ordering.** QoS 1 means "at least once", and queued messages can arrive out of order. The
   first duplicate filter used (`uptime`, `seq`), and these repeat after every reboot, so some valid samples were dropped.
   **Fix:** the firmware now sends a random `boot` id per start-up. The filter uses (`boot`, `seq`). Litres are counted as
   the growth of the highest meter reading, so a late sample adds nothing. Unit tests cover each case.
3. **Duplicate online/offline alerts.** The backend's own status topic (`swm/backend/status`) matched the device
   pattern `swm/+/status`. **Fix:** it is ignored, and a regression test was added.
4. **Clock drift.** The simulation runs slower than real time, so device timestamps fell minutes behind. **Fix:** the backend
   stamps live samples on arrival and corrects buffered samples using the measured offset.
5. **Stuck valve: an alert, but no reaction.** The first version sent `VALVE_FAILURE` once and did nothing else, and the
   dashboard still said "valve closed" while water was flowing. If the user had closed the valve by hand, there was not even
   an alarm. **Fix:** the `valve_guard` module (alarm, three attempts, then a clear instruction to the user), T9 and T10.
6. **One second too early.** The new firmware tests showed that the sample measured just *before* the valve closed was
   counted as flow *after* closing. **Fix:** the first sample after closing is ignored.
7. **Commands lost while the device was off.** A command sent to a powered-off ESP32 disappeared, and its log entry stayed
   "pending". **Fix:** each command has an id that the device returns, and the backend follows it to a clear result (T13).

# 11. Behaviour on failure

| Failure | Detection | System response |
|-------|---------|--------------------|
| Wi-Fi or broker down | MQTT disconnect event | leak rules and valve keep working locally; data buffered in RAM (300 samples, 16 alerts) and re-sent in order, flagged `buffered` |
| Node-RED down | broker publishes Node-RED's Last Will on `swm/backend/status` | persistent session: broker queues QoS 1 messages; nothing lost (T7) |
| ESP32 crash or power loss | broker Last Will after ~22 s | `DEVICE_OFFLINE` alert and banner; watchdog reboots a hung firmware; meter and thresholds restored from flash; retained config re-applied |
| Command while the device is off | no ack within 5 s, or device already offline | `COMMAND_FAILED` alert or immediate warning. "Close" waits and is sent on reconnect; "open" and "reset" are never sent late, because an old "open" could restart a leak |
| Device connected but silent | no telemetry for 30 s | `DATA_STALE` alert |
| Impossible readings | range checks on device and backend | `SENSOR_FAULT` (edge) / `INVALID_DATA` (backend); sample not stored |
| Valve does not close | flow continues 5 s after closing | alarm + `VALVE_FAILURE`, up to 3 attempts to free the valve; then `VALVE_STUCK` with the instruction to close the main valve by hand, repeated every 5 min |
| Reboot during a leak | alarm state saved in flash | the valve stays closed and the alarm stays on until it is reset |
| Bad configuration from dashboard | validated on both sides | refused, ack `rejected_out_of_range`, old values kept |
| Controller loses power | (hardware) | the relay's NC contact keeps water **on**, so a power cut never stops the supply. The trade-off: without power the valve cannot be closed remotely, only by hand |

# 12. Challenges and future work

**Challenges.** (1) Wokwi has no flow sensor, so we built our own chip in C/WebAssembly, including the valve-to-flow
coupling. (2) Keeping everything private: the Wokwi VS Code private gateway lets the simulated ESP32 reach a broker on
`localhost` without a public broker. (3) Reliable delivery is harder than it looks: QoS, sessions, duplicates, ordering and
clock drift each needed a deliberate design (section 10.3). (4) Pulse quantisation: with a 1 s window, one pulse equals
0.13 L/min, so very small leaks are measured coarsely.

**Limitations.** One device and one dashboard; the simulation runs slower than real time; RAM buffers are lost if the
device also reboots during an outage; time windows (60 s continuous flow) are shortened for the demo; if the only valve is
mechanically stuck, the system can only warn, because nothing else can stop the water. While the controller has no power, the
valve is open (fail-safe for supply).

**Future work.** A second shut-off valve in series as a backup for a stuck valve; physical prototype with a real YF-S201 and a 12 V valve; buffers in flash so they survive a reboot;
pressure sensor for leaks with no flow; learning each home's normal pattern (ML anomaly detection); TLS (port 8883) and
per-device certificates; notifications by Telegram or e-mail; multi-device support with a device selector; OTA firmware updates.

# 13. Team contributions

<span class="todo">Check and adjust this split so it matches the actual work before submitting.</span>

| Member | Tasks | Evidence in the submission |
|----|--------------------|---------|
| **Hamza Nasser** | Wokwi circuit; custom flow-sensor chip; ESP32 firmware (ISR, leak detector, state machine, MQTT, offline buffering, watchdog); edge test scenarios T1–T4, T9–T13; report sections 6, 8, 9.1 and 11 | `firmware/`, `firmware/chips/`, test results T1–T4, T9–T13 |
| **Osaid Motawi** | Mosquitto setup and ACL; Node-RED backend (validation, analytics, SQLite) and Dashboard 2.0; automated tests; failure tests T5–T8; report sections 7, 9.2 and 10 | `config/`, `node-red/`, `tests/`, `scripts/` |
| **Both** | problem definition, architecture, README, presentation and demo | `docs/`, `README.md` |

<div style="page-break-before: always"></div>

# Appendix A: Reproducing the demo

See `README.md` in the submission: setup (once), then *Running the demo* with the step-by-step demo script for T1–T13.
In short: start Mosquitto and Node-RED, run `python3 node-red/deploy.py`, open `firmware/` in VS Code and start the Wokwi
simulator, then open `http://127.0.0.1:1880/dashboard`.

# Appendix B: More code and configuration

Interrupt and flow calculation (`flow_sensor.cpp`):

```cpp
void IRAM_ATTR FlowSensor::onPulse() {          // ISR: only count the edge
  portENTER_CRITICAL_ISR(&mux_);
  pulseCount_ = pulseCount_ + 1;
  portEXIT_CRITICAL_ISR(&mux_);
}
bool FlowSensor::update() {                      // called from loop(), once per second
  ...
  portENTER_CRITICAL(&mux_);                    // take + clear the count atomically
  uint32_t pulses = pulseCount_;  pulseCount_ = 0;
  portEXIT_CRITICAL(&mux_);
  flowLpm_    = (pulses / seconds) / PULSE_HZ_PER_LPM;   // Hz / 7.5 = L/min
  litresLast_ = pulses / PULSES_PER_LITRE;                // 450 pulses per litre
  totalL_    += litresLast_;
}
```

MQTT session with Last Will (`mqtt_link.cpp`):

```cpp
cfg.credentials.client_id   = "esp32-dev01";
cfg.session.last_will.topic = TOPIC_STATUS;   cfg.session.last_will.msg = "offline";
cfg.session.last_will.qos   = 1;              cfg.session.last_will.retain = 1;
cfg.session.keepalive       = 15;             // broker declares us dead after ~22 s of silence
// on connect: subscribe cmd + config at QoS 1, then publish "online" (retained)
```

Mosquitto (`config/mosquitto/water_flow.conf` and `.acl`):

```
listener 1883 127.0.0.1          # local only; Wokwi's gateway connects from this computer
allow_anonymous false
password_file /etc/mosquitto/passwd
acl_file /etc/mosquitto/water_flow.acl

user swm-dev01                    # the ESP32: least privilege
topic write swm/dev01/telemetry
topic write swm/dev01/alert
topic write swm/dev01/status
topic write swm/dev01/ack
topic read  swm/dev01/cmd
topic read  swm/dev01/config
```

Duplicate and out-of-order handling in the validation function (excerpt):

```js
const msgKey = `${d.boot}-${d.seq}`;                 // QoS 1 = "at least once"
if (seen.includes(msgKey)) return null;              // already stored
// litres = growth of the highest meter reading seen in this boot: a late, older sample adds 0
if (d.total > meter.max) { delta = d.total - meter.max; meter.max = d.total; }
```

# Appendix C: Alerts, Control and offline pages

![Figure 6: Alerts page with every edge and backend alert stored in SQLite](screenshots/dashboard_alerts.png){width=100%}

![Figure 7: Control page with valve and alarm commands, thresholds and command log](screenshots/dashboard_control.png){width=100%}

![Figure 8: ESP32 switched off: the card shows the last known valve position and the waiting command](screenshots/dashboard_offline.png){width=100%}

# Appendix D: Detailed test results

| # | Scenario | Input | Expected | Actual | Result |
|--|---------|------------|----------------|----------------------|-----|
| T1 | Normal use | 6 L/min for ~30 s, then 0 | state IN_USE, ~6 L/min, 0.1 L/s added; IDLE 3 s after flow stops; no alert | 6.0 L/min, exactly 0.1 L per second added; IDLE after the 3 s grace; no alert | **Pass** |
| T2 | Burst pipe (threshold violation) | 22–26 L/min (max 20) | after 10 s: `BURST`, valve closes, flow drops to 0, red LED + buzzer | `BURST` after exactly 10 s (flow 22.27 L/min); next sample 0.0 L/min with valve closed; alarm on; alert on the dashboard | **Pass** |
| T3 | Hidden leak | 0.5 L/min | `CONTINUOUS_FLOW` after 60 s; valve closes | measured 0.53 L/min (1 s window resolution: 1 pulse = 0.13 L/min); alert after 60 s; valve closed | **Pass** |
| T4 | Return to normal | flow 0, then reset by button and by dashboard | `ALARM_CLEARED`, valve opens, IDLE, ack | button: `ALARM_CLEARED` (source button); dashboard: ack `done`, IDLE/open after 1 s (19:45:49 → 19:45:50) | **Pass** |
| T5 | Broker outage, 60 s | `systemctl stop mosquitto`; start 60 s later | device keeps measuring and protecting; DEVICE_OFFLINE shown; buffered data stored with no gap | run 1: device buffered and re-sent 15 samples, but the backend lost them (see 10.3). After the fix, run 2: all 11 samples taken during the outage were stored, flagged `buffered`; `CONTINUOUS_FLOW` was still raised on the device | **Pass** (after fix) |
| T6 | Device lost | stop the simulation | Last Will → DEVICE_OFFLINE within keep-alive × 1.5 (~23 s) | DEVICE_OFFLINE after ~22 s | **Pass** |
| T7 | Backend restart | restart Node-RED during operation | no telemetry lost | sequence 1–135 complete, 0 missing, 0 duplicates (`scripts/check_gaps.py`) | **Pass** |
| T8 | Remote control and settings | Close/Open valve, Ping, Reset; change a threshold; enter an out-of-range value | every command acknowledged within ~1 s; valid config applied; invalid refused | all acked in ≤ 1 s; `leakMinFlow` change applied and acknowledged; out-of-range value refused by the dashboard and the device | **Pass** |
| T9 | Stuck valve | "valve stuck open" = 1 and 25 L/min | burst closes the valve, flow continues → alarm + `VALVE_FAILURE` after 5 s, 3 attempts, then `VALVE_STUCK` | `BURST` at 24.93 L/min; `VALVE_FAILURE` 5 s after closing; `VALVE_STUCK` (action `CLOSE_MAIN_VALVE`) 26 s after closing; dashboard: "VALVE STUCK, WATER STILL FLOWING: CLOSE THE MAIN VALVE BY HAND" (Figure 3); fault removed: `FLOW_STOPPED`, alarm on until reset | **Pass** |
| T10 | Stuck valve freed | like T9, but "stuck" back to 0 during the first attempt | `VALVE_FAILURE`, then `FLOW_STOPPED`; no `VALVE_STUCK`; alarm stays on | `FLOW_STOPPED` 10 s after closing; no `VALVE_STUCK`; state ALARM, valve closed until reset | **Pass** |
| T11 | Excess volume | `maxEventL` lowered to 5 L for the test (default 100 L), 15 L/min | `EXCESS_VOLUME` after 5 L; valve closes | alert at 5.17 L after 21 s (15.07 L/min); valve closed | **Pass** |
| T12 | Reboot during a leak | burst alarm, then a software restart, tap still at 25 L/min | valve stays closed, alarm still on, until reset | first message of the new boot: ALARM, valve closed, flow 0; reset opened the valve | **Pass** |
| T13 | Commands while the ESP32 is off | simulation stopped; Close pressed at once, Open and Close pressed after the offline alert; simulation started. Second run: Open, then thresholds | a clear result for each command; only Close and thresholds delivered later | Close: `COMMAND_FAILED` 5 s after the press, 16 s before `DEVICE_OFFLINE`; Open: refused at once and cancelled the waiting Close; second Close: sent on reconnect, valve open → closed, ack within 1 s. Second run: Open `NO RESPONSE`, not sent again; thresholds applied on reconnect | **Pass** |

T13 was also repeated on a separate test broker with a simulated device and the broker stopped. Thresholds set during the outage are lost by
Node-RED's MQTT client, so the backend compares them with the broker's retained copy and sends them again before it reports
"confirmed". The waiting Close was delivered and the Open was not.

T12 used a test build of the same firmware that restarts itself 4 s after an alarm, because Wokwi does not simulate the board's
reset button.

| Suite | Checks |
|------------|------------------------------|
| `tests/firmware/test_leak_rules.cpp` (17) | compiles the real firmware logic for the PC: burst, continuous flow, excess volume, the 3 s pause rule, sensor fault, reset; stuck valve: 3 attempts then `VALVE_STUCK`, valve freed by a retry, repeat after 5 min, valve closed by the user but stuck; alarm restored after a reboot |
| `tests/test_broker.py` (7) | anonymous rejected; wrong password rejected; each user accepted; device telemetry reaches the backend; backend command reaches the device; **device cannot publish commands**; **device cannot publish as another device** |
| `tests/test_backend_e2e.py` (10) | backend API up; telemetry stored; litres computed; QoS 1 duplicate stored once; buffered sample stored and flagged; invalid data rejected with `INVALID_DATA` alert; edge alert recorded as critical; Last Will raises `DEVICE_OFFLINE`; CSV export works; unknown export table refused |
| `tests/nodered_functions.test.js` (26) | runs the deployed function code: validation, duplicate drop, same `seq` after a reboot kept, out-of-order samples not double-counted, meter restored from flash vs reset to 0, buffered sample doesn't overwrite live state, offline raised once, backend's own status ignored; command tracking: confirmed, no response, waiting close sent on reconnect, old open never sent, late and repeated acks, Node-RED restart |

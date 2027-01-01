# Smart Water Management: Project Plan & Setup Guide

**Course:** Internet of Things (Bachelor) · **Instructor:** Dr. Moamin Abu Ghazaleh
**Team:** Hamza Nasser, Osaid Motawi
**Stack:** ESP32 (Wokwi for VS Code + PlatformIO) → Wi-Fi → MQTT → **private local Mosquitto** → Node-RED (backend + SQLite + Dashboard 2.0). Everything runs on our own laptop; nothing goes through a public broker.

---

## 1. Problem & idea (one paragraph for the report)

Hidden leaks (a running toilet, a dripping tap, a cracked pipe) waste a lot of water and are usually found
only when the bill arrives. We monitor water flow at the main inlet of a house or building in real time.
An ESP32 counts pulses from a hall-effect flow sensor, works out the flow rate (L/min) and the volume used (L),
and runs the leak-detection rules **locally**, so the system stays safe even when the network is down.
It publishes data over MQTT to a Node-RED backend, which stores the history, runs extra analytics, raises alerts
and shows everything on a web dashboard. If a leak is confirmed, the ESP32 closes a **solenoid shut-off valve**
on its own, and the user can also open or close it from the dashboard.

**Users:** home owners, building or facility managers, small farms, and schools/mosques with shared washrooms.

---

## 2. Architecture: 4 layers

```mermaid
flowchart LR
  subgraph L1["① Perception layer (sensing + actuation)"]
    FS["YF-S201 flow sensor<br/>(Wokwi custom chip: pulse generator)"]
    BTN["Push button<br/>(alarm reset / manual valve)"]
    VALVE["Relay → solenoid valve"]
    BUZ["Buzzer + LEDs<br/>(green/yellow/red)"]
    LCD["LCD 16x2 I²C"]
  end
  subgraph L2["② Edge / processing layer"]
    ESP["ESP32 DevKit V1<br/>• ISR pulse counting<br/>• L/min + total litres<br/>• leak state machine<br/>• offline buffer<br/>• JSON encoding"]
  end
  subgraph L3["③ Network / connectivity layer"]
    WIFI["Wi-Fi 802.11 b/g/n<br/>(Wokwi-GUEST)"]
    BROKER["Private Mosquitto broker<br/>127.0.0.1:1883 (host.wokwi.internal)<br/>user/password + ACL"]
  end
  subgraph L4["④ Application layer (Node-RED)"]
    BE["Backend flows<br/>validation · analytics<br/>alerts · stale-device check"]
    DB[("SQLite<br/>telemetry + alerts")]
    UI["Dashboard 2.0<br/>live · history · alerts · control"]
  end

  FS -- pulses (GPIO interrupt) --> ESP
  BTN -- digital in --> ESP
  ESP -- GPIO --> VALVE
  ESP -- GPIO/PWM --> BUZ
  ESP -- I²C --> LCD
  ESP <--> WIFI <--> BROKER
  BROKER -- "telemetry / alert / status (↑)" --> BE
  BE -- "cmd / config (↓)" --> BROKER
  BE <--> DB
  BE <-- "WebSocket / HTTP" --> UI
```

| Layer | Responsibility | Components |
|---|---|---|
| ① Perception | Measure flow, act on the pipe, local feedback | Flow sensor, relay + solenoid valve, buzzer, LEDs, LCD, button |
| ② Edge (device) | Pulse counting, flow and volume maths, **local leak detection and auto shut-off**, buffering while offline | ESP32 firmware (Arduino C++) |
| ③ Network | Move the data up and the commands down | Wi-Fi, TCP/IP, MQTT, JSON |
| ④ Application | Store, analyse, visualise, alert, control | Node-RED flows, SQLite, Dashboard 2.0 |

**Data path (up):** sensor pulses → ESP32 ISR → 1 s computation → JSON → MQTT `telemetry` → Node-RED → SQLite + charts.
**Control path (down):** dashboard switch/slider → Node-RED → MQTT `cmd`/`config` → ESP32 → relay/valve → ack back up.

---

## 3. Hardware (simulated in Wokwi) & why

| Part | Role | Wokwi part | Why we chose it |
|---|---|---|---|
| **ESP32 DevKit V1** | Controller | `board-esp32-devkit-c-v4` | Built-in Wi-Fi, dual core, many GPIO interrupts, cheap. Required by the course. |
| **YF-S201 hall-effect flow sensor** | Main measurement | **Custom chip** (we write `yf-s201.chip.c` with a flow-rate slider that sends out pulses) | The real sensor gives F(Hz) = 7.5 × Q(L/min), about 450 pulses per litre. Wokwi has no flow sensor, so a custom chip lets the **same firmware** run on real hardware. A potentiometer is the fallback. |
| *(optional)* 2nd flow sensor | Branch/outlet line | Custom chip #2 | If inlet minus outlet is greater than 0, the pipe between them is leaking. This is a nice "advanced" feature. |
| **Relay module + 12 V solenoid valve** | Actuator: automatic or remote shut-off | `wokwi-relay-module` (+ LED to show the valve state) | A **normally-open** valve fails safe for a water supply: if the controller loses power the relay drops out and the water stays on; the edge closes the valve only on a leak. The relay isolates the 12 V side from the ESP32. |
| **Buzzer** | Local audible alarm | `wokwi-buzzer` | Gives a local alarm when there is no internet. |
| **3 LEDs** (green/yellow/red) | Status: normal / water in use / leak | `wokwi-led` | Easy to see during the demo. |
| **LCD 16×2 I²C** | Local display: L/min, total L, state | `wokwi-lcd1602` (I²C) | Local monitoring without the dashboard. |
| **Push button** | Reset alarm / reopen valve on site | `wokwi-pushbutton` | A local manual override. |

Suggested pin map: flow sensor → **GPIO 27** (interrupt) · relay → **GPIO 26** · buzzer → **GPIO 25** ·
LEDs → **GPIO 18/19/23** · button → **GPIO 14** (INPUT_PULLUP) · LCD SDA/SCL → **GPIO 21/22**.

---

## 4. Protocols & technologies

| Level | Choice | Justification |
|---|---|---|
| Link | **Wi-Fi 802.11** (`Wokwi-GUEST`, no password, channel 6) | This is the only network Wokwi simulates. A real ESP32 also has Wi-Fi built in. |
| Transport | **TCP/IP** (via the ESP32 lwIP stack) | Used by MQTT |
| Messaging | **MQTT 3.1.1** (ESP-IDF `esp-mqtt` client) | Publish/subscribe and lightweight (2-byte header). It works in both directions for control, has QoS, retained messages and **Last Will (LWT)** for offline detection. It suits low bandwidth better than HTTP polling. |
| Payload | **JSON** (ArduinoJson) | Readable by people, and Node-RED parses it natively. |
| Time | **NTP** (`pool.ntp.org`) | Real timestamps on readings, plus night-time rules |
| Dashboard | **HTTP + WebSocket** (Dashboard 2.0 / socket.io) | Live push to the browser |
| Storage | **SQLite** (`node-red-node-sqlite`) | Zero-admin persistent history and CSV export |
| Security | **Username/password per client + topic ACLs**, no anonymous clients, broker bound to localhost | Least privilege: the ESP32 can only publish its own data and read its own commands |
| *(upgrade)* | MQTT over **TLS 8883** | Future work: encryption on real networks |

### MQTT topic design (Node-RED uses a **persistent session** (clean session off) so the broker queues QoS 1 messages while the backend reconnects; `<root>` = `swm`; users `swm-dev01`, `swm-nodered`, `swm-tester`, credentials in `.env`)

| Topic | Direction | QoS | Retained | Payload example |
|---|---|---|---|---|
| `<root>/dev01/telemetry` | ESP32 → NR | 1 | no | `{"ts":1766073600,"flow":6.4,"total":152.3,"today":38.1,"valve":"open","state":"IN_USE","rssi":-58}` (every 2 s) |
| `<root>/dev01/alert` | ESP32 → NR | 1 | no | `{"ts":…,"type":"CONTINUOUS_FLOW","flow":0.8,"duration_s":60,"action":"VALVE_CLOSED"}` |
| `<root>/dev01/status` | ESP32 → NR | 1 | **yes** | `online` / `offline` (**sent as the LWT**) |
| `<root>/dev01/cmd` | NR → ESP32 | 1 | no | `{"valve":"close"}` · `{"reset":true}` |
| `<root>/dev01/config` | NR → ESP32 | 1 | **yes** | `{"maxFlow":20,"contLimitS":60,"leakMinFlow":0.3}` |
| `<root>/dev01/ack` | ESP32 → NR | 1 | no | `{"cmd":"valve","result":"closed"}` |

---

## 5. Leak-detection logic

**Edge (ESP32). This is safety-critical, so it also runs offline.** It is a state machine:
`IDLE → IN_USE → LEAK_ALARM (valve closed) → (reset from dashboard or button) → IDLE`

| Rule | Condition (demo value / real value) | Action |
|---|---|---|
| **Burst pipe** | flow > `maxFlow` (20 L/min) for more than 10 s | Close the valve, red LED, buzzer, alert |
| **Continuous flow** | flow > `leakMinFlow` (0.3 L/min) with no pause for more than `contLimitS` (demo 60 s / real 30 min) | Close the valve, alert |
| **Excess volume** | a single continuous use > 200 L | Alert, then close the valve |

**Backend (Node-RED). Analytics and history:**
- **Night-time minimum flow**: any flow between 01:00 and 05:00 → "possible drip leak" warning
- **Daily quota**: today's litres above the user limit → warning
- **Stale device**: no telemetry for 30 s, or `status=offline` (LWT) → "Device offline" banner
- **Data validation**: reject negative or impossible values (> 60 L/min) and log them as sensor faults
- Daily/hourly consumption totals for the bar charts

---

## 6. Failure behaviour (5 rubric points)

| Failure | System response |
|---|---|
| Wi-Fi lost | Non-blocking reconnect with exponential backoff. **Leak rules keep running locally.** |
| MQTT broker down | Readings go into a RAM ring buffer (e.g. the last 300 samples), which is **flushed when the connection comes back** |
| ESP32 crashes or loses power | The broker publishes the **LWT `offline`** and the dashboard shows the device as offline. A hardware watchdog reboots it. |
| Command while the ESP32 is off | `COMMAND_FAILED` after 5 s without an ack; "close" waits and is sent on reconnect, "open" is never sent late |
| Node-RED down | The ESP32 still protects the pipe. The retained `config` survives restarts. |
| Bad sensor data | Plausibility checks on both the edge and the backend, logged as `SENSOR_FAULT` |
| Valve stuck (flow > 0 after closing) | Alarm + alert `VALVE_FAILURE`; the device cycles the valve up to 3 times; if water still flows, `VALVE_STUCK`: close the main valve by hand |

---

## 7. Dashboard (Node-RED Dashboard 2.0) pages

1. **Live**: flow gauge (L/min), total and today litres, valve state, device online/offline, RSSI, alarm banner
2. **History**: flow line chart (last hour/day), daily consumption bar chart, CSV export
3. **Alerts**: table of alerts from SQLite with time, type and action
4. **Control & settings**: valve open/close switch, **reset alarm** button, threshold sliders (published as retained `config`)

---

## 8. Test scenarios (need ≥ 3; we plan 6)

| # | Scenario | Input (Wokwi slider) | Expected |
|---|---|---|---|
| T1 | Normal use | 6 L/min for 30 s, then 0 | State IN_USE → IDLE, about 3 L added, chart updates, no alert |
| T2 | Burst pipe | 30 L/min | After 10 s: valve closes, alert `BURST`, red LED and buzzer |
| T3 | Continuous small leak | 0.8 L/min for > 60 s | Alert `CONTINUOUS_FLOW`, valve closes |
| T4 | Return to normal | "Reset" on the dashboard with flow at 0 | Valve opens, state IDLE, ack received |
| T5 | Network failure | Stop the broker or Node-RED for 30 s, then start it again | Device keeps protecting. Buffered data appears after reconnect with no gap. |
| T6 | Device offline | Stop the Wokwi simulation | The LWT `offline` reaches the dashboard within the keep-alive time |

**Automation:** a `pytest` + `paho-mqtt` script publishes synthetic telemetry and alerts, then checks that Node-RED
reacts correctly (for example, an alert row is stored and a `cmd` is sent). Optionally, `wokwi-cli` scenario files can
drive the simulator in CI.

---

## 9. Repository layout (to be created)

```
water_flow/
├── firmware/              # Wokwi project
│   ├── platformio.ini     # board + lib_deps
│   ├── src/main.cpp       # firmware
│   ├── include/secrets.h  # Wi-Fi/MQTT credentials (git-ignored)
│   ├── diagram.json       # circuit
│   ├── wokwi.toml         # firmware + custom chip paths
│   └── chips/yf-s201.chip.{c,json}
├── node-red/flows.json    # exported backend + dashboard
├── config/mosquitto/     # broker config + ACL
├── scripts/setup_mosquitto.sh
├── tests/test_scenarios.py + requirements.txt
├── .env                   # MQTT credentials (git-ignored)
├── docs/                  # report, architecture diagram, screenshots
└── README.md              # how to reproduce the demo
```

---

## 10. What is installed (done 18 Dec 2026)

| What | Status / how |
|---|---|
| Node.js 22, **Node-RED 5.0.12**, Docker, Python 3.12, VS Code, git | Were already there |
| **Mosquitto** broker + `mosquitto_pub/sub` | `apt`. Private config installed by `sudo bash scripts/setup_mosquitto.sh` |
| **sqlite3** CLI, **python3-venv/pip** | `apt` |
| **MQTT Explorer** (GUI) | `snap` |
| Node-RED **@flowfuse/node-red-dashboard** (Dashboard 2.0) + **node-red-node-sqlite** | `npm` in `~/.node-red` (restart Node-RED to load them) |
| Python venv `.venv` with **paho-mqtt**, **pytest** | `python3 -m venv .venv && .venv/bin/pip install -r tests/requirements.txt` |
| VS Code **Wokwi for VS Code** (`wokwi.wokwi-vscode`) + **PlatformIO IDE** | `code --install-extension …` |
| *(optional, not installed)* **wokwi-cli** | Only for compiling the custom chip or headless sim tests: `curl -L https://wokwi.com/ci/install.sh \| sh`. Docker image `wokwi/builder-clang-wasm` is an alternative for compiling the chip. |

### Manual one-time steps
1. **Wokwi licence:** in VS Code, press `F1` → **Wokwi: Request a New License** → sign in at wokwi.com → confirm. It must be renewed periodically.
2. **Restart Node-RED** so the new nodes load.
3. The first time you open the project in PlatformIO, it downloads the ESP32 toolchain (a few minutes).

### Arduino libraries (declared in `platformio.ini` `lib_deps`, downloaded automatically by PlatformIO)
`bblanchon/ArduinoJson`, `marcoschwartz/LiquidCrystal_I2C` (MQTT uses the `esp-mqtt` client built into the ESP-IDF framework, so no MQTT library is listed)

---

## 11. Decision: fully private, all on our machine

```
Wokwi for VS Code (simulated ESP32) --Wi-Fi "Wokwi-GUEST"--> bundled Wokwi Private IoT Gateway (runs on the laptop)
   --> host.wokwi.internal:1883 = local Mosquitto (127.0.0.1, auth + ACL) <--> Node-RED :1880 <--> browser dashboard
```

- Firmware is built by **PlatformIO** and run by the Wokwi extension from `wokwi.toml` (`firmware = '.pio/build/esp32dev/firmware.bin'`).
- The ESP32 connects to **`host.wokwi.internal`** port 1883 with user `swm-dev01`.
- The custom flow-sensor chip is declared in `wokwi.toml` as `[[chip]] name = 'yf-s201'  binary = 'chips/yf-s201.chip.wasm'`.
- Failure tests are easy: `sudo systemctl stop mosquitto` (T5), stop the simulator (T6).
- ✅ **Gateway verified on 18 Dec 2026** with `experiments/mqtt_hello` on the free *Community* licence. The ESP32 got the private-gateway IP `10.13.37.2`, connected to `host.wokwi.internal:1883` as `swm-dev01` while the broker is bound to 127.0.0.1, published retained `status=online` and telemetry every 2 s, and received a command sent by the backend user.

---

## 12. Suggested split of work

| Hamza | Osaid |
|---|---|
| Wokwi circuit, custom flow-sensor chip, ESP32 firmware (ISR, state machine, MQTT, buffering) | Node-RED backend (validation, SQLite, analytics, alerts), Dashboard 2.0 pages |
| Edge test scenarios T1–T3 | Automated pytest checks, T4–T6 |
| Report: hardware, firmware, failure handling | Report: platform, data flow, testing |

Both: architecture diagram, README, presentation.

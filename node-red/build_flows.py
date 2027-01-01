"""Generate node-red/flows.json (Smart Water Management backend + Dashboard 2.0).

The generated file contains NO secrets: the MQTT credentials and the SQLite
path are filled in at deploy time by node-red/deploy.py (from the project .env).

    python3 node-red/build_flows.py      # writes node-red/flows.json
    python3 node-red/deploy.py           # pushes it to the running Node-RED

You can keep editing the flows in the Node-RED editor afterwards; export them
back to node-red/flows.json (Menu > Export) if you do.

Tabs
  SWM · Backend    MQTT ingest -> validation -> SQLite, analytics, alerts, HTTP API
  SWM · Dashboard  Dashboard 2.0 pages (Live / History / Alerts / Control) + downlink
"""
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "flows.json"
DEVICE_ROOT = "swm"
DEVICE = "dev01"

nodes = []


def nid(name: str) -> str:
    """Stable 16-hex node id derived from a readable name."""
    return hashlib.sha1(name.encode()).hexdigest()[:16]


def add(key, type_, **props):
    node = {"id": nid(key), "type": type_}
    node.update(props)
    nodes.append(node)
    return node["id"]


def wires(*outputs):
    """wires(["a","b"], ["c"]) -> [[id(a), id(b)], [id(c)]]"""
    return [[nid(n) for n in out] for out in outputs]


# =========================================================================== config nodes
add("broker", "mqtt-broker", name="Local Mosquitto (private)", broker="127.0.0.1", port="1883",
    clientid="nodered-swm-backend", autoConnect=True, usetls=False, protocolVersion="4", keepalive="30",
    # persistent session: the broker keeps our subscriptions and queues QoS1 messages while we are away
    cleansession=False, autoUnsubscribe=True,
    birthTopic=f"{DEVICE_ROOT}/backend/status", birthQos="1", birthRetain="true", birthPayload="online", birthMsg={},
    closeTopic=f"{DEVICE_ROOT}/backend/status", closeQos="1", closeRetain="true", closePayload="offline", closeMsg={},
    willTopic=f"{DEVICE_ROOT}/backend/status", willQos="1", willRetain="true", willPayload="offline", willMsg={},
    userProps="", sessionExpiry="")
add("db", "sqlitedb", db="__DB_PATH__", mode="RWC")

add("ui_base", "ui-base", name="Smart Water", path="/dashboard", appIcon="", includeClientData=True,
    acceptsClientConfig=["ui-notification", "ui-control"], showPathInSidebar=False, headerContent="page",
    navigationStyle="default", titleBarStyle="default", showReconnectNotification=True,
    notificationDisplayTime=1, showDisconnectNotification=True, allowInstall=False, allowDebugView=False)
add("ui_theme", "ui-theme", name="Water theme",
    colors={"surface": "#0b4f6c", "primary": "#0b7fab", "bgPage": "#eef5f9", "groupBg": "#ffffff",
            "groupOutline": "#cfe3ec"},
    sizes={"density": "default", "pagePadding": "12px", "groupGap": "12px", "groupBorderRadius": "8px",
           "widgetGap": "12px"})

BREAKPOINTS = [{"name": "Default", "px": 0, "cols": 3}, {"name": "Tablet", "px": 576, "cols": 6},
               {"name": "Small Desktop", "px": 768, "cols": 9}, {"name": "Desktop", "px": 1024, "cols": 12}]


def page(key, name, path, icon, order):
    add(key, "ui-page", name=name, ui=nid("ui_base"), path=path, icon=icon, layout="grid",
        theme=nid("ui_theme"), breakpoints=BREAKPOINTS, order=order, className="", visible="true",
        disabled="false")


def group(key, name, page_key, width, order):
    add(key, "ui-group", name=name, page=nid(page_key), width=str(width), height="1", order=order,
        showTitle=True, className="", visible="true", disabled="false", groupType="default")


page("pg_live", "Live", "/live", "water", 1)
page("pg_history", "History", "/history", "chart-line", 2)
page("pg_alerts", "Alerts", "/alerts", "alert", 3)
page("pg_control", "Control", "/control", "tune", 4)

group("g_flow", "Flow now", "pg_live", 4, 1)
group("g_device", "Device", "pg_live", 4, 2)
group("g_usage", "Consumption", "pg_live", 4, 3)
group("g_livechart", "Live flow (last 10 min)", "pg_live", 12, 4)
group("g_range", "Range & summary", "pg_history", 12, 1)
group("g_histchart", "Flow history (L/min)", "pg_history", 12, 2)
group("g_daily", "Daily consumption (L)", "pg_history", 12, 3)
group("g_alertlog", "Alert log", "pg_alerts", 12, 1)
group("g_export", "Export logged data (CSV)", "pg_alerts", 12, 2)
group("g_valve", "Valve & alarm", "pg_control", 4, 1)
group("g_thresholds", "Device thresholds (edge)", "pg_control", 4, 2)
group("g_backendcfg", "Backend analytics", "pg_control", 4, 3)
group("g_cmdlog", "Command log", "pg_control", 12, 4)

# =========================================================================== tabs
TAB_B = add("tab_backend", "tab", label="SWM · Backend", disabled=False,
            info="MQTT ingest → validation → SQLite storage, backend analytics, alerts, HTTP API.")
TAB_D = add("tab_dashboard", "tab", label="SWM · Dashboard", disabled=False,
            info="Dashboard 2.0 pages and the downlink (commands / config) to the ESP32.")


def fn(key, tab, x, y, code, outputs=1, out=None, label=None, init=""):
    code = code.replace("{DEVICE}", DEVICE)   # placeholder for plain (non f-string) function bodies
    add(key, "function", z=tab, name=label or key, func=code.strip(), outputs=outputs, timeout=0, noerr=0,
        initialize=init.strip(), finalize="", libs=[], x=x, y=y, wires=wires(*(out or [[]] * outputs)))


def mqtt_in(key, tab, x, y, topic, datatype, out, label=None):
    add(key, "mqtt in", z=tab, name=label or topic, topic=topic, qos="1", datatype=datatype,
        broker=nid("broker"), nl=False, rap=True, rh=0, inputs=0, x=x, y=y, wires=wires(out))


def mqtt_out(key, tab, x, y, label):
    add(key, "mqtt out", z=tab, name=label, topic="", qos="", retain="", respTopic="", contentType="",
        userProps="", correl="", expiry="", broker=nid("broker"), x=x, y=y, wires=[])


def sqlite(key, tab, x, y, out, mode="msg.topic", sql="", label=None):
    add(key, "sqlite", z=tab, mydb=nid("db"), sqlquery=mode, sql=sql, name=label or key, x=x, y=y,
        wires=wires(out))


def inject(key, tab, x, y, out, repeat="", once=True, delay="1", topic="", label=None):
    add(key, "inject", z=tab, name=label or key, props=[{"p": "payload"}, {"p": "topic", "vt": "str"}],
        repeat=repeat, crontab="", once=once, onceDelay=delay, topic=topic, payload="", payloadType="date",
        x=x, y=y, wires=wires(out))


def link_out(key, tab, x, y, targets, label):
    add(key, "link out", z=tab, name=label, mode="link", links=[nid(t) for t in targets], x=x, y=y)


def link_in(key, tab, x, y, sources, out, label):
    add(key, "link in", z=tab, name=label, links=[nid(s) for s in sources], x=x, y=y, wires=wires(out))


def debug(key, tab, x, y, label):
    add(key, "debug", z=tab, name=label, active=True, tosidebar=True, console=False, tostatus=False,
        complete="true", targetType="full", statusVal="", statusType="auto", x=x, y=y, wires=[])


def comment(key, tab, x, y, text, info=""):
    add(key, "comment", z=tab, name=text, info=info, x=x, y=y, wires=[])


# =========================================================================== BACKEND TAB
comment("c_ingest", TAB_B, 190, 40, "① Telemetry ingest: validate → enrich → store → live",
        "Every message on swm/<device>/telemetry is validated, the consumed litres since the previous "
        "sample are computed (handles device restarts), night-time flow is analysed, then the row is "
        "stored in SQLite and the latest snapshot is pushed to the dashboard.")

mqtt_in("mq_tel", TAB_B, 150, 100, f"{DEVICE_ROOT}/+/telemetry", "json", ["f_validate"])
fn("f_validate", TAB_B, 400, 100, r"""
// Validate + enrich one telemetry message from an ESP32 node.
// Outputs: 1 -> SQLite insert, 2 -> live dashboard, 3 -> backend alert, 4 -> reload live chart (after a backlog flush)
const d = msg.payload;
const device = msg.topic.split('/')[1];
const now = Date.now();
const isNum = (v) => typeof v === 'number' && Number.isFinite(v);

// ---- 1. validation (reject impossible / malformed data instead of storing it)
const problems = [];
if (typeof d !== 'object' || d === null) problems.push('payload is not a JSON object');
else {
    if (!isNum(d.flow) || d.flow < 0 || d.flow > 60) problems.push('flow out of range');
    if (!isNum(d.total) || d.total < 0) problems.push('total invalid');
    if (!['IDLE', 'IN_USE', 'ALARM'].includes(d.state)) problems.push('unknown state');
    if (!['open', 'closed'].includes(d.valve)) problems.push('unknown valve state');
    if (d.valve_fault !== undefined && !['none', 'retrying', 'stuck'].includes(d.valve_fault)) problems.push('unknown valve fault');
}
if (problems.length) {
    node.status({ fill: 'red', shape: 'ring', text: 'rejected: ' + problems[0] });
    return [null, null, { payload: { device, ts: now, type: 'INVALID_DATA', origin: 'backend',
        details: problems.join('; ') + ' | ' + JSON.stringify(d).slice(0, 160) } }, null];
}

// ---- 1b. QoS 1 is "at least once": drop a message we have already stored (same boot uptime + seq)
const msgKey = `${d.boot ?? 'x'}-${d.seq}-${d.boot === undefined ? d.up : ''}`;
const seen = context.get('seen_' + device) || [];
if (seen.includes(msgKey)) { node.status({ fill: 'grey', shape: 'ring', text: 'duplicate dropped' }); return null; }
seen.push(msgKey);
if (seen.length > 200) seen.shift();
context.set('seen_' + device, seen);

// ---- 2. enrichment
// Timestamps: a live sample is stamped with its arrival time and teaches us the device clock offset
// (the Wokwi simulation runs slower than real time, so the device clock drifts). A buffered sample
// (sent late after an outage) gets its device time corrected by that offset.
const devTs = d.ts > 1700000000 ? d.ts * 1000 : null;
let ts = now;
if (!d.buffered && devTs) global.set('clockOffset_' + device, now - devTs);
const offset = global.get('clockOffset_' + device);
if (d.buffered && devTs && offset !== undefined) ts = Math.min(devTs + offset, now);
// Litres consumed = growth of the highest meter reading seen in this boot. Robust to QoS 1
// re-deliveries arriving out of order (an older sample adds 0) and to device restarts.
const meterKey = 'meter_' + device;
let meter = context.get(meterKey);
let delta = 0;
if (!meter) {
    meter = { boot: d.boot, max: d.total };              // backend just started: count from here
} else if (d.boot !== undefined && d.boot !== meter.boot) {
    // device restarted: its meter either continued (saved in flash) or restarted from 0
    const base = d.total >= meter.max ? meter.max : 0;
    meter = { boot: d.boot, max: base };
}
if (d.total > meter.max) {
    delta = d.total - meter.max;
    meter.max = d.total;
}
context.set(meterKey, meter);
delta = Math.round(delta * 1000) / 1000;

const row = { device, ts, received: now, boot: d.boot ?? null, seq: d.seq ?? null, flow: d.flow, total: d.total, delta_l: delta,
              event_l: d.event_l ?? 0, state: d.state, valve: d.valve, rssi: d.rssi ?? null,
              buffered: d.buffered ? 1 : 0 };
const dbMsg = { params: Object.fromEntries(Object.entries(row).map(([k, v]) => ['$' + k, v])) };

// ---- 3. backend analytic: water moving during the night window = probable hidden leak
const cfg = global.get('backendCfg') || { dailyQuotaL: 500, nightStart: 1, nightEnd: 5 };
const h = new Date(ts).getHours();
const inNight = cfg.nightStart <= cfg.nightEnd
    ? (h >= cfg.nightStart && h < cfg.nightEnd)
    : (h >= cfg.nightStart || h < cfg.nightEnd);       // window across midnight, e.g. 23 -> 5
const night = context.get('night_' + device) || { run: 0, lastAlert: 0 };
let alertMsg = null;
if (inNight && d.flow >= 0.2) {
    night.run++;
    if (night.run >= 3 && now - night.lastAlert > 3600e3) {
        night.lastAlert = now;
        alertMsg = { payload: { device, ts, type: 'NIGHT_FLOW', origin: 'backend', flow: d.flow,
            details: `water flowing inside the night window ${cfg.nightStart}:00-${cfg.nightEnd}:00` } };
    }
} else night.run = 0;
context.set('night_' + device, night);

// ---- 4. live snapshot (buffered samples are history: they must not overwrite "now")
const snap = global.get('device_' + device) || { device };
snap.lastSeen = now;
snap.online = true;
snap.stale = false;
if (!d.buffered) Object.assign(snap, row, { valve_fault: d.valve_fault ?? 'none' });   // live only, not a DB column
global.set('device_' + device, snap);

node.status({ fill: d.state === 'ALARM' ? 'red' : 'green', shape: 'dot',
              text: `${d.flow} L/min · ${d.state}${d.buffered ? ' · buffered' : ''}` });
return [dbMsg, d.buffered ? null : { topic: 'telemetry', payload: snap }, alertMsg,
        d.buffered ? { payload: 'reload' } : null];
""", outputs=4, out=[["sq_ins_tel"], ["lo_live"], ["f_alert_sink"], ["t_reload"]],
   label="Validate + enrich + night-flow analytic")
sqlite("sq_ins_tel", TAB_B, 700, 60, [], mode="prepared", label="INSERT telemetry",
       sql="INSERT INTO telemetry (device, ts, received, boot, seq, flow, total, delta_l, event_l, state, valve, rssi, "
           "buffered) VALUES ($device, $ts, $received, $boot, $seq, $flow, $total, $delta_l, $event_l, $state, $valve, "
           "$rssi, $buffered)")
link_out("lo_live", TAB_B, 655, 100, ["li_live"], "to dashboard: live")
add("t_reload", "trigger", z=TAB_B, name="after backlog flush (3 s quiet)", op1="", op2="reload", op1type="nul",
    op2type="str", duration="3", extend=True, overrideDelay=False, units="s", reset="", bytopic="all",
    topic="topic", outputs=1, x=700, y=180, wires=wires(["lo_reload"]))
link_out("lo_reload", TAB_B, 895, 180, ["li_reload"], "to dashboard: reload chart")

comment("c_alerts", TAB_B, 170, 260, "② Alerts: edge alerts + backend alerts → SQLite → dashboard")
mqtt_in("mq_alert", TAB_B, 140, 320, f"{DEVICE_ROOT}/+/alert", "json", ["f_edge_alert"])
fn("f_edge_alert", TAB_B, 380, 320, r"""
// Normalise an alert raised by the ESP32 (edge) into an alert record
const d = msg.payload || {};
const device = msg.topic.split('/')[1];
const offset = global.get('clockOffset_' + device);   // learnt from live telemetry
const late = d.buffered && d.ts > 1700000000 && offset !== undefined;
msg.payload = {
    device,
    ts: late ? Math.min(d.ts * 1000 + offset, Date.now()) : Date.now(),
    type: d.type || 'UNKNOWN', origin: 'edge',
    flow: d.flow ?? null, duration_s: d.duration_s ?? null, event_l: d.event_l ?? null,
    action: d.action || 'NONE', source: d.source || null,
    details: [{ VALVE_FAILURE: 'valve closed but water still flows: the device is trying to free it',
                VALVE_STUCK: 'the valve cannot stop the water: CLOSE THE MAIN VALVE BY HAND',
                FLOW_STOPPED: 'the water has stopped after a valve fault; check the valve, then reset the alarm' }[d.type],
              d.buffered ? 'delivered late (was buffered on the device while offline)' : null]
        .filter(Boolean).join('; ') || null,
};
return msg;
""", out=[["f_alert_sink"]], label="Edge alert → record")

mqtt_in("mq_status", TAB_B, 140, 380, f"{DEVICE_ROOT}/+/status", "utf8", ["f_status"])
fn("f_status", TAB_B, 380, 380, r"""
// Device online/offline (retained "online" + Last Will "offline")
if (msg.payload !== 'online' && msg.payload !== 'offline') return null;   // cleared retained message
const device = msg.topic.split('/')[1];
if (device === 'backend') return null;   // Node-RED's own birth/will message (swm/backend/status), not a device
const online = msg.payload === 'online';
const snap = global.get('device_' + device) || { device };
const was = snap.online;
snap.online = online;
snap.statusChangedAt = Date.now();
if (!online) snap.stale = false;
global.set('device_' + device, snap);
node.status({ fill: online ? 'green' : 'red', shape: 'dot', text: device + ' ' + msg.payload });
let alert = null;
const type = online ? 'DEVICE_ONLINE' : 'DEVICE_OFFLINE';
const last = context.get('lastAlert_' + device) || {};
const repeat = last.type === type && Date.now() - last.at < 10000;   // same event delivered twice (e.g. broker restart)
if (was !== undefined && was !== online && !repeat) {
    context.set('lastAlert_' + device, { type, at: Date.now() });
    alert = { payload: { device, ts: Date.now(), type, origin: 'backend',
        details: online ? 'device (re)connected to the broker' : 'Last Will received: device lost its connection' } };
}
return [alert, { topic: 'status', payload: snap }];
""", outputs=2, out=[["f_alert_sink"], ["lo_live"]], label="Online / offline (LWT)")

inject("i_watchdog", TAB_B, 160, 440, ["f_stale"], repeat="5", label="every 5 s")
fn("f_stale", TAB_B, 380, 440, r"""
// Broker still says "online" but no telemetry for 30 s -> firmware stuck / data path broken
const now = Date.now();
const out = [[], []];
for (const key of global.keys().filter((k) => k.startsWith('device_'))) {
    const s = global.get(key);
    if (!s.online || !s.lastSeen) continue;
    if (now - s.lastSeen > 30000 && !s.stale) {
        s.stale = true;
        global.set(key, s);
        out[0].push({ payload: { device: s.device, ts: now, type: 'DATA_STALE', origin: 'backend',
            details: `no telemetry for ${Math.round((now - s.lastSeen) / 1000)} s while connected` } });
        out[1].push({ topic: 'status', payload: s });
    }
}
return out;
""", outputs=2, out=[["f_alert_sink"], ["lo_live"]], label="Stale-data watchdog (30 s)")

inject("i_daily", TAB_B, 160, 500, ["f_today_q"], repeat="15", label="every 15 s")
fn("f_today_q", TAB_B, 370, 500, r"""
const start = new Date(); start.setHours(0, 0, 0, 0);
msg.topic = `SELECT device, ROUND(SUM(delta_l), 2) AS today, ROUND(MAX(flow), 2) AS peak, COUNT(*) AS samples
             FROM telemetry WHERE ts >= ${start.getTime()} GROUP BY device`;
msg.payload = [];
return msg;
""", out=[["sq_today"]], label="query today's consumption")
sqlite("sq_today", TAB_B, 570, 500, ["f_quota"], label="SQL today")
fn("f_quota", TAB_B, 780, 500, r"""
// Daily consumption per device + quota analytic (one alert per device per day)
const cfg = global.get('backendCfg') || { dailyQuotaL: 500 };
const day = new Date().toDateString();
const out = [[], []];
for (const r of msg.payload) {
    const key = 'device_' + r.device;
    const s = global.get(key) || { device: r.device };
    s.todayL = r.today || 0;
    s.todayPeak = r.peak || 0;
    global.set(key, s);
    out[1].push({ topic: 'status', payload: s });
    const flag = `quota_${r.device}_${day}`;
    if (s.todayL > cfg.dailyQuotaL && !context.get(flag)) {
        context.set(flag, true);
        out[0].push({ payload: { device: r.device, ts: Date.now(), type: 'DAILY_QUOTA', origin: 'backend',
            details: `today ${s.todayL} L > quota ${cfg.dailyQuotaL} L` } });
    }
}
return out;
""", outputs=2, out=[["f_alert_sink"], ["lo_live"]], label="Daily total + quota analytic")

fn("f_alert_sink", TAB_B, 700, 340, r"""
// Single entry point for every alert (edge + backend): store it and notify the dashboard
const a = msg.payload;
const row = {
    device: a.device, ts: a.ts || Date.now(), received: Date.now(), type: a.type, origin: a.origin || 'backend',
    flow: a.flow ?? null, duration_s: a.duration_s ?? null, event_l: a.event_l ?? null,
    action: a.action || 'NONE', source: a.source || null, details: a.details || null,
};
const severity = a.severity || {
    BURST: 'critical', CONTINUOUS_FLOW: 'critical', EXCESS_VOLUME: 'critical', VALVE_FAILURE: 'critical',
    VALVE_STUCK: 'critical',
    NIGHT_FLOW: 'warning', DAILY_QUOTA: 'warning', DEVICE_OFFLINE: 'warning', DATA_STALE: 'warning',
    SENSOR_FAULT: 'warning', INVALID_DATA: 'warning', COMMAND_FAILED: 'warning',
}[row.type] || 'info';
row.severity = severity;
const dbMsg = { params: Object.fromEntries(Object.entries(row).map(([k, v]) => ['$' + k, v])) };
node.status({ fill: severity === 'critical' ? 'red' : severity === 'warning' ? 'yellow' : 'blue', shape: 'dot',
              text: `${row.type} (${row.origin})` });
return [dbMsg, { topic: 'alert', payload: row }];
""", outputs=2, out=[["sq_ins_alert"], ["lo_alert"]], label="Alert sink")
sqlite("sq_ins_alert", TAB_B, 950, 320, [], mode="prepared", label="INSERT alert",
       sql="INSERT INTO alerts (device, ts, received, type, origin, severity, flow, duration_s, event_l, action, "
           "source, details) VALUES ($device, $ts, $received, $type, $origin, $severity, $flow, $duration_s, "
           "$event_l, $action, $source, $details)")
link_out("lo_alert", TAB_B, 915, 360, ["li_alert"], "to dashboard: alert")

comment("c_ack", TAB_B, 190, 580, "③ Commands: send → wait for the ack → confirmed / no response / waiting")
mqtt_in("mq_ack", TAB_B, 140, 630, f"{DEVICE_ROOT}/+/ack", "json", ["f_track"])
link_in("li_cmd", TAB_B, 195, 670, ["lo_cmd"], ["f_track"], "from dashboard: command")
inject("i_tick", TAB_B, 150, 710, ["f_track"], repeat="1", topic="tick", label="every 1 s")
inject("i_restore", TAB_B, 150, 590, ["f_restore_q"], delay="3", label="3 s after start")
fn("f_restore_q", TAB_B, 340, 590, r"""
// After a Node-RED restart: reload the commands that were still open
msg.topic = `SELECT device, ts, command, payload FROM commands WHERE direction = 'sent'
             AND result IN ('awaiting reply', 'waiting for device') ORDER BY ts`;
msg.payload = [];
return msg;
""", out=[["sq_restore"]], label="open commands")
sqlite("sq_restore", TAB_B, 500, 590, ["f_restored"], label="SQL open commands")
fn("f_restored", TAB_B, 660, 590, "return { topic: 'restore', payload: msg.payload || [] };", out=[["f_track"]],
   label="→ tracker")
fn("f_track", TAB_B, 400, 660, r"""
// Every command ends in a clear result: confirmed, refused, NO RESPONSE, not sent, or waiting for the device.
//  * no ack within 5 s           -> NO RESPONSE + COMMAND_FAILED alert
//  * "close" is never forgotten  -> sent again when the device is back (closing late is safe)
//  * open/reset/mute/ping        -> never sent later (an old "open" could restart a leak)
//  * thresholds                  -> retained by the broker, the device reads them when it reconnects
const TIMEOUT = 5000, KEEP = 600000;
const now = Date.now();
const cmds = context.get('cmds') || {};          // key -> { id, device, command, payload, state, at, tries }
const out = [[], [], [], [], [], []];            // mqtt, INSERT, UPDATE, alert, toast, live snapshot
const changed = new Set();
const names = { close: 'Close valve', open: 'Open valve', reset: 'Reset alarm', mute: 'Mute buzzer',
                ping: 'Ping device', config: 'Thresholds' };
const isOpen = (c) => c.state === 'inflight' || c.state === 'queued';
const toast = (text) => out[4].push({ topic: 'toast', payload: text });
const params = (c, result) => ({ params: { $device: c.device, $ts: c.id, $result: result } });
function setState(c, state, result) {
    c.state = state;
    if (state === 'done') c.doneAt = now;
    out[2].push(params(c, result));
    changed.add(c.device);
}
function publish(c) {
    c.state = 'inflight'; c.at = now; c.tries = (c.tries || 0) + 1;
    out[0].push(c.command === 'config'
        ? { topic: `swm/${c.device}/config`, payload: c.payload, qos: 1, retain: true }
        : { topic: `swm/${c.device}/cmd`, payload: { ...c.payload, id: String(c.id) }, qos: 1, retain: false });
}
// The ack only says "I applied what the broker gave me". Is that really what the user asked for? (A message
// published while the broker itself was down is lost, and the device would then confirm the OLD thresholds.)
function sameConfig(c) {
    const kept = global.get('deviceConfig') || {};
    return Object.keys(c.payload).every((k) => kept[k] === c.payload[k]);
}
function confirm(c, d) {
    const ok = !/invalid|rejected/.test(d.result);
    setState(c, 'done', `${ok ? 'confirmed' : 'refused'}: ${d.result}`);
    toast(`${ok ? '✅' : '❌'} ${c.device} confirmed ${d.cmd}: ${d.result} (state ${d.state}, valve ${d.valve})`);
}

if (msg.topic === 'send') {
    const { device, command, payload } = msg;
    const mine = Object.values(cmds).filter((c) => c.device === device && isOpen(c));
    // A newer valve command (or new thresholds) replaces the older one. "reset" also opens the valve.
    const group = command === 'config' ? ['config'] : ['close', 'open', 'reset'];
    const replaced = group.includes(command) ? mine.filter((c) => group.includes(c.command)) : [];
    const cancelled = replaced.some((c) => c.command === 'close' && c.state === 'queued') && command !== 'close';
    for (const c of replaced) setState(c, 'done', `replaced by ${command}`);

    let id = now;
    while (cmds[device + id]) id++;
    const c = { id, device, command, payload, at: now, tries: 0 };
    cmds[device + id] = c;
    const offline = (global.get('device_' + device) || {}).online === false;
    let result = 'awaiting reply';
    if (!offline) {
        publish(c);
        toast(`📤 "${names[command]}" sent to ${device}, waiting for confirmation…`);
    } else if (command === 'config') {
        publish(c);
        c.state = 'queued';
        result = 'waiting for device';
        toast(`⏳ ${device} is offline. The thresholds are saved and will be applied when it reconnects.`);
    } else if (command === 'close') {
        c.state = 'queued';
        result = 'waiting for device';
        toast(`⚠️ ${device} is OFFLINE: the valve did not move. It will be closed when the device is back. ` +
              'If this is urgent, close the main valve by hand.');
    } else {
        c.state = 'done'; c.doneAt = now;
        result = 'not sent: device offline';
        toast(`❌ ${device} is OFFLINE: "${names[command]}" was not sent.` +
              (cancelled ? ' The waiting "Close valve" is cancelled.' : ''));
    }
    out[1].push({ params: { $device: device, $ts: id, $direction: 'sent', $command: command,
                            $payload: JSON.stringify(payload), $result: result } });
    changed.add(device);
} else if (msg.topic === 'restore') {
    for (const r of msg.payload) {
        if (cmds[r.device + r.ts]) continue;
        const c = { id: r.ts, device: r.device, command: r.command, payload: JSON.parse(r.payload), at: r.ts, tries: 0 };
        cmds[r.device + r.ts] = c;
        const newer = Object.values(cmds).some((o) => o !== c && o.device === c.device && o.id > c.id &&
                                                      ['close', 'open', 'reset'].includes(o.command));
        if (c.command === 'config' && (context.get('cfgAck_' + c.device) || 0) > c.id && sameConfig(c)) setState(c, 'done', 'confirmed: applied');
        else if (c.command === 'config' || (c.command === 'close' && !newer)) setState(c, 'queued', 'waiting for device');
        else setState(c, 'done', newer && c.command === 'close' ? 'replaced' : 'NO RESPONSE');
    }
} else if (/\/ack$/.test(msg.topic || '')) {
    const d = msg.payload || {};
    const device = msg.topic.split('/')[1];
    const kinds = d.cmd === 'valve' ? [{ closed: 'close', opened: 'open' }[d.result]] : [d.cmd];
    if (d.cmd === 'config') context.set('cfgAck_' + device, now);
    // Commands are matched by id. Threshold acks (and older firmware) have none: take the newest open one.
    const c = d.id ? cmds[device + d.id]
        : Object.values(cmds).filter((o) => o.device === device && isOpen(o) && kinds.includes(o.command))
            .sort((a, b) => b.id - a.id)[0];
    if (c && c.command === 'config' && !sameConfig(c)) {
        publish(c);                                          // old thresholds were applied: send ours again
        out[2].push(params(c, 'awaiting reply'));
        changed.add(device);
    } else if (c) {
        if (!c.acked) { c.acked = true; confirm(c, d); }     // also when the ack is late; a repeated ack is ignored
    } else {
        if (d.id) out[2].push({ params: { $device: device, $ts: Number(d.id) || 0, $result: `confirmed: ${d.result}` } });
        out[1].push({ params: { $device: device, $ts: now, $direction: 'ack', $command: d.cmd || '?',
                                $payload: JSON.stringify(d), $result: d.result || '?' } });
        toast(`✅ ${device}: ${d.cmd} ${d.result}`);
    }
}

// Checked on every message, at least once per second
for (const [key, c] of Object.entries(cmds)) {
    const s = global.get('device_' + c.device) || {};
    if (c.state === 'done' && now - c.doneAt > KEEP) delete cmds[key];
    if (c.state === 'inflight' && now - c.at >= TIMEOUT) {
        if (c.command === 'config') {
            setState(c, 'queued', 'waiting for device');
            toast(`⏳ no reply from ${c.device}. The thresholds are saved and will be applied when it reconnects.`);
            continue;
        }
        const close = c.command === 'close';
        setState(c, close ? 'queued' : 'done', close ? 'waiting for device' : 'NO RESPONSE');
        if (!c.alerted) {
            c.alerted = true;
            out[3].push({ payload: { device: c.device, ts: now, type: 'COMMAND_FAILED', origin: 'backend',
                severity: close ? 'critical' : 'warning', action: close ? 'WAITING_TO_RESEND' : 'NONE',
                details: `"${names[c.command]}" got no reply in ${TIMEOUT / 1000} s. ` + (close
                    ? 'It will be sent again when the device answers. If water is running, close the main valve by hand.'
                    : 'It will not be sent again.') } });
        }
    } else if (c.state === 'queued' && c.command === 'close' && s.online) {
        // only when the device showed a sign of life after our last attempt; slow down after 3 attempts
        const alive = Math.max(s.lastSeen || 0, s.statusChangedAt || 0) > c.at;
        if (alive && (c.tries < 3 || s.statusChangedAt > c.at || now - c.at > 60000)) {
            publish(c);
            out[2].push(params(c, 'awaiting reply'));
            toast(`📤 ${c.device} is back: sending the waiting "Close valve"…`);
            changed.add(c.device);
        }
    }
}
context.set('cmds', cmds);

for (const device of changed) {                  // show what is still waiting on the device card
    const s = global.get('device_' + device) || { device };
    s.waiting = Object.values(cmds).filter((c) => c.device === device && c.state === 'queued')
        .map((c) => names[c.command]).join(', ') || null;
    global.set('device_' + device, s);
    out[5].push({ topic: 'status', payload: s });
}
return out.some((o) => o.length) ? out : null;
""", outputs=6, out=[["mq_out_b"], ["sq_ins_cmd"], ["sq_upd_cmd"], ["f_alert_sink"], ["lo_toast"], ["lo_live"]],
   label="Command tracker")
mqtt_out("mq_out_b", TAB_B, 680, 630, "MQTT downlink (cmd / config)")
sqlite("sq_ins_cmd", TAB_B, 680, 660, ["lo_cmdlog"], mode="prepared", label="INSERT command",
       sql="INSERT INTO commands (device, ts, direction, command, payload, result) VALUES ($device, $ts, "
           "$direction, $command, $payload, $result)")
sqlite("sq_upd_cmd", TAB_B, 680, 690, ["lo_cmdlog"], mode="prepared", label="UPDATE result",
       sql="UPDATE commands SET result = $result WHERE device = $device AND ts = $ts AND direction = 'sent'")
link_out("lo_toast", TAB_B, 615, 720, ["li_toast"], "to dashboard: toast")
link_out("lo_cmdlog", TAB_B, 835, 675, ["li_cmdlog"], "to dashboard: command log")

comment("c_db", TAB_B, 140, 720, "④ Database schema, defaults, retention")
inject("i_init", TAB_B, 150, 770, ["f_schema"], delay="0.5", label="on deploy / start")
fn("f_schema", TAB_B, 360, 770, r"""
// Create tables once (idempotent) and set backend defaults
if (!global.get('backendCfg')) global.set('backendCfg', { dailyQuotaL: 500, nightStart: 1, nightEnd: 5 });
global.set('device_backend', undefined);   // clean up a snapshot created by an older version
const stmts = [
    `CREATE TABLE IF NOT EXISTS telemetry (
        id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT NOT NULL, ts INTEGER NOT NULL, received INTEGER,
        seq INTEGER, flow REAL, total REAL, delta_l REAL, event_l REAL, state TEXT, valve TEXT, rssi INTEGER,
        buffered INTEGER DEFAULT 0, boot INTEGER)`,
    `CREATE INDEX IF NOT EXISTS idx_telemetry_ts ON telemetry (ts)`,
    `CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT, ts INTEGER NOT NULL, received INTEGER, type TEXT,
        origin TEXT, severity TEXT, flow REAL, duration_s INTEGER, event_l REAL, action TEXT, source TEXT,
        details TEXT)`,
    `CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts (ts)`,
    `CREATE TABLE IF NOT EXISTS commands (
        id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT, ts INTEGER NOT NULL, direction TEXT, command TEXT,
        payload TEXT, result TEXT)`,
];
return [stmts.map((s) => ({ topic: s, payload: [] }))];
""", out=[["sq_schema"]], label="schema + defaults")
sqlite("sq_schema", TAB_B, 560, 770, ["f_schema_done"], label="SQL schema")
fn("f_schema_done", TAB_B, 760, 770, r"""
const n = (context.get('n') || 0) + 1;
context.set('n', n);
node.status({ fill: 'green', shape: 'dot', text: `schema ok (${n} statements)` });
if (n === 5) return { payload: 'schema-ready' };
return null;
""", out=[["lo_ready"]], label="schema ready")
link_out("lo_ready", TAB_B, 935, 770, ["li_reload"], "to dashboard: reload chart")

inject("i_retention", TAB_B, 160, 830, ["sq_retention"], repeat="21600", delay="30", label="every 6 h")
sqlite("sq_retention", TAB_B, 400, 830, [], mode="fixed", label="DELETE data older than 90 days",
       sql="DELETE FROM telemetry WHERE ts < (CAST(strftime('%s','now') AS INTEGER) - 90*86400) * 1000")

comment("c_http", TAB_B, 160, 900, "⑤ HTTP API: CSV export + JSON status")
add("http_export", "http in", z=TAB_B, name="GET /swm/export/:table", url="/swm/export/:table", method="get",
    upload=False, swaggerDoc="", x=170, y=950, wires=wires(["f_export_q"]))
fn("f_export_q", TAB_B, 400, 950, r"""
// Only whitelisted tables; optional ?days=N (default 7)
const table = String(msg.req.params.table || '').replace(/\.csv$/, '');
const allowed = { telemetry: 'telemetry', alerts: 'alerts', commands: 'commands' };
if (!allowed[table]) {
    msg.statusCode = 404;
    msg.payload = 'unknown table';
    return [null, msg];
}
const days = Math.min(Math.max(parseInt(msg.req.query.days || '7', 10) || 7, 1), 365);
const since = Date.now() - days * 86400e3;
msg.table = table;
msg.topic = `SELECT datetime(ts/1000, 'unixepoch', 'localtime') AS time_local, * FROM ${allowed[table]}
             WHERE ts >= ${since} ORDER BY ts`;
msg.payload = [];
return [msg, null];
""", outputs=2, out=[["sq_export"], ["http_resp"]], label="build export query")
sqlite("sq_export", TAB_B, 610, 940, ["f_csv"], label="SQL export")
fn("f_csv", TAB_B, 790, 940, r"""
const rows = msg.payload || [];
const cols = rows.length ? Object.keys(rows[0]) : ['no data'];
const esc = (v) => v === null || v === undefined ? '' : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v);
msg.payload = [cols.join(','), ...rows.map((r) => cols.map((c) => esc(r[c])).join(','))].join('\n') + '\n';
msg.headers = { 'Content-Type': 'text/csv; charset=utf-8',
                'Content-Disposition': `attachment; filename="swm_${msg.table}_${new Date().toISOString().slice(0, 10)}.csv"` };
return msg;
""", out=[["http_resp"]], label="rows → CSV")
add("http_resp", "http response", z=TAB_B, name="HTTP response", statusCode="", headers={}, x=980, y=980,
    wires=[])
add("http_status", "http in", z=TAB_B, name="GET /swm/api/status", url="/swm/api/status", method="get",
    upload=False, swaggerDoc="", x=160, y=1010, wires=wires(["f_api_status"]))
fn("f_api_status", TAB_B, 400, 1010, r"""
const devices = global.keys().filter((k) => k.startsWith('device_')).map((k) => global.get(k));
msg.payload = { generated: new Date().toISOString(), backendCfg: global.get('backendCfg'),
                deviceConfig: global.get('deviceConfig') || null, devices };
msg.headers = { 'Content-Type': 'application/json' };
return msg;
""", out=[["http_resp"]], label="latest snapshot (JSON)")

# =========================================================================== DASHBOARD TAB
comment("c_live", TAB_D, 160, 40, "① Live page")
link_in("li_live", TAB_D, 110, 100, ["lo_live"], ["f_live_fan"], "live data")
fn("f_live_fan", TAB_D, 320, 100, r"""
// Fan the device snapshot out to the Live page widgets
const s = msg.payload;
if (s.device !== '{DEVICE}') return null;   // this dashboard shows one device (others, e.g. test devices, are still stored)
const out = [null, null, null, null];
if (msg.topic === 'telemetry') {
    out[0] = { payload: s.flow };                                   // gauge
    out[1] = { payload: { t: s.ts, flow: s.flow } };                // live chart point
}
out[2] = { payload: s };                                            // device card
out[3] = { payload: s };                                            // consumption card
return out;
""", outputs=4, out=[["w_gauge"], ["w_livechart"], ["w_device"], ["w_usage"]], label="Live fan-out")
add("w_gauge", "ui-gauge", z=TAB_D, group=nid("g_flow"), name="Flow gauge", order=1, width="4", height="4",
    gtype="gauge-half", gstyle="needle", title="Flow rate", alwaysShowTitle=False, floatingTitlePosition="top-left",
    units="L/min", icon="water", prefix="", suffix="", value="payload", valueType="msg",
    segments=[{"from": "0", "color": "#3fb950"}, {"from": "15", "color": "#d29922"}, {"from": "20", "color": "#f85149"}],
    min=0, max=30, sizeThickness=16, sizeGap=4, sizeKeyThickness=8, styleRounded=True, styleGlow=False,
    className="", x=560, y=60, wires=[])
add("w_livechart", "ui-chart", z=TAB_D, group=nid("g_livechart"), name="Live flow chart", label="Flow (L/min)",
    order=1, chartType="line", category="Flow (L/min)", categoryType="str", xAxisLabel="", xAxisProperty="t",
    xAxisPropertyType="property", xAxisType="time", xAxisFormat="", xAxisFormatType="auto", xmin="", xmax="",
    yAxisLabel="L/min", yAxisProperty="flow", yAxisPropertyType="property", ymin="0", ymax="", bins=10,
    action="append", stackSeries=False, pointShape="false", pointRadius=4, showLegend=False, removeOlder="10",
    removeOlderUnit="60", removeOlderPoints="", colors=["#0b7fab", "#f85149", "#3fb950", "#d29922", "#a371f7",
                                                       "#79c0ff", "#ff7b72", "#56d364", "#e3b341"],
    textColor=["#666666"], textColorDefault=True, gridColor=["#e5e5e5"], gridColorDefault=True, width="12",
    height="6", className="", interpolation="linear", x=570, y=100, wires=[[]])

DEVICE_CARD = r"""
<template>
  <div class="swm">
    <div class="banner" :class="bannerClass">{{ bannerText }}</div>
    <div class="row"><span>Device</span><b>{{ s.device || '—' }}</b></div>
    <div class="row"><span>Connection</span>
      <b :class="s.online ? (s.stale ? 'warn' : 'ok') : 'bad'">{{ s.online ? (s.stale ? 'NO DATA' : 'ONLINE') : 'OFFLINE' }}</b></div>
    <div class="row"><span>Valve</span><b :class="!s.online ? 'warn' : fault || s.valve === 'closed' ? 'bad' : 'ok'">{{ valveText }}</b></div>
    <div v-if="s.waiting" class="row"><span>Waiting for device</span><b class="warn">{{ s.waiting }}</b></div>
    <div class="row"><span>Wi-Fi RSSI</span><b>{{ s.rssi != null ? s.rssi + ' dBm' : '—' }}</b></div>
    <div class="row"><span>Last data</span><b>{{ lastSeen }}</b></div>
  </div>
</template>
<script>
export default {
  computed: {
    s () { return (this.msg && this.msg.payload) || {} },
    fault () { return ['retrying', 'stuck'].includes(this.s.valve_fault) ? this.s.valve_fault : null },
    valveText () { return this.fault ? (this.fault === 'stuck' ? 'STUCK' : 'NOT CLOSING') : (this.s.valve || '—').toUpperCase() + (this.s.valve && !this.s.online ? ' (last known)' : '') },
    bannerClass () { return !this.s.online ? 'b-off' : this.fault ? 'b-alarm' : this.s.state === 'ALARM' ? 'b-alarm' : this.s.state === 'IN_USE' ? 'b-use' : 'b-idle' },
    bannerText () {
      if (!this.s.online) return 'DEVICE OFFLINE'
      if (this.fault === 'stuck') return '🚨 VALVE STUCK, WATER STILL FLOWING: CLOSE THE MAIN VALVE BY HAND'
      if (this.fault) return '🚨 VALVE NOT CLOSING: TRYING TO FREE IT'
      return { ALARM: '🚨 LEAK ALARM: VALVE CLOSED', IN_USE: '💧 WATER IN USE', IDLE: '✅ NO FLOW' }[this.s.state] || '…'
    },
    lastSeen () { return this.s.lastSeen ? new Date(this.s.lastSeen).toLocaleTimeString() : '—' }
  }
}
</script>
<style scoped>
.swm { width: 100%; }
.banner { padding: 10px; border-radius: 6px; text-align: center; font-weight: 700; margin-bottom: 8px; color: #fff; }
.b-idle { background: #2da44e; } .b-use { background: #0b7fab; } .b-alarm { background: #cf222e; animation: blink 1s infinite; } .b-off { background: #6e7781; }
@keyframes blink { 50% { opacity: .55; } }
.row { display: flex; justify-content: space-between; padding: 4px 2px; border-bottom: 1px solid #eef2f5; }
.ok { color: #1a7f37; } .bad { color: #cf222e; } .warn { color: #9a6700; }
</style>
"""
add("w_device", "ui-template", z=TAB_D, group=nid("g_device"), page="", ui="", name="Device card", order=1,
    width="4", height="4", head="", format=DEVICE_CARD.strip(), storeOutMessages=True, passthru=False,
    resendOnRefresh=True, templateScope="local", className="", x=560, y=140, wires=[[]])

USAGE_CARD = r"""
<template>
  <div class="swm">
    <div class="big">{{ fmt(s.todayL) }} <small>L today</small></div>
    <div class="row"><span>Meter total</span><b>{{ fmt(s.total) }} L</b></div>
    <div class="row"><span>Current usage event</span><b>{{ fmt(s.event_l) }} L</b></div>
    <div class="row"><span>Peak flow today</span><b>{{ fmt(s.todayPeak) }} L/min</b></div>
  </div>
</template>
<script>
export default {
  computed: { s () { return (this.msg && this.msg.payload) || {} } },
  methods: { fmt (v) { return v == null ? '—' : Number(v).toFixed(1) } }
}
</script>
<style scoped>
.swm { width: 100%; }
.big { font-size: 2.2em; font-weight: 700; color: #0b7fab; text-align: center; margin: 6px 0 10px; }
.big small { font-size: .4em; color: #57606a; }
.row { display: flex; justify-content: space-between; padding: 4px 2px; border-bottom: 1px solid #eef2f5; }
</style>
"""
add("w_usage", "ui-template", z=TAB_D, group=nid("g_usage"), page="", ui="", name="Consumption card", order=1,
    width="4", height="4", head="", format=USAGE_CARD.strip(), storeOutMessages=True, passthru=False,
    resendOnRefresh=True, templateScope="local", className="", x=570, y=180, wires=[[]])

link_in("li_reload", TAB_D, 110, 240, ["lo_reload", "lo_ready"], ["f_live_q"], "reload live chart")
fn("f_live_q", TAB_D, 320, 240, r"""
msg.kind = 'live';
msg.topic = `SELECT ts AS t, flow FROM telemetry WHERE device = '{DEVICE}' AND ts >= ${Date.now() - 10 * 60e3} ORDER BY ts`;
msg.payload = [];
return msg;
""", out=[["sq_ui"]], label="query last 10 min")

# ---- shared query path for the dashboard
sqlite("sq_ui", TAB_D, 560, 320, ["f_router"], label="SQL (dashboard queries)")
fn("f_router", TAB_D, 780, 320, r"""
// Route query results back to the widget that asked (msg.kind is kept through the sqlite node)
const rows = msg.payload || [];
switch (msg.kind) {
    case 'live':    return [[{ payload: [] }, { payload: rows }], null, null, null, null, null, null];
    case 'history': return [null, [{ payload: [] }, { payload: rows }], null, null, null, null, null];
    case 'daily':   return [null, null, { payload: rows }, null, null, null, null];
    case 'summary': return [null, null, null, { payload: rows[0] || {}, range: msg.rangeLabel }, null, null, null];
    case 'alerts':  return [null, null, null, null, { payload: rows }, null, null];
    case 'cmdlog':  return [null, null, null, null, null, { payload: rows }, null];
    default:        return [null, null, null, null, null, null, msg];
}
""", outputs=7, out=[["w_livechart"], ["w_histchart"], ["w_daily"], ["w_summary"], ["w_alerts"], ["w_cmdlog"],
                     ["dbg_ui"]], label="query result router")
debug("dbg_ui", TAB_D, 1000, 380, "unrouted query result")

# ---- page navigation -> refresh the data of the page being opened
comment("c_nav", TAB_D, 170, 300, "② History / Alerts / Control data")
add("ui_event", "ui-event", z=TAB_D, ui=nid("ui_base"), name="page views", x=110, y=360,
    wires=wires(["f_nav"]))
fn("f_nav", TAB_D, 320, 360, r"""
if (msg.topic !== '$pageview') return null;
const page = (msg.payload && msg.payload.page) || {};
const name = page.name || '';
return [name === 'History' ? { payload: 'refresh' } : null,
        name === 'Alerts' ? { payload: 'refresh' } : null,
        name === 'Control' ? { payload: 'refresh' } : null];
""", outputs=3, out=[["f_hist_q"], ["f_alerts_q"], ["f_cmdlog_q"]], label="page → refresh")

add("w_range", "ui-dropdown", z=TAB_D, group=nid("g_range"), name="History range", label="Time range",
    tooltip="", order=1, width="3", height="1", passthru=False, multiple=False, chips=False, clearable=False,
    options=[{"label": "Last hour", "value": "1h", "type": "str"}, {"label": "Last 6 hours", "value": "6h", "type": "str"},
             {"label": "Last 24 hours", "value": "24h", "type": "str"}, {"label": "Last 7 days", "value": "7d", "type": "str"}],
    payload="", topic="range", topicType="str", className="", typeIsComboBox=True, msgTrigger="onChange",
    x=110, y=420, wires=wires(["f_hist_q"]))
fn("f_hist_q", TAB_D, 320, 420, r"""
// Build the 3 History queries for the selected range (down-sampled to ~300 points)
const ranges = { '1h': 3600, '6h': 6 * 3600, '24h': 86400, '7d': 7 * 86400 };
if (msg.topic === 'range' && ranges[msg.payload]) flow.set('range', msg.payload);
const key = flow.get('range') || '1h';
const sec = ranges[key];
const since = Date.now() - sec * 1000;
const bucket = Math.max(1, Math.floor(sec / 300)) * 1000;    // ms per point
const labels = { '1h': 'last hour', '6h': 'last 6 hours', '24h': 'last 24 hours', '7d': 'last 7 days' };
return [[
    { kind: 'history', payload: [], topic: `SELECT (ts / ${bucket}) * ${bucket} AS t, ROUND(AVG(flow), 2) AS flow
        FROM telemetry WHERE device = '{DEVICE}' AND ts >= ${since} GROUP BY ts / ${bucket} ORDER BY t` },
    { kind: 'summary', rangeLabel: labels[key], payload: [], topic: `SELECT ROUND(SUM(delta_l), 1) AS litres,
        ROUND(MAX(flow), 1) AS peak, ROUND(AVG(flow), 2) AS avg, COUNT(*) AS samples,
        (SELECT COUNT(*) FROM alerts WHERE device = '{DEVICE}' AND ts >= ${since} AND type IN ('BURST', 'CONTINUOUS_FLOW', 'EXCESS_VOLUME')) AS leaks
        FROM telemetry WHERE device = '{DEVICE}' AND ts >= ${since}` },
    { kind: 'daily', payload: [], topic: `SELECT date(ts / 1000, 'unixepoch', 'localtime') AS day,
        ROUND(SUM(delta_l), 1) AS litres FROM telemetry WHERE device = '{DEVICE}' AND ts >= ${Date.now() - 14 * 86400e3}
        GROUP BY day ORDER BY day` },
]];
""", out=[["sq_ui"]], label="history queries")

SUMMARY = r"""
<template>
  <div class="sum">
    <div v-for="k in items" :key="k.label" class="tile"><div class="v">{{ k.value }}</div><div class="l">{{ k.label }}</div></div>
  </div>
</template>
<script>
export default {
  computed: {
    items () {
      const p = (this.msg && this.msg.payload) || {}
      const r = (this.msg && this.msg.range) || ''
      const f = (v, u) => v == null ? '—' : v + ' ' + u
      return [
        { label: 'consumed (' + r + ')', value: f(p.litres, 'L') },
        { label: 'average flow', value: f(p.avg, 'L/min') },
        { label: 'peak flow', value: f(p.peak, 'L/min') },
        { label: 'leak alarms', value: p.leaks ?? '—' },
        { label: 'logged samples', value: p.samples ?? '—' }
      ]
    }
  }
}
</script>
<style scoped>
.sum { display: flex; gap: 10px; flex-wrap: wrap; width: 100%; }
.tile { flex: 1 1 120px; background: #eef5f9; border-radius: 8px; padding: 8px; text-align: center; }
.v { font-size: 1.4em; font-weight: 700; color: #0b4f6c; } .l { font-size: .8em; color: #57606a; }
</style>
"""
add("w_summary", "ui-template", z=TAB_D, group=nid("g_range"), page="", ui="", name="History summary", order=2,
    width="9", height="2", head="", format=SUMMARY.strip(), storeOutMessages=True, passthru=False,
    resendOnRefresh=True, templateScope="local", className="", x=1010, y=260, wires=[[]])
add("w_histchart", "ui-chart", z=TAB_D, group=nid("g_histchart"), name="History chart", label="Flow (L/min)",
    order=1, chartType="line", category="Average flow (L/min)", categoryType="str", xAxisLabel="",
    xAxisProperty="t", xAxisPropertyType="property", xAxisType="time", xAxisFormat="", xAxisFormatType="auto",
    xmin="", xmax="", yAxisLabel="L/min", yAxisProperty="flow", yAxisPropertyType="property", ymin="0", ymax="",
    bins=10, action="append", stackSeries=False, pointShape="false", pointRadius=4, showLegend=False,
    removeOlder="7", removeOlderUnit="86400", removeOlderPoints="", colors=["#0b7fab"], textColor=["#666666"],
    textColorDefault=True, gridColor=["#e5e5e5"], gridColorDefault=True, width="12", height="6", className="",
    interpolation="linear", x=1000, y=300, wires=[[]])
add("w_daily", "ui-chart", z=TAB_D, group=nid("g_daily"), name="Daily bars", label="Litres per day", order=1,
    chartType="bar", category="Litres", categoryType="str", xAxisLabel="", xAxisProperty="day",
    xAxisPropertyType="property", xAxisType="category", xAxisFormat="", xAxisFormatType="auto", xmin="", xmax="",
    yAxisLabel="L", yAxisProperty="litres", yAxisPropertyType="property", ymin="0", ymax="", bins=10,
    action="replace", stackSeries=False, pointShape="circle", pointRadius=4, showLegend=False, removeOlder=1,
    removeOlderUnit="3600", removeOlderPoints="", colors=["#0b7fab"], textColor=["#666666"],
    textColorDefault=True, gridColor=["#e5e5e5"], gridColorDefault=True, width="12", height="5", className="",
    interpolation="linear", x=990, y=340, wires=[[]])

# ---- alerts page
link_in("li_alert", TAB_D, 110, 500, ["lo_alert"], ["f_alert_ui"], "alerts")
fn("f_alert_ui", TAB_D, 320, 500, r"""
const a = msg.payload;
const icon = { critical: '🚨', warning: '⚠️' }[a.severity] || 'ℹ️';
const text = `${icon} ${a.type} on ${a.device}` + (a.action && a.action !== 'NONE' ? ` → ${a.action}` : '') +
             (a.details ? ` (${a.details})` : '');
return [{ payload: text }, { payload: 'refresh' }];
""", outputs=2, out=[["w_notify"], ["f_alerts_q"]], label="alert → toast + table")
add("w_notify", "ui-notification", z=TAB_D, ui=nid("ui_base"), position="top right", colorDefault=True,
    color=None, displayTime="6", showCountdown=True, outputs=0, allowDismiss=True, dismissText="Close",
    allowConfirm=False, confirmText="Confirm", showInput=False, inputType="text", inputLabel="", raw=False,
    className="", name="Toast", x=550, y=520, wires=[])
fn("f_alerts_q", TAB_D, 560, 460, r"""
return { kind: 'alerts', payload: [], topic: `SELECT datetime(ts / 1000, 'unixepoch', 'localtime') AS time, device,
    severity, type, origin, action, flow, duration_s, event_l, COALESCE(source, '') AS source,
    COALESCE(details, '') AS details FROM alerts WHERE device = '{DEVICE}' ORDER BY ts DESC LIMIT 200` };
""", out=[["sq_ui"]], label="alerts query")
add("w_alerts", "ui-table", z=TAB_D, group=nid("g_alertlog"), name="Alerts table", label="", order=1,
    width="12", height="0", maxrows=12, passthru=False, autocols=True, showSearch=True, deselect=True,
    selectionType="none", columns=[], mobileBreakpoint="sm", mobileBreakpointType="defaults", action="replace",
    uniqueKey="", className="", x=1000, y=420, wires=[[]])
EXPORT = r"""
<template>
  <div class="exp">
    <p>Download the logged data (last 7 days; add <code>?days=30</code> to the link for more):</p>
    <a class="btn" href="/swm/export/telemetry.csv" target="_blank">⬇ Telemetry CSV</a>
    <a class="btn" href="/swm/export/alerts.csv" target="_blank">⬇ Alerts CSV</a>
    <a class="btn" href="/swm/export/commands.csv" target="_blank">⬇ Command log CSV</a>
    <a class="btn alt" href="/swm/api/status" target="_blank">{ } Live status JSON</a>
  </div>
</template>
<style scoped>
.exp { width: 100%; } .exp p { margin: 0 0 8px; color: #57606a; }
.btn { display: inline-block; margin: 4px 8px 4px 0; padding: 8px 14px; border-radius: 6px; background: #0b7fab;
       color: #fff !important; text-decoration: none; font-weight: 600; }
.alt { background: #57606a; }
</style>
"""
add("w_export", "ui-template", z=TAB_D, group=nid("g_export"), page="", ui="", name="Export links", order=1,
    width="12", height="2", head="", format=EXPORT.strip(), storeOutMessages=True, passthru=False,
    resendOnRefresh=True, templateScope="local", className="", x=1000, y=460, wires=[[]])

# ---- control page: valve / alarm commands
comment("c_ctrl", TAB_D, 150, 580, "③ Control page: commands + thresholds (downlink)")
buttons = [("b_close", "Close valve", "close", '{"valve":"close"}', "#cf222e", "water-off"),
           ("b_open", "Open valve", "open", '{"valve":"open"}', "#2da44e", "water"),
           ("b_reset", "Reset alarm", "reset", '{"reset":true}', "#0b7fab", "restore"),
           ("b_mute", "Mute buzzer", "mute", '{"mute":true}', "#6e7781", "volume-off"),
           ("b_ping", "Ping device", "ping", '{"ping":true}', "#6e7781", "access-point")]
for i, (key, label, topic, payload, color, icon) in enumerate(buttons):
    add(key, "ui-button", z=TAB_D, group=nid("g_valve"), name=label, label=label, order=i + 1, width="2",
        height="1", emulateClick=False, tooltip="", color="", bgcolor="", className="", icon=icon,
        iconPosition="left", payload=payload, payloadType="json", topic=topic, topicType="str",
        buttonColor=color, textColor="#ffffff", iconColor="#ffffff", enableClick=True, enablePointerdown=False,
        pointerdownPayload="", pointerdownPayloadType="str", enablePointerup=False, pointerupPayload="",
        pointerupPayloadType="str", x=130, y=640 + i * 40, wires=wires(["f_cmd"]))
fn("f_cmd", TAB_D, 360, 700, r"""
// Dashboard button -> command tracker (backend tab), which sends it and follows the answer
return { topic: 'send', device: '{DEVICE}', command: msg.topic, payload: msg.payload };
""", out=[["lo_cmd"]], label="button → command")
link_out("lo_cmd", TAB_D, 555, 700, ["li_cmd"], "to backend: command")

link_in("li_toast", TAB_D, 110, 860, ["lo_toast"], ["w_notify"], "toast")
link_in("li_cmdlog", TAB_D, 655, 800, ["lo_cmdlog"], ["f_cmdlog_q"], "command log changed")
fn("f_cmdlog_q", TAB_D, 800, 760, r"""
return { kind: 'cmdlog', payload: [], topic: `SELECT datetime(ts / 1000, 'unixepoch', 'localtime') AS time, device,
    direction, command, CASE WHEN direction = 'sent' AND result = 'pending' THEN 'not tracked (old version)'
    ELSE result END AS result, payload FROM commands WHERE device = '{DEVICE}' ORDER BY ts DESC LIMIT 100` };
""", out=[["sq_ui"]], label="command log query")
add("w_cmdlog", "ui-table", z=TAB_D, group=nid("g_cmdlog"), name="Command log table", label="", order=1,
    width="12", height="0", maxrows=10, passthru=False, autocols=True, showSearch=True, deselect=True,
    selectionType="none", columns=[], mobileBreakpoint="sm", mobileBreakpointType="defaults", action="replace",
    uniqueKey="", className="", x=1010, y=500, wires=[[]])

# ---- control page: edge thresholds (retained config)
THRESH = [("n_maxFlow", "maxFlow", "Burst threshold (L/min)", 1, 60, 0.5),
          ("n_burstTimeS", "burstTimeS", "Burst duration (s)", 1, 600, 1),
          ("n_leakMinFlow", "leakMinFlow", "'Water moving' above (L/min)", 0.05, 5, 0.05),
          ("n_contLimitS", "contLimitS", "Continuous-flow limit (s)", 10, 86400, 10),
          ("n_maxEventL", "maxEventL", "Max litres per usage (L)", 1, 10000, 5),
          ("n_telemetryS", "telemetryS", "Telemetry period (s)", 1, 60, 1)]
for i, (key, topic, label, lo, hi, step) in enumerate(THRESH):
    add(key, "ui-number-input", z=TAB_D, group=nid("g_thresholds"), name=label, label=label, order=i + 1,
        width="4", height="1", topic=topic, topicType="str", min=lo, max=hi, step=step, tooltip="", delay=300,
        passthru=False, sendOnDelay=False, sendOnBlur=True, sendOnEnter=True, className="", clearable=False,
        icon="", iconPosition="left", iconInnerPosition="inside", spinner="default",
        x=1000, y=600 + i * 40, wires=wires(["f_stage"]))
add("b_apply", "ui-button", z=TAB_D, group=nid("g_thresholds"), name="Apply to device", label="Apply to device",
    order=7, width="4", height="1", emulateClick=False, tooltip="Publishes the thresholds as a retained MQTT message",
    color="", bgcolor="", className="", icon="send", iconPosition="left", payload="apply", payloadType="str",
    topic="apply", topicType="str", buttonColor="#0b7fab", textColor="#ffffff", iconColor="#ffffff",
    enableClick=True, enablePointerdown=False, pointerdownPayload="", pointerdownPayloadType="str",
    enablePointerup=False, pointerupPayload="", pointerupPayloadType="str", x=1000, y=860, wires=wires(["f_stage"]))
add("sp_thresholds", "ui-spacer", group=nid("g_thresholds"), name="spacer", tooltip="", order=8, width=1, height=1,
    className="")
fn("f_stage", TAB_D, 1220, 700, rf"""
// Collect edited thresholds; "Apply" publishes the merged config (retained) to the device
const device = '{DEVICE}';
const limits = {{ maxFlow: [1, 60], burstTimeS: [1, 600], leakMinFlow: [0.05, 5], contLimitS: [10, 86400],
                  maxEventL: [1, 10000], telemetryS: [1, 60] }};
const pending = flow.get('pendingConfig') || {{}};
if (msg.topic !== 'apply') {{
    if (limits[msg.topic] && typeof msg.payload === 'number') pending[msg.topic] = msg.payload;
    flow.set('pendingConfig', pending);
    node.status({{ fill: 'yellow', shape: 'ring', text: Object.keys(pending).length + ' unsaved change(s)' }});
    return null;
}}
const cfg = Object.assign({{}}, global.get('deviceConfig') || {{}}, pending);
for (const [k, [lo, hi]] of Object.entries(limits)) {{
    if (typeof cfg[k] !== 'number' || cfg[k] < lo || cfg[k] > hi) {{
        return [null, {{ payload: `❌ ${{k}} must be between ${{lo}} and ${{hi}}` }}];
    }}
}}
for (const k of ['burstTimeS', 'contLimitS', 'telemetryS']) cfg[k] = Math.round(cfg[k]);
flow.set('pendingConfig', {{}});
node.status({{ fill: 'green', shape: 'dot', text: 'published' }});
return [{{ topic: 'send', device, command: 'config', payload: cfg }}, null];
""", outputs=2, out=[["lo_cmd"], ["w_notify"]], label="stage + apply thresholds")

mqtt_in("mq_config", TAB_D, 130, 920, f"{DEVICE_ROOT}/+/config", "json", ["f_cfg_in"])
fn("f_cfg_in", TAB_D, 360, 920, r"""
// Retained device config -> show current values in the inputs
const c = msg.payload || {};
global.set('deviceConfig', c);
const keys = ['maxFlow', 'burstTimeS', 'leakMinFlow', 'contLimitS', 'maxEventL', 'telemetryS'];
return keys.map((k) => (typeof c[k] === 'number' ? { payload: c[k] } : null));
""", outputs=6, out=[["n_maxFlow"], ["n_burstTimeS"], ["n_leakMinFlow"], ["n_contLimitS"], ["n_maxEventL"],
                     ["n_telemetryS"]], label="config → inputs")

# ---- control page: backend analytics settings
BCFG = [("n_quota", "dailyQuotaL", "Daily quota (L)", 10, 10000, 10),
        ("n_nightStart", "nightStart", "Night window start (hour)", 0, 23, 1),
        ("n_nightEnd", "nightEnd", "Night window end (hour)", 0, 23, 1)]
for i, (key, topic, label, lo, hi, step) in enumerate(BCFG):
    add(key, "ui-number-input", z=TAB_D, group=nid("g_backendcfg"), name=label, label=label, order=i + 1,
        width="4", height="1", topic=topic, topicType="str", min=lo, max=hi, step=step, tooltip="", delay=300,
        passthru=False, sendOnDelay=False, sendOnBlur=True, sendOnEnter=True, className="", clearable=False,
        icon="", iconPosition="left", iconInnerPosition="inside", spinner="default",
        x=1000, y=960 + i * 40, wires=wires(["f_bcfg"]))
fn("f_bcfg", TAB_D, 1220, 1000, r"""
// Backend analytics settings (also pushes current values to the inputs on start)
const cfg = global.get('backendCfg') || { dailyQuotaL: 500, nightStart: 1, nightEnd: 5 };
if (msg.topic === 'init') return [null, { payload: cfg.dailyQuotaL }, { payload: cfg.nightStart }, { payload: cfg.nightEnd }];
if (msg.topic in cfg && typeof msg.payload === 'number') {
    cfg[msg.topic] = msg.payload;
    global.set('backendCfg', cfg);
    return [{ payload: `✅ backend ${msg.topic} = ${msg.payload}` }, null, null, null];
}
return null;
""", outputs=4, out=[["w_notify"], ["n_quota"], ["n_nightStart"], ["n_nightEnd"]], label="backend settings")
inject("i_bcfg", TAB_D, 1000, 1080, ["f_bcfg"], delay="2", topic="init", label="push defaults on start")

# =========================================================================== write
OUT.write_text(json.dumps(nodes, indent=2, ensure_ascii=False) + "\n")
print(f"wrote {OUT} ({len(nodes)} nodes)")

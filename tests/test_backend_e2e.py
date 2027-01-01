"""End-to-end checks of the running backend: MQTT -> Node-RED -> SQLite / HTTP API.

Needs Mosquitto and Node-RED running with the deployed flows (the ESP32 simulation is NOT needed).
A dedicated test device id is used and everything it creates is deleted afterwards, so the
dashboard (which only shows dev01) and the real data are not affected.

Run:  .venv/bin/pytest tests/test_backend_e2e.py -v
"""
import json
import random
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "water.db"
NODE_RED = "http://127.0.0.1:1880"
DEV = "e2etest"


def db_rows(sql, params=()):
    con = sqlite3.connect(DB, timeout=5)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def wait_for(sql, params=(), want=1, timeout=6.0):
    """Poll the database until the query returns at least `want` rows."""
    end = time.time() + timeout
    rows = []
    while time.time() < end:
        rows = db_rows(sql, params)
        if len(rows) >= want:
            return rows
        time.sleep(0.2)
    return rows


def http_get(path):
    with urllib.request.urlopen(NODE_RED + path, timeout=5) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read().decode()


@pytest.fixture(scope="module")
def pub(env):
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"pytest-e2e-{random.randint(0, 1 << 30)}")
    c.username_pw_set(env["MQTT_TEST_USER"], env["MQTT_TEST_PASS"])
    c.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]))
    c.loop_start()

    def publish(sub, payload, retain=False):
        data = payload if isinstance(payload, str) else json.dumps(payload)
        c.publish(f"swm/{DEV}/{sub}", data, qos=1, retain=retain).wait_for_publish(5)

    yield publish
    # clean up: retained status, and every row the test device produced
    c.publish(f"swm/{DEV}/status", b"", qos=1, retain=True).wait_for_publish(5)
    c.loop_stop()
    c.disconnect()
    con = sqlite3.connect(DB, timeout=5)
    with con:
        for table in ("telemetry", "alerts", "commands"):
            con.execute(f"DELETE FROM {table} WHERE device = ?", (DEV,))
    con.close()


@pytest.fixture(scope="module")
def boot():
    return random.randint(1, 0xFFFFFF)  # like the firmware: a fresh id per start-up


def telemetry(boot, seq, **kw):
    t = {"boot": boot, "seq": seq, "ts": int(time.time()), "up": seq, "flow": 5.5, "total": 1.0,
         "event_l": 0.5, "state": "IN_USE", "valve": "open", "rssi": -60, "buffered": False}
    t.update(kw)
    return t


def test_backend_is_up():
    status, ctype, body = http_get("/swm/api/status")
    assert status == 200 and "json" in ctype
    assert "devices" in json.loads(body)


def test_telemetry_is_stored(pub, boot):
    pub("telemetry", telemetry(boot, 1, flow=5.5, total=1.0))
    rows = wait_for("SELECT flow, total, state, valve FROM telemetry WHERE device=? AND seq=1", (DEV,))
    assert rows == [(5.5, 1.0, "IN_USE", "open")]


def test_consumption_is_computed(pub, boot):
    pub("telemetry", telemetry(boot, 2, total=1.75))
    rows = wait_for("SELECT delta_l FROM telemetry WHERE device=? AND seq=2", (DEV,))
    assert rows and rows[0][0] == pytest.approx(0.75)


def test_qos1_duplicate_is_stored_once(pub, boot):
    for _ in range(2):
        pub("telemetry", telemetry(boot, 3, total=2.0))
    time.sleep(1.5)
    assert db_rows("SELECT COUNT(*) FROM telemetry WHERE device=? AND seq=3", (DEV,)) == [(1,)]


def test_buffered_sample_is_stored_and_flagged(pub, boot):
    pub("telemetry", telemetry(boot, 4, total=2.1, buffered=True))
    rows = wait_for("SELECT buffered FROM telemetry WHERE device=? AND seq=4", (DEV,))
    assert rows == [(1,)]


def test_invalid_data_is_rejected_and_alerted(pub, boot):
    pub("telemetry", telemetry(boot, 5, flow=999))
    alerts = wait_for("SELECT type FROM alerts WHERE device=? AND type='INVALID_DATA'", (DEV,))
    assert alerts, "expected an INVALID_DATA alert"
    assert db_rows("SELECT COUNT(*) FROM telemetry WHERE device=? AND seq=5", (DEV,)) == [(0,)]


def test_edge_alert_is_recorded(pub, boot):
    pub("alert", {"boot": boot, "seq": 1, "ts": int(time.time()), "up": 9, "type": "BURST", "flow": 25.0,
                  "duration_s": 10, "event_l": 4.0, "action": "VALVE_CLOSED", "buffered": False})
    rows = wait_for("SELECT origin, severity, action FROM alerts WHERE device=? AND type='BURST'", (DEV,))
    assert rows == [("edge", "critical", "VALVE_CLOSED")]


def test_last_will_raises_offline_alert(pub):
    pub("status", "online", retain=True)
    time.sleep(0.5)
    pub("status", "offline", retain=True)
    rows = wait_for("SELECT origin FROM alerts WHERE device=? AND type='DEVICE_OFFLINE'", (DEV,))
    assert rows == [("backend",)]


def test_history_export_csv():
    status, ctype, body = http_get("/swm/export/telemetry?days=1")
    assert status == 200 and "csv" in ctype
    header = body.splitlines()[0]
    for col in ("device", "ts", "flow", "total"):
        assert col in header


def test_export_rejects_unknown_table():
    with pytest.raises(urllib.error.HTTPError) as e:
        http_get("/swm/export/sqlite_master")
    assert e.value.code in (400, 404)

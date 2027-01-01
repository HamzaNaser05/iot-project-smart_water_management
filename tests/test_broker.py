"""Broker security checks: authentication and topic ACLs of the private Mosquitto.

Run:  .venv/bin/pytest -v tests/test_broker.py
"""
import threading
import time
import uuid

import paho.mqtt.client as mqtt

TIMEOUT = 3.0


def connect(env, user=None, password=None):
    """Connect and return (client, reason_code). reason_code 0 means accepted."""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"test-{uuid.uuid4().hex[:8]}")
    if user is not None:
        client.username_pw_set(user, password)
    result = {}
    done = threading.Event()

    def on_connect(c, userdata, flags, reason_code, properties):
        result["rc"] = reason_code.value
        done.set()

    client.on_connect = on_connect
    client.connect(env["MQTT_HOST"], int(env["MQTT_PORT"]), keepalive=10)
    client.loop_start()
    done.wait(TIMEOUT)
    return client, result.get("rc", -1)


def close(client):
    client.disconnect()
    client.loop_stop()


def roundtrip(env, publisher, subscriber, topic):
    """Return True if a message published by `publisher` reaches `subscriber` on `topic`."""
    got = threading.Event()
    payload = uuid.uuid4().hex

    def on_message(c, userdata, msg):
        if msg.payload.decode() == payload:
            got.set()

    sub, rc = connect(env, *subscriber)
    assert rc == 0
    sub.on_message = on_message
    sub.subscribe(topic, qos=1)
    time.sleep(0.3)
    pub, rc = connect(env, *publisher)
    assert rc == 0
    pub.publish(topic, payload, qos=1).wait_for_publish(TIMEOUT)
    ok = got.wait(TIMEOUT)
    close(pub)
    close(sub)
    return ok


def creds(env, who):
    return env[f"MQTT_{who}_USER"], env[f"MQTT_{who}_PASS"]


def test_anonymous_rejected(env):
    client, rc = connect(env)
    close(client)
    assert rc != 0, "anonymous clients must be refused"


def test_wrong_password_rejected(env):
    client, rc = connect(env, env["MQTT_DEVICE_USER"], "wrong-password")
    close(client)
    assert rc != 0, "a wrong password must be refused"


def test_valid_users_accepted(env):
    for who in ("DEVICE", "NODERED", "TEST"):
        client, rc = connect(env, *creds(env, who))
        close(client)
        assert rc == 0, f"{who} login failed (rc={rc})"


def test_device_telemetry_reaches_backend(env):
    assert roundtrip(env, creds(env, "DEVICE"), creds(env, "NODERED"), "swm/dev01/telemetry")


def test_backend_command_reaches_device(env):
    assert roundtrip(env, creds(env, "NODERED"), creds(env, "DEVICE"), "swm/dev01/cmd")


def test_device_cannot_send_commands(env):
    """ACL: the device may not write to its own cmd topic (only the backend may)."""
    assert not roundtrip(env, creds(env, "DEVICE"), creds(env, "NODERED"), "swm/dev01/cmd")


def test_device_cannot_publish_outside_its_topics(env):
    assert not roundtrip(env, creds(env, "DEVICE"), creds(env, "NODERED"), "swm/dev02/telemetry")

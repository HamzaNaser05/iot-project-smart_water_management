#!/usr/bin/env bash
# Installs the private Mosquitto config and creates the MQTT users from ../.env
# Usage:  sudo bash scripts/setup_mosquitto.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
set -a; . "$ROOT/.env"; set +a

install -m 644 "$ROOT/config/mosquitto/water_flow.conf" /etc/mosquitto/conf.d/water_flow.conf
install -m 640 -o root -g mosquitto "$ROOT/config/mosquitto/water_flow.acl" /etc/mosquitto/water_flow.acl

rm -f /etc/mosquitto/passwd
touch /etc/mosquitto/passwd
mosquitto_passwd -b /etc/mosquitto/passwd "$MQTT_DEVICE_USER"  "$MQTT_DEVICE_PASS"
mosquitto_passwd -b /etc/mosquitto/passwd "$MQTT_NODERED_USER" "$MQTT_NODERED_PASS"
mosquitto_passwd -b /etc/mosquitto/passwd "$MQTT_TEST_USER"    "$MQTT_TEST_PASS"
chown root:mosquitto /etc/mosquitto/passwd
chmod 640 /etc/mosquitto/passwd

systemctl enable --now mosquitto
systemctl restart mosquitto
sleep 1
systemctl is-active mosquitto && echo "=== MOSQUITTO CONFIGURED ==="

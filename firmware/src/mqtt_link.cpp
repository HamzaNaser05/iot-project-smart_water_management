#include "mqtt_link.h"
#include <ArduinoJson.h>
#include <WiFi.h>
#include <mqtt_client.h>
#include <time.h>
#include "secrets.h"

static const char *TOPIC_TELEMETRY = TOPIC_ROOT "/telemetry";
static const char *TOPIC_ALERT     = TOPIC_ROOT "/alert";
static const char *TOPIC_STATUS    = TOPIC_ROOT "/status";
static const char *TOPIC_ACK       = TOPIC_ROOT "/ack";
static const char *TOPIC_CMD       = TOPIC_ROOT "/cmd";
static const char *TOPIC_CONFIG    = TOPIC_ROOT "/config";

static esp_mqtt_client_handle_t client = nullptr;
static QueueHandle_t inbox = nullptr;
static volatile bool mqttConnected = false;
static char brokerUri[96];
static uint32_t bootId = 0;  // random per start-up: lets the backend tell reboots apart (seq restarts at 1)

static double round2(float v) { return roundf(v * 100.0f) / 100.0; }

// Runs in the esp-mqtt task, NOT in loop(): only flags + queue, no app logic here.
static void onMqttEvent(void *, esp_event_base_t, int32_t eventId, void *eventData) {
  auto *ev = static_cast<esp_mqtt_event_handle_t>(eventData);
  switch (static_cast<esp_mqtt_event_id_t>(eventId)) {
    case MQTT_EVENT_CONNECTED:
      mqttConnected = true;
      // Subscribe BEFORE saying "online": the backend sends a waiting command as soon as it sees us
      esp_mqtt_client_subscribe_single(client, TOPIC_CMD, 1);
      esp_mqtt_client_subscribe_single(client, TOPIC_CONFIG, 1);
      esp_mqtt_client_publish(client, TOPIC_STATUS, "online", 0, 1, 1);
      Serial.printf("[MQTT] connected to %s\n", brokerUri);
      break;
    case MQTT_EVENT_DISCONNECTED:
      if (mqttConnected) Serial.println("[MQTT] disconnected - buffering, auto-reconnect");
      mqttConnected = false;
      break;
    case MQTT_EVENT_ERROR:
      if (ev->error_handle && ev->error_handle->error_type == MQTT_ERROR_TYPE_CONNECTION_REFUSED)
        Serial.printf("[MQTT] connection refused, code %d (check credentials/ACL)\n",
                      ev->error_handle->connect_return_code);
      break;
    case MQTT_EVENT_DATA: {
      // Only whole messages that fit (commands/config are small JSON documents)
      if (ev->current_data_offset != 0 || ev->data_len != ev->total_data_len) break;
      InboundMessage msg{};
      if (ev->topic_len >= (int)sizeof msg.topic || ev->data_len >= (int)sizeof msg.payload) {
        Serial.println("[MQTT] inbound message too large, dropped");
        break;
      }
      memcpy(msg.topic, ev->topic, ev->topic_len);
      memcpy(msg.payload, ev->data, ev->data_len);
      if (xQueueSend(inbox, &msg, 0) != pdTRUE) Serial.println("[MQTT] inbox full, dropped");
      break;
    }
    default:
      break;
  }
}

void MqttLink::begin() {
  bootId = esp_random() & 0xFFFFFF;
  inbox = xQueueCreate(8, sizeof(InboundMessage));

  // Wi-Fi: the driver reconnects on its own after a drop
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS, 6);  // Wokwi-GUEST is on channel 6
  Serial.printf("[WiFi] connecting to %s\n", WIFI_SSID);

  // Time: SNTP runs in the background; timestamps are 0 until it syncs
  configTzTime(TZ_INFO, NTP_SERVER);

  snprintf(brokerUri, sizeof brokerUri, "mqtt://%s:%d", MQTT_HOST, MQTT_PORT);
  esp_mqtt_client_config_t cfg = {};
  cfg.broker.address.uri = brokerUri;
  cfg.credentials.username = MQTT_USER;
  cfg.credentials.authentication.password = MQTT_PASS;
  cfg.credentials.client_id = "esp32-dev01";
  cfg.session.last_will.topic = TOPIC_STATUS;  // broker announces our death
  cfg.session.last_will.msg = "offline";
  cfg.session.last_will.qos = 1;
  cfg.session.last_will.retain = 1;
  cfg.session.keepalive = MQTT_KEEPALIVE_S;
  cfg.network.reconnect_timeout_ms = MQTT_RECONNECT_MS;
  cfg.network.timeout_ms = 5000;

  client = esp_mqtt_client_init(&cfg);
  esp_mqtt_client_register_event(client, MQTT_EVENT_ANY, onMqttEvent, nullptr);
  esp_mqtt_client_start(client);  // runs in its own FreeRTOS task, reconnects automatically
}

bool MqttLink::online() const { return mqttConnected && WiFi.status() == WL_CONNECTED; }

bool MqttLink::timeValid() const { return time(nullptr) > 1700000000; }

uint32_t MqttLink::epochNow() const { return timeValid() ? (uint32_t)time(nullptr) : 0; }

bool MqttLink::nextInbound(InboundMessage &msg) { return inbox && xQueueReceive(inbox, &msg, 0) == pdTRUE; }

bool MqttLink::isCommandTopic(const char *topic) { return strcmp(topic, TOPIC_CMD) == 0; }
bool MqttLink::isConfigTopic(const char *topic) { return strcmp(topic, TOPIC_CONFIG) == 0; }

void MqttLink::loop() {
  bool up = online();
  if (up && !wasOnline_ && (!alertBuf_.empty() || !telemetryBuf_.empty())) {
    Serial.printf("[MQTT] back online - flushing %u alerts, %u telemetry samples (%u dropped)\n",
                  (unsigned)alertBuf_.size(), (unsigned)telemetryBuf_.size(), (unsigned)telemetryBuf_.droppedTotal());
  }
  wasOnline_ = up;
  if (!up) return;

  // Alerts first (more important), then telemetry, oldest first, a few per pass
  size_t budget = FLUSH_PER_LOOP;
  AlertRecord a;
  while (budget && alertBuf_.peek(a) && publishAlert(a, true)) { alertBuf_.pop(); budget--; }
  TelemetryRecord t;
  while (budget && telemetryBuf_.peek(t) && publishTelemetry(t, true)) { telemetryBuf_.pop(); budget--; }
}

bool MqttLink::publishTelemetry(const TelemetryRecord &t, bool buffered) {
  JsonDocument doc;
  doc["boot"] = bootId;
  doc["seq"] = t.seq;
  doc["ts"] = t.ts;
  doc["up"] = t.uptimeS;
  doc["flow"] = round2(t.flowLpm);
  doc["total"] = round2(t.totalL);
  doc["event_l"] = round2(t.eventL);
  doc["state"] = stateName(t.state);
  doc["valve"] = t.valveOpen ? "open" : "closed";
  doc["valve_fault"] = faultName(t.valveFault);
  doc["rssi"] = t.rssi;
  doc["buffered"] = buffered;
  char buf[256];
  size_t n = serializeJson(doc, buf, sizeof buf);
  // QoS 1: the broker queues it for the backend's persistent session if Node-RED is briefly away
  return esp_mqtt_client_publish(client, TOPIC_TELEMETRY, buf, n, 1, 0) >= 0;
}

bool MqttLink::publishAlert(const AlertRecord &a, bool buffered) {
  JsonDocument doc;
  doc["boot"] = bootId;
  doc["seq"] = a.seq;
  doc["ts"] = a.ts;
  doc["up"] = a.uptimeS;
  doc["type"] = alertName(a.type);
  doc["flow"] = round2(a.flowLpm);
  doc["duration_s"] = a.durationS;
  doc["event_l"] = round2(a.eventL);
  doc["action"] = a.action ? a.action : "NONE";
  if (a.source[0]) doc["source"] = a.source;
  doc["buffered"] = buffered;
  char buf[256];
  size_t n = serializeJson(doc, buf, sizeof buf);
  return esp_mqtt_client_publish(client, TOPIC_ALERT, buf, n, 1, 0) >= 0;
}

void MqttLink::sendTelemetry(const TelemetryRecord &t) {
  // Keep ordering: while a backlog exists, new samples queue behind it
  if (online() && telemetryBuf_.empty() && publishTelemetry(t, false)) return;
  telemetryBuf_.push(t);
}

void MqttLink::sendAlert(const AlertRecord &a) {
  if (online() && alertBuf_.empty() && publishAlert(a, false)) return;
  alertBuf_.push(a);
}

void MqttLink::sendAck(const char *cmd, const char *result, const char *id, SystemState s, bool valveOpen) {
  if (!online()) return;  // an ack is only meaningful to a live backend
  JsonDocument doc;
  if (id[0]) doc["id"] = id;  // lets the backend match this answer to one button press
  doc["cmd"] = cmd;
  doc["result"] = result;
  doc["state"] = stateName(s);
  doc["valve"] = valveOpen ? "open" : "closed";
  doc["ts"] = epochNow();
  char buf[224];
  size_t n = serializeJson(doc, buf, sizeof buf);
  esp_mqtt_client_publish(client, TOPIC_ACK, buf, n, 1, 0);
}

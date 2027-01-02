// Connectivity layer: Wi-Fi + MQTT (ESP-IDF esp-mqtt client) + NTP time.
//
// Topics (TOPIC_ROOT = "swm/dev01"):
//   ↑ telemetry  QoS1            every telemetryS + on every state change
//   ↑ alert      QoS1            leak / fault / cleared events
//   ↑ status     QoS1 retained   "online"; Last Will "offline"
//   ↑ ack        QoS1            result of each command
//   ↓ cmd        QoS1            {"valve":"open|close"} {"reset":true} {"mute":true} {"ping":true}
//                                 plus an optional "id" (max 23 characters), returned in the ack
//   ↓ config     QoS1 retained   {"maxFlow":..,"burstTimeS":..,"leakMinFlow":..,"contLimitS":..,"maxEventL":..,"telemetryS":..}
//
// While the broker is unreachable telemetry and alerts are kept in RAM ring
// buffers and re-sent (flagged "buffered":true) after reconnection.
#pragma once
#include "app_types.h"
#include "ring_buffer.h"

struct InboundMessage {
  char topic[64];
  char payload[256];
};

class MqttLink {
 public:
  void begin();
  void loop();  // flushes buffers; call every loop()

  bool online() const;   // MQTT session up
  bool timeValid() const;
  uint32_t epochNow() const;

  // Messages from the broker are queued by the MQTT task; read them from loop().
  bool nextInbound(InboundMessage &msg);
  static bool isCommandTopic(const char *topic);
  static bool isConfigTopic(const char *topic);

  void sendTelemetry(const TelemetryRecord &t);
  void sendAlert(const AlertRecord &a);
  void sendAck(const char *cmd, const char *result, const char *id, SystemState s, bool valveOpen);

  size_t bufferedTelemetry() const { return telemetryBuf_.size(); }
  size_t bufferedAlerts() const { return alertBuf_.size(); }

 private:
  bool publishTelemetry(const TelemetryRecord &t, bool buffered);
  bool publishAlert(const AlertRecord &a, bool buffered);

  RingBuffer<TelemetryRecord, OFFLINE_TELEMETRY_SLOTS> telemetryBuf_;
  RingBuffer<AlertRecord, OFFLINE_ALERT_SLOTS> alertBuf_;
  bool wasOnline_ = false;
};

// Sensor node - MQTT PUBLISHER (Arduino Uno + Ethernet shield + Arduino Sensor Kit Base)
// Every 5 s: read sensors, build the Comm. B JSON message, publish it to Mosquitto on the Pi.
//
//   confortroom/<roomId>/sensors   one JSON message per cycle (schema: sensors/message-schema.json)
//   confortroom/<roomId>/status    "online" / "offline", retained. The broker publishes "offline"
//                                  itself (MQTT Last Will) when the node disappears.
//
// Libraries (Library Manager): Arduino_SensorKit, PubSubClient (Nick O'Leary). Ethernet is built in.
// The Serial Monitor (9600 baud) shows every message and the connection state.

#include <SPI.h>
#include <Ethernet.h>
#include <PubSubClient.h>
#include "Arduino_SensorKit.h"

// If the temperature/humidity module is the newer DHT20 (I2C) instead of DHT11, uncomment:
// #define Environment Environment_I2C

// ================== SETTINGS: CHANGE THESE ==================
#define ROOM_ID "room-a"                       // must match a room id on the Pi
IPAddress BROKER_IP(192, 168, 1, 100);         // <-- the Pi's IP address (on the Pi: hostname -I)
const int BROKER_PORT = 1883;
byte MAC[] = { 0xDE, 0xAD, 0xBE, 0xEF, 0xFE, 0x01 };  // unique per node: change the last byte per room

// Used only when the network has no DHCP server (for example the node cabled directly to the Pi):
IPAddress FALLBACK_IP(192, 168, 1, 177);

const unsigned long SEND_INTERVAL      = 5000;    // ms between messages
const unsigned long RECONNECT_INTERVAL = 5000;    // ms between broker reconnect attempts
const unsigned long AIR_WARMUP         = 120000;  // air quality heater needs about 2 min
const int SOUND_LOUD = 500;                       // peak-to-peak value that counts as 100 %
// ============================================================

#define TOPIC_SENSORS "confortroom/" ROOM_ID "/sensors"
#define TOPIC_STATUS  "confortroom/" ROOM_ID "/status"
#define CLIENT_ID     "arduino-" ROOM_ID

// ----- Pin map (Arduino Sensor Kit Base on top of the Ethernet shield) -----
const int AIR_PIN   = A1;  // Grove Air Quality Sensor v1.3 (analog)
const int SOUND_PIN = A2;  // sound sensor (analog)
const int LIGHT_PIN = A3;  // light sensor (analog)
const int LED_PIN   = 6;   // on while connected to the broker
const int SD_CS_PIN = 4;   // Ethernet shield SD card select; the kit's button shares D4 and is unused
// D3 = DHT11 (library), I2C = BMP280 pressure, D10 to D13 = Ethernet chip (SPI)

EthernetClient ethClient;
PubSubClient mqtt(ethClient);

int soundFloor = 0;
bool hasPressure = false;
unsigned long lastSend = 0;
unsigned long lastReconnect = 0;
unsigned long seq = 0;

struct Reading {
  float temperature, humidity, pressure;   // degC, %, hPa
  int soundPct, soundRaw, light, airQuality;
  bool airQualityReady;
};

// ---------- sensor and message helpers (identical in sensor_node_serial_test) ----------
bool i2cPresent(byte addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

int readSoundLevel() {
  int minVal = 1023, maxVal = 0;
  unsigned long start = millis();
  while (millis() - start < 50) {
    int v = analogRead(SOUND_PIN);
    if (v < minVal) minVal = v;
    if (v > maxVal) maxVal = v;
  }
  return maxVal - minVal;
}

void calibrateSound() {
  long total = 0;
  for (int i = 0; i < 20; i++) total += readSoundLevel();
  soundFloor = total / 20 + 5;
  if (soundFloor >= SOUND_LOUD) soundFloor = SOUND_LOUD - 50;
}

Reading readSensors() {
  Reading r;
  r.soundRaw        = readSoundLevel();
  r.soundPct        = constrain((long)(r.soundRaw - soundFloor) * 100 / (SOUND_LOUD - soundFloor), 0, 100);
  r.light           = analogRead(LIGHT_PIN);
  r.airQuality      = analogRead(AIR_PIN);
  r.airQualityReady = millis() > AIR_WARMUP;
  r.temperature     = Environment.readTemperature();
  r.humidity        = Environment.readHumidity();
  r.pressure        = hasPressure ? Pressure.readPressure() / 100.0 : NAN;   // Pa -> hPa
  return r;
}

void fmtFloat(char* dst, float v, int decimals) {
  if (isnan(v)) strcpy(dst, "null");
  else dtostrf(v, 1, decimals, dst);
}

void buildJson(char* out, size_t size, const Reading& r) {
  char t[12], h[12], p[12];
  fmtFloat(t, r.temperature, 1);
  fmtFloat(h, r.humidity, 1);
  fmtFloat(p, r.pressure, 1);
  snprintf_P(out, size,
    PSTR("{\"roomId\":\"%s\",\"seq\":%lu,\"temperature\":%s,\"humidity\":%s,\"sound\":%d,\"soundRaw\":%d,"
         "\"light\":%d,\"airQuality\":%d,\"airQualityReady\":%s,\"pressure\":%s}"),
    ROOM_ID, seq, t, h, r.soundPct, r.soundRaw, r.light, r.airQuality,
    r.airQualityReady ? "true" : "false", p);
}
// ----------------------------------------------------------------------------------------

void startEthernet() {
  Serial.println(F("Starting Ethernet (DHCP)..."));
  if (Ethernet.begin(MAC) == 0) {
    if (Ethernet.hardwareStatus() == EthernetNoHardware) {
      Serial.println(F("ERROR: Ethernet shield not found. Check that it is seated properly."));
      while (true) delay(1000);
    }
    Serial.println(F("DHCP failed, using the fallback static IP"));
    Ethernet.begin(MAC, FALLBACK_IP);
  }
  delay(1000);  // let the Ethernet chip settle
  Serial.print(F("Node IP:   ")); Serial.println(Ethernet.localIP());
  Serial.print(F("Broker IP: ")); Serial.println(BROKER_IP);
}

// Non-blocking: one attempt, then return. Sensors keep being read while the Pi is down.
bool tryConnectMqtt() {
  Serial.print(F("Connecting to the MQTT broker... "));
  // Last Will: if the node disappears, the broker publishes "offline" (retained) for it.
  if (mqtt.connect(CLIENT_ID, TOPIC_STATUS, 1, true, "offline")) {
    Serial.println(F("connected"));
    mqtt.publish(TOPIC_STATUS, "online", true);   // retained
    return true;
  }
  Serial.print(F("failed, state="));
  Serial.println(mqtt.state());   // -2: Pi not reachable, 5: not authorised
  return false;
}

void setup() {
  Serial.begin(9600);
  delay(2000);
  Serial.println(F("Sensor node MQTT publisher - " ROOM_ID));

  pinMode(LED_PIN, OUTPUT);
  pinMode(SD_CS_PIN, OUTPUT);
  digitalWrite(SD_CS_PIN, HIGH);   // keep the shield's SD card off the SPI bus

  Wire.begin();
  Environment.begin();
  hasPressure = i2cPresent(0x76) || i2cPresent(0x77);
  if (hasPressure) Pressure.begin();

  Serial.println(F("Calibrating sound, stay quiet for 1 s"));
  calibrateSound();

  startEthernet();
  mqtt.setServer(BROKER_IP, BROKER_PORT);
  tryConnectMqtt();
}

void loop() {
  // keep the network alive
  Ethernet.maintain();               // renews the DHCP lease when needed
  if (!mqtt.connected()) {
    digitalWrite(LED_PIN, LOW);
    if (millis() - lastReconnect >= RECONNECT_INTERVAL) {
      lastReconnect = millis();
      tryConnectMqtt();
    }
  } else {
    digitalWrite(LED_PIN, HIGH);
    mqtt.loop();                     // must run often: no long delay() anywhere
  }

  // every SEND_INTERVAL: read, build the message, publish
  if (millis() - lastSend < SEND_INTERVAL) return;
  lastSend = millis();
  seq++;

  Reading r = readSensors();
  char payload[220];
  buildJson(payload, sizeof(payload), r);

  Serial.print(F("> ")); Serial.println(payload);
  if (mqtt.connected()) {
    if (!mqtt.publish(TOPIC_SENSORS, payload)) Serial.println(F("  publish FAILED"));
  } else {
    Serial.println(F("  (not sent: no broker connection)"));
  }
}

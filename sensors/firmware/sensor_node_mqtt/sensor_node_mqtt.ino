// Sensor node - MQTT PUBLISHER (Arduino Uno + Ethernet shield + Arduino Sensor Kit Base)
// Every 5 s: read sensors, build the Comm. B JSON message, publish it to Mosquitto on the Pi.
//
//   confortroom/<roomId>/sensors   one JSON message per cycle (schema: sensors/message-schema.json)
//   confortroom/<roomId>/status    "online" / "offline", retained. The broker publishes "offline"
//                                  itself (MQTT Last Will) when the node disappears.
//
// Libraries (Library Manager): PubSubClient (Nick O'Leary). Ethernet and Wire are built in.
// The DHT and BMP280 drivers are the Seeed Grove ones (MIT), copied into this folder: the whole Arduino_SensorKit
// library also links the OLED and accelerometer code, and with Ethernet that no longer fits in the Uno's flash.
// The Serial Monitor (9600 baud) shows every message and the connection state.

#include <SPI.h>
#include <Ethernet.h>
#include <PubSubClient.h>
#include <Wire.h>
#include "DHT.h"            // Seeed Grove temperature and humidity driver (this folder)
#include "Seeed_BMP280.h"   // Seeed Grove BMP280 driver (this folder)

// If the temperature/humidity module is the newer DHT20 (I2C) instead of DHT11, uncomment:
// #define USE_DHT20

// ================== SETTINGS: CHANGE THESE ==================
#define ROOM_ID "Room_1"                       // must match a room id on the Pi
IPAddress BROKER_IP(192, 168, 1, 100);         // <-- the Pi's IP address (on the Pi: hostname -I)
const int BROKER_PORT = 1883;
byte MAC[] = { 0xDE, 0xAD, 0xBE, 0xEF, 0xFE, 0x01 };  // unique per node: change the last byte per room

// Used only when the network has no DHCP server (for example the node cabled directly to the Pi):
IPAddress FALLBACK_IP(192, 168, 1, 177);

const unsigned long SEND_INTERVAL      = 5000;    // ms between messages
const unsigned long RECONNECT_INTERVAL = 5000;    // ms between broker reconnect attempts
const unsigned long AIR_WARMUP         = 120000;  // air quality heater needs about 2 min
const int SOUND_LOUD = 500;                       // peak-to-peak value that counts as 100 %
// ----- Emergency module (#51): off until the sensor is chosen. Uncomment to enable: -----
// #define USE_EMERGENCY
#define ALERT_TYPE "gas"                       // gas, smoke or flame: whatever the sensor detects
const int ALERT_PIN  = A0;                     // the kit's potentiometer is on A0 too: use it to test without a sensor
const int ALERT_ON   = 600;                    // PLACEHOLDER 0 to 1023: at or above this the alert starts
const int ALERT_OFF  = 500;                    // PLACEHOLDER: below this it ends (the space between avoids flicker)
const bool ALERT_INVERTED = false;             // true for sensors that go LOW when they detect something
const unsigned long ALERT_WARMUP = 0;          // ms after power-on to ignore (heated gas sensors need minutes)
// ============================================================

#define TOPIC_SENSORS "confortroom/" ROOM_ID "/sensors"
#define TOPIC_STATUS  "confortroom/" ROOM_ID "/status"
#define CLIENT_ID     "arduino-" ROOM_ID

// ----- Pin map (Arduino Sensor Kit Base on top of the Ethernet shield) -----
const int AIR_PIN   = A1;  // Grove Air Quality Sensor v1.3 (analog)
const int SOUND_PIN = A2;  // sound sensor (analog)
const int LIGHT_PIN = A3;  // light sensor (analog)
const int BUZZER_PIN = 5;   // kit buzzer, used by the emergency module only
const int LED_PIN   = 6;   // on while connected to the broker
const int SD_CS_PIN = 4;   // Ethernet shield SD card select; the kit's button shares D4 and is unused
// D3 = DHT11 (library), I2C = BMP280 pressure, D10 to D13 = Ethernet chip (SPI)

#ifdef USE_DHT20
DHT Environment(DHT20);       // I2C
#else
DHT Environment(3, DHT11);    // D3
#endif
BMP280 Pressure;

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

#ifdef USE_EMERGENCY
bool alertActive = false;
byte alertCount = 0;
unsigned long lastAlertCheck = 0;

// 976 Hz tone from the PWM hardware of D5. Unlike tone() it needs almost no flash, and it keeps sounding while the
// sketch waits for the network.
void buzzer(bool on) { analogWrite(BUZZER_PIN, on ? 128 : 0); }

// Call often. Samples every 100 ms; the state changes after 10 samples in a row (1 s), so a spike does nothing.
// Returns true when the alert has just started or ended. A digital sensor works too: it reads about 0 or 1023.
bool updateAlert() {
  if (millis() < ALERT_WARMUP || millis() - lastAlertCheck < 100) return false;
  lastAlertCheck = millis();
  int v = analogRead(ALERT_PIN);
  if (ALERT_INVERTED) v = 1023 - v;
  bool wantsChange = alertActive ? v < ALERT_OFF : v >= ALERT_ON;
  if (!wantsChange) { alertCount = 0; return false; }
  if (++alertCount < 10) return false;
  alertCount = 0;
  alertActive = !alertActive;
  buzzer(alertActive);
  return true;
}
#endif

Reading readSensors() {
  Reading r;
#ifdef USE_EMERGENCY
  buzzer(false);                                // or the microphone would measure our own buzzer
#endif
  r.soundRaw        = readSoundLevel();
#ifdef USE_EMERGENCY
  buzzer(alertActive);
#endif
  r.soundPct        = constrain((long)(r.soundRaw - soundFloor) * 100 / (SOUND_LOUD - soundFloor), 0, 100);
  r.light           = analogRead(LIGHT_PIN);
  r.airQuality      = analogRead(AIR_PIN);
  r.airQualityReady = millis() > AIR_WARMUP;
  r.temperature     = Environment.readTemperature();
  r.humidity        = Environment.readHumidity();
  r.pressure        = hasPressure ? Pressure.getPressure() / 100.0 : NAN;   // Pa -> hPa
  return r;
}

// The JSON line is built by hand: snprintf and dtostrf would add about 2 KB of flash, which the Uno does not have.
// Writes into the JSON buffer, never past its end. Member functions on purpose: the Arduino IDE adds its own
// prototypes for free functions above the sketch's types, and a free function taking an Out would not compile.
struct Out {
  char* p;
  char* end;
  void put(const char* s) { while (*s && p < end) *p++ = *s++; *p = 0; }
  void putP(PGM_P s) { char c; while ((c = pgm_read_byte(s++)) && p < end) *p++ = c; *p = 0; }
  void putU(unsigned long v) { char b[11]; ultoa(v, b, 10); put(b); }
  void putI(long v) { char b[12]; ltoa(v, b, 10); put(b); }
  void putTenths(float v) {                     // one decimal, or null when the sensor gave nothing
    if (isnan(v)) { putP(PSTR("null")); return; }
    long x = (long)(v * 10 + (v < 0 ? -0.5f : 0.5f));
    if (x < 0) { put("-"); x = -x; }
    putI(x / 10);
    char d[3] = { '.', (char)('0' + x % 10), 0 };
    put(d);
  }
};

void buildJson(char* out, size_t size, const Reading& r) {
  Out o = { out, out + size - 1 };
  *out = 0;
  o.putP(PSTR("{\"roomId\":\"")); o.put(ROOM_ID);
  o.putP(PSTR("\",\"seq\":"));           o.putU(seq);
  o.putP(PSTR(",\"temperature\":"));     o.putTenths(r.temperature);
  o.putP(PSTR(",\"humidity\":"));        o.putTenths(r.humidity);
  o.putP(PSTR(",\"sound\":"));           o.putI(r.soundPct);
  o.putP(PSTR(",\"soundRaw\":"));        o.putI(r.soundRaw);
  o.putP(PSTR(",\"light\":"));           o.putI(r.light);
  o.putP(PSTR(",\"airQuality\":"));      o.putI(r.airQuality);
  o.putP(PSTR(",\"airQualityReady\":")); o.putP(r.airQualityReady ? PSTR("true") : PSTR("false"));
  o.putP(PSTR(",\"pressure\":"));        o.putTenths(r.pressure);
#ifdef USE_EMERGENCY
  if (alertActive) o.putP(PSTR(",\"kind\":\"alert\",\"alertType\":\"" ALERT_TYPE "\""));
#endif
  o.putP(PSTR("}"));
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
  hasPressure = (i2cPresent(0x76) || i2cPresent(0x77)) && Pressure.init(Wire);

  Serial.println(F("Calibrating sound, stay quiet for 1 s"));
  calibrateSound();

  startEthernet();
  mqtt.setServer(BROKER_IP, BROKER_PORT);
#ifdef USE_EMERGENCY
  mqtt.setBufferSize(320);           // the default of 256 is too small for the longest alert message
#endif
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
  bool alertChanged = false;
#ifdef USE_EMERGENCY
  alertChanged = updateAlert();      // an alert that starts or ends is sent at once, not at the next cycle
#endif
  if (!alertChanged && millis() - lastSend < SEND_INTERVAL) return;
  lastSend = millis();
  seq++;

  Reading r = readSensors();
#ifdef USE_EMERGENCY
  char payload[260];
#else
  char payload[220];
#endif
  buildJson(payload, sizeof(payload), r);

  Serial.print(F("> ")); Serial.println(payload);
  if (mqtt.connected()) {
    if (!mqtt.publish(TOPIC_SENSORS, payload)) Serial.println(F("  publish FAILED"));
  } else {
    Serial.println(F("  (not sent: no broker connection)"));
  }
}

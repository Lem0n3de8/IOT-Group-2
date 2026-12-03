// Sensor node - SERIAL TEST (no Ethernet, no MQTT)
// Reads the room sensors and prints ONE JSON line every 5 s on the USB serial port (9600 baud).
// The line is exactly the Comm. B message that sensor_node_mqtt publishes
// (schema: sensors/message-schema.json). Lines starting with '#' are log lines, not messages.
//
// Use it to check the sensors, or as the USB fallback with sensors/tools/serial_to_mqtt.py.
// Libraries (Library Manager): Arduino_SensorKit

#include "Arduino_SensorKit.h"

// If the temperature/humidity module is the newer DHT20 (I2C) instead of DHT11, uncomment:
// #define Environment Environment_I2C

// ================== SETTINGS ==================
#define ROOM_ID "room-a"                     // must match a room id on the Pi
const unsigned long SEND_INTERVAL = 5000;    // ms between messages
const unsigned long AIR_WARMUP    = 120000;  // air quality heater needs about 2 min
const int SOUND_LOUD = 500;                  // peak-to-peak value that counts as 100 %
// ==============================================

// ----- Pin map (Arduino Sensor Kit Base) -----
const int AIR_PIN   = A1;   // Grove Air Quality Sensor v1.3 (analog)
const int SOUND_PIN = A2;   // sound sensor (analog)
const int LIGHT_PIN = A3;   // light sensor (analog)
// D3 = DHT11 temperature/humidity (library), I2C = BMP280 air pressure

int soundFloor = 0;
bool hasPressure = false;
unsigned long lastSend = 0;
unsigned long seq = 0;

struct Reading {
  float temperature, humidity, pressure;   // degC, %, hPa
  int soundPct, soundRaw, light, airQuality;
  bool airQualityReady;
};

// ---------- sensor and message helpers (identical in sensor_node_mqtt) ----------
bool i2cPresent(byte addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

// Sound is a fast wave: sample for 50 ms and return the peak-to-peak amplitude.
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

// Measures the background level at start-up (stay quiet), so silence reads 0 %.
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

// Float to text, or null when the sensor gave no value (AVR snprintf has no %f).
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
// ---------------------------------------------------------------------------------

void setup() {
  Serial.begin(9600);
  delay(2000);
  Serial.println(F("# sensor node serial test - " ROOM_ID));

  Wire.begin();
  Environment.begin();
  hasPressure = i2cPresent(0x76) || i2cPresent(0x77);
  if (hasPressure) Pressure.begin();

  Serial.println(F("# calibrating sound, stay quiet for 1 s"));
  calibrateSound();
  Serial.println(F("# ready"));
}

void loop() {
  if (millis() - lastSend < SEND_INTERVAL) return;
  lastSend = millis();
  seq++;

  Reading r = readSensors();
  char payload[220];
  buildJson(payload, sizeof(payload), r);
  Serial.println(payload);
}

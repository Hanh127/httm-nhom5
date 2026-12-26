#include <Wire.h>
#if __has_include("mqtt_local.h")
#include "mqtt_local.h"
#include <WiFi.h>
#include <mqtt_client.h>
static esp_mqtt_client_handle_t parkingClient = nullptr;
#endif
#include <Preferences.h>
#include <ESP32Servo.h>
#include <ArduinoJson.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_PN532.h>

// ===================== CẤU HÌNH CHÂN ESP32-S3 =====================
#define I2C_SDA       8
#define I2C_SCL       9
// Bus I2C dùng chung (SDA=8, SCL=9): LCD 16x2 (0x27/0x26), PN532 NFC (0x24), BH1750 (0x23/0x5C)

#define PN532_IRQ     15
#define PN532_RESET   255   // Không nối chân RST

#define SERVO_IN_PIN  18    // Servo 1 - Cổng Vào
#define SERVO_OUT_PIN 39    // Servo 2 - Cổng Ra
#define ENTRY_SENSOR_PIN 17 // E18-D80NK NPN cổng vào, phát hiện vật ở mức LOW
#define EXIT_SENSOR_PIN  40 // E18-D80NK NPN cổng ra, phát hiện vật ở mức LOW
#define GATE_AUTO_CLOSE_MS 1500UL // Tự đóng cổng sau khi xe rời cảm biến (ms)

#define RELAY_PIN     19    // IN1 Relay bật/tắt đèn trạng thái
#define RELAY_ACTIVE_LOW false // HIGH = BẬT, LOW = TẮT
#define LUX_DARK_ON   30.0f // Bật đèn khi trời tối (< 30 lux)
#define LUX_BRIGHT_OFF 60.0f // Tắt đèn khi trời sáng (>= 60 lux)

const uint8_t LED_PINS[4] = {11, 12, 13, 14};
const uint8_t HCSR04_TRIG[4] = {4, 6, 1, 47};
const uint8_t HCSR04_ECHO[4] = {5, 7, 2, 21};
#define HCSR04_OCCUPIED_CM 12.0f

// ===================== ĐỐI TƯỢNG PHẦN CỨNG =====================
Preferences prefs;
Servo servoIn;
Servo servoOut;
LiquidCrystal_I2C *lcd = nullptr;
Adafruit_PN532 nfc(PN532_IRQ, PN532_RESET);

bool nfcReady = false;
bool lcdReady = false;
bool bh1750Ready = false;
uint8_t bh1750Addr = 0;
float currentLux = -1.0f;

// ===================== TRẠNG THÁI SERVO =====================
struct ServoState {
  const char *id;
  int angle;
  int closedAngle;
  int openAngle;
};

ServoState sIn  = {"in",  0, 0, 90};
ServoState sOut = {"out", 0, 0, 90};

// ===================== TRẠNG THÁI LCD & Ô ĐỖ =====================
bool lcdCustomMode = false;
String lcdCustomL1 = "";
String lcdCustomL2 = "";
String lcdGate     = "VAO";
String lcdVType    = "";
String lcdPlate    = "";
uint8_t slotStates[4] = {0, 0, 0, 0}; // 0: Trống, 1: Có xe, 2: Cảnh báo, 3: Tắt
float slotDistCm[4] = {-1.0f, -1.0f, -1.0f, -1.0f};
bool sensorAuto = false;
bool lightAuto  = true; // Tự động bật/tắt đèn theo BH1750
bool relayState = false; // false = OFF, true = ON

uint8_t lcdScreenIdx = 0;
unsigned long lastLcdRotateMs = 0;
unsigned long lastNfcPollMs   = 0;
unsigned long lastNfcEmitMs   = 0;
unsigned long lastLuxPollMs   = 0;
unsigned long lastSr04PollMs  = 0;
String lastNfcUid = "";
struct GateSensorState {
  uint8_t pin;
  bool present;
  uint32_t visit;
  uint32_t scan;
  uint32_t scannedVisit;
  unsigned long lowSince;
  unsigned long highSince;
  bool low;
  bool opened;
  String openedToken;
};

GateSensorState entryGate = {ENTRY_SENSOR_PIN, false, 0, 0, 0, 0, 0, false, false, ""};
GateSensorState exitGate  = {EXIT_SENSOR_PIN,  false, 0, 0, 0, 0, 0, false, false, ""};

String rxBuffer = "";

// ===================== TIỆN ÍCH =====================
int clampAngle(int v) {
  if (v < 0) return 0;
  if (v > 180) return 180;
  return v;
}

String pad16(const String &s) {
  String out = s.substring(0, min((unsigned int)16, s.length()));
  while (out.length() < 16) out += ' ';
  return out;
}

uint8_t detectLcdAddress() {
  const uint8_t candidates[2] = {0x27, 0x26};
  for (uint8_t i = 0; i < 2; i++) {
    Wire.beginTransmission(candidates[i]);
    if (Wire.endTransmission() == 0) return candidates[i];
  }
  return 0;
}

bool initBh1750() {
  const uint8_t candidates[2] = {0x23, 0x5C};
  for (uint8_t i = 0; i < 2; i++) {
    Wire.beginTransmission(candidates[i]);
    Wire.write(0x01); // Power On
    if (Wire.endTransmission() != 0) continue;
    Wire.beginTransmission(candidates[i]);
    Wire.write(0x10); // Continuous High-Res Mode
    if (Wire.endTransmission() == 0) {
      bh1750Addr = candidates[i];
      return true;
    }
  }
  return false;
}

void pollUltrasonicSlots() {
  if (!sensorAuto) return;
  unsigned long now = millis();
  if (now - lastSr04PollMs < 500) return;
  lastSr04PollMs = now;

  bool changed = false;
  for (int i = 0; i < 4; i++) {
    digitalWrite(HCSR04_TRIG[i], LOW);
    delayMicroseconds(2);
    digitalWrite(HCSR04_TRIG[i], HIGH);
    delayMicroseconds(10);
    digitalWrite(HCSR04_TRIG[i], LOW);

    unsigned long dur = pulseIn(HCSR04_ECHO[i], HIGH, 15000UL);
    float distCm = (dur > 0) ? ((dur * 0.0343f) / 2.0f) : -1.0f;
    if ((distCm < 0.0f && slotDistCm[i] >= 0.0f) ||
        (distCm >= 0.0f && (slotDistCm[i] < 0.0f || abs(distCm - slotDistCm[i]) >= 0.5f))) {
      slotDistCm[i] = distCm;
      changed = true;
    }
  }
  if (changed) {
    sendStatusJson();
  }
}

void pollBh1750() {
  if (!bh1750Ready || bh1750Addr == 0) return;
  unsigned long now = millis();
  if (now - lastLuxPollMs < 1000) return;
  lastLuxPollMs = now;

  if (Wire.requestFrom(bh1750Addr, (uint8_t)2) == 2) {
    uint16_t raw = ((uint16_t)Wire.read() << 8) | Wire.read();
    float lux = raw / 1.2f;
    bool changed = (currentLux < 0.0f) || (abs(lux - currentLux) >= 5.0f);
    currentLux = lux;
    if (lightAuto) {
      if (!relayState && lux < LUX_DARK_ON) {
        setRelay(true);
        changed = true;
      } else if (relayState && lux >= LUX_BRIGHT_OFF) {
        setRelay(false);
        changed = true;
      }
    }
    if (changed) sendStatusJson();
  }
}

void applyServoAngle(ServoState &st, int angle) {
  st.angle = clampAngle(angle);
  if (strcmp(st.id, "in") == 0) {
    servoIn.write(st.angle);
  } else {
    servoOut.write(st.angle);
  }
}

void applySlotLeds() {
  for (int i = 0; i < 4; i++) {
    // 0 (Trống) -> sáng LED; 1/2/3 -> tắt (hoặc tùy chỉnh theo mạch LED đơn/RGB)
    digitalWrite(LED_PINS[i], slotStates[i] == 0 ? HIGH : LOW);
  }
}

void setRelay(bool on) {
  relayState = on;
  uint8_t level = RELAY_ACTIVE_LOW ? (on ? LOW : HIGH) : (on ? HIGH : LOW);
  digitalWrite(RELAY_PIN, level);
}

void renderLcd() {
  if (!lcdReady || !lcd) return;
  String l1 = "";
  String l2 = "";

  if (lcdCustomMode) {
    l1 = lcdCustomL1;
    l2 = lcdCustomL2;
  } else {
    int emptyCnt = 0;
    for (int i = 0; i < 4; i++) {
      if (slotStates[i] == 0) emptyCnt++;
    }
    if (lcdScreenIdx == 0) {
      l1 = "CON CHO: " + String(emptyCnt) + "/4";
      l2 = "CONG: " + lcdGate;
    } else if (lcdScreenIdx == 1) {
      l1 = "XE: " + (lcdVType.length() ? lcdVType : String("--"));
      l2 = "BS: " + (lcdPlate.length() ? lcdPlate : String("--"));
    } else {
      l1 = "CHO TRONG: " + String(emptyCnt) + "/4";
      const char chMap[4] = {'0', 'x', '!', '-'};
      for (int i = 0; i < 4; i++) {
        uint8_t st = slotStates[i] < 4 ? slotStates[i] : 0;
        l2 += String(i + 1) + ":" + String(chMap[st]);
        if (i < 3) l2 += " ";
      }
    }
  }

  lcd->setCursor(0, 0);
  lcd->print(pad16(l1));
  lcd->setCursor(0, 1);
  lcd->print(pad16(l2));
}

void saveServoToFlash(const ServoState &st) {
  prefs.begin("hmi_servo", false);
  String prefix = st.id;
  prefs.putInt((prefix + "_closed").c_str(), st.closedAngle);
  prefs.putInt((prefix + "_open").c_str(), st.openAngle);
  prefs.end();
}

void loadServoFromFlash() {
  prefs.begin("hmi_servo", true);
  sIn.closedAngle  = clampAngle(prefs.getInt("in_closed", 0));
  sIn.openAngle    = clampAngle(prefs.getInt("in_open", 90));
  sOut.closedAngle = clampAngle(prefs.getInt("out_closed", 0));
  sOut.openAngle   = clampAngle(prefs.getInt("out_open", 90));
  prefs.end();

  applyServoAngle(sIn, sIn.closedAngle);
  applyServoAngle(sOut, sOut.closedAngle);
}

void sendStatusJson() {
  JsonDocument doc;
  JsonArray servos = doc["servos"].to<JsonArray>();

  JsonObject oIn = servos.add<JsonObject>();
  oIn["id"]          = sIn.id;
  oIn["angle"]       = sIn.angle;
  oIn["closedAngle"] = sIn.closedAngle;
  oIn["openAngle"]   = sIn.openAngle;

  JsonObject oOut = servos.add<JsonObject>();
  oOut["id"]          = sOut.id;
  oOut["angle"]       = sOut.angle;
  oOut["closedAngle"] = sOut.closedAngle;
  oOut["openAngle"]   = sOut.openAngle;

  JsonObject jLcd = doc["lcd"].to<JsonObject>();
  jLcd["customMode"] = lcdCustomMode;
  jLcd["l1"]         = lcdCustomL1;
  jLcd["l2"]         = lcdCustomL2;
  jLcd["gate"]       = lcdGate;
  jLcd["vtype"]      = lcdVType;
  jLcd["plate"]      = lcdPlate;

  JsonArray jSlots = jLcd["slots"].to<JsonArray>();
  for (int i = 0; i < 4; i++) jSlots.add(slotStates[i]);

  JsonArray jDist = doc["distances"].to<JsonArray>();
  for (int i = 0; i < 4; i++) {
    jDist.add(slotDistCm[i] >= 0.0f ? roundf(slotDistCm[i] * 10.0f) / 10.0f : -1.0f);
  }

  doc["sensorAuto"] = sensorAuto;
  doc["nfcReady"]   = nfcReady;
  doc["bh1750Ready"] = bh1750Ready;
  if (bh1750Ready && currentLux >= 0.0f) {
    doc["lux"] = roundf(currentLux * 10.0f) / 10.0f;
  }
  doc["relay"]      = relayState;
  doc["lightAuto"]  = lightAuto;
  doc["entryPresent"] = entryGate.present;
  doc["entryVisit"] = entryGate.visit;
  doc["exitPresent"]  = exitGate.present;
  doc["exitVisit"]  = exitGate.visit;

  serializeJson(doc, Serial);
  Serial.println();
}

void sendNfcEvent(const String &uidHex) {
  JsonDocument doc;
  doc["event"] = "nfc";
  doc["uid"]   = uidHex;
  doc["entryPresent"] = entryGate.present;
  doc["entryVisit"] = entryGate.visit;
  doc["entryScan"] = entryGate.scan;
  doc["exitPresent"]  = exitGate.present;
  doc["exitVisit"]  = exitGate.visit;
  doc["exitScan"]  = exitGate.scan;
  serializeJson(doc, Serial);
  Serial.println();
}

void updateGateSensor(GateSensorState &gs, ServoState &servo) {
  const unsigned long now = millis();
  const bool low = digitalRead(gs.pin) == LOW;
  if (low && !gs.low) gs.lowSince = now;
  if (low || gs.low) gs.highSince = now;
  gs.low = low;

  const bool present = low && (now - gs.lowSince >= 120);
  if (present != gs.present) {
    gs.present = present;
    if (present) {
      if (++gs.visit == 0) ++gs.visit;
      gs.opened = false;
    }
    sendStatusJson();
  }

  // Tự đóng servo sau khi xe đã đi qua cảm biến tiệm cận ổn định
  if (!low && servo.angle != servo.closedAngle && (now - gs.highSince >= GATE_AUTO_CLOSE_MS)) {
    applyServoAngle(servo, servo.closedAngle);
    sendStatusJson();
  }
}

void updateEntrySensor() {
  updateGateSensor(entryGate, sIn);
  updateGateSensor(exitGate, sOut);
}

ServoState *findServo(const char *id) {
  if (!id) return nullptr;
  if (strcmp(id, "in") == 0) return &sIn;
  if (strcmp(id, "out") == 0) return &sOut;
  return nullptr;
}

// Probe after begin(): the PN532 may not acknowledge its address until woken.
void diagnoseNfc() {
  const bool started = nfc.begin();
  Wire.beginTransmission(PN532_I2C_ADDRESS);
  const uint8_t busError = Wire.endTransmission();
  const uint32_t version = started && busError == 0 ? nfc.getFirmwareVersion() : 0;
  nfcReady = version != 0 && nfc.SAMConfig();
  JsonDocument report;
  report["event"] = "nfc_diag";
  report["sda"] = I2C_SDA;
  report["scl"] = I2C_SCL;
  report["address"] = "0x24";
  report["i2cError"] = busError;
  report["lcdReady"] = lcdReady;
  report["bh1750Ready"] = bh1750Ready;
  report["nfcReady"] = nfcReady;
  report["stage"] = !started ? "BEGIN_FAILED" : busError ? "I2C_NO_ACK" :
                    !version ? "VERSION_FAILED" : !nfcReady ? "SAM_FAILED" : "READY";
  serializeJson(report, Serial);
  Serial.println();
}

void handleUartLine(const String &line) {
  String upper = line;
  upper.trim();
  upper.toUpperCase();
  if (upper == "NFC") {
    // Library initialization can block. Keep servicing sensors during gate movement.
    if (sIn.angle != sIn.closedAngle || sOut.angle != sOut.closedAngle) {
      Serial.println("{\"event\":\"nfc_diag\",\"stage\":\"GATE_BUSY\"}");
      return;
    }
    diagnoseNfc();
    sendStatusJson();
    return;
  }
  if (upper == "ON" || upper == "RELAY ON") {
    lightAuto = false;
    setRelay(true);
    Serial.println("Den da BAT (ON)");
    sendStatusJson();
    return;
  }
  if (upper == "OFF" || upper == "RELAY OFF") {
    lightAuto = false;
    setRelay(false);
    Serial.println("Den da TAT (OFF)");
    sendStatusJson();
    return;
  }

  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, line);
  if (err) {
    Serial.println("{\"error\":\"JSON khong hop le\"}");
    return;
  }

  const char *cmd = doc["cmd"];
  if (!cmd) return;

  if (strcmp(cmd, "status") == 0) {
    sendStatusJson();
    return;
  }

  if (strcmp(cmd, "entry_open") == 0 || strcmp(cmd, "exit_open") == 0) {
    const bool isEntry = strcmp(cmd, "entry_open") == 0;
    GateSensorState &gs = isEntry ? entryGate : exitGate;
    ServoState &servo = isEntry ? sIn : sOut;
    const char *token = doc["token"] | "";
    const char *uid = doc["uid"] | "";
    const uint32_t visit = doc["visit"] | 0UL;
    const uint32_t scan = doc["scan"] | 0UL;
    const bool replay = gs.openedToken.length() && gs.openedToken == token;
    const bool allowed = strlen(token) > 0 && gs.present && digitalRead(gs.pin) == LOW &&
                         !gs.opened && visit != 0 && visit == gs.visit && visit == gs.scannedVisit &&
                         scan != 0 && scan == gs.scan && lastNfcUid == uid && millis() - lastNfcEmitMs <= 15000;
    if (!replay && allowed) {
      gs.opened = true;
      gs.openedToken = token;
      applyServoAngle(servo, servo.openAngle);
    }
    JsonDocument reply;
    reply["event"] = isEntry ? "entry_open_result" : "exit_open_result";
    reply["token"] = token;
    reply["accepted"] = replay || allowed;
    serializeJson(reply, Serial);
    Serial.println();
    sendStatusJson();
    return;
  }

  if (strcmp(cmd, "angle") == 0) {
    ServoState *st = findServo(doc["id"]);
    if (st) {
      const int requested = clampAngle(doc["angle"] | st->angle);
      if (requested == st->closedAngle) applyServoAngle(*st, requested);
      sendStatusJson();
    }
    return;
  }

  if (strcmp(cmd, "action") == 0) {
    ServoState *st = findServo(doc["id"]);
    const char *act = doc["action"];
    if (st && act) {
      if (strcmp(act, "close") == 0) applyServoAngle(*st, st->closedAngle);
      sendStatusJson();
    }
    return;
  }

  if (strcmp(cmd, "save") == 0) {
    ServoState *st = findServo(doc["id"]);
    const char *mode = doc["mode"];
    if (st && mode) {
      int ang = clampAngle(doc["angle"] | st->angle);
      if (strcmp(mode, "closed") == 0) st->closedAngle = ang;
      else if (strcmp(mode, "open") == 0) st->openAngle = ang;
      saveServoToFlash(*st);
      sendStatusJson();
    }
    return;
  }

  if (strcmp(cmd, "reset") == 0) {
    ServoState *st = findServo(doc["id"]);
    if (st) {
      st->closedAngle = 0;
      st->openAngle   = 90;
      applyServoAngle(*st, 0);
      saveServoToFlash(*st);
      sendStatusJson();
    }
    return;
  }

  if (strcmp(cmd, "led") == 0) {
    int slot = doc["slot"] | -1;
    int val  = doc["state"] | 0;
    if (slot >= 0 && slot < 4 && val >= 0 && val <= 3) {
      slotStates[slot] = (uint8_t)val;
      applySlotLeds();
      renderLcd();
      sendStatusJson();
    }
    return;
  }

  if (strcmp(cmd, "sensor_mode") == 0) {
    sensorAuto = doc["enabled"] | false;
    sendStatusJson();
    return;
  }

  if (strcmp(cmd, "lcd_text") == 0) {
    lcdCustomMode = true;
    lcdCustomL1   = String((const char *)(doc["l1"] | ""));
    lcdCustomL2   = String((const char *)(doc["l2"] | ""));
    renderLcd();
    sendStatusJson();
    return;
  }

  if (strcmp(cmd, "lcd_default") == 0) {
    lcdCustomMode = false;
    lcdCustomL1   = "";
    lcdCustomL2   = "";
    lcdScreenIdx  = 0;
    renderLcd();
    sendStatusJson();
    return;
  }

  if (strcmp(cmd, "lcd_data") == 0) {
    lcdCustomMode = false;
    if (doc["gate"].is<const char *>())  lcdGate  = String(doc["gate"].as<const char *>());
    if (doc["vtype"].is<const char *>()) lcdVType = String(doc["vtype"].as<const char *>());
    if (doc["plate"].is<const char *>()) lcdPlate = String(doc["plate"].as<const char *>());
    if (doc["slots"].is<JsonArray>()) {
      JsonArray arr = doc["slots"].as<JsonArray>();
      for (int i = 0; i < 4 && i < (int)arr.size(); i++) {
        int v = arr[i] | 0;
        slotStates[i] = (v >= 0 && v <= 3) ? (uint8_t)v : 0;
      }
      applySlotLeds();
    }
    renderLcd();
    sendStatusJson();
    return;
  }

  if (strcmp(cmd, "relay") == 0) {
    bool on = relayState;
    if (doc["state"].is<bool>()) {
      on = doc["state"].as<bool>();
    } else if (doc["state"].is<const char *>()) {
      String s = String(doc["state"].as<const char *>());
      s.toUpperCase();
      on = (s == "ON" || s == "1" || s == "TRUE");
    } else if (doc["action"].is<const char *>()) {
      String a = String(doc["action"].as<const char *>());
      a.toUpperCase();
      on = (a == "ON");
    }
    lightAuto = false;
    setRelay(on);
    sendStatusJson();
    return;
  }

  if (strcmp(cmd, "light_auto") == 0) {
    lightAuto = doc["enabled"] | true;
    if (lightAuto && bh1750Ready && currentLux >= 0.0f) {
      if (!relayState && currentLux < LUX_DARK_ON) setRelay(true);
      else if (relayState && currentLux >= LUX_BRIGHT_OFF) setRelay(false);
    }
    sendStatusJson();
    return;
  }
}

void pollNfc() {
  if (!nfcReady) return;
  unsigned long now = millis();
  if (now - lastNfcPollMs < 220) return;
  lastNfcPollMs = now;

  uint8_t uid[7] = {0};
  uint8_t uidLength = 0;
  // Timeout ngắn 35ms để không làm khựng giao tiếp UART & LCD
  if (nfc.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &uidLength, 35)) {
    String uidHex = "";
    for (uint8_t i = 0; i < uidLength; i++) {
      if (uid[i] < 0x10) uidHex += "0";
      uidHex += String(uid[i], HEX);
      if (i < uidLength - 1) uidHex += ":";
    }
    uidHex.toUpperCase();

    // Chống gửi lặp liên tục nếu vẫn giữ nguyên 1 thẻ trong < 1.5s
    if (uidHex != lastNfcUid || entryGate.scannedVisit != entryGate.visit ||
        exitGate.scannedVisit != exitGate.visit || (now - lastNfcEmitMs > 1500)) {
      if (uidHex != lastNfcUid || entryGate.scannedVisit != entryGate.visit) {
        if (++entryGate.scan == 0) ++entryGate.scan;
        entryGate.scannedVisit = entryGate.visit;
      }
      if (uidHex != lastNfcUid || exitGate.scannedVisit != exitGate.visit) {
        if (++exitGate.scan == 0) ++exitGate.scan;
        exitGate.scannedVisit = exitGate.visit;
      }
      lastNfcUid = uidHex;
      lastNfcEmitMs = now;
      sendNfcEvent(uidHex);
    }
  }
}

// ===================== SETUP & LOOP =====================
#ifdef PARKING_BROKER_URI
static void startTelemetry() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(PARKING_SSID, PARKING_WIFI_PASSWORD);
  esp_mqtt_client_config_t cfg = {};
  cfg.broker.address.uri = PARKING_BROKER_URI;
  cfg.credentials.username = PARKING_MQTT_USER;
  cfg.credentials.authentication.password = PARKING_MQTT_PASSWORD;
  cfg.outbox.limit = 2048;
  parkingClient = esp_mqtt_client_init(&cfg);
  if (parkingClient) esp_mqtt_client_start(parkingClient);
}
#endif

void setup() {
  Serial.begin(115200);
  delay(300);
  pinMode(ENTRY_SENSOR_PIN, INPUT_PULLUP);
  pinMode(EXIT_SENSOR_PIN, INPUT_PULLUP);

  // Relay đèn trạng thái (IN1 -> GPIO 19, mặc định OFF)
  pinMode(RELAY_PIN, OUTPUT);
  setRelay(false);

  // LED 4 ô đỗ & 4 cảm biến siêu âm HC-SR04
  for (int i = 0; i < 4; i++) {
    pinMode(LED_PINS[i], OUTPUT);
    pinMode(HCSR04_TRIG[i], OUTPUT);
    digitalWrite(HCSR04_TRIG[i], LOW);
    pinMode(HCSR04_ECHO[i], INPUT);
  }
  applySlotLeds();

  // Servo Cổng Vào (18) & Cổng Ra (39)
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  servoIn.setPeriodHertz(50);
  servoOut.setPeriodHertz(50);
  servoIn.attach(SERVO_IN_PIN, 500, 2400);
  servoOut.attach(SERVO_OUT_PIN, 500, 2400);
  loadServoFromFlash();

  // Bus I2C chung (SDA=8, SCL=9) cho LCD 16x2 và PN532 NFC V3
  Wire.begin(I2C_SDA, I2C_SCL);

  // Khởi tạo LCD 16x2 (tự dò 0x27 / 0x26)
  uint8_t lcdAddr = detectLcdAddress();
  if (lcdAddr != 0) {
    lcd = new LiquidCrystal_I2C(lcdAddr, 16, 2);
    lcd->init();
    lcd->backlight();
    lcdReady = true;
    renderLcd();
  }

  // Khởi tạo cảm biến ánh sáng BH1750 chung bus I2C (0x23 / 0x5C)
  bh1750Ready = initBh1750();
  diagnoseNfc();
  if (!nfcReady) {
    delay(250);
    diagnoseNfc();
  }

  sendStatusJson();
#ifdef PARKING_BROKER_URI
  startTelemetry();
#endif
}

void loop() {
#ifdef PARKING_BROKER_URI
  static uint32_t lastTelemetry = 0;
  if (parkingClient && millis() - lastTelemetry >= 2000 && WiFi.status() == WL_CONNECTED) {
    lastTelemetry = millis();
    JsonDocument packet;
    packet["entryPresent"] = entryGate.present;
    packet["exitPresent"] = exitGate.present;
    packet["sensorAuto"] = sensorAuto;
    packet["relay"] = relayState;
    JsonArray distances = packet["distances"].to<JsonArray>();
    for (int i=0; i<4; ++i) distances.add(slotDistCm[i]);
    char data[256];
    size_t len = serializeJson(packet, data, sizeof(data));
    if (len < sizeof(data)) {
      esp_mqtt_client_enqueue(parkingClient, "parking/hmi/telemetry", data, len, 0, 0, true);
    }
  }
#endif
  updateEntrySensor();
  // Đọc lệnh JSON từ HMI qua Serial UART
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      rxBuffer.trim();
      if (rxBuffer.length() > 0) {
        handleUartLine(rxBuffer);
      }
      rxBuffer = "";
    } else if (c != '\r') {
      rxBuffer += c;
    }
  }

  // Xoay 3 màn hình LCD mỗi 3 giây khi ở chế độ mặc định
  if (!lcdCustomMode && millis() - lastLcdRotateMs >= 3000) {
    lastLcdRotateMs = millis();
    lcdScreenIdx = (lcdScreenIdx + 1) % 3;
    renderLcd();
  }

  // Quét thẻ NFC PN532
  pollNfc();

  // Đọc cảm biến ánh sáng BH1750
  pollBh1750();

  // Đọc 4 cảm biến HC-SR04 khi bật chế độ tự đọc cảm biến
  pollUltrasonicSlots();
}

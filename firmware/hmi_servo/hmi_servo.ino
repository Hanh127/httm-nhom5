#include <Wire.h>
#include <Preferences.h>
#include <ESP32Servo.h>
#include <ArduinoJson.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_PN532.h>

// ===================== CẤU HÌNH CHÂN ESP32-S3 =====================
#define I2C_SDA       8
#define I2C_SCL       9

#define PN532_IRQ     15
#define PN532_RESET   255   // Không nối chân RST

#define SERVO_IN_PIN  18    // Servo 1 - Cổng Vào
#define SERVO_OUT_PIN 39    // Servo 2 - Cổng Ra

#define RELAY_PIN     19    // IN1 Relay bật/tắt đèn trạng thái
#define RELAY_ACTIVE_LOW false // Đổi thành true nếu module relay kích mức LOW

const uint8_t LED_PINS[4] = {11, 12, 13, 14};

// ===================== ĐỐI TƯỢNG PHẦN CỨNG =====================
Preferences prefs;
Servo servoIn;
Servo servoOut;
LiquidCrystal_I2C *lcd = nullptr;
Adafruit_PN532 nfc(PN532_IRQ, PN532_RESET);

bool nfcReady = false;
bool lcdReady = false;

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
String lcdVType    = "O TO";
String lcdPlate    = "61A-123.45";
uint8_t slotStates[4] = {0, 0, 0, 0}; // 0: Trống, 1: Có xe, 2: Cảnh báo, 3: Tắt
bool sensorAuto = false;
bool relayState = false; // false = OFF, true = ON

uint8_t lcdScreenIdx = 0;
unsigned long lastLcdRotateMs = 0;
unsigned long lastNfcPollMs   = 0;
unsigned long lastNfcEmitMs   = 0;
String lastNfcUid = "";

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
      l1 = "XE: " + lcdVType;
      l2 = "BS: " + lcdPlate;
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

  doc["sensorAuto"] = sensorAuto;
  doc["nfcReady"]   = nfcReady;
  doc["relay"]      = relayState;

  serializeJson(doc, Serial);
  Serial.println();
}

void sendNfcEvent(const String &uidHex) {
  JsonDocument doc;
  doc["event"] = "nfc";
  doc["uid"]   = uidHex;
  serializeJson(doc, Serial);
  Serial.println();
}

ServoState *findServo(const char *id) {
  if (!id) return nullptr;
  if (strcmp(id, "in") == 0) return &sIn;
  if (strcmp(id, "out") == 0) return &sOut;
  return nullptr;
}

void handleUartLine(const String &line) {
  String upper = line;
  upper.trim();
  upper.toUpperCase();
  if (upper == "ON" || upper == "RELAY ON") {
    setRelay(true);
    Serial.println("Den da BAT (ON)");
    sendStatusJson();
    return;
  }
  if (upper == "OFF" || upper == "RELAY OFF") {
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

  if (strcmp(cmd, "angle") == 0) {
    ServoState *st = findServo(doc["id"]);
    if (st) {
      applyServoAngle(*st, doc["angle"] | st->angle);
      sendStatusJson();
    }
    return;
  }

  if (strcmp(cmd, "action") == 0) {
    ServoState *st = findServo(doc["id"]);
    const char *act = doc["action"];
    if (st && act) {
      if (strcmp(act, "open") == 0) applyServoAngle(*st, st->openAngle);
      else if (strcmp(act, "close") == 0) applyServoAngle(*st, st->closedAngle);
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
    setRelay(on);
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
    if (uidHex != lastNfcUid || (now - lastNfcEmitMs > 1500)) {
      lastNfcUid = uidHex;
      lastNfcEmitMs = now;
      sendNfcEvent(uidHex);
    }
  }
}

// ===================== SETUP & LOOP =====================
void setup() {
  Serial.begin(115200);
  delay(300);

  // Relay đèn trạng thái (IN1 -> GPIO 19, mặc định OFF)
  pinMode(RELAY_PIN, OUTPUT);
  setRelay(false);

  // LED 4 ô đỗ
  for (int i = 0; i < 4; i++) {
    pinMode(LED_PINS[i], OUTPUT);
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

  // Khởi tạo PN532 NFC V3 (IRQ=15)
  nfc.begin();
  uint32_t ver = nfc.getFirmwareVersion();
  if (ver) {
    nfc.SAMConfig();
    nfcReady = true;
  }

  sendStatusJson();
}

void loop() {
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
}
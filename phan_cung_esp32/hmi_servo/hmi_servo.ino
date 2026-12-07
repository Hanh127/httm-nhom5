/*
 * HMI Điều Khiển Servo & LCD 16x2 qua UART (115200) - ESP32-S3
 * Không chứa HTML, không cần Wi-Fi. Giao tiếp trực tiếp với trang web HMI bên ngoài qua cổng USB-UART.
 *
 * Giao thức JSON từng dòng (kết thúc bằng '\n', baudrate 115200):
 *  Servo:
 *   - {"cmd":"status"}
 *   - {"cmd":"angle","id":"in","angle":45}
 *   - {"cmd":"action","id":"in","action":"open"}         (hoặc "close")
 *   - {"cmd":"save","id":"in","mode":"open","angle":90}   (hoặc "closed")
 *   - {"cmd":"reset","id":"in"}
 *  LCD 16x2:
 *   - {"cmd":"lcd_text","l1":"...","l2":"..."}            (Text tùy chỉnh của bảo vệ)
 *   - {"cmd":"lcd_default"}                               (Quay về mặc định 3 màn hình x 3s)
 *   - {"cmd":"lcd_data","gate":"VAO","vtype":"O TO","plate":"61A-123.45","slots":[0,1,0,1]}
 *
 * Thư viện cần thiết: ESP32Servo, ArduinoJson (bản 7.x), LiquidCrystal_I2C
 * Board: ESP32S3 Dev Module
 */

#include <Arduino.h>
#include <Wire.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <ESP32Servo.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_NeoPixel.h>

// ===================== CẤU HÌNH CHÂN PHẦN CỨNG =====================
#define SERVO_IN_PIN   18   // Servo 1 - Cổng Vào
#define SERVO_OUT_PIN  39   // Servo 2 - Cổng Ra

#define I2C_SDA_PIN    8
#define I2C_SCL_PIN    9

// 4x LED RGB WS2812B tương ứng 4 ô đỗ (Xanh: còn chỗ, Đỏ: hết chỗ)
const int LED_PINS[4] = {11, 12, 13, 14};

struct ServoChannel {
  const char* id;
  int pin;
  Servo servo;
  int angle;
  int closedAngle;
  int openAngle;
};

ServoChannel servos[2] = {
  {"in",  SERVO_IN_PIN,  Servo(), 0, 0, 90},
  {"out", SERVO_OUT_PIN, Servo(), 0, 0, 90}
};

LiquidCrystal_I2C lcdIn(0x27, 16, 2);
LiquidCrystal_I2C lcdOut(0x26, 16, 2);

Adafruit_NeoPixel slotLeds[4] = {
  Adafruit_NeoPixel(1, LED_PINS[0], NEO_GRB + NEO_KHZ800),
  Adafruit_NeoPixel(1, LED_PINS[1], NEO_GRB + NEO_KHZ800),
  Adafruit_NeoPixel(1, LED_PINS[2], NEO_GRB + NEO_KHZ800),
  Adafruit_NeoPixel(1, LED_PINS[3], NEO_GRB + NEO_KHZ800)
};

// ===================== TRẠNG THÁI LCD =====================
bool lcdCustomMode = false;
String lcdCustomL1 = "";
String lcdCustomL2 = "";

String lcdGate   = "VAO";         // "VAO" hoặc "RA"
String lcdVType  = "O TO";        // "O TO" hoặc "TAI"
String lcdPlate  = "61A-123.45";
int lcdSlots[4]  = {0, 0, 0, 0};  // 0 = trống (0), 1 = có xe (x)

int lcdScreenIdx = 0;             // 0, 1, 2
unsigned long lastLcdSwitchMs = 0;
const unsigned long LCD_INTERVAL_MS = 3000;

Preferences prefs;
String uartBuffer = "";

// ===================== HÀM HỖ TRỢ SERVO & NVS =====================
int clampAngle(int a) {
  if (a < 0) return 0;
  if (a > 180) return 180;
  return a;
}

ServoChannel* findServo(const char* id) {
  if (!id) return nullptr;
  for (int i = 0; i < 2; i++) {
    if (strcmp(id, servos[i].id) == 0) return &servos[i];
  }
  return nullptr;
}

void moveServo(ServoChannel& ch, int angle) {
  ch.angle = clampAngle(angle);
  ch.servo.write(ch.angle);
}

void loadSavedAngles() {
  prefs.begin("hmi_servo", true);
  for (int i = 0; i < 2; i++) {
    String keyClose = String(servos[i].id) + "_close";
    String keyOpen  = String(servos[i].id) + "_open";
    servos[i].closedAngle = clampAngle(prefs.getInt(keyClose.c_str(), 0));
    servos[i].openAngle   = clampAngle(prefs.getInt(keyOpen.c_str(), 90));
  }
  prefs.end();
}

void saveServoAngle(const char* id, const char* mode, int angle) {
  prefs.begin("hmi_servo", false);
  String key = String(id) + (strcmp(mode, "closed") == 0 ? "_close" : "_open");
  prefs.putInt(key.c_str(), clampAngle(angle));
  prefs.end();
}

// ===================== HÀM HIỂN THỊ LCD 16x2 =====================
String pad16(const String& s) {
  String out = s.substring(0, 16);
  while (out.length() < 16) out += ' ';
  return out;
}

void writeLcdBoth(const String& l1, const String& l2) {
  String p1 = pad16(l1);
  String p2 = pad16(l2);
  lcdIn.setCursor(0, 0);
  lcdIn.print(p1);
  lcdIn.setCursor(0, 1);
  lcdIn.print(p2);

  lcdOut.setCursor(0, 0);
  lcdOut.print(p1);
  lcdOut.setCursor(0, 1);
  lcdOut.print(p2);
}

int countEmptySlots() {
  int cnt = 0;
  for (int i = 0; i < 4; i++) {
    if (lcdSlots[i] == 0) cnt++;
  }
  return cnt;
}

void updateSlotLeds() {
  for (int i = 0; i < 4; i++) {
    if (lcdSlots[i] == 0) {
      // Còn chỗ -> Xanh lá
      slotLeds[i].setPixelColor(0, slotLeds[i].Color(0, 255, 0));
    } else {
      // Hết chỗ -> Đỏ
      slotLeds[i].setPixelColor(0, slotLeds[i].Color(255, 0, 0));
    }
    slotLeds[i].show();
  }
}

void refreshLcd() {
  if (lcdCustomMode) {
    writeLcdBoth(lcdCustomL1, lcdCustomL2);
    return;
  }

  int emptyCnt = countEmptySlots();
  if (lcdScreenIdx == 0) {
    // Màn 1 (3s): Còn chỗ 0/4, Vào/Ra
    String l1 = "CON CHO: " + String(emptyCnt) + "/4";
    String l2 = "CONG: " + lcdGate;
    writeLcdBoth(l1, l2);
  } else if (lcdScreenIdx == 1) {
    // Màn 2 (3s): Xe tải/ô tô, Biển số
    String l1 = "XE: " + lcdVType;
    String l2 = "BS: " + lcdPlate;
    writeLcdBoth(l1, l2);
  } else {
    // Màn 3 (3s): Chỗ trống 0/4 và 1:x/0 2:x/0 3:x/0 4:x/0
    String l1 = "CHO TRONG: " + String(emptyCnt) + "/4";
    String l2 = "1:" + String(lcdSlots[0] ? "x" : "0") +
                " 2:" + String(lcdSlots[1] ? "x" : "0") +
                " 3:" + String(lcdSlots[2] ? "x" : "0") +
                " 4:" + String(lcdSlots[3] ? "x" : "0");
    writeLcdBoth(l1, l2);
  }
}

// ===================== PHẢN HỒI JSON UART =====================
void sendStatusUart() {
  JsonDocument doc;
  JsonArray arr = doc["servos"].to<JsonArray>();
  for (int i = 0; i < 2; i++) {
    JsonObject obj = arr.add<JsonObject>();
    obj["id"]          = servos[i].id;
    obj["pin"]         = servos[i].pin;
    obj["angle"]       = servos[i].angle;
    obj["closedAngle"] = servos[i].closedAngle;
    obj["openAngle"]   = servos[i].openAngle;
  }

  JsonObject lcdObj = doc["lcd"].to<JsonObject>();
  lcdObj["customMode"] = lcdCustomMode;
  lcdObj["l1"]         = lcdCustomL1;
  lcdObj["l2"]         = lcdCustomL2;
  lcdObj["gate"]       = lcdGate;
  lcdObj["vtype"]      = lcdVType;
  lcdObj["plate"]      = lcdPlate;
  JsonArray sl = lcdObj["slots"].to<JsonArray>();
  for (int i = 0; i < 4; i++) sl.add(lcdSlots[i]);

  serializeJson(doc, Serial);
  Serial.println();
}

void sendErrorUart(const char* msg) {
  JsonDocument doc;
  doc["error"] = msg;
  serializeJson(doc, Serial);
  Serial.println();
}

// ===================== XỬ LÝ LỆNH UART =====================
void processUartCommand(const String& line) {
  JsonDocument doc;
  DeserializationError err = deserializeJson(doc, line);
  if (err) {
    sendErrorUart("JSON khong hop le");
    return;
  }

  const char* cmd = doc["cmd"] | "";
  if (strcmp(cmd, "status") == 0) {
    sendStatusUart();
    return;
  }

  // Lệnh điều khiển LCD
  if (strcmp(cmd, "lcd_text") == 0) {
    lcdCustomL1 = doc["l1"] | "";
    lcdCustomL2 = doc["l2"] | "";
    lcdCustomMode = (lcdCustomL1.length() > 0 || lcdCustomL2.length() > 0);
    if (!lcdCustomMode) {
      lcdScreenIdx = 0;
      lastLcdSwitchMs = millis();
    }
    refreshLcd();
    sendStatusUart();
    return;
  }

  if (strcmp(cmd, "lcd_default") == 0) {
    lcdCustomMode = false;
    lcdCustomL1 = "";
    lcdCustomL2 = "";
    lcdScreenIdx = 0;
    lastLcdSwitchMs = millis();
    refreshLcd();
    sendStatusUart();
    return;
  }

  if (strcmp(cmd, "lcd_data") == 0 || strcmp(cmd, "slots") == 0) {
    if (doc["gate"].is<const char*>())  lcdGate  = doc["gate"].as<String>();
    if (doc["vtype"].is<const char*>()) lcdVType = doc["vtype"].as<String>();
    if (doc["plate"].is<const char*>()) lcdPlate = doc["plate"].as<String>();
    if (doc["slots"].is<JsonArray>()) {
      JsonArray sl = doc["slots"].as<JsonArray>();
      for (int i = 0; i < 4 && i < (int)sl.size(); i++) {
        lcdSlots[i] = sl[i].as<int>() ? 1 : 0;
      }
    }
    refreshLcd();
    updateSlotLeds();
    sendStatusUart();
    return;
  }

  // Lệnh điều khiển Servo
  const char* id = doc["id"] | "";
  ServoChannel* ch = findServo(id);
  if (!ch) {
    sendErrorUart("Khong tim thay servo id");
    return;
  }

  if (strcmp(cmd, "angle") == 0) {
    int angle = doc["angle"] | ch->angle;
    moveServo(*ch, angle);
    sendStatusUart();
  } else if (strcmp(cmd, "action") == 0) {
    const char* action = doc["action"] | "close";
    if (strcmp(action, "open") == 0) {
      moveServo(*ch, ch->openAngle);
    } else {
      moveServo(*ch, ch->closedAngle);
    }
    sendStatusUart();
  } else if (strcmp(cmd, "save") == 0) {
    const char* mode = doc["mode"] | "closed";
    int angle = doc["angle"].is<int>() ? clampAngle(doc["angle"].as<int>()) : ch->angle;
    if (strcmp(mode, "closed") == 0) {
      ch->closedAngle = angle;
    } else {
      ch->openAngle = angle;
    }
    saveServoAngle(ch->id, mode, angle);
    sendStatusUart();
  } else if (strcmp(cmd, "reset") == 0) {
    ch->closedAngle = 0;
    ch->openAngle   = 90;
    saveServoAngle(ch->id, "closed", 0);
    saveServoAngle(ch->id, "open", 90);
    moveServo(*ch, ch->closedAngle);
    sendStatusUart();
  } else {
    sendErrorUart("Lenh cmd khong ho tro");
  }
}

// ===================== SETUP & LOOP =====================
void setup() {
  Serial.begin(115200);
  delay(300);

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  lcdIn.init();
  lcdIn.backlight();
  lcdOut.init();
  lcdOut.backlight();

  loadSavedAngles();

  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  for (int i = 0; i < 2; i++) {
    servos[i].servo.setPeriodHertz(50);
    servos[i].servo.attach(servos[i].pin, 500, 2400);
    moveServo(servos[i], servos[i].closedAngle);
  }

  for (int i = 0; i < 4; i++) {
    slotLeds[i].begin();
    slotLeds[i].setBrightness(150);
  }
  updateSlotLeds();

  lastLcdSwitchMs = millis();
  refreshLcd();
  sendStatusUart();
}

void loop() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      uartBuffer.trim();
      if (uartBuffer.length() > 0) {
        processUartCommand(uartBuffer);
      }
      uartBuffer = "";
    } else {
      uartBuffer += c;
      if (uartBuffer.length() > 512) {
        uartBuffer = "";
      }
    }
  }

  // Xoay vòng 3 màn hình LCD mặc định (mỗi màn 3 giây)
  if (!lcdCustomMode && (millis() - lastLcdSwitchMs >= LCD_INTERVAL_MS)) {
    lastLcdSwitchMs = millis();
    lcdScreenIdx = (lcdScreenIdx + 1) % 3;
    refreshLcd();
  }
}

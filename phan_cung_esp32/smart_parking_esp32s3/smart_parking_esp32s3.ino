/*
 * Smart Parking ĐH Bình Dương - Nhóm 5 (CK-C04)
 * Firmware ESP32-S3 DevKit + IO Shield (CH343)
 * Hỗ trợ: 4x HC-SR04, 4x WS2812B, 2x LCD 1602 I2C, 2x E18-D80NK (chống kẹt),
 *         2x Servo SG90, 2x RFID RC522, BH1750 + Dimming PWM Đèn, 2 Nút bấm.
 * Giao tiếp: Song song Wi-Fi MQTT và USB-UART 115200 (JSON).
 */

#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_NeoPixel.h>
#include <MFRC522.h>
#include <BH1750.h>

// ===================== CẤU HÌNH WI-FI & MQTT =====================
const char* WIFI_SSID   = "BDU_SmartParking";
const char* WIFI_PASS   = "12345678";
const char* MQTT_BROKER = "192.168.1.100";
const int   MQTT_PORT   = 1883;

// ===================== BẢNG CHÂN GPIO ESP32-S3 =====================
// 4x Siêu âm HC-SR04 (ECHO qua mạch chia áp 1k / 2k)
const int TRIG_PINS[4] = {4, 6, 1, 47};
const int ECHO_PINS[4] = {5, 7, 2, 21};

// 4x LED RGB WS2812B (mỗi ô 1 chân)
const int LED_PINS[4]  = {11, 12, 13, 14};

// I2C chung (LCD 1 = 0x27, LCD 2 = 0x26, BH1750 = 0x23)
#define I2C_SDA_PIN 8
#define I2C_SCL_PIN 9

// Cảm biến hồng ngoại & Servo Barie Cổng Vào / Ra
#define IR_IN_PIN     17
#define SERVO_IN_PIN  18
#define IR_OUT_PIN    40
#define SERVO_OUT_PIN 39

// 2x RFID RC522 (chung SPI)
#define SPI_SCK_PIN   10
#define SPI_MOSI_PIN  15
#define SPI_MISO_PIN  16
#define RFID_IN_CS    38
#define RFID_OUT_CS   41
#define RFID_RST_PIN  42

// Chiếu sáng Dimming PWM (qua MOSFET) & 2 Nút bấm
#define LIGHT_PWM_PIN 48
#define BTN_EMERG_PIN 3
#define BTN_CASH_PIN  0

// ===================== NGƯỠNG & THÔNG SỐ =====================
const float DIST_OCCUPIED_CM   = 18.0;
const float DIST_MISALIGNED_CM = 28.0;
const float LUX_DARK_THRESHOLD = 40.0;

const int SERVO_CLOSED_ANGLE = 0;
const int SERVO_OPEN_ANGLE   = 90;

// ===================== ĐỐI TƯỢNG PHẦN CỨNG =====================
WiFiClient espClient;
PubSubClient mqtt(espClient);

LiquidCrystal_I2C lcdIn(0x27, 16, 2);
LiquidCrystal_I2C lcdOut(0x26, 16, 2);
BH1750 lightMeter(0x23);

Adafruit_NeoPixel slotLeds[4] = {
  Adafruit_NeoPixel(1, LED_PINS[0], NEO_GRB + NEO_KHZ800),
  Adafruit_NeoPixel(1, LED_PINS[1], NEO_GRB + NEO_KHZ800),
  Adafruit_NeoPixel(1, LED_PINS[2], NEO_GRB + NEO_KHZ800),
  Adafruit_NeoPixel(1, LED_PINS[3], NEO_GRB + NEO_KHZ800)
};

Servo servoIn;
Servo servoOut;

MFRC522 rfidIn(RFID_IN_CS, RFID_RST_PIN);
MFRC522 rfidOut(RFID_OUT_CS, RFID_RST_PIN);

// Trạng thái cổng & chống kẹt barie
bool gateInOpen  = false;
bool gateOutOpen = false;
unsigned long gateInOpenedAt  = 0;
unsigned long gateOutOpenedAt = 0;
bool lastIrIn  = false;
bool lastIrOut = false;

unsigned long lastSlotPollMs  = 0;
unsigned long lastLightPollMs = 0;
int lastEmptyCount = -1;

// ===================== HÀM HỖ TRỢ =====================
void showLcd(LiquidCrystal_I2C& lcd, const String& l1, const String& l2) {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(l1.substring(0, 16));
  lcd.setCursor(0, 1);
  lcd.print(l2.substring(0, 16));
}

void emitEvent(const char* topic, const JsonDocument& doc) {
  String out;
  serializeJson(doc, out);
  // Gửi qua USB-UART cho cau_noi_uart.py (dự phòng)
  Serial.println(out);
  // Gửi qua MQTT nếu đang kết nối
  if (mqtt.connected()) {
    mqtt.publish(topic, out.c_str());
  }
}

float readUltrasonicCm(int trigPin, int echoPin) {
  digitalWrite(trigPin, LOW);
  delayMicroseconds(2);
  digitalWrite(trigPin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trigPin, LOW);
  long duration = pulseIn(echoPin, HIGH, 25000); // timeout 25ms (~4.3m)
  if (duration <= 0) return -1.0;
  return (duration * 0.0343f) / 2.0f;
}

void setSlotColor(int idx, uint8_t r, uint8_t g, uint8_t b) {
  slotLeds[idx].setPixelColor(0, slotLeds[idx].Color(r, g, b));
  slotLeds[idx].show();
}

void setGate(const char* gate, bool open) {
  if (strcmp(gate, "in") == 0) {
    gateInOpen = open;
    servoIn.write(open ? SERVO_OPEN_ANGLE : SERVO_CLOSED_ANGLE);
    if (open) gateInOpenedAt = millis();
  } else {
    gateOutOpen = open;
    servoOut.write(open ? SERVO_OPEN_ANGLE : SERVO_CLOSED_ANGLE);
    if (open) gateOutOpenedAt = millis();
  }
}

void handleCommandJson(const String& payload) {
  JsonDocument doc;
  if (deserializeJson(doc, payload)) return;

  const char* type = doc["type"] | "";
  if (strcmp(type, "gate_cmd") == 0) {
    const char* gate = doc["gate"] | "in";
    bool open = doc["open"] | false;
    setGate(gate, open);

    const char* l1 = doc["lcd_l1"] | "";
    const char* l2 = doc["lcd_l2"] | "";
    if (strlen(l1) > 0 || strlen(l2) > 0) {
      if (strcmp(gate, "in") == 0) showLcd(lcdIn, l1, l2);
      else showLcd(lcdOut, l1, l2);
    }
  } else if (strcmp(type, "light_cmd") == 0) {
    int pwmPct = constrain((int)(doc["pwm_percent"] | 0), 0, 100);
    ledcWrite(LIGHT_PWM_PIN, map(pwmPct, 0, 100, 0, 255));
  }
}

void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String msg;
  for (unsigned int i = 0; i < length; i++) msg += (char)payload[i];
  handleCommandJson(msg);
}

void ensureMqtt() {
  if (WiFi.status() != WL_CONNECTED || mqtt.connected()) return;
  if (mqtt.connect("ESP32S3_SmartParking_Nhom5")) {
    mqtt.subscribe("parking/gate/+/cmd");
    mqtt.subscribe("parking/lighting/cmd");
  }
}

String readRfidUid(MFRC522& reader) {
  if (!reader.PICC_IsNewCardPresent() || !reader.PICC_ReadCardSerial()) return "";
  String uid = "";
  for (byte i = 0; i < reader.uid.size; i++) {
    if (reader.uid.uidByte[i] < 0x10) uid += "0";
    uid += String(reader.uid.uidByte[i], HEX);
  }
  uid.toUpperCase();
  reader.PICC_HaltA();
  reader.PCD_StopCrypto1();
  return uid;
}

// ===================== SETUP =====================
void setup() {
  Serial.begin(115200);

  // I2C & LCD & BH1750
  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  lcdIn.init();  lcdIn.backlight();
  lcdOut.init(); lcdOut.backlight();
  showLcd(lcdIn,  "DH BINH DUONG", "Dang khoi dong..");
  showLcd(lcdOut, "CONG RA - NHOM 5", "San sang...");
  lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE);

  // Siêu âm & LED WS2812B
  for (int i = 0; i < 4; i++) {
    pinMode(TRIG_PINS[i], OUTPUT);
    pinMode(ECHO_PINS[i], INPUT);
    slotLeds[i].begin();
    setSlotColor(i, 0, 200, 0);
  }

  // Hồng ngoại, Nút bấm & Servo
  pinMode(IR_IN_PIN, INPUT_PULLUP);
  pinMode(IR_OUT_PIN, INPUT_PULLUP);
  pinMode(BTN_EMERG_PIN, INPUT_PULLUP);
  pinMode(BTN_CASH_PIN, INPUT_PULLUP);

  servoIn.attach(SERVO_IN_PIN);
  servoOut.attach(SERVO_OUT_PIN);
  setGate("in", false);
  setGate("out", false);

  // PWM đèn chiếu sáng
  ledcAttach(LIGHT_PWM_PIN, 5000, 8);
  ledcWrite(LIGHT_PWM_PIN, 0);

  // SPI & 2x RFID RC522
  SPI.begin(SPI_SCK_PIN, SPI_MISO_PIN, SPI_MOSI_PIN);
  rfidIn.PCD_Init();
  rfidOut.PCD_Init();

  // Wi-Fi & MQTT (không block nếu mất Wi-Fi để vẫn chạy UART)
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setCallback(mqttCallback);
}

// ===================== LOOP =====================
void loop() {
  ensureMqtt();
  mqtt.loop();

  // Nhận lệnh JSON qua USB-UART (khi dùng cau_noi_uart.py)
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    if (line.startsWith("{")) handleCommandJson(line);
  }

  // 1. Đọc 2 cảm biến hồng ngoại E18-D80NK (mức LOW = có xe)
  bool irIn  = (digitalRead(IR_IN_PIN) == LOW);
  bool irOut = (digitalRead(IR_OUT_PIN) == LOW);

  if (irIn != lastIrIn) {
    lastIrIn = irIn;
    JsonDocument d;
    d["type"] = "gate_sensor"; d["gate"] = "in"; d["vehicle_present"] = irIn;
    emitEvent("parking/gate/in/sensor", d);
  }
  if (irOut != lastIrOut) {
    lastIrOut = irOut;
    JsonDocument d;
    d["type"] = "gate_sensor"; d["gate"] = "out"; d["vehicle_present"] = irOut;
    emitEvent("parking/gate/out/sensor", d);
  }

  // Tự động đóng barie sau 5s, CHỐNG KẸT: không đóng nếu còn xe dưới cảm biến
  unsigned long now = millis();
  if (gateInOpen && !irIn && (now - gateInOpenedAt > 5000)) {
    setGate("in", false);
  }
  if (gateOutOpen && !irOut && (now - gateOutOpenedAt > 5000)) {
    setGate("out", false);
  }

  // 2. Quét 2 đầu đọc RFID RC522
  String uidIn = readRfidUid(rfidIn);
  if (uidIn.length() > 0) {
    JsonDocument d;
    d["type"] = "rfid"; d["gate"] = "in"; d["rfid_uid"] = uidIn;
    emitEvent("parking/gate/in/rfid", d);
  }

  String uidOut = readRfidUid(rfidOut);
  if (uidOut.length() > 0) {
    JsonDocument d;
    d["type"] = "rfid"; d["gate"] = "out"; d["rfid_uid"] = uidOut;
    emitEvent("parking/gate/out/rfid", d);
  }

  // 3. Nút bấm vật lý: Khẩn cấp (GPIO3) & Xác nhận thu tiền mặt (GPIO0)
  if (digitalRead(BTN_EMERG_PIN) == LOW) {
    setGate("in", true);
    setGate("out", true);
    JsonDocument d;
    d["type"] = "button"; d["action"] = "emergency_open";
    emitEvent("parking/gate/manual", d);
    delay(350);
  }
  if (digitalRead(BTN_CASH_PIN) == LOW) {
    JsonDocument d;
    d["type"] = "button"; d["action"] = "confirm_cash";
    emitEvent("parking/gate/out/cash", d);
    delay(350);
  }

  // 4. Đo 4 ô đỗ HC-SR04 + cập nhật WS2812B & LCD 1 mỗi 1.5s
  if (now - lastSlotPollMs > 1500) {
    lastSlotPollMs = now;
    int emptyCount = 0;
    JsonDocument d;
    d["type"] = "slots";
    JsonArray arr = d["slots"].to<JsonArray>();

    for (int i = 0; i < 4; i++) {
      float cm = readUltrasonicCm(TRIG_PINS[i], ECHO_PINS[i]);
      const char* status = "empty";
      if (cm < 0) {
        status = "error";
        setSlotColor(i, 160, 0, 220); // Tím: lỗi
      } else if (cm <= DIST_OCCUPIED_CM) {
        status = "occupied";
        setSlotColor(i, 220, 0, 0);   // Đỏ: có xe
      } else if (cm <= DIST_MISALIGNED_CM) {
        status = "misaligned";
        setSlotColor(i, 230, 150, 0); // Vàng: đỗ lệch
      } else {
        status = "empty";
        emptyCount++;
        setSlotColor(i, 0, 200, 0);   // Xanh: trống
      }
      JsonObject o = arr.add<JsonObject>();
      o["slot_id"] = i + 1;
      o["status"] = status;
      o["distance_cm"] = roundf(cm * 10) / 10.0f;
    }

    if (emptyCount != lastEmptyCount) {
      lastEmptyCount = emptyCount;
      showLcd(lcdIn, "XIN CHAO BDU!", "Con trong: " + String(emptyCount) + "/4");
    }
    emitEvent("parking/slots/state", d);
  }

  // 5. Chiếu sáng thông minh Dimming PWM (Hướng cải tiến 1) mỗi 2s
  if (now - lastLightPollMs > 2000) {
    lastLightPollMs = now;
    float lux = lightMeter.readLightLevel();
    int pwmPct = 0;
    if (lux >= 0 && lux < LUX_DARK_THRESHOLD) {
      pwmPct = (irIn || irOut || gateInOpen || gateOutOpen) ? 100 : 30;
    }
    ledcWrite(LIGHT_PWM_PIN, map(pwmPct, 0, 100, 0, 255));

    JsonDocument d;
    d["type"] = "lighting"; d["lux"] = lux; d["pwm_percent"] = pwmPct;
    emitEvent("parking/lighting/state", d);
  }
}

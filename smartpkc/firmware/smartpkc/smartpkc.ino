#include <Arduino.h>
#include <esp_system.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Preferences.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_NeoPixel.h>

#include "calibration_page.h"

#ifndef MO_HINH
#define MO_HINH 1
#endif

#if MO_HINH == 2
constexpr uint8_t TRIG_PINS[] = {38, 6, 1, 47};
constexpr uint8_t ECHO_PINS[] = {10, 7, 2, 21};
#else
constexpr uint8_t TRIG_PINS[] = {4, 6, 1, 47};
constexpr uint8_t ECHO_PINS[] = {5, 7, 2, 21};
#endif
constexpr uint8_t SERVO_PINS[] = {18, 39};
constexpr uint8_t IR_PINS[] = {17, 40};
constexpr uint8_t I2C_SDA = 8;
constexpr uint8_t I2C_SCL = 9;
constexpr uint8_t SLOT_COUNT = 4;

WebServer server(80);
Preferences prefs;
Adafruit_NeoPixel slotPixels[] = {
  {1, 11, NEO_GRB + NEO_KHZ800}, {1, 12, NEO_GRB + NEO_KHZ800},
  {1, 13, NEO_GRB + NEO_KHZ800}, {1, 14, NEO_GRB + NEO_KHZ800}
};
LiquidCrystal_I2C* lcd = nullptr;
uint32_t bootId;
uint32_t visitSequence;

enum class Phase : uint8_t {
  Idle, Waiting, Opening, Passing, HoldOpen, Closing, Maintenance
};

struct Gate {
  Phase phase = Phase::Idle;
  String visit;
  String plate;
  String lastVisit;
  String lastPass;
  const char* result = "";
  float openAngle = 90;
  float closeAngle = 0;
  float angle = 0;
  float target = 0;
  uint32_t ms90Right = 0;
  uint32_t ms90Left = 0;
  uint32_t debounceMs = 150;
  uint32_t closeDelay = 1500;
  uint32_t changedAt = 0;
  uint32_t clearAt = 0;
  uint32_t updatedAt = 0;
  int speedUs = 300;
  int8_t motion = 0;
  bool continuous = false;
  bool calibrated = false;
  bool attached = false;
  bool outputOn = false;
  bool inverted = false;
  bool raw = false;
  bool present = false;
  bool savedOpen = false;
};

struct Slot {
  float distance = -1;
  const char* state = "UNKNOWN";
  uint8_t error = 1;
  uint32_t noEchoAt = 0;
  uint32_t color = UINT32_MAX;
  uint32_t candidateAt = 0;
  bool candidateKnown = false;
  bool candidateOccupied = false;
  bool swapped = false;
  bool hasEcho = false;
  uint8_t failedReads = 0;
};

Gate gates[2];
Slot slots[SLOT_COUNT];

String gateKey(int lane, const char* key) {
  return String("g") + lane + key;
}

bool atAngle(const Gate& gate, float angle) {
  return fabsf(gate.angle - angle) < 0.5f;
}

bool isOpen(const Gate& gate) {
  return gate.calibrated && atAngle(gate, gate.openAngle);
}

bool authorized(const Gate& gate) {
  return gate.phase == Phase::Opening || gate.phase == Phase::Passing;
}

const char* phaseName(int lane) {
  switch (gates[lane].phase) {
    case Phase::Idle: return "IDLE";
    case Phase::Waiting: return lane == 0 ? "WAIT_CAMERA" : "WAIT_PAYMENT";
    case Phase::Opening: return "OPENING";
    case Phase::Passing: return "WAIT_PASS";
    case Phase::HoldOpen: return "HOLD_OPEN";
    case Phase::Closing: return "CLOSING";
    case Phase::Maintenance: return "MAINTENANCE";
  }
  return "";
}

void writeServo(int lane, int pulseUs) {
  constexpr uint32_t MAX_DUTY = (1UL << 14) - 1;
  if (!gates[lane].attached) return;
  uint32_t duty = pulseUs * MAX_DUTY / 20000UL;
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(SERVO_PINS[lane], duty);
#else
  ledcWrite(4 + lane, duty);
#endif
}

bool readIR(int lane) {
  // E18-D80NK NPN, active LOW.
  return (digitalRead(IR_PINS[lane]) == LOW) != gates[lane].inverted;
}

void sampleIR(int lane, uint32_t now) {
  Gate& gate = gates[lane];
  bool detected = readIR(lane);
  if (detected != gate.raw) {
    gate.raw = detected;
    gate.changedAt = now;
  }
  if (now - gate.changedAt >= gate.debounceMs) gate.present = detected;
}

void saveOpenPosition(int lane, bool open) {
  Gate& gate = gates[lane];
  if (gate.savedOpen == open) return;
  if (prefs.begin("parking2", false)) {
    if (prefs.putBool(gateKey(lane, "isOpen").c_str(), open)) gate.savedOpen = open;
    prefs.end();
  }
}

void moveTo(int lane, float target) {
  Gate& gate = gates[lane];
  gate.target = target;
  gate.outputOn = true;
}

void updateServo(int lane, uint32_t now) {
  Gate& gate = gates[lane];
  if (!gate.attached || !gate.outputOn) return;
  float remaining = gate.target - gate.angle;
  if (gate.continuous) {
    if (atAngle(gate, gate.target)) {
      gate.motion = 0;
      writeServo(lane, 0);
      return;
    }
    int8_t direction = remaining > 0 ? 1 : -1;
    if (gate.motion != direction) {
      gate.updatedAt = now;
      gate.motion = direction;
      writeServo(lane, 1500 + direction * gate.speedUs);
      return;
    }
    uint32_t time90 = direction > 0 ? gate.ms90Right : gate.ms90Left;
    float step = 90.0f * (now - gate.updatedAt) / time90;
    gate.angle += direction * min(step, fabsf(remaining));
    if (atAngle(gate, gate.target)) {
      gate.angle = gate.target;
      gate.motion = 0;
      writeServo(lane, 0);
    }
  } else {
    if (now - gate.updatedAt < 15) return;
    gate.angle += constrain(remaining, -3.0f, 3.0f);
    gate.motion = remaining > 0.5f ? 1 : remaining < -0.5f ? -1 : 0;
    writeServo(lane, 500 + gate.angle * (2000.0f / 180.0f));
  }
  gate.updatedAt = now;
}

void sendLine(const String& line) {
  Serial.println(line);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial0.println(line);
#endif
}

void publishVisit(const char* event, int lane, const String& id) {
  sendLine(String(event) + "," + lane + "," + id);
}

void finishVisit(int lane, bool passed) {
  Gate& gate = gates[lane];
  gate.lastVisit = gate.visit;
  gate.result = passed ? "PASS" : "CANCEL";
  if (passed) gate.lastPass = gate.visit;
  gate.visit = "";
  gate.plate = "";
  publishVisit(gate.result, lane, gate.lastVisit);
}

void updateGate(int lane, uint32_t now) {
  Gate& gate = gates[lane];
  if (!gate.calibrated) return;
  switch (gate.phase) {
    case Phase::Idle:
      if (gate.present && gate.raw) {
        gate.visit = String(bootId, HEX) + "-" + String(++visitSequence);
        gate.phase = Phase::Waiting;
        publishVisit("ARRIVE", lane, gate.visit);
      }
      break;
    case Phase::Waiting:
      if (!gate.present) {
        finishVisit(lane, false);
        gate.phase = Phase::Idle;
      }
      break;
    case Phase::Opening:
      if (!gate.present) {
        finishVisit(lane, false);
        gate.clearAt = now;
        gate.phase = Phase::HoldOpen;
      } else if (gate.raw && isOpen(gate)) {
        gate.phase = Phase::Passing;
      }
      break;
    case Phase::Passing:
      if (!gate.present) {
        finishVisit(lane, true);
        gate.clearAt = now;
        gate.phase = Phase::HoldOpen;
      }
      break;
    case Phase::HoldOpen:
      if (gate.raw || gate.present) gate.clearAt = now;
      if (!gate.raw && !gate.present && now - gate.clearAt >= gate.closeDelay) {
        moveTo(lane, gate.closeAngle);
        gate.phase = Phase::Closing;
      }
      break;
    case Phase::Closing:
      if (gate.raw && !atAngle(gate, gate.closeAngle)) {
        moveTo(lane, gate.openAngle);
        gate.clearAt = now;
        gate.phase = Phase::HoldOpen;
      } else if (atAngle(gate, gate.closeAngle)) {
        saveOpenPosition(lane, false);
        gate.phase = Phase::Idle;
      }
      break;
    case Phase::Maintenance:
      if (gate.raw && gate.outputOn) {
        gate.target = gate.angle;
        gate.motion = 0;
        gate.outputOn = false;
        writeServo(lane, 0);
      }
      if (gate.outputOn && atAngle(gate, gate.closeAngle) && atAngle(gate, gate.target)) {
        saveOpenPosition(lane, false);
      }
      break;
  }
}

bool validPlate(const String& plate) {
  if (plate.length() < 5 || plate.length() > 12) return false;
  for (size_t i = 0; i < plate.length(); ++i) {
    char c = plate[i];
    if (!(c >= '0' && c <= '9') && !(c >= 'A' && c <= 'Z')) return false;
  }
  return true;
}

void handleCommand(const String& line, Stream& port) {
  int first = line.indexOf(',');
  int second = line.indexOf(',', first + 1);
  if (first < 0 || second <= first + 1) return;
  String command = line.substring(0, first);
  int lane;
  if (command == "ENTRY_OK") lane = 0;
  else if (command == "PAYMENT_OK") lane = 1;
  else return;

  Gate& gate = gates[lane];
  String id = line.substring(first + 1, second);
  String plate = line.substring(second + 1);
  bool matches = gate.visit == id && validPlate(plate);
  bool accepted = matches && authorized(gate) && gate.plate == plate;
  if (matches && gate.phase == Phase::Waiting && gate.present && readIR(lane)) {
    gate.plate = plate;
    // Ghi trước khi bắt đầu mở để khi mất điện firmware còn biết cần phục hồi đóng.
    saveOpenPosition(lane, true);
    moveTo(lane, gate.openAngle);
    gate.phase = Phase::Opening;
    accepted = true;
  }
  port.println(String(accepted ? "ACK," : "REJECT,") + lane + "," + id);
}

void pollPort(Stream& port, String& buffer, bool& overflow) {
  for (int i = 0; i < 128 && port.available(); ++i) {
    char c = port.read();
    if (c == '\n') {
      if (!overflow) handleCommand(buffer, port);
      overflow = false;
      buffer = "";
    } else if (c != '\r' && !overflow) {
      if (buffer.length() < 80) buffer += c;
      else overflow = true;
    }
  }
}

void applySlotPins(int index) {
  const Slot& slot = slots[index];
  uint8_t trig = slot.swapped ? ECHO_PINS[index] : TRIG_PINS[index];
  uint8_t echo = slot.swapped ? TRIG_PINS[index] : ECHO_PINS[index];
  pinMode(echo, INPUT_PULLDOWN);
  pinMode(trig, OUTPUT);
  digitalWrite(trig, LOW);
}

void classifySlot(Slot& slot, uint32_t now) {
  bool occupied = slot.distance <= 20;
  if (!slot.candidateKnown || slot.candidateOccupied != occupied) {
    slot.candidateKnown = true;
    slot.candidateOccupied = occupied;
    slot.candidateAt = now;
  }
  if (now - slot.candidateAt < 1000) return;
  if (!occupied) slot.state = "EMPTY";
  else if (slot.distance < 7) slot.state = "CLOSE";
  else if (slot.distance <= 12) slot.state = "GOOD";
  else slot.state = "WARNING";
}

void measureSlot(int index, uint32_t now) {
  Slot& slot = slots[index];
  uint8_t trig = slot.swapped ? ECHO_PINS[index] : TRIG_PINS[index];
  uint8_t echo = slot.swapped ? TRIG_PINS[index] : ECHO_PINS[index];
  bool stuck = digitalRead(echo) == HIGH;
  unsigned long pulse = 0;
  if (!stuck) {
    digitalWrite(trig, HIGH);
    delayMicroseconds(10);
    digitalWrite(trig, LOW);
    pulse = pulseIn(echo, HIGH, 30000);
  }
  if (pulse) {
    if (!slot.hasEcho) {
      slot.hasEcho = true;
      if (prefs.begin("parking2", false)) {
        uint8_t oldMask = prefs.getUChar("hcSwap", 0);
        uint8_t newMask = slot.swapped ? oldMask | (1 << index) : oldMask & ~(1 << index);
        if (newMask != oldMask) prefs.putUChar("hcSwap", newMask);
        prefs.end();
      }
    }
    slot.noEchoAt = now;
    slot.distance = pulse * 0.01715f;
    slot.error = slot.distance < 2 ? 3 : 0;
    classifySlot(slot, now);
  } else {
    slot.distance = -1;
    slot.error = stuck ? 2 : now - slot.noEchoAt >= 3000 ? 4 : 1;
    slot.candidateKnown = false;
    if (slot.error != 1) {
      slot.state = "ERROR";
    } else if (strcmp(slot.state, "ERROR") != 0) {
      slot.state = "UNKNOWN";
    }
    if (!slot.hasEcho && ++slot.failedReads >= 6) {
      slot.failedReads = 0;
      slot.swapped = !slot.swapped;
      applySlotPins(index);
    }
  }
}

int freeSlots() {
  int count = 0;
  for (const Slot& slot : slots) count += strcmp(slot.state, "EMPTY") == 0;
  return count;
}

bool unknownOccupancy(const Slot& slot) {
  return strcmp(slot.state, "UNKNOWN") == 0 || strcmp(slot.state, "ERROR") == 0;
}

void updateSlotLEDs(uint32_t now) {
  using Pixel = Adafruit_NeoPixel;
  for (int i = 0; i < SLOT_COUNT; ++i) {
    Slot& slot = slots[i];
    uint32_t color = 0;
    if (strcmp(slot.state, "EMPTY") == 0) color = Pixel::Color(0, 160, 0);
    else if (strcmp(slot.state, "GOOD") == 0) color = Pixel::Color(0, 0, 255);
    else if (strcmp(slot.state, "CLOSE") == 0) color = Pixel::Color(255, 0, 0);
    else if (strcmp(slot.state, "WARNING") == 0) color = Pixel::Color(255, 150, 0);
    else if (strcmp(slot.state, "ERROR") == 0 && (now / 500) % 2) color = Pixel::Color(150, 0, 255);
    if (slot.color != color) {
      slot.color = color;
      slotPixels[i].setPixelColor(0, color);
      slotPixels[i].show();
    }
  }
}

void printLCDLine(uint8_t row, String text) {
  while (text.length() < 16) text += ' ';
  lcd->setCursor(0, row);
  lcd->print(text.substring(0, 16));
}

void updateLCD(uint32_t now) {
  static uint32_t lastLCD = 0;
  static uint32_t lastProbe = 0;
  if (!lcd && (lastProbe == 0 || now - lastProbe >= 10000)) {
    lastProbe = now;
    for (uint8_t address : {0x27, 0x3f}) {
      Wire.beginTransmission(address);
      if (Wire.endTransmission() != 0) continue;
      lcd = new LiquidCrystal_I2C(address, 16, 2);
      lcd->init();
      lcd->backlight();
      break;
    }
  }
  if (!lcd || now - lastLCD < 500) return;
  lastLCD = now;
  for (const Gate& gate : gates) {
    if (authorized(gate)) {
      printLCDLine(0, &gate == &gates[0] ? "CONG VAO" : "DA THANH TOAN");
      printLCDLine(1, gate.plate);
      return;
    }
  }
  String line = "O:";
  for (const Slot& slot : slots) {
    line += ' ';
    line += unknownOccupancy(slot) ? '?' : strcmp(slot.state, "EMPTY") == 0 ? 'O' : 'X';
  }
  printLCDLine(0, "Trong: " + String(freeSlots()) + "/4");
  printLCDLine(1, line);
}

String statusJson() {
  String json;
  json.reserve(950);
  json = "{\"free\":" + String(freeSlots()) + ",\"s\":[";
  for (int i = 0; i < SLOT_COUNT; ++i) {
    const Slot& slot = slots[i];
    if (i) json += ',';
    json += "{\"d\":" + String(slot.distance, 1) + ",\"f\":\"" + slot.state + "\"";
    json += ",\"o\":";
    if (unknownOccupancy(slot)) json += "null";
    else json += strcmp(slot.state, "EMPTY") == 0 ? "0" : "1";
    json += ",\"e\":" + String(slot.error) + "}";
  }
  json += "],\"g\":[";
  for (int lane = 0; lane < 2; ++lane) {
    const Gate& gate = gates[lane];
    if (lane) json += ',';
    json += "{\"visit\":\"" + gate.visit + "\",\"last\":\"" + gate.lastVisit;
    json += "\",\"passed\":\"" + gate.lastPass + "\",\"result\":\"" + gate.result;
    json += "\",\"phase\":\"" + String(phaseName(lane)) + "\",\"det\":" + int(gate.present);
    json += ",\"open\":" + String(isOpen(gate)) + ",\"mv\":" + int(gate.motion);
    json += ",\"ln\":" + String(gate.calibrated) + ",\"man\":" + int(gate.phase == Phase::Maintenance);
    json += ",\"auth\":" + String(authorized(gate)) + ",\"en\":1";
    json += ",\"oa\":" + String(gate.openAngle) + ",\"ca\":" + String(gate.closeAngle);
    json += ",\"m90R\":" + String(gate.ms90Right) + ",\"m90L\":" + gate.ms90Left;
    json += ",\"speed\":" + String(gate.speedUs) + ",\"inv\":" + String(gate.inverted);
    json += ",\"mode\":" + String(gate.continuous ? 360 : 180) + "}";
  }
  json += "],\"lcd\":" + String(lcd != nullptr) + ",\"up\":" + millis() / 1000 + "}";
  return json;
}

bool validAngles(bool continuous, float open, float close) {
  float limit = continuous ? -180.0f : 0.0f;
  return isfinite(open) && isfinite(close) && open >= limit && open <= 180 &&
         close >= limit && close <= 180 && fabsf(open - close) >= 10;
}

void loadGateSettings(int lane) {
  Gate& gate = gates[lane];
  gate.inverted = prefs.getBool(gateKey(lane, "inv").c_str(), false);
  gate.continuous = prefs.getInt(gateKey(lane, "mode").c_str(), 180) == 360;
  gate.openAngle = prefs.getFloat(gateKey(lane, "oa").c_str(), 90);
  gate.closeAngle = prefs.getFloat(gateKey(lane, "ca").c_str(), 0);
  gate.ms90Right = prefs.getULong(gateKey(lane, "m90R").c_str(), 0);
  gate.ms90Left = prefs.getULong(gateKey(lane, "m90L").c_str(), 0);
  gate.speedUs = constrain(prefs.getInt(gateKey(lane, "spd").c_str(), 300), 100, 600);
  gate.debounceMs = constrain(prefs.getULong(gateKey(lane, "cf").c_str(), 150), 20UL, 5000UL);
  gate.closeDelay = constrain(prefs.getULong(gateKey(lane, "cd").c_str(), 1500), 200UL, 20000UL);
  gate.savedOpen = prefs.getBool(gateKey(lane, "isOpen").c_str(), false);
  bool positionsSet = prefs.getBool(gateKey(lane, "os").c_str(), false) &&
                      prefs.getBool(gateKey(lane, "cs").c_str(), false);
#if MO_HINH == 2
  if (!gate.continuous && !positionsSet) {
    gate.openAngle = lane == 0 ? 15 : 29;
    gate.closeAngle = 90;
    positionsSet = true;
  }
#endif
  gate.calibrated = gate.attached && positionsSet &&
                    validAngles(gate.continuous, gate.openAngle, gate.closeAngle) &&
                    (!gate.continuous || (gate.ms90Right >= 50 && gate.ms90Left >= 50));
}

bool parseNumber(const String& input, float& output) {
  if (input.isEmpty()) return false;
  char* end;
  output = strtof(input.c_str(), &end);
  return end != input.c_str() && *end == '\0' && isfinite(output);
}

void calibrateGate() {
  const char* type = "text/plain; charset=utf-8";
  String laneArg = server.arg("g");
  if (laneArg != "0" && laneArg != "1") {
    server.send(400, type, "Chọn cổng hợp lệ.");
    return;
  }
  int lane = laneArg.toInt();
  Gate& gate = gates[lane];
  String action = server.arg("action");
  bool configuring = action == "save";
  bool available = configuring
      ? gate.phase == Phase::Idle || gate.phase == Phase::Waiting || gate.phase == Phase::Maintenance
      : gate.phase == Phase::Maintenance && !readIR(lane) && !gate.present;
  if (!available) {
    server.send(409, type, "Chờ cổng rảnh và dọn trống vùng cảm biến.");
    return;
  }
  if (!gate.attached) {
    server.send(503, type, "Chưa khởi tạo được PWM servo.");
    return;
  }

  if (action == "save") {
    float open, close, right, left, speed;
    String mode = server.arg("mode");
    bool continuous = mode == "360";
    bool inverted = server.arg("inv") == "1";
    if ((mode != "180" && !continuous) || !parseNumber(server.arg("oa"), open) ||
        !parseNumber(server.arg("ca"), close) || !validAngles(continuous, open, close) ||
        !parseNumber(server.arg("speed"), speed) || speed < 100 || speed > 600 ||
        (continuous && (!parseNumber(server.arg("m90R"), right) || right < 50 || right > 20000 ||
                        !parseNumber(server.arg("m90L"), left) || left < 50 || left > 20000))) {
      server.send(400, type, "Kiểm tra góc mở/đóng, tốc độ và thời gian quay 90°.");
      return;
    }
    if (gate.motion || (gate.outputOn && !atAngle(gate, gate.target))) {
      server.send(409, type, "Chờ servo dừng trước khi lưu.");
      return;
    }
    if (!prefs.begin("parking2", false)) {
      server.send(503, type, "Không ghi được cấu hình vào bộ nhớ.");
      return;
    }
    prefs.putInt(gateKey(lane, "mode").c_str(), continuous ? 360 : 180);
    prefs.putBool(gateKey(lane, "inv").c_str(), inverted);
    prefs.putFloat(gateKey(lane, "oa").c_str(), open);
    prefs.putFloat(gateKey(lane, "ca").c_str(), close);
    prefs.putBool(gateKey(lane, "os").c_str(), true);
    prefs.putBool(gateKey(lane, "cs").c_str(), true);
    prefs.putULong(gateKey(lane, "m90R").c_str(), continuous ? right : 0);
    prefs.putULong(gateKey(lane, "m90L").c_str(), continuous ? left : 0);
    prefs.putInt(gateKey(lane, "spd").c_str(), speed);
    loadGateSettings(lane);
    prefs.end();
    if (gate.phase == Phase::Waiting) finishVisit(lane, false);
    gate.phase = Phase::Maintenance;
    gate.outputOn = false;
    gate.angle = gate.target = gate.continuous ? gate.closeAngle : gate.angle;
    writeServo(lane, 0);
  } else if (!gate.calibrated ||
             (action != "auto" && action != "test_open" && action != "test_close")) {
    server.send(400, type, "Lưu hiệu chỉnh trước khi kiểm tra cổng.");
    return;
  } else if (action == "auto") {
    gate.phase = Phase::Closing;
    moveTo(lane, gate.closeAngle);
  } else {
    if (action == "test_open") saveOpenPosition(lane, true);
    moveTo(lane, action == "test_open" ? gate.openAngle : gate.closeAngle);
  }
  server.send(200, type, action == "auto" ? "Đã chuyển về tự động." : "Cổng đang ở chế độ hiệu chỉnh.");
}

void setup() {
  Serial.begin(115200);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial0.begin(115200);
#endif
  bootId = esp_random();
  prefs.begin("parking2", true);
  for (int lane = 0; lane < 2; ++lane) {
    Gate& gate = gates[lane];
    pinMode(IR_PINS[lane], INPUT_PULLUP);
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    gate.attached = ledcAttach(SERVO_PINS[lane], 50, 14);
#else
    gate.attached = ledcSetup(4 + lane, 50, 14) > 0;
    if (gate.attached) ledcAttachPin(SERVO_PINS[lane], 4 + lane);
#endif
    loadGateSettings(lane);
    gate.angle = gate.target = gate.savedOpen ? gate.openAngle : gate.closeAngle;
    gate.raw = readIR(lane);
    gate.changedAt = gate.clearAt = millis();
    if (gate.calibrated) {
      if (gate.savedOpen) gate.phase = Phase::HoldOpen;
      if (gate.savedOpen || !gate.raw) moveTo(lane, gate.target);
    }
  }
  uint8_t swapMask = prefs.getUChar("hcSwap", 0);
  prefs.end();

  for (int i = 0; i < SLOT_COUNT; ++i) {
    slots[i].swapped = (swapMask >> i) & 1;
    slots[i].noEchoAt = millis();
    applySlotPins(i);
    slotPixels[i].begin();
    slotPixels[i].setBrightness(80);
  }
  Wire.begin(I2C_SDA, I2C_SCL, 100000);
  Wire.setTimeOut(20);

  WiFi.mode(WIFI_AP);
  WiFi.softAP("BAI_XE_ESP32S3", "12345678", 6);
  server.on("/", HTTP_GET, [] { server.sendHeader("Location", "/caidat", true); server.send(302); });
  server.on("/caidat", HTTP_GET, [] { server.send_P(200, "text/html; charset=utf-8", CALIBRATION_PAGE); });
  server.on("/api/status", HTTP_GET, [] { server.send(200, "application/json", statusJson()); });
  server.on("/api/calibration", HTTP_POST, calibrateGate);
  server.begin();
}

void loop() {
  static uint32_t lastMeasure = 0;
  static uint32_t lastStatus = 0;
  static uint8_t sensorIndex = 0;
  static String usbBuffer;
  static bool usbOverflow = false;
  uint32_t now = millis();
  for (int lane = 0; lane < 2; ++lane) {
    sampleIR(lane, now);
    updateGate(lane, now);
    updateServo(lane, now);
  }
  pollPort(Serial, usbBuffer, usbOverflow);
#if ARDUINO_USB_CDC_ON_BOOT
  static String uartBuffer;
  static bool uartOverflow = false;
  pollPort(Serial0, uartBuffer, uartOverflow);
#endif
  server.handleClient();
  if (now - lastMeasure >= 70) {
    lastMeasure = now;
    measureSlot(sensorIndex, now);
    sensorIndex = (sensorIndex + 1) % SLOT_COUNT;
  }
  if (now - lastStatus >= 1000) {
    lastStatus = now;
    sendLine(String("ST,") + statusJson());
  }
  updateSlotLEDs(now);
  updateLCD(now);
  delay(2);
}

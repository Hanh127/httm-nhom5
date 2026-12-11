#define RELAY_PIN 9

void setup() {
  Serial.begin(115200);

  pinMode(RELAY_PIN, OUTPUT);
  digitalWrite(RELAY_PIN, LOW);

  Serial.println("He thong da san sang!");
  Serial.println("ON: Bat den");
  Serial.println("OFF: Tat den");
}

void loop() {
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    command.trim();
    command.toUpperCase();

    if (command == "ON") {
      digitalWrite(RELAY_PIN, HIGH);
      Serial.println("Den da BAT");
    }
    else if (command == "OFF") {
      digitalWrite(RELAY_PIN, LOW);
      Serial.println("Den da TAT");
    }
    else {
      Serial.println("Lenh khong hop le!");
    }
  }
}
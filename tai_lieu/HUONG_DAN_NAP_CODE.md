# Hướng dẫn nạp code & chạy Phần cứng ESP32-S3 (Phần của Thắng)

## 1. Thư viện cần cài trong Arduino IDE
Vào **Sketch -> Include Library -> Manage Libraries...** và cài các thư viện:
1. `PubSubClient` (by Nick O'Leary)
2. `ArduinoJson` (by Benoit Blanchon, bản 7.x)
3. `ESP32Servo` (by Kevin Harrington)
4. `LiquidCrystal_I2C` (by Frank de Brabander)
5. `Adafruit NeoPixel`
6. `MFRC522` (by GithubCommunity)
7. `BH1750` (by Christopher Laws)

## 2. Cấu hình Board nạp code
* **Board:** `ESP32S3 Dev Module`
* **Upload Speed:** `921600` (qua cổng USB-UART CH343)
* **LCD 1 (Cổng vào):** địa chỉ `0x27`
* **LCD 2 (Cổng ra):** hàn/gỡ jumper A0 trên module I2C để đổi sang `0x26`

## 3. Chế độ dự phòng cắm dây USB trực tiếp (không cần Wi-Fi)
Nếu mạng Wi-Fi phòng thi không ổn định, chỉ cần cắm cáp USB-C từ ESP32-S3 vào laptop và chạy:
```powershell
pip install pyserial requests
python phan_cung_esp32/cau_noi_uart.py --port COM3
```
*(Đổi `COM3` thành cổng COM thực tế của CH343 trong Device Manager).*

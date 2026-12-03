# Hồ sơ Kiến trúc 4 Lớp, Luồng dữ liệu & Bảng chân GPIO — Tuần 2 (Minh chứng S1-02 / Câu 2b)

**Đề tài (`CK-C04`):** Hệ thống quản lý bãi đỗ xe ngoài trời tại Trường ĐH Bình Dương  

---

## 1. Sơ đồ khối Kiến trúc 4 Lớp

![Sơ đồ khối Kiến trúc 4 lớp](so_do_kien_truc_4_lop.png)

---

## 2. Luồng dữ liệu TH1, TH2 & Phát hiện vi phạm (`CK-C04`)

![Sơ đồ luồng dữ liệu TH1, TH2 và Phát hiện vi phạm](so_do_luong_du_lieu.png)

---

## 3. Bảng quy hoạch chân GPIO ESP32-S3 đầy đủ

### A. Các chân giữ nguyên theo sơ đồ cơ bản
| Chân ESP32-S3 | Linh kiện | Chân module | Ghi chú |
| :--- | :--- | :--- | :--- |
| `GPIO4` / `GPIO5` | HC-SR04 Ô 1 | TRIG / ECHO | ECHO qua chia áp 1kΩ / 2kΩ |
| `GPIO6` / `GPIO7` | HC-SR04 Ô 2 | TRIG / ECHO | ECHO qua chia áp 1kΩ / 2kΩ |
| `GPIO1` / `GPIO2` | HC-SR04 Ô 3 | TRIG / ECHO | ECHO qua chia áp 1kΩ / 2kΩ |
| `GPIO47` / `GPIO21` | HC-SR04 Ô 4 | TRIG / ECHO | ECHO qua chia áp 1kΩ / 2kΩ |
| `GPIO11` – `GPIO14` | 4x LED WS2812B | DIN | Xanh: trống, Đỏ: có xe, Vàng: lệch |
| `GPIO8` / `GPIO9` | Bus I2C (LCD 1) | SDA / SCL | LCD 1 Cổng vào địa chỉ `0x27` |
| `GPIO17` / `GPIO18` | E18-D80NK / Servo Vào | OUT / PWM | Chống kẹt barie cổng vào |
| `GPIO40` / `GPIO39` | E18-D80NK / Servo Ra | OUT / PWM | Chống kẹt barie cổng ra |
| `GPIO43` / `GPIO44` | USB-UART CH343 | TX / RX | Nạp code & UART 115200 dự phòng |

### B. Các chân bổ sung cho thiết bị mở rộng
| Chân ESP32-S3 | Linh kiện bổ sung | Chân module | Ghi chú |
| :--- | :--- | :--- | :--- |
| Chung `GPIO8`/`9` | **LCD 2 (Cổng ra)** | SDA / SCL | Đổi địa chỉ I2C sang `0x26` |
| Chung `GPIO8`/`9` | **Cảm biến ánh sáng BH1750** | SDA / SCL | Địa chỉ `0x23`, nguồn `3.3V` |
| `GPIO10`, `15`, `16` | **2x RFID RC522 (chung SPI)** | SCK, MOSI, MISO | Nguồn `3.3V` (không cấp 5V) |
| `GPIO38` / `GPIO41` / `GPIO42` | **2x RFID RC522** | CS Vào / CS Ra / RST | Tách 2 đầu đọc độc lập |
| `GPIO48` | **2 Đèn bãi xe (PWM)** | MOSFET Gate | Dimming `0% / 30% / 100%` |
| `GPIO3` / `GPIO0` | **2 Nút bấm vật lý** | Tín hiệu | Mở khẩn cấp / Thu tiền vãng lai |

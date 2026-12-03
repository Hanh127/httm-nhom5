# Hồ sơ Kiến trúc 4 Lớp, Luồng dữ liệu & Bảng chân GPIO — Tuần 2 (Minh chứng S1-02 / Câu 2b)

**Đề tài (`CK-C04`):** Hệ thống quản lý bãi đỗ xe ngoài trời tại Trường ĐH Bình Dương  

---

## 1. Sơ đồ khối Kiến trúc 4 Lớp

```mermaid
flowchart LR
    L1["<b>Lớp 1: Thiết bị & Cảm biến (IoT)</b><br/>ESP32-S3, 4x HC-SR04, 4x WS2812B,<br/>2x RFID RC522, 2x E18-D80NK,<br/>2x Servo SG90, BH1750, Đèn PWM, 2x LCD"]
    L2["<b>Lớp 2: Truyền thông</b><br/>Wi-Fi MQTT Broker<br/>(Dự phòng: USB-UART 115200)"]
    L3["<b>Lớp 3: Bộ não AI & Xử lý</b><br/>Python YOLOv8 + EasyOCR<br/>Backend FastAPI + MySQL 8.0"]
    L4["<b>Lớp 4: Giao diện (HMI/Web/App)</b><br/>2x LCD 1602 tại trạm<br/>Web Dashboard Bảo vệ<br/>Mobile App Sinh viên (APK)"]

    L1 <-->|"JSON (Trạng thái / Lệnh)"| L2
    L2 <-->|"MQTT / HTTP"| L3
    L3 <-->|"WebSocket / REST API"| L4
```

---

## 2. Luồng dữ liệu TH1, TH2 & Phát hiện vi phạm (`CK-C04`)

```mermaid
flowchart TD
    A["Xe vào cổng (E18-D80NK)"] --> B["Camera + AI đọc Loại xe & Biển số"]
    B --> C["Quẹt thẻ RFID cổng vào"]
    C --> D{"Loại thẻ?"}
    D -->|"TH1: Thành viên"| E["Kiểm tra khóa thẻ & số dư >= 10k"]
    D -->|"TH2: Vãng lai"| F["Lưu phiên đỗ (guest)"]
    E --> G["Lưu (UID + Biển số + Giờ vào) -> Mở barie vào"]
    F --> G
    G --> H["Trong bãi: HC-SR04 giám sát 4 ô & Phát hiện đỗ lệch"]
    H --> I["Xe ra cổng: AI đọc Biển số ra + Quẹt thẻ RFID"]
    I --> J{"Khớp Biển số vào == ra?"}
    J -->|"KHÔNG KHỚP (Vi phạm)"| K["Chặn barie + Cảnh báo đỏ Web + Log"]
    J -->|"KHỚP"| L{"TH1 hay TH2?"}
    L -->|"TH1: Thành viên"| M["Tự trừ ví trên App -> Mở barie ra"]
    L -->|"TH2: Vãng lai"| N["Hiện phí LCD 2 -> Bảo vệ bấm thu tiền -> Mở barie ra"]
```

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

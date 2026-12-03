# Hồ sơ Khảo sát, Phân tích Yêu cầu & So sánh Giải pháp (Minh chứng S1-01 / Câu 1 & Câu 2a)

**Đề tài:** `CK-C04` — Hệ thống quản lý bãi đỗ xe ngoài trời tại trường đại học thông minh  
**Địa điểm khảo sát:** Bãi đỗ xe ngoài trời — Trường Đại học Bình Dương (Nhóm 5)

---

## 1. Khảo sát hiện trạng & Quy trình bãi đỗ xe ĐH Bình Dương
* **Hiện trạng:** Kiểm soát ra/vào chủ yếu bằng thẻ giấy hoặc quẹt thẻ từ rời rạc không đối chiếu biển số; bảo vệ phải quan sát thủ công chỗ trống, dễ xảy ra ùn tắc giờ cao điểm, rủi ro tráo xe/mất thẻ, và đèn chiếu sáng bật/tắt thủ công gây lãng phí điện ban đêm.
* **Nhu cầu thực tế:**
  1. **TH1 (Thành viên — SV/GV/CB):** Dùng thẻ từ gắn liền tài khoản/ví trên App, quẹt vào–ra tự động trừ tiền theo giờ.
  2. **TH2 (Vãng lai):** Bảo vệ phát thẻ khi vào, thu tiền mặt dựa trên thời gian đỗ thực tế khi ra.
  3. **Phát hiện vi phạm (`CK-C04`):** Tự động phát hiện xe đỗ lệch vạch, cảnh báo khi biển số ra không khớp thẻ vào (chống tráo xe/trộm thẻ) hoặc thẻ bị khóa.

---

## 2. Xác định đầu vào / đầu ra & Yêu cầu kỹ thuật, an toàn
* **Đầu vào (Inputs):** Hình ảnh camera cổng vào/ra (Ô tô, Xe tải & Biển số), UID thẻ RFID RC522, khoảng cách 4 cảm biến siêu âm `HC-SR04`, cảm biến hồng ngoại `E18-D80NK`, cường độ sáng `BH1750` (Lux), nút bấm khẩn cấp/thu tiền.
* **Đầu ra (Outputs):** Lệnh đóng/mở 2 Servo barie, màu 4 LED `WS2812B`, thông báo 2 màn hình `LCD 1602`, độ sáng PWM đèn bãi xe (`0% / 30% / 100%`), dữ liệu đồng bộ MySQL, Web Dashboard & App Android.
* **Ràng buộc kỹ thuật & An toàn:**
  * Hạ áp chân `ECHO` của `HC-SR04` (5V → 3.3V) bằng mạch chia áp `1kΩ / 2kΩ` bảo vệ ESP32-S3.
  * **Chống kẹt barie:** Cảm biến hồng ngoại `E18-D80NK` giữ barie mở khi còn xe bên dưới, không đóng đè lên xe.
  * **Dự phòng mất mạng:** Nếu rớt Wi-Fi/MQTT, ESP32-S3 tự chuyển qua cầu nối USB-UART `115200` (`cau_noi_uart.py`).

---

## 3. So sánh tối thiểu 2 giải pháp theo 4 tiêu chí (Câu 2a)

### 3.1. Khối Bộ não AI (Nhận diện phương tiện & Biển số / Phát hiện vi phạm)
| Tiêu chí | Phương án A: YOLOv8 + EasyOCR (Chạy Local/ONNX) **[CHỌN]** | Phương án B: OpenCV truyền thống (Haar/Contour + Tesseract) |
| :--- | :--- | :--- |
| **Độ chính xác** | **Cao (>90%)**, phân biệt tốt Ô tô/Xe tải & biển 1–2 dòng dù nghiêng/thiếu sáng | Trung bình (~60–70%), dễ nhầm nền gỗ, decal trên xe |
| **Chi phí** | **0đ (Mã nguồn mở)**, tận dụng laptop sẵn có | 0đ (Mã nguồn mở) |
| **Độ trễ** | **Nhanh (~80–180 ms/frame)** với YOLOv8n / ONNX | Nhanh (~50 ms) nhưng tốn thời gian xử lý lại khi đọc sai |
| **Khả năng mở rộng** | **Rất tốt:** Dễ train thêm lớp vi phạm mới (đỗ lệch, nhiều xe) | Thấp: Phải viết tay lại luật lọc ảnh cho từng bối cảnh mới |

**Giải trình lựa chọn:** Nhóm chọn **Phương án A (YOLOv8 + EasyOCR)** vì đáp ứng chính xác bài toán *Phát hiện vi phạm* của mã đề `CK-C04` trên mô hình sa bàn thực tế có nhiều chi tiết nền.

### 3.2. Khối Truyền thông IoT & Cơ sở dữ liệu
| Tiêu chí | Phương án A: ESP32-S3 (MQTT + UART dự phòng) + MySQL 8.0 **[CHỌN]** | Phương án B: Chỉ dùng UART nối thẳng + lưu file CSV/SQLite |
| :--- | :--- | :--- |
| **Độ chính xác / Tin cậy** | **Cao:** Có khóa ngoại (`FOREIGN KEY`) đảm bảo toàn vẹn dữ liệu, có dự phòng UART | Trung bình: Dễ lỗi đồng bộ khi nhiều client (Web + App) truy cập cùng lúc |
| **Chi phí** | **Thấp:** Dùng ESP32-S3 có sẵn Wi-Fi + MySQL Community miễn phí | Thấp |
| **Độ trễ** | **Thấp (<100 ms)** qua MQTT & WebSocket real-time | Thấp nhưng không đẩy real-time ra App di động được |
| **Khả năng mở rộng** | **Cao:** Mở rộng thêm nhiều cổng/ô đỗ và kết nối trực tiếp App Android APK | Hạn chế: Khó mở rộng nhiều thiết bị IoT độc lập |

### 3.3. Chiếu sáng thông minh (Hướng cải tiến 1)
| Tiêu chí | Phương án A: BH1750 + Dimming PWM (30%–100%) **[CHỌN]** | Phương án B: Quang trở LDR + Relay On/Off |
| :--- | :--- | :--- |
| **Độ chính xác** | Đo chính xác theo đơn vị **Lux**, không nhiễu | Phụ thuộc ngưỡng biến trở, dễ chập chờn lúc chạng vạng |
| **Chi phí** | Chênh lệch rất thấp (~25.000đ cho BH1750 + MOSFET) | Thấp nhất |
| **Độ trễ** | Phản hồi tức thì, chuyển độ sáng mượt không nhấp nháy | Đóng/ngắt cơ học kêu tách tách |
| **Khả năng mở rộng** | Dễ điều chỉnh nhiều mức sáng tiết kiệm điện ban đêm | Chỉ có 2 trạng thái Bật/Tắt |

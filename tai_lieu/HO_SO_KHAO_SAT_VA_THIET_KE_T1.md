# Hồ sơ Khảo sát & So sánh Giải pháp — Tuần 1 (Nhóm 5)

**Đề tài (`CK-C04`):** Hệ thống quản lý bãi đỗ xe ngoài trời tại Trường ĐH Bình Dương  
**Trọng tâm thông minh:** Phát hiện vi phạm *(đỗ lệch ô, sai biển số/tráo xe, thẻ bị khóa)*

---

## 1. Khảo sát & Bài toán cần giải quyết
* **Vấn đề thực tế:** Bãi xe hiện kiểm soát thủ công bằng thẻ rời, không đối chiếu biển số → dễ nhầm lẫn/tráo xe, khó biết chỗ trống từ xa và đèn bãi xe bật/tắt thủ công gây tốn điện.
* **Giải pháp của nhóm:**
  * **Thành viên (TH1):** Quẹt thẻ từ → tự động trừ tiền ví trên App.
  * **Vãng lai (TH2):** Bảo vệ phát thẻ lúc vào → thu tiền mặt theo giờ lúc ra.
  * **An toàn & Thông minh:** Đối chiếu **Biển số + Mã thẻ** lúc ra; phát hiện đỗ lệch ô; đèn tự bật khi tối & giảm sáng còn **30%** khi đêm vắng xe.

---

## 2. Đầu vào / Đầu ra & Yêu cầu an toàn
* **Đầu vào:** Ảnh camera (Ô tô, Xe tải, Biển số), mã thẻ RFID, khoảng cách 4 ô (`HC-SR04`), hồng ngoại cổng (`E18-D80NK`), độ sáng (`BH1750`), nút bấm khẩn cấp.
* **Đầu ra:** Đóng/mở 2 Servo barie, màu 4 LED ô đỗ, 2 màn hình LCD, độ sáng đèn PWM, đồng bộ lên MySQL, Web & App Android.
* **An toàn bắt buộc:**
  * Hạ áp chân `ECHO` (5V → 3.3V) để không cháy ESP32-S3.
  * Hồng ngoại `E18-D80NK` giữ barie mở khi còn xe bên dưới (chống kẹt).
  * Mất Wi-Fi tự chuyển sang dây USB-UART `115200` để không gián đoạn.

---

## 3. So sánh 2 phương án theo 4 tiêu chí

### A. Nhận diện xe & Biển số (AI)
| Tiêu chí | PA1: YOLOv8 + EasyOCR *(Chọn)* | PA2: OpenCV truyền thống |
| :--- | :--- | :--- |
| **Độ chính xác** | Cao (>90%), đọc tốt biển 1–2 dòng | Trung bình (~65%), dễ nhầm nền |
| **Chi phí** | 0đ (chạy trên laptop sẵn có) | 0đ |
| **Độ trễ** | Nhanh (~100 ms/ảnh) | Nhanh (~50 ms) nhưng hay đọc lại |
| **Mở rộng** | Dễ train thêm xe & lỗi vi phạm mới | Khó, phải sửa code thủ công |

### B. Kết nối IoT & Lưu trữ dữ liệu
| Tiêu chí | PA1: ESP32-S3 (MQTT + UART) + MySQL *(Chọn)* | PA2: Chỉ dùng dây UART + File CSV |
| :--- | :--- | :--- |
| **Độ chính xác** | Cao, có khóa ngoại chống sai dữ liệu | Dễ lỗi khi Web & App đọc cùng lúc |
| **Chi phí** | Thấp (dùng sẵn ESP32-S3 & MySQL miễn phí) | Thấp |
| **Độ trễ** | Rất nhanh (<100 ms), đồng bộ tức thì | Không đẩy lên App điện thoại được |
| **Mở rộng** | Dễ gắn thêm cổng/ô & kết nối App APK | Khó mở rộng nhiều thiết bị |

### C. Chiếu sáng bãi xe (Cải tiến 1)
| Tiêu chí | PA1: Cảm biến BH1750 + Dimming PWM *(Chọn)* | PA2: Quang trở LDR + Relay Bật/Tắt |
| :--- | :--- | :--- |
| **Độ chính xác** | Đo chuẩn theo Lux, ổn định | Dễ chập chờn lúc chạng vạng |
| **Chi phí** | Rẻ (~25.000đ) | Rẻ nhất |
| **Độ trễ** | Chuyển sáng mượt, không kêu | Đóng ngắt cơ học kêu tách tách |
| **Mở rộng** | Điều chỉnh được nhiều mức sáng (30%–100%) | Chỉ có 2 mức Bật hoặc Tắt |

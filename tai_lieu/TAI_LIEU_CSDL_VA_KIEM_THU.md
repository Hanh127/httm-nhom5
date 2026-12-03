# Tài liệu Thiết kế Cơ sở dữ liệu & Kịch bản Kiểm thử (Phần của Nguyễn Thị Yến Thơ)

## 1. Sơ đồ ERD Cơ sở dữ liệu (MySQL 8.0 - `smart_parking`)

![Sơ đồ ERD MySQL smart_parking](so_do_erd_smart_parking.png)

## 1.1. Phân tích các đối tượng dữ liệu trong hệ thống

| STT | Đối tượng (Bảng) | Mô tả & Vai trò | Thuộc tính chính | Khóa & Quan hệ |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **`cards`** *(Thẻ RFID)* | Quản lý toàn bộ thẻ thành viên (`member`) và thẻ vãng lai (`guest`), trạng thái khóa/đang sử dụng | `rfid_uid`, `card_type`, `label`, `is_locked`, `in_use` | **PK:** `rfid_uid` |
| **2** | **`members`** *(Thành viên)* | Lưu thông tin SV/GV/CB, biển số đăng ký, loại xe mặc định và số dư ví điện tử | `id`, `student_id`, `full_name`, `role`, `rfid_uid`, `registered_plate`, `vehicle_type`, `balance`, `is_locked` | **PK:** `id`, **UK:** `student_id`, **FK:** `rfid_uid → cards` (`1:1`) |
| **3** | **`parking_slots`** *(Ô đỗ xe)* | Lưu trạng thái thời gian thực của 4 ô đỗ (`empty`, `occupied`, `misaligned`, `error`) và khoảng cách đo được | `slot_id` (`1..4`), `status`, `distance_cm`, `updated_at` | **PK:** `slot_id` |
| **4** | **`parking_sessions`** *(Lượt gửi xe)* | Ghi nhận từng lượt xe vào/ra: loại xe (`oto`/`xe_tai`), biển số vào/ra, ảnh chụp, thời gian, phí & trạng thái | `id`, `rfid_uid`, `slot_id`, `card_type`, `vehicle_type`, `plate_in`, `plate_out`, `image_in`, `image_out`, `time_in`, `time_out`, `fee`, `payment_method`, `status` | **PK:** `id`, **FK:** `rfid_uid → cards` (`1:N`), **FK:** `slot_id → parking_slots` (`1:N`) |
| **5** | **`transactions`** *(Giao dịch ví/tiền)* | Lưu lịch sử nạp tiền ví (`topup`), trừ tiền ví (`parking_fee_wallet`) và thu tiền mặt (`parking_fee_cash`) | `id`, `student_id`, `rfid_uid`, `tx_type`, `amount`, `description`, `created_at` | **PK:** `id`, **FK:** `student_id → members` (`1:N`), **FK:** `rfid_uid → cards` (`1:N`) |
| **6** | **`system_logs`** *(Nhật ký hệ thống)* | Lưu lịch sử hoạt động, cảnh báo tráo xe (Anti-Theft), khóa thẻ và mở barie khẩn cấp | `id`, `session_id`, `level`, `source`, `message`, `created_at` | **PK:** `id`, **FK:** `session_id → parking_sessions` (`1:N`) |

## 2. Bộ 5 Ca Kiểm Thử Chuẩn Đề Thi INF1203 (`T01–T05`)

| Mã | Kịch bản | Mong đợi | Thực tế / Minh chứng | Đạt? |
| :--- | :--- | :--- | :--- | :--- |
| **T01** | Luồng dữ liệu cảm biến / AI | Cảm biến `E18-D80NK` báo có xe -> Camera chụp -> AI phân loại đúng `oto`/`xe_tai` & đọc đúng biển số; `HC-SR04` cập nhật `occupied`/`empty` | *(Điền kết quả đo Precision/Recall/F1, độ trễ ms & ảnh chụp)* | |
| **T02** | Điều khiển tự động và phản hồi | Quẹt thẻ `RFID` hợp lệ & khớp biển số -> Servo mở barie `90°`, xe qua hết `E18-D80NK` -> đóng `0°`; trời tối tự bật/dimming đèn PWM `30%`/`100%` | *(Điền kết quả thực tế & ảnh/video sa bàn)* | |
| **T03** | HMI và chế độ vận hành | `LCD 1` (cổng vào) hiện `Con trong: X/4`, `LCD 2` (cổng ra) hiện phí; nút bấm khẩn cấp / nút Web mở barie thủ công hoạt động tức thì | *(Điền ảnh LCD & thao tác Auto/Manual)* | |
| **T04** | Web / Mobile đồng bộ | Dữ liệu từ ESP32-S3 & AI lưu vào MySQL `smart_parking`; Web Dashboard cập nhật real-time qua WebSocket; App Android (`.apk`) xem chỗ trống, nạp tiền, khóa thẻ đồng bộ | *(Điền ảnh chụp Web Dashboard & App APK)* | |
| **T05** | Mất kết nối hoặc dữ liệu bất thường | Rớt Wi-Fi -> chuyển sang cầu nối USB-UART (`cau_noi_uart.py`); sai biển số lúc ra -> chặn mở cổng (`403` + `alert_mismatch`); quẹt thẻ bị khóa -> từ chối | *(Điền log lỗi & ảnh cảnh báo đỏ)* | |

## 3. Bộ Test Case Chi Tiết Mở Rộng (`TC01–TC08`)

| Mã TC | Chức năng | Điều kiện đầu vào | Kết quả mong đợi | Trạng thái |
| :--- | :--- | :--- | :--- | :--- |
| **TC01** | Xe thành viên vào bãi (TH1) | Thẻ `MEM-60D4-001` hợp lệ, số dư `>= 10.000đ`, AI đọc `60D4-11418` (`oto`) | Lưu `parking_sessions` (`parked`), mở barie cổng vào, LCD 1 chào mừng | Sẵn sàng |
| **TC02** | Xe thành viên ra bãi & trừ ví (TH1) | Thẻ `MEM-60D4-001`, AI đọc đúng `60D4-11418` | Khớp biển số, tính phí theo giờ (`10.000đ/h` ô tô, `15.000đ/h` xe tải), trừ ví tự động, mở barie ra | Sẵn sàng |
| **TC03** | Xe vãng lai vào & ra thu tiền mặt (TH2) | Thẻ `GUEST-002` quẹt vào -> ra khớp biển số | Chuyển trạng thái `awaiting_cash`, hiện phí lên LCD 2 & Web; bảo vệ bấm xác nhận -> mở barie ra | Sẵn sàng |
| **TC04** | Khóa chéo chống tráo xe (Anti-Theft) | Xe vào biển `60D4-11418`, xe ra quẹt cùng thẻ nhưng biển `62B9-99296` | Hệ thống chặn không mở barie, lưu trạng thái `alert_mismatch`, bật cảnh báo đỏ trên Web Dashboard | Sẵn sàng |
| **TC05** | Khóa thẻ từ xa & Tra cứu mất thẻ | Khóa thẻ `MEM-60D4-001` trên Web/App -> mang thẻ đi quẹt cổng | Từ chối mở cổng (`403`), báo `THE BI KHOA!`; tra cứu biển số trên tab mất thẻ hiện đầy đủ ảnh vào | Sẵn sàng |
| **TC06** | Giám sát 4 ô đỗ & LED WS2812B | Thay đổi khoảng cách HC-SR04 từng ô | Cập nhật real-time lên Web Dashboard & App SV/GV qua WebSocket | Sẵn sàng |
| **TC07** | Chiếu sáng thông minh (Dimming PWM) | Trời tối (`< ngưỡng Lux`): không có xe vs có xe | Giảm độ sáng PWM xuống `30%` khi vắng xe, tăng `100%` khi có xe, tắt `0%` ban ngày | Sẵn sàng |
| **TC08** | Nạp tiền ví trên App SV/GV | Đăng nhập MSSV `24050094`, bấm `+ Nạp 50.000 đ` | Số dư ví tăng thêm `50.000 đ`, ghi nhận vào bảng `transactions` | Sẵn sàng |

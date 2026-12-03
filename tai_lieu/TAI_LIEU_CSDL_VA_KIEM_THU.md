# Tài liệu Thiết kế Cơ sở dữ liệu & Kịch bản Kiểm thử (Phần của Nguyễn Thị Yến Thơ)

## 1. Sơ đồ ERD Cơ sở dữ liệu

```mermaid
erDiagram
    MEMBERS ||--|| CARDS : "so_huu"
    CARDS ||--o{ PARKING_SESSIONS : "quet_the"
    MEMBERS ||--o{ TRANSACTIONS : "giao_dich"

    MEMBERS {
        int id PK
        string student_id UK
        string full_name
        string role
        string rfid_uid UK
        string registered_plate
        string vehicle_type
        int balance
        int is_locked
    }

    CARDS {
        string rfid_uid PK
        string card_type
        string label
        int is_locked
        int in_use
    }

    PARKING_SLOTS {
        int slot_id PK
        string status
        float distance_cm
        string updated_at
    }

    PARKING_SESSIONS {
        int id PK
        string rfid_uid FK
        string card_type
        string vehicle_type
        string plate_in
        string plate_out
        string image_in
        string image_out
        string time_in
        string time_out
        int fee
        string payment_method
        string status
    }

    TRANSACTIONS {
        int id PK
        string student_id FK
        string rfid_uid
        string tx_type
        int amount
        string description
        string created_at
    }
```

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

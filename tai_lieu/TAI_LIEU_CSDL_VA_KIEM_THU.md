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

## 2. Bộ Test Case Kiểm thử Hệ thống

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

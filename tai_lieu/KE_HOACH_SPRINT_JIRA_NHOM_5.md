# Kế hoạch Sprint & Backlog Jira Full — Nhóm 5 (CK-C04)

**Project Jira:** `https://student-httm-nhom5.atlassian.net/jira/software/projects/SCRUM/boards/1/backlog`
**Thành viên:**
* **Danh Thị Hồng Hạnh (24050127):** AI Thị giác máy tính, Train Model, Logic điều phối & MQTT
* **Nguyễn Thị Yến Thơ (24050094):** DB MySQL, Backend API, Frontend Web Dashboard, Mobile App (APK) & Tài liệu/Test
* **Lê Quốc Thắng (24050129):** Phần cứng IoT, Sa bàn, Sơ đồ chân & Firmware ESP32-S3 (`.ino`)

---

## Danh sách Epic trên Jira

| Mã Epic | Tên Epic | Phụ trách chính |
| :--- | :--- | :--- |
| **EPIC-1** | Khởi tạo, Logic nghiệp vụ & Kiến trúc hệ thống | Cả nhóm |
| **EPIC-2** | AI Thị giác máy tính & Train Model (`xe_hoi`, `xe_tai`, `bien_so`) | Hạnh |
| **EPIC-3** | Phần cứng IoT, Sa bàn & Firmware ESP32-S3 (`.ino`) | Thắng |
| **EPIC-4** | Cơ sở dữ liệu MySQL 8.0 (DB) & Backend FastAPI (BE) | Thơ |
| **EPIC-5** | Frontend Web Dashboard (FE/Web) & Mobile App Sinh viên (APK) | Thơ |
| **EPIC-6** | Tích hợp hệ thống, Kiểm thử (QA) & Hồ sơ Bảo vệ | Cả nhóm |

---

## SPRINT 1 (Tuần 1–2): Thiết kế, Phần cứng cơ bản & Dữ liệu AI

| ID | Epic | Task / Story trên Jira | Người làm | Điểm (SP) | Trạng thái |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **SP1-01** | EPIC-1 | Nộp Phiếu đăng ký, tạo Jira Project & cấu trúc nhánh Git (`main`, `ai`, `iot`, `web-app`) | Hạnh | 2 | Done |
| **SP1-02** | EPIC-1 | Chốt sơ đồ luồng nghiệp vụ TH1 (Thành viên), TH2 (Vãng lai) & Khóa chéo Anti-Theft | Cả nhóm | 3 | Done |
| **SP1-03** | EPIC-1 | Chốt kiến trúc Hybrid (MQTT + dự phòng UART 115200) & quy hoạch bảng chân GPIO ESP32-S3 | Thắng, Hạnh | 3 | Done |
| **SP1-04** | EPIC-2 | Chụp bộ ảnh sa bàn Ô tô, Xe tải & Biển số VN (113 ảnh trong `anh/`) | Hạnh | 3 | Done |
| **SP1-05** | EPIC-2 | Dán nhãn YOLO 3 lớp (`xe_hoi`, `xe_tai`, `bien_so`) + tạo `data.yaml`, `classes.txt` | Hạnh | 3 | Done |
| **SP1-06** | EPIC-4 | Thiết kế sơ đồ ERD 6 bảng & tạo CSDL MySQL 8.0 (`smart_parking`) đủ 6 Khóa ngoại (`FK`) | Thơ | 5 | Done |
| **SP1-07** | EPIC-3 | Đấu nối linh kiện cơ bản trên sa bàn (4 HC-SR04 + chia áp, 4 WS2812B, 2 Servo, 2 E18-D80NK, LCD 1) | Thắng | 5 | In Progress |

---

## SPRINT 2 (Tuần 3–4): Lập trình AI, Firmware `.ino`, Backend & Web/App MVP

| ID | Epic | Task / Story trên Jira | Người làm | Điểm (SP) | Trạng thái |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **SP2-01** | EPIC-2 | Train model YOLOv8 trên tập dữ liệu `anh/data.yaml` & xuất trọng số `.pt` / `.onnx` | Hạnh | 5 | To Do |
| **SP2-02** | EPIC-2 | Hoàn thiện pipeline nhận diện loại xe + đọc biển số OCR (`nhan_dien_bien_so.py`) | Hạnh | 5 | Done |
| **SP2-03** | EPIC-2 | Viết service lắng nghe cảm biến cổng từ MQTT, chụp ảnh & gửi kết quả về Backend (`dich_vu_camera_mqtt.py`) | Hạnh | 3 | Done |
| **SP2-04** | EPIC-4 | Xây dựng Backend FastAPI + WebSocket (`ung_dung_chinh.py`) xử lý TH1 trừ ví & TH2 thu tiền mặt | Thơ | 5 | Done |
| **SP2-05** | EPIC-4 | Cài đặt logic khóa chéo Anti-Theft (đối chiếu `plate_in == plate_out`), API khóa thẻ & tra cứu mất thẻ | Thơ | 3 | Done |
| **SP2-06** | EPIC-5 | Thiết kế & lập trình Frontend Web Dashboard Bảo vệ (`bang_dieu_khien.html`, sơ đồ 4 ô, mô phỏng, biểu đồ) | Thơ | 5 | Done |
| **SP2-07** | EPIC-5 | Thiết kế & lập trình App Sinh viên (`ung_dung_sinh_vien.html` không QR, không vào Dashboard) | Thơ | 3 | Done |
| **SP2-08** | EPIC-3 | Đấu nối linh kiện bổ sung (2 RFID RC522, LCD 2 đổi `0x26`, BH1750, MOSFET đèn, 2 nút bấm) | Thắng | 5 | To Do |
| **SP2-09** | EPIC-3 | Lập trình Firmware ESP32-S3 (`smart_parking_esp32s3.ino`) & cầu nối UART (`cau_noi_uart.py`) | Thắng | 5 | Done |

---

## SPRINT 3 (Tuần 5–6): Cải tiến, Đóng gói APK, Kiểm thử & Bảo vệ

| ID | Epic | Task / Story trên Jira | Người làm | Điểm (SP) | Trạng thái |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **SP3-01** | EPIC-5 | Đóng gói Capacitor Android (`app_sinh_vien_android/`) & cấu hình GitHub Actions build file `.apk` | Thơ | 3 | Done |
| **SP3-02** | EPIC-3 | Triển khai Hướng cải tiến 1: Dimming PWM đèn bãi xe (0% ban ngày, 30% đêm vắng, 100% khi có xe) | Thắng | 3 | Done |
| **SP3-03** | EPIC-3 | Tinh chỉnh độ nhạy cảm biến, kiểm thử chống kẹt barie E18-D80NK & cố định dây trên sa bàn | Thắng | 3 | To Do |
| **SP3-04** | EPIC-2 | Tối ưu độ trễ nhận diện biển số & xử lý ngoại lệ (biển mờ, góc nghiêng) khi chạy camera thật | Hạnh | 3 | To Do |
| **SP3-05** | EPIC-6 | Kiểm thử tích hợp toàn hệ thống (ESP32-S3 + AI + MySQL + Web + APK) theo 8 Test Case | Thơ, Cả nhóm | 5 | To Do |
| **SP3-06** | EPIC-6 | Viết Biên bản Sprint 1–3, xuất Test Report, hoàn thiện Báo cáo cuối kỳ & xuất Burndown Chart Jira | Thơ, Hạnh | 5 | In Progress |
| **SP3-07** | EPIC-6 | Quay video demo thực tế trên sa bàn, làm Slide thuyết trình & chuẩn bị kịch bản vấn đáp | Cả nhóm | 3 | To Do |

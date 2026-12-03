# Kế hoạch Sprint & Backlog Jira Chi Tiết — Nhóm 5 (Đề thi INF1203 / CK-C04)

**Jira URL:** `https://student-httm-nhom5.atlassian.net/jira/software/projects/SCRUM/boards/1/backlog`  
**GitHub URL:** `https://github.com/Hanh127/httm-nhom5`  
**Giảng viên ra đề:** Dương Anh Tuấn | **Mentor:** Nguyễn Hoàng Nhật Tân, Trầm Gia Nguyên

### Phân công theo bảng Vai trò đề thi
* **Danh Thị Hồng Hạnh (24050127) — AI / Team Leader:** Bộ não AI (YOLOv8 + OCR), chỉ số đánh giá (Precision/Recall/F1, độ trễ), điều phối hệ thống & tích hợp MQTT.
* **Lê Quốc Thắng (24050129) — IoT & HMI:** Firmware ESP32-S3 (`.ino`), cảm biến, chấp hành, xử lý mất kết nối (UART fallback), HMI LCD 1602, chế độ Auto/Manual & sa bàn.
* **Nguyễn Thị Yến Thơ (24050094) — Backend/DB, Web & Mobile/QA:** CSDL MySQL 8.0, FastAPI/WebSocket, phân quyền Bảo vệ vs SV/GV, Web Dashboard, Mobile App (APK), kiểm thử `T01–T05` & hồ sơ tài liệu.

---

## 1. Danh sách 7 Epic (Khớp 7 Phân hệ Yêu cầu tối thiểu)

| Mã Epic | Tên Epic (Phân hệ) | Yêu cầu tối thiểu theo đề thi | Phụ trách |
| :--- | :--- | :--- | :--- |
| **EPIC-01** | Khởi tạo & Điều phối (Setup & Integration) | Jira, Git, kiến trúc tổng thể, luồng dữ liệu thật đồng bộ giữa các phân hệ | Hạnh (Chủ trì) |
| **EPIC-02** | Bộ não AI Thị giác máy tính (`nhan_dien_ai/`) | Deep Learning (YOLOv8 + OCR), đầu vào/đầu ra, chỉ số đánh giá (Precision/Recall/F1, độ trễ) | Hạnh |
| **EPIC-03** | IoT Phần cứng & Firmware ESP32-S3 (`phan_cung_esp32/`) | Thu thập cảm biến, nhận lệnh, điều khiển thiết bị, phản hồi trạng thái & xử lý mất kết nối | Thắng |
| **EPIC-04** | Giao diện tại trạm HMI (LCD 1602 & Web HMI) | Trạng thái, chế độ Auto/Manual, Start/Stop, cấu hình ngưỡng & cảnh báo | Thắng, Thơ |
| **EPIC-05** | Backend & Cơ sở dữ liệu MySQL (`may_chu_web/`) | API, lưu dữ liệu 6 bảng + 6 FK, sự kiện, cấu hình, xác thực & phân quyền | Thơ |
| **EPIC-06** | Web Dashboard & Mobile App APK (`giao_dien/`, `app_sinh_vien_android/`) | Web quản lý danh mục/thiết bị/lịch sử/báo cáo; Mobile giám sát/tra cứu/cảnh báo/khóa thẻ an toàn | Thơ |
| **EPIC-07** | Kiểm thử `T01–T05`, Cải tiến & Bàn giao | Tối thiểu 5 ca kiểm thử + so sánh trước/sau cải tiến, báo cáo Word/PDF, Slide, Video demo | Cả nhóm (Thơ QA) |

---

## 2. Chi tiết Backlog theo 5 Giai đoạn (Khởi tạo → Sprint 1–3 → Kết thúc)

### GIAI ĐOẠN 0: Khởi tạo (Đầu tuần 1)
| Key | Epic | Tên Task / Story trên Jira | Người làm | SP | Mô tả & Tiêu chí nghiệm thu (Acceptance Criteria) |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **INI-01** | EPIC-01 | Hoàn thiện & nộp Phiếu đăng ký đề tài CK-C04 | Hạnh, Cả nhóm | 2 | Có đủ chữ ký thành viên, Mentor, Giảng viên. |
| **INI-02** | EPIC-01 | Khởi tạo Jira Project, phân quyền & lập Product Backlog | Hạnh | 2 | Tạo đủ 7 Epic, thiết lập Sprint 1–3, phân quyền 3 thành viên. |
| **INI-03** | EPIC-01 | Khởi tạo Git Repository & thống nhất tiêu chí nghiệm thu | Hạnh, Thắng | 2 | Repo `httm-nhom5`, nhánh `main` + quy ước commit. |

---

### SPRINT 1 (Tuần 1–2): Khảo sát, Thiết kế & Nguyên mẫu (Prototype)
*Mục tiêu Sprint 1:* Chốt thiết kế kiến trúc, AI, IoT, HMI, DB, Web/Mobile và chạy thử nguyên mẫu rời.

| Key | Epic | Tuần | Tên Task / Story trên Jira | Người làm | SP | Minh chứng / Deliverables |
| :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| **S1-01** | EPIC-01 | T1 | Khảo sát quy trình bãi xe ĐH Bình Dương & so sánh giải pháp | Cả nhóm | 3 | Tài liệu phân tích yêu cầu, bảng so sánh giải pháp AI/IoT. |
| **S1-02** | EPIC-01 | T1 | Chốt sơ đồ luồng TH1 (Thành viên), TH2 (Vãng lai) & Anti-Theft | Cả nhóm | 3 | Sơ đồ luồng nghiệp vụ & tiêu chí nghiệm thu. |
| **S1-03** | EPIC-02 | T1–2 | Thu thập & dán nhãn 113 ảnh `xe_hoi`, `xe_tai`, `bien_so` (`anh/`) | Hạnh | 3 | Bộ dữ liệu `anh/` + `data.yaml`, `classes.txt`. |
| **S1-04** | EPIC-02 | T2 | Thử nghiệm nguyên mẫu AI (YOLOv8 + EasyOCR) đọc biển số VN 1–2 dòng | Hạnh | 5 | Code prototype `nhan_dien_bien_so.py`, `chay_thu_ai.py`. |
| **S1-05** | EPIC-03 | T2 | Quy hoạch sơ đồ chân GPIO ESP32-S3 & test rời từng linh kiện | Thắng | 5 | Bảng chân chi tiết (HC-SR04, WS2812B, E18-D80NK, Servo, RC522, BH1750, 2 LCD). |
| **S1-06** | EPIC-05 | T2 | Thiết kế ERD 6 bảng & tạo DB MySQL 8.0 (`smart_parking`) đủ 6 FK | Thơ | 5 | Script `co_so_du_lieu.py` + ảnh ERD `so_do_erd_smart_parking.png`. |
| **S1-07** | EPIC-06 | T2 | Thiết kế Wireframe & nguyên mẫu giao diện Web Dashboard + App Sinh viên | Thơ | 3 | Giao diện mẫu HTML/CSS tông Xanh Ngọc Bích BDU. |
| **S1-08** | EPIC-01 | T2 | Họp Sprint 1 Review & Retrospective | Cả nhóm | 1 | Biên bản Sprint 1 Review & Retrospective. |

---

### SPRINT 2 (Tuần 3–4): Phát triển các phân hệ & Tích hợp MVP
*Mục tiêu Sprint 2:* Hoàn thiện code AI, Firmware `.ino`, Backend/DB, HMI, Web, App và chạy thông suốt luồng MVP.

| Key | Epic | Tuần | Tên Task / Story trên Jira | Người làm | SP | Mô tả & Tiêu chí nghiệm thu |
| :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| **S2-01** | EPIC-02 | T3 | Train model YOLOv8 trên `anh/data.yaml` & đo Precision/Recall/F1 | Hạnh | 5 | Đạt nhận diện chính xác Ô tô, Xe tải, Biển số; xuất bảng chỉ số đánh giá. |
| **S2-02** | EPIC-02 | T3 | Viết service Camera + MQTT (`dich_vu_camera_mqtt.py`) & lưu ảnh snapshot | Hạnh | 3 | Nhận trigger cảm biến cổng -> chụp ảnh -> gửi biển số & loại xe lên Backend. |
| **S2-03** | EPIC-03 | T3 | Lắp ráp sa bàn 4 ô đỗ, 2 cổng & đấu nối linh kiện bổ sung | Thắng | 5 | Đấu đủ 2 RC522 (SPI), LCD 2 (`0x26`), BH1750 (`0x23`), MOSFET đèn, 2 nút bấm. |
| **S2-04** | EPIC-03 | T3 | Lập trình Firmware ESP32-S3 (`smart_parking_esp32s3.ino`) & xử lý mất kết nối | Thắng | 5 | Hỗ trợ song song Wi-Fi MQTT và USB-UART (`cau_noi_uart.py`) khi rớt mạng. |
| **S2-05** | EPIC-04 | T3–4 | Xây dựng HMI LCD 1602 (cổng vào/ra) & điều khiển Auto/Manual trên Web | Thắng, Thơ | 3 | LCD 1 hiện chỗ trống, LCD 2 hiện phí; Web có nút Mở khẩn cấp/Đóng barie. |
| **S2-06** | EPIC-05 | T3 | Xây dựng Backend FastAPI + WebSocket (`ung_dung_chinh.py`) & phân quyền | Thơ | 5 | API TH1/TH2, khóa chéo Anti-Theft, tách quyền Bảo vệ (`/`) vs Sinh viên (`/member`). |
| **S2-07** | EPIC-06 | T3–4 | Hoàn thiện Web Dashboard (Sơ đồ 4 ô, Mất thẻ, Khóa thẻ, Doanh thu, Log) | Thơ | 5 | Đồng bộ real-time qua WebSocket, tra cứu ảnh mất thẻ, khóa thẻ từ xa. |
| **S2-08** | EPIC-06 | T3–4 | Hoàn thiện Mobile App Sinh viên & đóng gói Capacitor Android (`.apk`) | Thơ | 5 | Không có đường dẫn vào Web Dashboard, không QR, build thành công trên GitHub Actions. |
| **S2-09** | EPIC-01 | T4 | Tích hợp luồng MVP khép kín (Cảm biến → AI → DB → Barie → Web/App) | Cả nhóm | 5 | Dữ liệu thật chạy thông suốt từ sa bàn lên Web/App & MySQL. |
| **S2-10** | EPIC-01 | T4 | Họp Sprint 2 Review & Retrospective | Cả nhóm | 1 | Bản MVP chạy thông suốt + Biên bản Sprint 2 Review & Retrospective. |

---

### SPRINT 3 (Tuần 5–6): Cải tiến, Kiểm thử `T01–T05` & Nghiệm thu nội bộ
*Mục tiêu Sprint 3:* Triển khai 2 hướng cải tiến, đo đạc so sánh, chạy đủ test case và hoàn tất hồ sơ.

| Key | Epic | Tuần | Tên Task / Story trên Jira | Người làm | SP | Mô tả & Tiêu chí nghiệm thu |
| :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| **S3-01** | EPIC-03 | T5 | Cải tiến 1: Dimming PWM đèn bãi xe (0% ngày, 30% đêm vắng, 100% có xe) | Thắng | 3 | Đo công suất/độ sáng PWM trước & sau cải tiến. |
| **S3-02** | EPIC-06 | T5 | Cải tiến 2: Khóa thẻ từ xa & Tra cứu ảnh/biển số khi mất thẻ trên Web/App | Thơ | 3 | Khóa thẻ từ App/Web -> quẹt cổng bị chặn ngay (`403` + LCD `THE BI KHOA!`). |
| **S3-03** | EPIC-02 | T5 | Tối ưu độ trễ AI & tinh chỉnh chống kẹt barie E18-D80NK | Hạnh, Thắng | 3 | Đo độ trễ nhận diện frame (ms) và xác minh barie không đóng khi còn xe. |
| **S3-04** | EPIC-07 | T5–6 | Thực hiện 5+ ca kiểm thử `T01–T05` & lập Báo cáo kiểm thử (Test Report) | Thơ, Cả nhóm | 5 | Điền đầy đủ Mong đợi, Thực tế/Minh chứng, Đạt/Không đạt trong `TAI_LIEU_CSDL_VA_KIEM_THU.md`. |
| **S3-05** | EPIC-07 | T6 | Viết Báo cáo đồ án Word/PDF, Slide thuyết trình & quay Video demo thực tế | Cả nhóm | 5 | Đầy đủ sơ đồ kiến trúc, API, DB, hướng dẫn cài đặt & video sa bàn chạy thật. |
| **S3-06** | EPIC-07 | T6 | Nghiệm thu nội bộ, sửa lỗi cuối & Họp Sprint 3 Review/Retrospective | Cả nhóm | 2 | Biên bản Sprint 3 Review & Retrospective, nhật ký tự học & tự đánh giá. |

---

### GIAI ĐOẠN KẾT THÚC (Cuối tuần 6)
| Key | Epic | Tên Task / Story trên Jira | Người làm | SP | Minh chứng bàn giao |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **END-01** | EPIC-01 | Chốt mã nguồn nhánh `main` trên GitHub & kiểm tra danh mục 7 mục bàn giao | Thắng, Cả nhóm | 1 | Tag release cuối cùng trên `github.com/Hanh127/httm-nhom5`. |
| **END-02** | EPIC-07 | Xuất hồ sơ Jira (Burndown Chart, danh sách Issue) & nộp báo cáo/sản phẩm | Hạnh, Thơ | 2 | File xuất Jira, Báo cáo Word/PDF, Slide, Video demo, APK. |
| **END-03** | EPIC-07 | Trình diễn sa bàn & vấn đáp trước hội đồng theo lịch thi chính thức | Cả nhóm | 2 | Bảo vệ đồ án INF1203. |

---

## 3. Checklist 7 Mục Bàn Giao Cuối Kỳ (Theo đề thi)
- [ ] Mô hình vật lý hoạt động; video demo
- [x] Mã nguồn AI (`nhan_dien_ai/`), IoT (`phan_cung_esp32/`), HMI, Backend (`may_chu_web/`), Web (`giao_dien/`), Mobile (`app_sinh_vien_android/` + `.apk`)
- [x] Cấu hình, dữ liệu mẫu (`co_so_du_lieu.py`), hướng dẫn cài đặt và vận hành (`HUONG_DAN_NAP_CODE.md`)
- [x] Sơ đồ kiến trúc, kết nối, API, cơ sở dữ liệu (`so_do_erd_smart_parking.png`)
- [ ] Báo cáo Word/PDF và slide bảo vệ
- [ ] Hồ sơ kiểm thử (`T01–T05`), kết quả đo và minh chứng cải tiến
- [ ] Jira/Git, nhật ký tự học và tự đánh giá từng thành viên

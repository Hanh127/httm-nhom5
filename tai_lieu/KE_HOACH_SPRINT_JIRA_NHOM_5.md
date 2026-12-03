# Kế hoạch Sprint & Backlog Jira Chuẩn Đề Thi INF1203 — Nhóm 5 (`CK-C04`)

**Đề tài:** `CK-C04` — Hệ thống quản lý bãi đỗ xe ngoài trời tại trường đại học thông minh  
**Bộ não thông minh (theo Phụ lục 01):** **Phát hiện vi phạm** *(đỗ lệch vạch, tráo xe/sai biển số Anti-Theft, đi qua cổng chưa hợp lệ)*  
**Jira URL:** `https://student-httm-nhom5.atlassian.net/jira/software/projects/SCRUM/boards/1/backlog`  
**GitHub URL:** `https://github.com/Hanh127/httm-nhom5`

---

## 1. Quy chuẩn Issue trên Jira (Bắt buộc theo Phụ lục 03 đề thi INF1203)
Mỗi Issue trên Jira **bắt buộc** có đủ 7 thông tin:
1. **Mô tả (Description):** Rõ đầu vào, đầu ra, phạm vi làm mới vs kế thừa.
2. **Người phụ trách (Assignee):** Đúng 1 người chịu trách nhiệm chính.
3. **Hạn chót (Due Date):** Gắn theo từng tuần (Tuần 1 → Tuần 6).
4. **Tiêu chí chấp nhận (Acceptance Criteria):** Điều kiện đo lường để chuyển sang `Done`.
5. **Trạng thái (4 cột chuẩn):** `To Do` → `In Progress` → `Review` → `Done`.
6. **Liên kết Commit / Minh chứng:** Dán link commit GitHub hoặc ảnh chụp/video.
7. **Phản hồi từ Review:** Ghi nhận nhận xét của nhóm/Mentor trước khi chốt `Done`.

---

## 2. Danh sách 7 Epic (Khớp 7 Phân hệ Phụ lục 02)

| Mã Epic | Tên Epic (Phân hệ) | Yêu cầu tối thiểu theo đề thi | Phụ trách |
| :--- | :--- | :--- | :--- |
| **EPIC-01** | Khởi tạo, Điều phối & Tích hợp | Jira, Git, dữ liệu thật từ mô hình đồng bộ giữa các phân hệ | Hạnh |
| **EPIC-02** | Bộ não AI (`Phát hiện vi phạm`) | Deep Learning (YOLOv8 + OCR), đầu vào/ra, chỉ số Precision/Recall/F1, độ trễ | Hạnh |
| **EPIC-03** | IoT Phần cứng & Firmware ESP32-S3 | Thu thập cảm biến, nhận lệnh, điều khiển thiết bị, phản hồi & xử lý mất kết nối | Thắng |
| **EPIC-04** | Giao diện tại trạm HMI | Trạng thái, chế độ Auto/Manual, Start/Stop, cấu hình & cảnh báo (LCD + Web HMI) | Thắng, Thơ |
| **EPIC-05** | Backend & CSDL MySQL 8.0 | API, lưu dữ liệu 6 bảng + 6 FK, sự kiện, cấu hình, xác thực & phân quyền | Thơ |
| **EPIC-06** | Web Dashboard & Mobile App APK | Web quản lý danh mục/thiết bị/lịch sử/báo cáo; Mobile giám sát/tra cứu/cảnh báo/khóa thẻ an toàn | Thơ |
| **EPIC-07** | Kiểm thử `T01–T05`, Cải tiến & Bàn giao | Tối thiểu 5 ca `T01–T05`, so sánh cải tiến, báo cáo Word/PDF, Slide, Video, Nhật ký tự học | Cả nhóm |

---

## 3. Backlog Chi Tiết Theo 5 Giai Đoạn

### GIAI ĐOẠN KHỞI TẠO (Đầu Tuần 1)
| Key | Epic | Task / Story | Assignee | Hạn chót | Tiêu chí chấp nhận (AC) | Trạng thái | Commit / Minh chứng |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| **INI-01** | EPIC-01 | Hoàn thiện & nộp Phiếu đăng ký đề tài `CK-C04` | Hạnh | Cuối T1 | Đủ chữ ký nhóm, Mentor, GV | `Done` | `PHIEU_DANG_KY_...docx` |
| **INI-02** | EPIC-01 | Khởi tạo Jira Project, phân quyền & lập Product Backlog | Hạnh | Đầu T1 | Đủ 7 Epic, 3 Sprint, cột `To Do/In Progress/Review/Done` | `Done` | Link Jira Project |
| **INI-03** | EPIC-01 | Tạo Git Repository & thống nhất tiêu chí nghiệm thu | Thắng | Đầu T1 | Repo `httm-nhom5`, nhánh `main` hoạt động | `Done` | Commit `272f8e4` |

---

### SPRINT 1 (Tuần 1–2): Khảo sát, Thiết kế & Nguyên mẫu (Prototype)
| Key | Epic | Task / Story | Assignee | Hạn chót | Tiêu chí chấp nhận (AC) | Trạng thái | Commit / Minh chứng |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| **S1-01** | EPIC-01 | Tuần 1: Khảo sát quy trình bãi xe ĐH Bình Dương & so sánh tối thiểu 2 giải pháp theo 4 tiêu chí | Cả nhóm | Cuối T1 | Bảng so sánh 2 phương án AI/IoT (độ chính xác, chi phí, độ trễ, khả năng mở rộng) | `Done` | `HO_SO_KHAO_SAT_VA_THIET_KE_T1.md` |
| **S1-02** | EPIC-01 | Tuần 2: Thiết kế kiến trúc tổng thể, luồng dữ liệu TH1/TH2 & **Phát hiện vi phạm** | Cả nhóm | Giữa T2 | Chốt sơ đồ khối 4 lớp + quy hoạch bảng chân GPIO ESP32-S3 | `Done` | `HO_SO_KIEN_TRUC_VA_GPIO_T2.md` |
| **S1-03** | EPIC-02 | Thu thập & dán nhãn 113 ảnh `xe_hoi`, `xe_tai`, `bien_so` (`anh/`) | Hạnh | Giữa T2 | Đạt >= 100 ảnh có nhãn `.txt` chuẩn YOLO + `data.yaml` | `Done` | Commit `ab4146c` |
| **S1-04** | EPIC-02 | Thử nghiệm nguyên mẫu AI (YOLOv8 + EasyOCR) đọc biển số VN | Hạnh | Cuối T2 | Chạy thử `chay_thu_ai.py` nhận diện được ô tô, xe tải & đọc biển số | `Done` | Commit `ab4146c` |
| **S1-05** | EPIC-03 | Đấu nối & test rời linh kiện cơ bản (4 HC-SR04 + chia áp, 4 WS2812B, 2 Servo, 2 E18-D80NK, LCD 1) | Thắng | Cuối T2 | Đọc được khoảng cách cm, LED đổi màu, Servo quay 0–90° | `In Progress` | Ảnh mạch test rời |
| **S1-06** | EPIC-05 | Thiết kế sơ đồ ERD & tạo CSDL MySQL 8.0 (`smart_parking`) 6 bảng + 6 FK | Thơ | Cuối T2 | `INFORMATION_SCHEMA` xác nhận đủ 6 FK, xuất ảnh ERD | `Done` | Commit `07bd175` |
| **S1-07** | EPIC-06 | Thiết kế nguyên mẫu giao diện Web Dashboard & Mobile App Sinh viên | Thơ | Cuối T2 | Giao diện Web/App hiển thị đúng thông tin, không lỗi bố cục | `Done` | Commit `3751e38` |
| **S1-08** | EPIC-01 | **Sprint 1 Review & Retrospective** | Cả nhóm | Cuối T2 | Có biên bản họp, ghi nhận phản hồi Mentor & kế hoạch Sprint 2 | `Done` | Biên bản Sprint 1 |

---

### SPRINT 2 (Tuần 3–4): Phát triển Các Phân Hệ & Tích hợp MVP
| Key | Epic | Task / Story | Assignee | Hạn chót | Tiêu chí chấp nhận (AC) | Trạng thái | Commit / Minh chứng |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| **S2-01** | EPIC-02 | Tuần 3: Train model YOLOv8 trên `anh/data.yaml` & tính Precision/Recall/F1 | Hạnh | Giữa T3 | Xuất `best.pt`/`best.onnx`, ghi nhận bảng Precision, Recall, F1, độ trễ (ms) | `To Do` | Trọng số & bảng chỉ số |
| **S2-02** | EPIC-02 | Tuần 3: Hoàn thiện **Bộ não Phát hiện vi phạm** (sai biển số Anti-Theft, đỗ lệch) & MQTT Worker | Hạnh | Cuối T3 | `dich_vu_camera_mqtt.py` chụp ảnh khi có xe, đẩy JSON lên MQTT/API | `Done` | Commit `1b58784` |
| **S2-03** | EPIC-03 | Tuần 3: Lắp sa bàn & đấu nối linh kiện bổ sung (2 RC522, LCD 2 `0x26`, BH1750, MOSFET, 2 nút) | Thắng | Cuối T3 | Đọc được UID 2 đầu đọc RFID, BH1750 đo Lux, 2 LCD hiển thị độc lập | `To Do` | Ảnh sa bàn hoàn chỉnh |
| **S2-04** | EPIC-03 | Tuần 3: Lập trình Firmware `smart_parking_esp32s3.ino` & xử lý mất kết nối (`cau_noi_uart.py`) | Thắng | Cuối T3 | Điều khiển được barie, đèn, LCD; rớt Wi-Fi vẫn chạy qua USB-UART 115200 | `Done` | Commit `1b58784` |
| **S2-05** | EPIC-04 | Tuần 3–4: Hoàn thiện HMI (LCD 1602 Vào/Ra + chế độ Auto/Manual, mở khẩn cấp trên Web) | Thắng, Thơ | Giữa T4 | LCD báo chỗ trống/phí; Web chuyển được chế độ và mở/đóng barie | `Done` | Commit `1b58784` |
| **S2-06** | EPIC-05 | Tuần 3: Xây dựng Backend FastAPI + WebSocket (`ung_dung_chinh.py`) & tách quyền `/` vs `/member` | Thơ | Cuối T3 | API xử lý thông suốt TH1 (trừ ví), TH2 (tiền mặt), Anti-Theft (`403`) | `Done` | Commit `31b6af2` |
| **S2-07** | EPIC-06 | Tuần 3–4: Hoàn thiện Web Dashboard (Sơ đồ 4 ô, Mất thẻ, Khóa thẻ, Doanh thu, Cảnh báo) | Thơ | Giữa T4 | Đồng bộ real-time WebSocket, tra cứu ảnh mất thẻ, khóa thẻ từ xa | `Done` | Commit `1b9f7b1` |
| **S2-08** | EPIC-06 | Tuần 3–4: Hoàn thiện App Sinh viên & đóng gói Capacitor Android build `.apk` | Thơ | Giữa T4 | App không vào được Web Dashboard, build `app-debug.apk` thành công | `Done` | Commit `eaa01b5` |
| **S2-09** | EPIC-01 | Tuần 4: Tích hợp luồng MVP khép kín trên sa bàn (Cảm biến → AI → MySQL → Barie → Web/App) | Cả nhóm | Cuối T4 | Dữ liệu thật từ ESP32-S3 & Camera đồng bộ lên MySQL, Web và App APK | `To Do` | Video MVP chạy thật |
| **S2-10** | EPIC-01 | **Sprint 2 Review & Retrospective** | Cả nhóm | Cuối T4 | Biên bản Review MVP, danh sách lỗi cần tối ưu ở Sprint 3 | `To Do` | Biên bản Sprint 2 |

---

### SPRINT 3 (Tuần 5–6): Cải tiến, Kiểm thử `T01–T05` & Hoàn thiện
| Key | Epic | Task / Story | Assignee | Hạn chót | Tiêu chí chấp nhận (AC) | Trạng thái | Commit / Minh chứng |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| **S3-01** | EPIC-03 | Cải tiến 1: Dimming PWM đèn bãi xe (`0%` ngày, `30%` đêm vắng, `100%` có xe) & đo hiệu quả | Thắng | Giữa T5 | Bảng so sánh điện năng / độ sáng PWM trước & sau cải tiến | `Review` | `smart_parking_esp32s3.ino` |
| **S3-02** | EPIC-06 | Cải tiến 2: Khóa thẻ từ xa & Tra cứu ảnh mất thẻ trên Web/App | Thơ | Giữa T5 | Thẻ bị khóa quẹt cổng bị chặn (`403` + LCD `THE BI KHOA!`) | `Review` | Commit `07bd175` |
| **S3-03** | EPIC-02 | Tối ưu độ trễ AI, chống kẹt barie `E18-D80NK` & kiểm chứng phát hiện vi phạm đỗ lệch | Hạnh, Thắng | Cuối T5 | Độ trễ AI < 500ms/lượt; barie không đóng khi còn xe dưới cảm biến | `To Do` | Log đo độ trễ |
| **S3-04** | EPIC-07 | Chạy đủ 5 ca kiểm thử `T01–T05` (+ `TC01–TC08`) & lập Hồ sơ kiểm thử | Thơ | Giữa T6 | Điền đủ Mong đợi, Thực tế/Minh chứng, Đạt/Không đạt trong `TAI_LIEU_...md` | `In Progress` | `TAI_LIEU_CSDL_...md` |
| **S3-05** | EPIC-07 | Viết Báo cáo Word/PDF (Câu 1–6), làm Slide & quay Video demo thực tế trên sa bàn | Cả nhóm | Cuối T6 | Đủ bảng biểu, trích dẫn, ảnh ERD, sơ đồ kiến trúc, video rõ nét | `To Do` | Báo cáo, Slide, Video |
| **S3-06** | EPIC-07 | **Sprint 3 Review, Retrospective & Nghiệm thu nội bộ** | Cả nhóm | Cuối T6 | Biên bản Sprint 3 + xác nhận đủ 7 mục Danh mục bàn giao | `To Do` | Biên bản Sprint 3 |

---

### GIAI ĐOẠN KẾT THÚC (Cuối Tuần 6)
| Key | Epic | Task / Story | Assignee | Hạn chót | Tiêu chí chấp nhận (AC) | Trạng thái |
| :--- | :--- | :--- | :--- | :---: | :--- | :---: |
| **END-01** | EPIC-01 | Chốt mã nguồn nhánh `main` trên GitHub & kiểm tra 7 mục bàn giao | Thắng | Cuối T6 | Toàn bộ code AI, IoT, Web, App APK chạy ổn định trên `main` | `To Do` |
| **END-02** | EPIC-07 | Xuất hồ sơ Jira (Burndown Chart, danh sách Issue, Review) & nộp bài | Hạnh, Thơ | Cuối T6 | File PDF/CSV xuất từ Jira + Quyển báo cáo + Nhật ký tự học | `To Do` |
| **END-03** | EPIC-07 | Trình diễn mô hình vật lý & vấn đáp trước hội đồng thi | Cả nhóm | Ngày thi | Mỗi thành viên trả lời được phần code, thiết kế & đóng góp trên Jira | `To Do` |

---

## 4. Mẫu Nhật Ký Tự Học & Tự Đánh Giá Cá Nhân (Bắt buộc cho CLO4 — 2,0 điểm)
*(Mỗi bạn copy mẫu này điền vào cuối quyển báo cáo)*

| Thành viên | Kiến thức mới đã tự học | Nguồn học tập | Thử nghiệm & Kết quả | Tự đánh giá (%) |
| :--- | :--- | :--- | :--- | :---: |
| **Danh Thị Hồng Hạnh** | YOLOv8 object detection, EasyOCR biển số VN, MQTT | Docs Ultralytics, OpenCV | Gán nhãn 113 ảnh, viết pipeline AI nhận diện ô tô/xe tải | `...%` |
| **Nguyễn Thị Yến Thơ** | MySQL 8.0 Foreign Key, FastAPI WebSocket, Capacitor Android APK | FastAPI Docs, MySQL 8.0 Docs, Capacitor | Tạo DB 6 bảng + 6 FK, Web Dashboard, App APK, 5 ca `T01–T05` | `...%` |
| **Lê Quốc Thắng** | ESP32-S3 GPIO, SPI RC522, I2C LCD đa địa chỉ, Dimming PWM | Espressif Docs, Arduino | Đấu nối sa bàn, viết firmware `.ino` + cầu nối UART | `...%` |

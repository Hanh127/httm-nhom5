# Kiểm thử Sprint 2 trên mã nguồn hiện tại

Đã kiểm tra [backlog Jira](https://student-httm-nhom5.atlassian.net/jira/software/projects/SCRUM/boards/1/backlog). Sprint 2 từ 17/12 đến 24/12 có 40 việc từ SCRUM-43 đến SCRUM-82. Có 33 Done và 7 In Progress. SCRUM-105 thuộc Sprint 3. Cả bảy việc đang làm đều chưa có mô tả trên panel Jira tại thời điểm kiểm tra.

| Mã đang làm | Kết quả | Cần xác minh trước khi đóng |
|---|---|---|
| SCRUM-52 | Nguyên mẫu nhận biết xe vắt qua hai ô và cảnh báo khi khoảng cách bất thường | Thu ảnh sa bàn theo ma trận bên dưới |
| SCRUM-53 | Checklist sa bàn bốn ô, hai làn | Chụp toàn cảnh có đánh số ô và quay xe đi cả hai chiều |
| SCRUM-54 | Firmware hiện dùng một PN532 trên I²C, IRQ GPIO15 | Xác nhận nhóm giữ PN532 hay lắp hai RC522 theo Jira. Chụp module và UID từng đầu đọc |
| SCRUM-78 | Có test ảnh đầu vào, mất tín hiệu, hai kết quả OCR liên tiếp | Thử hai camera USB thật, quay lúc ngắt và kết nối lại |
| SCRUM-79 | Có kiểm thử HMI, API, MySQL riêng, bảo vệ trừ phí trùng và đồng bộ trạng thái ô | Quay lượt thật kèm kết quả Cam 1, Cam 2, UART, Web và app |
| SCRUM-80 | Firmware tùy chọn gửi trạng thái qua MQTT, backend đọc và hiển thị trên HMI. Đã thử broker cục bộ bằng thiết bị mô phỏng | Cấu hình mạng riêng, quay ESP32 thật và backend nhận dữ liệu, thử ngắt Wi-Fi |
| SCRUM-82 | Có đề cương review cuối tài liệu | Nhóm họp và ghi nhận quyết định, ngày, thành viên và phân công |

Các nhóm đã Done trên Jira gồm SCRUM-43–51 (AI), 55–67 (thiết bị và HMI), 68–77 (Web và app), 81 (MySQL). Chưa nghiệm thu lại toàn bộ thiết bị và giao diện. SCRUM-43 ghi YOLOv8, bản hiện tại chạy YOLO11n. SCRUM-48 cần kiểm tra lại độ chính xác OCR.

## SCRUM-52 · Phạm vi nghiên cứu

Nguyên mẫu giả định bốn vùng hình chữ nhật nằm ngang, được đánh số từ trái sang phải. Trên ảnh toàn cảnh, nếu hai ô liền nhau mỗi ô chứa ít nhất 25% diện tích khung xe và mỗi ô có diện tích ít nhất 60% khung xe, đánh dấu cả hai ô cảnh báo. Bỏ qua các vùng chồng nhau và khung quá lớn. Đây là ngưỡng ban đầu. Một ô báo khoảng cách bất thường chỉ là dấu hiệu cần kiểm tra. Chưa dùng kết quả này để xử phạt.

Thu tối thiểu các tình huống xe đúng ô, chắn hai ô, xe đi ngoài làn, hai xe đỗ cạnh nhau, bóng đổ và mất tín hiệu. Ghi nhãn từng ô và vạch bị lấn. So sánh cảnh báo đúng, sai và bỏ sót theo từng góc máy. Cần xem lại góc camera khi vạch không song song với biên vùng.

## SCRUM-80 · Cấu hình trên mạng thử nghiệm

- Cài requirements của backend. Đặt MQTT_BROKER, MQTT_PORT, MQTT_USER và MQTT_PASSWORD trong backend/.env theo broker của nhóm. Nếu chưa có MQTT_BROKER, backend bỏ qua kết nối.
- Sao chép firmware/hmi_servo/mqtt_local.h.example thành mqtt_local.h cùng thư mục và điền Wi-Fi, URI broker cùng tài khoản thiết bị. Tệp cục bộ đã được bỏ qua bởi Git. Mẫu dùng MQTT không mã hóa trên mạng thử nghiệm cô lập. Không đưa mật khẩu thật lên Jira. Khi không có tệp này, firmware chỉ dùng UART.
- Thiết bị gửi parking/hmi/telemetry mỗi hai giây. Kiểm tra GET /api/hmi/telemetry và nhãn MQTT trên HMI. Sau sáu giây thiếu gói, backend báo offline. Không có lệnh điều khiển barie qua MQTT.
- Chạy python backend/check_mqtt.py với amqtt và paho-mqtt 2.x trong môi trường test riêng. Broker chỉ lắng nghe 127.0.0.1 cổng 31883.

## Kết quả chạy

Tại thư mục gốc trong PowerShell. Backend test cần httpx, môi trường AI và quyền tạo schema MySQL cục bộ. Mỗi ca tạo schema ngẫu nhiên rồi dọn đúng schema đó. Không khởi động lifespan tạo dữ liệu mẫu.

~~~powershell
$env:PYTHONPATH="AI/smartpkc/src"
python -m unittest discover AI/smartpkc/tests
python backend/test_sprint2.py
node --test hmi/test_gate.cjs
python phan_cung_esp32/hmi_servo/tests/check_recognition.py
~~~

- Arduino CLI, esp32:esp32:esp32s3 3.3.11 biên dịch thành công cả bản UART mặc định (382.073 byte) và bản MQTT với thông số mẫu (1.059.328 byte). Có cảnh báo kiến trúc thư viện LiquidCrystal_I2C. Chưa nạp firmware, chưa kiểm tra màn hình thật.
- Broker loopback nhận gói mô phỏng, bỏ qua gói sai cấu trúc và báo offline sau 6 giây. HMI gửi trạng thái ô sang MySQL qua HTTP. MQTT hiện cung cấp thông tin cảm biến độc lập.
- SmartPKC đạt 26/26. Backend và logic camera đạt 8/8. HMI mô phỏng đạt 8/8.
- Ảnh mẫu đạt 2/4. 03 và 04 không còn báo biển giả. 01 có vùng biển nhưng OCR không đọc đúng 59C2-73157. 02 dự đoán một khung xe, không khớp bốn nhãn. Phép đo khung toàn ảnh bao gồm xe ngoài ô, còn HMI lọc theo vùng ô. Cần đo riêng độ đúng từng ô với ảnh đã gán nhãn trạng thái.
- Theo kết quả lưu từ lần đánh giá trước tại AI/smartpkc/data/entry-training/evaluation-hmi-448.json trên 16 ảnh, Precision 81,27%, Recall 86,59%, F1 tính từ P và R khoảng 83,85%, mAP50 92,38%, suy luận 24,73 ms/ảnh. Đây là chỉ số phát hiện vùng xe và biển. OCR và độ trễ mở cổng cần đo riêng.

## Kịch bản quay nghiệm thu

1. Khởi động lại backend để áp dụng cột exit_token, tải lại HMI. Ghi hình UART, hai camera và đồng hồ. Hướng Cam 1 đúng cổng đang quét, bật Cam 2 AI Live và kiểm tra bốn vùng đỗ.
2. Quẹt thẻ khi không có xe, khi bãi đầy, sai biển, thẻ bị khóa và khi rút xe trước phản hồi. Xác nhận barie giữ đóng, ví không đổi. Chụp log sai biển.
3. Cho xe thành viên vào, quay cảm biến, NFC, hai ảnh khớp, phản hồi ESP32, LCD và số ô trên Web/App. Khi ra quay số dư trước/sau, phí và doanh thu. Không quay mật khẩu.
4. Thử thẻ khách, hủy thu tiền và quẹt lại. Chỉ xác nhận sau khi thu. Nếu mất toàn bộ phản hồi UART, kiểm tra xe và đối soát lượt đang chờ trước khi xử lý tiếp. Hệ thống chưa tự xác minh được trạng thái cơ khí khi mất phản hồi.
5. Thử lặp phản hồi cùng token, kiểm tra một giao dịch. Quay thêm ngắt Wi-Fi, bật tắt đèn theo lux, hai LCD, góc servo và kết nối lại UART.

## SCRUM-82 · Đề cương họp, chờ nhóm xác nhận

- Ngày, người tham dự, người ghi biên bản và liên kết video để trống đến khi họp.
- Demo lượt thành viên, khách tiền mặt, sai biển và mất kết nối. Đối chiếu 33 mục Done với minh chứng, đặc biệt SCRUM-43, 48 và 54.
- Ưu tiên đề xuất cho Sprint 3 gồm sửa hai ảnh thất bại, hiệu chỉnh hai camera trên sa bàn, xác nhận cấu hình đầu đọc, thử MQTT thật và đối soát lượt mất phản hồi UART. Sau đó dùng dữ liệu đỗ lệch cho SCRUM-105.
- Chốt từng việc với người nhận, thời hạn và điều kiện nghiệm thu. Ghi quyết định thực tế vào Jira sau họp.

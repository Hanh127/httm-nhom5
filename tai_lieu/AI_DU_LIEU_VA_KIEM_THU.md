# Dữ liệu ảnh và kiểm thử nhận diện của Nhóm 5

## Phân loại bốn ảnh HMI

| Ảnh | Nội dung | Nhãn tham chiếu |
| --- | --- | --- |
| [1. Cổng vào](../phan_cung_esp32/hmi_servo/tests/fixtures/01-cong-vao.jpg) | Một xe mô hình có biển hai dòng. Khung AI đã được vẽ trên ảnh chụp màn hình. | Một `xe_hoi`, một `bien_so`. Biển in là `59-C2` và `731.57`, chuẩn hóa thành `59C2-73157`. |
| [2. Toàn cảnh](../phan_cung_esp32/hmi_servo/tests/fixtures/02-toan-canh.jpg) | Khung hình camera bãi có bốn vùng đỗ và bốn xe nhìn thấy được, kể cả xe bị cắt ở mép. | Bốn khung `xe`. Ca này đánh giá vị trí xe. Vùng đỗ được lấy xấp xỉ theo các khung hiển thị. |
| [3. Chọn tệp](../phan_cung_esp32/hmi_servo/tests/fixtures/03-chon-tep.jpg) | Giao diện chọn ảnh, đang hiện “Không có tệp nào được chọn”. | Không có xe hoặc biển số vật lý. Dùng làm ca âm tính cho nhận diện ảnh. |
| [4. Kết quả](../phan_cung_esp32/hmi_servo/tests/fixtures/04-ket-qua.jpg) | Giao diện hiện biển `59C2-03157`, OCR gốc `59-C2 031.57` và số ô có xe/trống là 2/4. | Không có xe hoặc biển số vật lý. Chuỗi trên giao diện lệch với biển in ở ảnh 1. Chưa xác định được hai ảnh có cùng lượt nhận diện. |

Các khung tham chiếu được gán bằng mắt theo vật thể nhìn thấy. [Tệp nhãn](../phan_cung_esp32/hmi_servo/tests/fixtures/annotations.json) dùng tọa độ pixel `[trái, trên, phải, dưới]` trên ảnh gốc. Bốn ảnh chụp màn hình được lưu cùng ca kiểm thử HMI.

## Phân loại và gán nhãn kho ảnh

Kho [`anh/`](../anh) có 113 ảnh JPG. Tệp [`data.yaml`](../anh/data.yaml) khai báo lớp YOLO `0 xe_hoi`, `1 xe_tai` và `2 bien_so`. Mỗi dòng nhãn lưu mã lớp và tâm, chiều rộng, chiều cao của khung theo tỷ lệ của ảnh. Một ảnh có thể có nhiều lớp. [Định dạng dữ liệu YOLO](https://docs.ultralytics.com/datasets/detect/)

| Nhãn | Số ảnh có lớp trong nhãn gốc | Số ảnh có lớp sau khi áp dụng bản rà cục bộ |
| --- | ---: | ---: |
| `xe_hoi` | 97 | 91 |
| `xe_tai` | 14 | 30 |
| `bien_so` | 103 | 95 |
| Không có khung | 2 | 0 |

Ảnh chụp dữ liệu tại workspace có 86 tệp nhãn hiệu chỉnh cục bộ. Trạng thái rà soát ghi 110 ảnh đã xác nhận và 3 ảnh cần sửa. Trên trang [Rà nhãn ảnh](http://127.0.0.1:8000/labels), chọn **Lớp trong ảnh** để lọc theo nhãn đã lưu. Có thể kết hợp với trạng thái rà soát. Tên lớp và số ảnh theo lớp được cập nhật sau khi lưu nhãn.

`anh/data.yaml` trỏ tới đường dẫn tuyệt đối của máy cũ và dùng cùng một thư mục cho `train` và `val`. Kiểm tra SHA-256 tìm thấy một cặp ảnh trùng byte. Khi cần đánh giá tổng quát, tạo tập riêng theo lần chụp hoặc cùng xe để các ảnh gần trùng nằm cùng một tập. Dùng precision, recall và mAP cho khung phát hiện, tỷ lệ khớp đầy đủ các ký tự cho OCR và độ trễ cho luồng xử lý. [Chỉ số đánh giá YOLO](https://docs.ultralytics.com/guides/yolo-performance-metrics/)

## Mô hình và OCR

| Thành phần | Cách dùng trong mã nguồn |
| --- | --- |
| YOLO11n cổng vào | HMI ưu tiên trọng số cục bộ `yolo11n-entry.pt` để dự đoán khung ô tô, xe tải và biển số. YOLO tổng quát dự phòng khi thiếu xe. |
| YOLOv9-t ONNX | Tìm khung biển số khi detector cổng vào bỏ sót. HMI dùng chung bộ đọc định dạng xuất ONNX với SmartPKC, gồm căn ảnh vuông và đổi tọa độ về ảnh ban đầu. |
| EasyOCR trong HMI | Tăng kích thước và độ tương phản vùng biển, giới hạn bảng ký tự, ghép dòng và chuẩn hóa biển số. |
| PP-OCRv5 trong SmartPKC | Tách dòng và đọc ký tự Latin. Trên một phần cắt của ảnh 1, dự đoán từng dòng là `59-C2` và `731.57`. Kết quả chưa được SmartPKC xác nhận vì dòng dưới đạt 91,74%, dưới ngưỡng 92%. |

Tài liệu tham khảo cho các thành phần nhận diện. [Ultralytics YOLO11](https://docs.ultralytics.com/models/yolo11) · [EasyOCR API](https://www.jaided.ai/easyocr/documentation/) · [PaddleOCR PP-OCRv5](https://www.paddleocr.ai/v3.1.1/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5.html)

## Kết quả chạy lại

Thử trên CPU với trọng số đang có tại workspace. So khớp một khung dự đoán với tối đa một khung gán tay bằng IoU từ 0,5 trở lên. Ca cổng vào thử cả ảnh chụp màn hình đầy đủ và riêng vùng camera. Ca toàn cảnh chạy luồng Cam 2. Hai ảnh giao diện chạy nhận diện ảnh để kiểm tra báo nhầm.

| Ca | Kết quả |
| --- | --- |
| Ảnh 1, toàn bộ | Đúng ô tô và vị trí biển. IoU lần lượt 0,707 và 0,617. OCR thô `590 JJLS` và không có biển hợp lệ. |
| Ảnh 1, vùng camera | Đúng vị trí biển với IoU 0,812. Bỏ sót xe. OCR thô `590 FI` và không có biển hợp lệ. |
| Ảnh 2, vùng camera | Trả bốn khung, trong đó ba khung khớp với nhãn tham chiếu. Mô hình trả trạng thái dự đoán ô 2 và ô 3 có xe theo vùng xấp xỉ từ ảnh. |
| Ảnh 3 | Không báo xe hay biển hợp lệ. Detector nhầm nút chọn tệp với khung biển và EasyOCR trả `CHTEP`. |
| Ảnh 4 | Không báo xe hoặc biển số. |

API tải ảnh HMI trả HTTP 200 cho cả bốn ảnh sau khi sửa bộ đọc ONNX dự phòng. Kết quả trên ảnh chụp màn hình đánh giá các ca cụ thể. Độ chính xác ở camera trực tiếp, các biển khác và các điều kiện ánh sáng khác còn cần ảnh gốc độc lập.

Từ thư mục repo, dùng môi trường có thư viện trong [`nhan_dien_ai/thu_vien_ai.txt`](../nhan_dien_ai/thu_vien_ai.txt) và FastAPI. Đặt các trọng số `yolo11n-entry.pt`, `yolo11n.pt` và `plate-yolov9t.onnx` trong `smartpkc/data/models/` để chạy cùng cấu hình. Xem phần cài mô hình dự phòng trong [SmartPKC README](../smartpkc/README.md).

```powershell
$env:PYTHONIOENCODING = 'utf-8'
& .\smartpkc\.venv\Scripts\python.exe .\phan_cung_esp32\hmi_servo\tests\check_recognition.py
```

Tập lệnh in báo cáo JSON. Có thể lưu báo cáo bằng `--report <đường-dẫn>`. Mã thoát 1 cho biết còn ca chưa đạt.

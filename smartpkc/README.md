# SmartPKC · Bãi đỗ xe thông minh

ESP32-S3 điều khiển hai thanh chắn theo lượt xe và đọc HC-SR04 của bốn ô đỗ. Laptop xử lý nhận diện ở cổng vào, hiển thị camera toàn cảnh và lưu phiên gửi bằng SQLite. Bảo vệ theo dõi lượt xe và xác nhận thanh toán mô phỏng trên web quản trị. App điện thoại hiển thị trạng thái các ô.

## Chạy demo trên Windows

Chạy trong PowerShell từ thư mục gốc của repo.

```powershell
Set-Location .\smartpkc
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\run.ps1 -Config config.example.json
```

| Giao diện | Địa chỉ mặc định |
| --- | --- |
| Web quản trị | `http://127.0.0.1:8000/web` |
| App người gửi xe | `http://127.0.0.1:8000/app/` |

1. Ở cổng vào, chọn **Xe đến** để mô phỏng kết quả nhận diện xe và biển số `59-X3 123.45`. Chọn **Xe đã qua** để ghi phiên gửi.
2. Ở cổng ra, chọn **Xe đến** cho cùng biển. Chọn **Xác nhận thanh toán mô phỏng** rồi **Xe đã qua** để đóng phiên.
3. Thử lấp đầy bãi bằng bốn biển khác nhau. Xe tiếp theo chờ cho đến khi một phiên được đóng sau khi xe qua cổng ra.

Mô phỏng lấy số ô đã chiếm từ các phiên gửi mở. Dữ liệu mô phỏng nằm trong `data/demo.db`. Chế độ phần cứng ghi vào `data/parking.db` và lấy số ô còn trống từ ESP32.

## Kết nối mô hình thật

1. Mở `firmware/smartpkc/smartpkc.ino` bằng Arduino IDE. Chọn đúng bo ESP32-S3 và cài **Adafruit NeoPixel** cùng **LiquidCrystal I2C**. Chọn `MO_HINH` ở đầu sketch theo cách đấu ô 1.
2. Nạp firmware. Kết nối Wi-Fi `BAI_XE_ESP32S3` để mở `http://192.168.4.1/caidat`. Trang dùng lại góc đã lưu trong flash. Nếu cần chỉnh, lưu thông số, thử hai góc khi làn trống rồi bấm **Về tự động**. Với servo 360°, nhập thời gian quay 90° theo từng chiều và đặt thanh chắn tại góc đóng trước khi lưu. Đóng Serial Monitor để ứng dụng dùng cổng COM.
3. Cài Tesseract OCR với dữ liệu tiếng Anh. Tạo cấu hình bằng `Copy-Item .\config.example.json .\config.json`, đặt `mode` thành `live`, điền cổng COM và đường dẫn `tesseract.exe` nếu chương trình chưa có trong PATH.
4. Đặt camera cổng vào ở mục đầu với `role: "entry"` và camera toàn cảnh ở mục sau với `role: "overview"`. `source` là chỉ số camera USB hoặc URL RTSP. `roi` cho camera đọc biển là `[x, y, rộng, cao]`, tính theo tỷ lệ khung hình từ góc trên trái. Canh biển tại vạch dừng chiếm phần lớn ROI, ngắm phía đuôi nếu demo xe máy. Có thể dùng `role: "exit"` cho mục thứ hai nếu đổi sang camera đọc biển ở cổng ra.
5. Chạy lại `run.ps1` và mở web quản trị trên laptop. Cho mỗi xe dừng tại vạch tới khi thanh chắn mở hết. Nếu camera cổng vào chưa xác nhận được, cho xe rời vùng E18 rồi thử lại. Ở cổng ra, chọn hoặc nhập biển của phiên gửi đang mở và xác nhận thanh toán mô phỏng.

Số phiên gửi đang mở là giới hạn sức chứa tại cổng. HC-SR04 vẫn đo khoảng cách và cập nhật LED, LCD. Web ưu tiên trạng thái từ camera toàn cảnh khi có kết quả mới và dùng dữ liệu HC-SR04 khi camera mất tín hiệu. Số ô trống trên web có thể khác số phiên khi xe đang di chuyển trong bãi.

Camera toàn cảnh nhận diện ô nào có xe trong bố cục `slot_zones`, kể cả khi `serial_port` là `null`. Điền bốn vùng theo thứ tự ô 1–4, mỗi vùng gồm bốn điểm `[x, y]` theo thứ tự quanh viền và chuẩn hóa từ 0 đến 1 trên khung hình hiển thị. Hiệu chỉnh lại các vùng nếu đổi góc đặt camera. Phần ghép biển số từ camera cổng vào với từng xe trong bãi vẫn đang chờ triển khai.

Mở `http://127.0.0.1:8000/diagnostics` để thử lõi tại laptop. Trang này hiển thị khung hình, độ phân giải, FPS nguồn, tuổi khung hình, khoảng cách 4 ô và trạng thái hai cổng. Camera ở chế độ tự động tự hiển thị kết quả OCR khi xe tới. Nút **Thử đọc biển** dành cho camera đọc biển chưa bật chế độ tự động. Các chỉ số cảm biến cần bản tin Serial từ ESP32. Khi thay đổi thứ tự cắm camera USB, kiểm tra lại chỉ số `source` trong cấu hình.

### Phát hiện xe và biển số tự động

Trong thư mục `smartpkc`, cài `requirements-vision.txt` và tải hai trọng số:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-vision.txt
New-Item -ItemType Directory -Path .\data\models -Force | Out-Null
Invoke-WebRequest -UseBasicParsing "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt" -OutFile .\data\models\yolo11n.pt
Invoke-WebRequest -UseBasicParsing "https://github.com/ankandrew/open-image-models/releases/download/assets/yolo-v9-t-640-license-plates-end2end.onnx" -OutFile .\data\models\plate-yolov9t.onnx
```

Đặt `"automatic": true` cho camera cổng vào khi chạy `live` với Serial. Để căn camera riêng, đặt `serial_port` thành `null`. USB cổng vào mặc định yêu cầu 1920 × 1080. Có thể đặt `"resolution": [1280, 720]` hoặc `null` để dùng mặc định thiết bị. Trang chẩn đoán báo độ phân giải camera thực nhận. Khung vàng đánh dấu vùng dừng, khung xanh dương đánh dấu xe, khung xanh lá đánh dấu biển.

Camera có thể hiển thị nhận diện khi thấy đối tượng tại vạch dừng. Để cho xe vào, laptop chờ lượt từ E18 và đọc lại trên ảnh mới của lượt đó. Cần ít nhất hai khung hình cho cùng một biển nằm trong vùng xe đã nhận diện. ESP32 chỉ mở khi nhận đúng kết quả của lượt đang chờ và E18 vẫn thấy xe.

Có thể đặt `"detection_model": "data/models/yolo11n-entry.pt"` trong cấu hình camera cổng vào. Đường dẫn tính từ thư mục chứa tệp cấu hình. Model riêng nhận diện các lớp `xe_hoi`, `xe_tai` và `bien_so`. Cổng dùng model tổng quát khi model riêng bỏ sót xe hoặc biển. Camera cổng vào dùng PaddleOCR PP-OCRv5 để đọc từng dòng ký tự. Khi dùng model riêng, hai phần cắt có lề khác nhau phải cho cùng kết quả trên ít nhất một khung dùng để xác nhận.

Cài thư viện từ `requirements-vision.txt`. Tải `inference.json`, `inference.pdiparams` và `inference.yml` của từng model từ Hugging Face. Đặt các tệp dưới `data/models/paddleocr/PP-OCRv5_mobile_det/` và `data/models/paddleocr/latin_PP-OCRv5_mobile_rec/` tương ứng. Ứng dụng đọc ảnh và chạy OCR cục bộ. [Model tách dòng](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det/tree/0d63e78e2b680928f6b1747d76a08db6e645efb7) · [Model đọc ký tự Latin](https://huggingface.co/PaddlePaddle/latin_PP-OCRv5_mobile_rec/tree/ab2cd5cc5fa6309be2e5acdfe66eca2c2c127d57)

### Camera trực tiếp và CUDA

SmartPKC lấy khung hình và mã hóa luồng MJPEG cho web trên các luồng riêng. Luồng nhận diện lấy khung mới nhất. Trang chẩn đoán hiển thị FPS thực của camera và FPS xử lý nhận diện. Đặt `capture_fps` cho camera USB có `resolution` để yêu cầu tốc độ từ driver. Có thể đặt `"zoom": 1.25` cho camera cổng vào để phóng khung quanh vùng dừng. Ảnh xem và bộ nhận diện dùng cùng khung đã cắt.

Đặt `"inference_device": "cuda:0"` ở camera cổng vào để chạy YOLO, PaddleOCR và các model dự phòng trên GPU. CUDA cần PyTorch có CUDA, ONNX Runtime GPU và trọng số PP-OCRv5 ONNX. Nếu model không nạp được vào CUDA, ứng dụng báo lỗi nhận diện. Luồng hình camera tiếp tục chạy.

```powershell
python -m venv --system-site-packages data/training-gpu
& .\data\training-gpu\Scripts\python.exe -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu126
& .\.venv\Scripts\python.exe -m pip install --target data/live-cuda-packages onnxruntime-gpu==1.23.2 onnx==1.17.0 huggingface_hub
$env:PYTHONPATH = "src;data/live-cuda-packages"
& .\.venv\Scripts\python.exe -m smartpkc.fetch_cuda_models
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

Script dùng hai bản ONNX được xuất từ đúng các phiên bản trọng số PaddlePaddle ở trên. Ảnh camera được xử lý cục bộ. [Nguồn ONNX](https://huggingface.co/nakamura196/ppocrv5-mobile-web-onnx/tree/dc7e2271c00d961a4c0a38dcebe23beb735ba33e) · [Tài liệu CUDA của ONNX Runtime](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)

Đặt `dataset_dir` theo đường dẫn tương đối từ tệp cấu hình hoặc dùng đường dẫn tuyệt đối. Mở [Rà nhãn ảnh](http://127.0.0.1:8000/labels) để xem khung YOLO từ tệp `.txt` cạnh ảnh hoặc trong thư mục `labels`. Bộ lọc **Lớp trong ảnh** đếm số ảnh có từng lớp và có thể dùng cùng bộ lọc trạng thái rà soát. Tên lớp lấy từ `data.yaml`. **Tự đánh nhãn** gợi ý khung ô tô, xe tải và biển số từ mô hình cục bộ. Chọn **Dùng** ở từng gợi ý, hoặc kéo trên ảnh để vẽ khung, rồi **Lưu nhãn**. Bản chỉnh YOLO nằm trong `data/dataset-labels/` và được ưu tiên hiển thị trên trang. Dùng **Xem nhãn gốc** để so sánh. Kết quả rà soát lưu ở `data/dataset-review.json`.

| Phần cứng | Đấu chân |
| --- | --- |
| HC-SR04 ô 1 | TRIG/ECHO `4/5` ở mô hình 1 hoặc `38/10` ở mô hình 2 |
| HC-SR04 ô 2–4 | TRIG/ECHO `6/7`, `1/2`, `47/21` |
| WS2812B ô 1–4 | `11`, `12`, `13`, `14` |
| LCD I²C | SDA `8`, SCL `9` |
| Cổng vào | E18 `17`, servo `18` |
| Cổng ra | E18 `40`, servo `39` |

Trên mô hình, dùng bề mặt phản xạ để HC-SR04 đọc được khoảng cách cả khi ô trống. Kiểm tra chia áp chân ECHO trước khi nối vào ESP32. Với một E18 mỗi làn, firmware ghi nhận xe qua khi E18 hết phát hiện sau lúc servo đến vị trí mở. Buổi demo cần đi từng xe một. Bãi thật cần thêm cảm biến xác nhận xe qua và chống kẹp độc lập.

## App điện thoại trong mạng nội bộ

Cho laptop và điện thoại vào cùng mạng, chạy `powershell -ExecutionPolicy Bypass -File .\run.ps1 -ListenAddress 0.0.0.0`. Trên điện thoại mở `http://<IP-laptop>:8000/app/`. Web quản trị vẫn mở bằng địa chỉ loopback của laptop.

Để trình duyệt cài app PWA trên điện thoại, chạy dịch vụ với HTTPS và chứng chỉ mà điện thoại tin cậy. Truyền `-Cert <certificate.pem> -Key <private-key.pem>` khi khởi động, rồi mở địa chỉ HTTPS khớp với chứng chỉ. Chọn **Cài ứng dụng** trên trình duyệt hỗ trợ hoặc **Thêm vào màn hình chính** trong menu chia sẻ Safari. App vẫn dùng được dưới dạng trang web qua HTTP trong LAN. Khi mất kết nối, app hiển thị trạng thái chưa rõ.

## Mã nguồn và kiểm thử

| Đường dẫn | Vai trò |
| --- | --- |
| `firmware/smartpkc/` | Firmware ESP32-S3 và trang hiệu chỉnh hai cổng |
| `src/smartpkc/vision.py` | Crop ROI, xử lý ảnh, OCR và bỏ phiếu qua nhiều khung hình |
| `src/smartpkc/transport.py` | Kết nối và đọc giao thức Serial 115200 |
| `src/smartpkc/parking.py` | Xác thực, xử lý lượt xe, phiên gửi và SQLite |
| `src/smartpkc/static/` | Web quản trị và app PWA |
| `tests/test_flow.py` | Luồng demo, giới hạn quyền và giả lập firmware/camera |

| Tín hiệu Serial 115200 | Điều kiện sử dụng |
| --- | --- |
| `ARRIVE,<cổng>,<mã_lượt>` | E18 đã ổn định tại làn vào (`0`) hoặc làn ra (`1`) |
| `ENTRY_OK,<mã_lượt>,<biển>` | Camera xác nhận xe và biển, bãi còn sức chứa theo phiên gửi |
| `PAYMENT_OK,<mã_lượt>,<biển>` | Web ghi nhận thanh toán mô phỏng cho lượt ra và phiên đang mở |
| `ACK` hoặc `REJECT` | ESP32 trả lời lệnh xác nhận có đúng lượt và điều kiện cổng hay không |
| `PASS` hoặc `CANCEL` | ESP32 ghi nhận lượt qua hoặc xe rời vạch trước khi đủ điều kiện |
| `ST,{...}` | Đồng bộ định kỳ trạng thái các ô, hai cổng và kết quả lượt gần nhất |

Sau khi thanh chắn tới góc mở và E18 hết phát hiện, ESP32 phát `PASS` để laptop tạo hoặc đóng phiên gửi. Firmware đợi E18 trống trước khi đóng và nâng lại thanh chắn nếu phát hiện vật cản trong lúc đang đóng. Firmware và ứng dụng laptop cần cập nhật cùng lúc vì hai lệnh xác nhận đã thay đổi.

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Khi thử ngoài trời, đo tỷ lệ đọc đúng cả biển và thời gian từ lúc E18 phát hiện xe tới lúc xác thực. Ghi riêng kết quả của từng camera với biển một dòng, biển hai dòng, nắng ngược và thiếu sáng. Bộ lọc OCR hiện ưu tiên mẫu biển dân sự phổ biến dùng cho mô hình.

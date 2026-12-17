# httm-nhom5

Dự án Hệ thống thông minh - Nhóm 5 (Bãi đỗ xe thông minh).

## Cấu trúc thư mục

- **`backend/`**: Backend FastAPI dùng chung + CSDL MySQL 8.0 (`app.py`, `database.py`, `schema.sql`)
- **`quan_tri/`**: Trang web quản trị cho ông chủ xem giám sát (Doanh thu, biểu đồ, lịch sử lượt xe)
- **`app_khach_hang/`**: App Mobile Expo (React Native) dành cho khách hàng (Xem chỗ trống, nạp ví, khóa thẻ, lịch sử)
- **`hmi/`**: Trang HMI điều khiển phần cứng qua UART & Camera (`hmi_servo.html`)
- **`firmware/`**: Mã nguồn ESP32-S3 ([hmi_servo.ino](firmware/hmi_servo/hmi_servo.ino))
- **`AI/`**: Toàn bộ mã nguồn AI & nhận diện (`nhan_dien_ai/`, `smartpkc/`, `yolov8n.pt`)
- **`tai_lieu/`**: Đề thi, hồ sơ thiết kế, sơ đồ chân đấu nối, hướng dẫn nạp code và hình ảnh

---

## 1. Chạy Backend dùng chung (MySQL) & Web Quản trị

### Cấu hình MySQL (chỉ làm lần đầu)
1. Đảm bảo dịch vụ **MySQL 8.0** đang chạy.
2. Tạo file `backend\.env` từ mẫu `backend\.env.example` và điền mật khẩu `MYSQL_PASSWORD`:
   ```powershell
   Copy-Item .\backend\.env.example .\backend\.env
   ```
3. Cài thư viện (nếu chưa cài):
   ```powershell
   pip install -r .\backend\requirements.txt
   ```

### Lệnh chạy
```powershell
Set-Location .\backend
python app.py
```
Khi chạy, backend tự động tạo database `smart_parking` (6 bảng) và dữ liệu mẫu nếu chưa có.
- **Trang Quản trị (Ông chủ xem):** `http://127.0.0.1:8000/quan-tri`
- **Trang HMI (Điều khiển UART & Camera):** `http://127.0.0.1:8000/hmi` *(hoặc mở qua server riêng ở `hmi/`)*

---

## 2. Chạy App Mobile Khách hàng (`app_khach_hang`)

### Cài thư viện lần đầu hoặc sau khi đổi SDK
```powershell
Set-Location .\app_khach_hang
npm install
```

### Lệnh chạy
- **Cách 1 — Chạy qua script (khuyến nghị, hỗ trợ cả đường dẫn có dấu tiếng Việt):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\app_khach_hang\run_expo.ps1
  ```
  *(Có thể truyền thêm cờ cho Expo, ví dụ: `-c` để xóa cache, `--tunnel` khi khác mạng/chặn LAN, `--web`, `--android`.)*
- **Cách 2 — Chạy trực tiếp bằng npm/npx (từ trong thư mục `app_khach_hang`):**
  ```powershell
  Set-Location .\app_khach_hang
  npx expo start        # hoặc: npm start
  ```
  Các lệnh nhanh khác trong `package.json`: `npm run android`, `npm run ios`, `npm run web`.

- Dùng **Expo Go hỗ trợ Expo SDK 58**. Kết nối điện thoại và laptop cùng Wi-Fi rồi quét mã QR mới trong terminal.
- Nếu cần nhập địa chỉ máy chủ thủ công, mở **Cấu hình máy chủ** ở màn hình đăng nhập và nhập `http://<IP-LAN-laptop>:8000` hoặc `http://10.0.2.2:8000` trên Android Emulator.

---

## 3. Chạy AI nhận diện biển số (`AI/nhan_dien_ai`)

```powershell
pip install -r .\AI\nhan_dien_ai\thu_vien_ai.txt
Set-Location .\AI\nhan_dien_ai
python chay_thu_ai.py --camera 0
```

---

## 4. Chạy bản `AI/smartpkc`

```powershell
# Cài lần đầu
Set-Location .\AI\smartpkc
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Chạy demo từ thư mục gốc của repo
powershell -ExecutionPolicy Bypass -File .\AI\smartpkc\run.ps1 -Config config.example.json
```

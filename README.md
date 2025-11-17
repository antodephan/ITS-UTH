# 🚦 Traffic Violation Detection (Flask App)

Ứng dụng web phát hiện phương tiện **vượt đèn đỏ** bằng cách xử lý video. Hệ thống sử dụng **OpenCV + Tesseract OCR** để nhận diện biển số xe và quản lý dữ liệu vi phạm thông qua **SQLite**.

## 📌 Tính năng chính

- Phát hiện trạng thái đèn giao thông (đỏ, vàng, xanh).
- Nhận diện biển số xe bằng Tesseract OCR.
- Phát hiện phương tiện vượt vạch dừng khi đèn đỏ.
- Tự động lưu ảnh vi phạm kèm thời gian và độ nét.
- Quản lý dữ liệu vi phạm (insert, view, delete) bằng SQLite.
- Giao diện web hiển thị video stream, danh sách vi phạm.
- Chức năng **Admin** (đăng nhập, xem, xóa vi phạm).

## 🛠 Công nghệ sử dụng

- [Python 3.9+](https://www.python.org/)
- [Flask](https://flask.palletsprojects.com/)
- [OpenCV](https://opencv.org/)
- [Tesseract OCR](https://github.com/tesseract-ocr/tesseract)
- [SQLite3](https://www.sqlite.org/)

## ⚙️ Cài đặt & chạy ứng dụng

### 1. Clone project

1. Tạo môi trường ảo & cài đặt thư viện
   python -m venv venv
   venv\Scripts\activate # Windows
   source venv/bin/activate # Linux/Mac

pip install -r requirements.txt 2. Cài đặt Tesseract OCR
Tải và cài đặt Tesseract OCR.
Chỉnh sửa đường dẫn trong file app.py nếu cần:
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe" 3. Chuẩn bị cơ sở dữ liệu
Tạo database violations.db với bảng users và violations.
Ví dụ lệnh tạo bảng tối thiểu:
CREATE TABLE users (
id INTEGER PRIMARY KEY AUTOINCREMENT,
username TEXT UNIQUE NOT NULL,
password_hash TEXT NOT NULL,
role TEXT NOT NULL
);

CREATE TABLE violations (
id INTEGER PRIMARY KEY AUTOINCREMENT,
plate TEXT,
file_path TEXT,
time TEXT,
type TEXT,
sharpness REAL
); 4. Chạy ứng dụng
python app.py
Mặc định ứng dụng chạy tại: http://127.0.0.1:5000

👤 Tài khoản mặc định
Username: admin
Password: admin123
🚀 Mở rộng
Thêm trang quản lý video & log vi phạm.
Tích hợp gửi email khi có vi phạm.
Tích hợp API REST để lấy dữ liệu JSON.

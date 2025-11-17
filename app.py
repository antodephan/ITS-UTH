from flask import Flask, render_template, Response, request, jsonify, redirect, url_for, session, flash
from werkzeug.utils import secure_filename
import cv2
import hashlib
from functools import wraps
import pytesseract
from datetime import datetime
import sqlite3
import os
from db_utils import insert_violation, get_all_violations, delete_violation
import numpy as np
import base64
import time

# ================= CẤU HÌNH =================
# Khởi tạo ứng dụng Flask
app = Flask(__name__)
app.secret_key = 'traffic-violation-admin-2024'
app.config['UPLOAD_FOLDER'] = 'uploads'  
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)  
# Thư mục lưu trữ ảnh vi phạm
THU_MUC_VI_PHAM = 'violations'
os.makedirs(THU_MUC_VI_PHAM, exist_ok=True) 
# Đường dẫn tới Tesseract OCR cho việc nhận diện biển số xe
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
# Các hằng số cấu hình
CHIEU_RONG_VE_SIZE = 960  
SAI_SO_PIXEL = 20  
TY_LE_TU_DAU_XE = 0.8  
bg_subtractor = cv2.createBackgroundSubtractorMOG2(detectShadows=True)
vi_pham_da_chup = {}
bo_phat_hien_bien_so = cv2.CascadeClassifier("haarcascade_russian_plate_number.xml")
state = {
    "light_roi": None,          
    "stop_line_y": None,        
    "big_rect": None,           
    "running": False,           
    "video_path": None,         
    "he_so_scale": 1.0,         
    "chieu_cao_resize": 540,    
}

# ================= HÀM HỖ TRỢ =================
def xoa_anh_cu_trong_thu_muc():
    """Xóa tất cả ảnh trong thư mục violations để làm sạch trước khi xử lý video mới"""
    for file_name in os.listdir(THU_MUC_VI_PHAM):
        file_path = os.path.join(THU_MUC_VI_PHAM, file_name)
        try:
            if os.path.isfile(file_path):
                os.remove(file_path) 
        except Exception as e:
            print(f"Lỗi khi xóa {file_path}: {e}")

def trong_hinh_chu_nhat(diem, goc_trai_tren, goc_phai_duoi):
    # kiểm tra điểm có nằm trong hình chữ nhật không
    x, y = diem
    x1, y1 = goc_trai_tren
    x2, y2 = goc_phai_duoi
    return x1 <= x <= x2 and y1 <= y <= y2

def phat_hien_trang_thai_den(vung_roi):
    # phát hiện đèn giao thông (đỏ, xanh, vàng, hoặc không rõ)
    if vung_roi is None or vung_roi.size == 0:
        return "khongro"
    hsv = cv2.cvtColor(vung_roi, cv2.COLOR_BGR2HSV)
    # phạm vi màu
    low1, high1 = (0, 100, 100), (10, 255, 255)      # đỏ
    low2, high2 = (160, 100, 100), (179, 255, 255)   # đỏ
    low_g, high_g = (40, 50, 50), (90, 255, 255)     # xanh lá
    low_y, high_y = (15, 100, 100), (35, 255, 255)   # vàng
    # mask từng màu
    mask_do = cv2.inRange(hsv, low1, high1) | cv2.inRange(hsv, low2, high2)
    mask_xanh = cv2.inRange(hsv, low_g, high_g)
    mask_vang = cv2.inRange(hsv, low_y, high_y)
    # đếm số pixel
    p_do = cv2.countNonZero(mask_do)
    p_xanh = cv2.countNonZero(mask_xanh)
    p_vang = cv2.countNonZero(mask_vang)
    # xác định trạng thái
    if p_do > p_xanh and p_do > p_vang and p_do > 50:
        return "do"
    elif p_xanh > p_do and p_xanh > p_vang and p_xanh > 50:
        return "xanhla"
    elif p_vang > p_do and p_vang > p_xanh and p_vang > 50:
        return "vang"
    else:
        return "khongro"

def phat_hien_bien_so(anh_xe):
    # phát hiện và đọc biển số từ ảnh xe
    if anh_xe is None or anh_xe.size == 0:
        return "khongro", 0.0
    # chuyển sang grayscale + cân bằng sáng
    gray = cv2.cvtColor(anh_xe, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    # phát hiện biển số bằng Haar Cascade
    plates = bo_phat_hien_bien_so.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(50, 50)
    )
    for (px, py, pw, ph) in plates:
        anh_bien = anh_xe[py:py+ph, px:px+pw]
        g = cv2.cvtColor(anh_bien, cv2.COLOR_BGR2GRAY)
        g = cv2.bilateralFilter(g, 11, 17, 17)  # lọc nhiễu
        _, th = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)  # phân ngưỡng
        # đọc ký tự bằng Tesseract (chỉ cho phép chữ + số)
        cfg = "--oem 3 --psm 8 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        text = pytesseract.image_to_string(th, config=cfg)
        plate = ''.join(c for c in text.strip() if c.isalnum()).upper()
        if len(plate) >= 5:
            conf = min(1.0, len(plate) / 10)
            return plate, conf
    return "khongro", 0.0

def tinh_do_net(anh):
    # tính độ nét ảnh bằng Laplacian
    gray = cv2.cvtColor(anh, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var()
def da_duoc_chup(plate):
    # kiểm tra biển số đã có trong danh sách vi phạm chưa
    return any(plate == key[0] for key in vi_pham_da_chup.keys())

def luu_anh_vi_pham(khung_goc, hop_resized, he_so_scale, plate, tg):
    # lưu ảnh vi phạm + encode base64
    x1, y1, x2, y2 = hop_resized
    hop_goc = [int(x1 * he_so_scale), int(y1 * he_so_scale), int(x2 * he_so_scale), int(y2 * he_so_scale)]
    h, w = khung_goc.shape[:2]
    ox1, oy1, ox2, oy2 = max(0, hop_goc[0]), max(0, hop_goc[1]), min(w, hop_goc[2]), min(h, hop_goc[3])
    if ox2 > ox1 and oy2 > oy1:
        le = 50 
        ox1 = max(0, ox1 - le)
        oy1 = max(0, oy1 - le)
        ox2 = min(w, ox2 + le)
        oy2 = min(h, oy2 + le)
        crop = khung_goc[oy1:oy2, ox1:ox2]
        ten_file = f"{THU_MUC_VI_PHAM}/vehicle_{plate}_{tg}.jpg"
        cv2.imwrite(ten_file, crop)
        with open(ten_file, 'rb') as f:
            img_data = base64.b64encode(f.read()).decode('utf-8')
        return ten_file, img_data
    return None, None

def phat_hien_xe_di_chuyen(frame):
    # phát hiện xe di chuyển bằng bg subtraction + contour
    fg_mask = bg_subtractor.apply(frame)
    # lọc nhiễu (morphology)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel)
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel)
    # tìm contour
    contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    ds_xe = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area > 2000:  # bỏ object nhỏ
            x, y, w, h = cv2.boundingRect(contour)
            if 0.5 < w/h < 3 and w > 50 and h > 30:
                ds_xe.append([x, y, x+w, y+h])

    return ds_xe, fg_mask


# ================== LUỒNG VIDEO STREAM ==================
cap = None 
def gen_frames():
    # Tạo luồng video stream để hiển thị trên giao diện web
    global cap, bg_subtractor
    DEFAULT_FPS = 30 
    while True:
        if state["video_path"] is None or cap is None or not cap.isOpened():
            # Hiển thị khung hình rỗng nếu chưa có video
            frame_rz = np.zeros((state["chieu_cao_resize"], CHIEU_RONG_VE_SIZE, 3), dtype=np.uint8)
            cv2.putText(frame_rz, "Vui long tai video", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            ok, buf = cv2.imencode('.jpg', frame_rz)
            yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + buf.tobytes() + b'\r\n')
            continue

        if not state["running"]:
            # Hệ thống ở trạng thái dừng, chỉ vẽ overlay
            ret, fr = cap.read()
            if not ret:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, fr = cap.read()
            fr_rz = cv2.resize(fr, (CHIEU_RONG_VE_SIZE, state["chieu_cao_resize"]))
            draw_and_encode = draw_overlay_only(fr, fr_rz)
            yield draw_and_encode
            continue

        ret, frame = cap.read()
        if not ret:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0) 
            ret, frame = cap.read()
            if not ret:
                continue
        # Resize khung hình để xử lý nhanh hơn
        frame_rz = cv2.resize(frame, (CHIEU_RONG_VE_SIZE, state["chieu_cao_resize"]))
        den_roi = state["light_roi"]
        stop_y = state["stop_line_y"]
        big_rect = state["big_rect"]
        # Phát hiện trạng thái đèn giao thông
        trang_thai_den = "khongro"
        if den_roi is not None:
            x1, y1, x2, y2 = den_roi
            roi_img = frame_rz[y1:y2, x1:x2]
            trang_thai_den = phat_hien_trang_thai_den(roi_img)
            color_map = {"do": (0,0,255), "xanhla": (0,255,0), "vang": (0,255,255), "khongro": (200,200,200)}
            cv2.rectangle(frame_rz, (x1,y1), (x2,y2), color_map.get(trang_thai_den, (255,255,255)), 2)
        cv2.putText(frame_rz, f"Traffic Light: {trang_thai_den.upper()}", (20,40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255,255,255), 2)
        # Vẽ vạch dừng
        if stop_y is not None:
            cv2.line(frame_rz, (0, stop_y), (CHIEU_RONG_VE_SIZE, stop_y), (0,255,255), 2)
            cv2.line(frame_rz, (0, stop_y + SAI_SO_PIXEL), (CHIEU_RONG_VE_SIZE, stop_y + SAI_SO_PIXEL), (255,0,255), 1)
            cv2.putText(frame_rz, "Stop Line", (10, max(20, stop_y-10)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,255), 2)
        # Vẽ hình chữ nhật lớn
        if big_rect is not None:
            (bx1, by1), (bx2, by2) = big_rect
            cv2.rectangle(frame_rz, (bx1,by1), (bx2,by2), (255,0,0), 2)

        # Phát hiện xe di chuyển
        ds_xe, fg_mask = phat_hien_xe_di_chuyen(frame_rz)
        # Xử lý từng xe phát hiện được
        now = datetime.now()
        tg = now.strftime("%Y%m%d_%H%M%S")  # Thời gian đến giây
        for hop in ds_xe:
            x1, y1, x2, y2 = hop
            h_box = y2 - y1
            y_dau_xe = y1 + int(TY_LE_TU_DAU_XE * h_box)  # Vị trí đầu xe
            # Phát hiện biển số
            anh_xe = frame_rz[y1:y2, x1:x2]
            plate, _ = phat_hien_bien_so(anh_xe)
            # Kiểm tra vi phạm (đèn đỏ + vượt vạch dừng + trong vùng kiểm tra)
            co_vipham = False
            if (trang_thai_den == "do" and stop_y is not None and big_rect is not None):
                (bx1, by1), (bx2, by2) = big_rect
                if y_dau_xe > stop_y and trong_hinh_chu_nhat((int((x1+x2)/2), y_dau_xe), (bx1,by1), (bx2,by2)):
                    co_vipham = True
            # Vẽ thông tin xe
            cv2.circle(frame_rz, (int((x1+x2)/2), y_dau_xe), 5, (255,0,255), -1)
            cv2.putText(frame_rz, f"Plate: {plate}", (x1, max(15, y1-25)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,255,255), 1)
            if stop_y is not None:
                cv2.putText(frame_rz, f"ref:{y_dau_xe} stop:{stop_y}", (x1, max(10, y1-10)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255,0,255), 1) 
            # Xử lý vi phạm
            if co_vipham:
                tg_file = now.strftime("%Y%m%d_%H%M%S_%f")  # Thời gian với microsecond cho tên file
                ten, img_data = luu_anh_vi_pham(frame, hop, state["he_so_scale"], plate, tg_file)
                if ten:
                    do_net = tinh_do_net(cv2.imread(ten))
                    key = (plate, tg)  # Key là (biển số, thời gian đến giây)
                    if key not in vi_pham_da_chup or do_net > vi_pham_da_chup[key]['do_net']:
                        # Xóa ảnh cũ nếu có
                        if key in vi_pham_da_chup:
                            try:
                                os.remove(vi_pham_da_chup[key]['ten_file'])
                            except:
                                pass
                        vi_pham_da_chup[key] = {
                            'ten_file': ten,
                            'do_net': do_net,
                            'nhan': 'vehicle',
                            'tg': tg
                        }
                        insert_violation(plate, ten, tg, 'vehicle', do_net)
                        cv2.putText(frame_rz, "VI PHAM!", (x1, min(y2+30, frame_rz.shape[0]-10)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0,0,255), 2)
                        cv2.rectangle(frame_rz, (x1,y1), (x2,y2), (0,0,255), 3)
                    else:
                        try:
                            os.remove(ten)
                        except:
                            pass
            else:
                cv2.rectangle(frame_rz, (x1,y1), (x2,y2), (0,255,0), 2)
                cv2.putText(frame_rz, "Vehicle", (x1, max(0, y1-40)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,255,0), 2)
                if da_duoc_chup(plate):
                    cv2.putText(frame_rz, "CAPTURED", (x1, min(y2+15, frame_rz.shape[0]-10)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,165,0), 2)

        # Hiển thị thông tin trạng thái trên khung hình
        cv2.putText(frame_rz, f"Vehicles: {len(ds_xe)}", (20,80), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255,255,255), 2)
        cv2.putText(frame_rz, f"Captured: {len(vi_pham_da_chup)}", (20,110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255,255,255), 2)
        cv2.putText(frame_rz, f"Time: {now.strftime('%H:%M:%S')}", (20,140), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255,255,255), 2)
        # Mã hóa khung hình thành JPEG
        ok, buf = cv2.imencode('.jpg', frame_rz)
        if not ok:
            continue
        frame_bytes = buf.tobytes()
        yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        
        delay = 1.0 / DEFAULT_FPS
        time.sleep(max(0, delay))

def draw_overlay_only(frame, frame_rz):
    # vẽ ROI đèn, vạch dừng, vùng kiểm tra (không xử lý vi phạm)
    den_roi = state["light_roi"]
    stop_y = state["stop_line_y"]
    big_rect = state["big_rect"]
    if den_roi is not None:
        x1, y1, x2, y2 = den_roi
        cv2.rectangle(frame_rz, (x1, y1), (x2, y2), (200, 200, 200), 2)
    if stop_y is not None:
        cv2.line(frame_rz, (0, stop_y), (CHIEU_RONG_VE_SIZE, stop_y), (0, 255, 255), 2)

    if big_rect is not None:
        (bx1, by1), (bx2, by2) = big_rect
        cv2.rectangle(frame_rz, (bx1, by1), (bx2, by2), (255, 0, 0), 2)
    ok, buf = cv2.imencode('.jpg', frame_rz)
    frame_bytes = buf.tobytes()
    return (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

def verify_user(username, password):
    # xác thực user (check username + password hash trong DB)
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect("violations.db")
    c = conn.cursor()
    c.execute(
        "SELECT id, username, role FROM users WHERE username = ? AND password_hash = ?",
        (username, password_hash),
    )
    user = c.fetchone()
    conn.close()
    return user

def login_required(f):
    # decorator: yêu cầu đăng nhập trước khi truy cập
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ================== FLASK ROUTES ==================
@app.route('/')
def index():
    """Trang chính hiển thị giao diện video stream"""
    return render_template('index.html', width=CHIEU_RONG_VE_SIZE, height=state["chieu_cao_resize"])

@app.route('/video_feed')
def video_feed():
    """Cung cấp luồng video stream cho giao diện web"""
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/upload_video', methods=['POST'])
def upload_video():
    """Xử lý tải lên video và khởi tạo xử lý"""
    global cap, bg_subtractor
    if 'video' not in request.files:
        return jsonify({'error': 'No video file provided'}), 400
    file = request.files['video']
    if file.filename == '':
        return jsonify({'error': 'No video file selected'}), 400
    filename = secure_filename(file.filename)
    video_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(video_path)

    if cap is not None:
        cap.release()

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return jsonify({'error': 'Cannot open video'}), 400

    ret, frame0 = cap.read()
    if not ret:
        cap.release()
        return jsonify({'error': 'Cannot read first frame'}), 400
    h0, w0 = frame0.shape[:2]
    state["chieu_cao_resize"] = int(CHIEU_RONG_VE_SIZE * h0 / w0)
    state["he_so_scale"] = w0 / CHIEU_RONG_VE_SIZE
    state["video_path"] = video_path
    state["running"] = True
    vi_pham_da_chup.clear()
    xoa_anh_cu_trong_thu_muc()
    bg_subtractor = cv2.createBackgroundSubtractorMOG2(detectShadows=True)
    return jsonify({'ok': True, 'width': CHIEU_RONG_VE_SIZE, 'height': state["chieu_cao_resize"]})

@app.route('/delete_video', methods=['POST'])
def delete_video():
    """Xóa video đã tải lên và reset trạng thái"""
    global cap, bg_subtractor
    if state["video_path"] and os.path.exists(state["video_path"]):
        try:
            os.remove(state["video_path"])
        except:
            pass
    if cap is not None:
        cap.release()
        cap = None
    state["video_path"] = None
    state["running"] = False
    state["light_roi"] = None
    state["stop_line_y"] = None
    state["big_rect"] = None
    vi_pham_da_chup.clear()
    xoa_anh_cu_trong_thu_muc()
    bg_subtractor = cv2.createBackgroundSubtractorMOG2(detectShadows=True)
    return jsonify({'ok': True})

@app.route('/get_violations')
def get_violations():
    """Lấy danh sách các vi phạm đã chụp"""
    violations = []
    for (plate, tg), vp in vi_pham_da_chup.items():
        try:
            with open(vp['ten_file'], 'rb') as f:
                img_data = base64.b64encode(f.read()).decode('utf-8')
            violations.append({
                'plate': plate,
                'image': img_data,
                'time': vp['tg'],
                'type': vp['nhan']
            })
        except:
            continue
    return jsonify({'violations': violations})

@app.route('/set_light_roi', methods=['POST'])
def set_light_roi():
    """Thiết lập vùng ROI cho đèn giao thông"""
    data = request.json
    x1, y1, x2, y2 = data['x1'], data['y1'], data['x2'], data['y2']
    state["light_roi"] = (min(x1,x2), min(y1,y2), max(x1,x2), max(y1,y2))
    return jsonify(ok=True, light_roi=state["light_roi"])

@app.route('/set_stopline', methods=['POST'])
def set_stopline():
    """Thiết lập vạch dừng"""
    data = request.json
    y = int(data['y'])
    state["stop_line_y"] = y
    return jsonify(ok=True, stop_line_y=y)

@app.route('/set_bigrect', methods=['POST'])
def set_bigrect():
    """Thiết lập hình chữ nhật lớn để kiểm tra vi phạm"""
    data = request.json
    x1, y1, x2, y2 = data['x1'], data['y1'], data['x2'], data['y2']
    state["big_rect"] = ((min(x1,x2), min(y1,y2)), (max(x1,x2), max(y1,y2)))
    return jsonify(ok=True, big_rect=state["big_rect"])

@app.route('/toggle', methods=['POST'])
def toggle_run():
    """Bật/tắt trạng thái xử lý video"""
    state["running"] = not state["running"]
    return jsonify(running=state["running"])

@app.route('/clear', methods=['POST'])
def clear_all():
    """Xóa các thiết lập ROI, vạch dừng, và hình chữ nhật lớn"""
    state["light_roi"] = None
    state["stop_line_y"] = None
    state["big_rect"] = None
    return jsonify(ok=True)

@app.route('/status')
def get_status():
    """Lấy trạng thái hiện tại của hệ thống"""
    return jsonify(state)

@app.route('/sql_violations')
def sql_violations():
    """Lấy danh sách vi phạm từ cơ sở dữ liệu"""
    rows = get_all_violations()
    violations = []
    for plate, time, file_path, vtype in rows:
        try:
            with open(file_path, 'rb') as f:
                img_data = base64.b64encode(f.read()).decode('utf-8')
            violations.append({
                'plate': plate,
                'time': time,
                'type': vtype,
                'image': img_data
            })
        except:
            continue
    return jsonify({'violations': violations})

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Xử lý đăng nhập người dùng"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if not username or not password:
            flash('Vui lòng nhập đầy đủ thông tin', 'error')
            return render_template('login.html')
        
        user = verify_user(username, password)
        if user:
            session['user_id'] = user[0]
            session['username'] = user[1]
            session['role'] = user[2]
            return redirect(url_for('admin'))
        else:
            flash('Tên đăng nhập hoặc mật khẩu không đúng', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    """Xử lý đăng xuất người dùng"""
    session.clear()
    return redirect(url_for('login'))

@app.route('/admin')
@login_required
def admin():
    """Trang quản trị hiển thị danh sách vi phạm"""
    violations = []
    for (plate, tg), vp in vi_pham_da_chup.items():
        try:
            with open(vp['ten_file'], 'rb') as f:
                img_data = base64.b64encode(f.read()).decode('utf-8')
            violations.append({
                'plate': plate,
                'image': img_data,
                'time': vp['tg'],
                'type': vp['nhan']
            })
        except:
            continue
    return render_template('admin.html', violations=violations, username=session.get('username'))

@app.route('/admin/delete_violation', methods=['POST'])
@login_required
def admin_delete_violation():
    """Xóa một vi phạm khỏi hệ thống và cơ sở dữ liệu"""
    data = request.json
    plate = data.get('plate')
    time = data.get('time')
    if plate and time:
        key = (plate, time)
        if key in vi_pham_da_chup:
            try:
                os.remove(vi_pham_da_chup[key]['ten_file'])
                del vi_pham_da_chup[key]
            except:
                pass
        delete_violation(plate, time)
        return jsonify({'ok': True})
    return jsonify({'ok': False, 'error': 'Invalid data'}), 400

if __name__ == '__main__':
    app.run(debug=True) 
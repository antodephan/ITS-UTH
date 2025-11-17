import sqlite3
import hashlib
import os

DB_PATH = "violations.db"

def create_database_with_admin():
    """Tạo database hoàn chỉnh với bảng violations và users"""
    
    # Xóa database cũ nếu có
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"Đã xóa database cũ")
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Tạo bảng violations
    c.execute("""
        CREATE TABLE violations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plate TEXT NOT NULL,
            file_path TEXT NOT NULL,
            time TEXT NOT NULL,
            type TEXT NOT NULL,
            sharpness REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print(" Đã tạo bảng violations")
    
    # Tạo bảng users
    c.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print(" Đã tạo bảng users")
    
    # Tạo tài khoản admin
    username = "admin"
    password = "admin123"
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    
    c.execute("""
        INSERT INTO users (username, password_hash, role) 
        VALUES (?, ?, 'admin')
    """, (username, password_hash))
    
    conn.commit()
    conn.close()
    
    print(" Đã tạo database hoàn chỉnh!")
    print(f" Thông tin đăng nhập:")
    print(f"   Username: {username}")
    print(f"   Password: {password}")
    print(f"   Database: {DB_PATH}")

if __name__ == '__main__':
    create_database_with_admin()
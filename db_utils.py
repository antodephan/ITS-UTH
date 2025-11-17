import sqlite3
DB_PATH = "violations.db"

def insert_violation(plate, file_path, time, vtype, sharpness):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        INSERT INTO violations (plate, file_path, time, type, sharpness)
        VALUES (?, ?, ?, ?, ?)
    """, (plate, file_path, time, vtype, sharpness))
    conn.commit()
    conn.close()

def get_all_violations():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT plate, time, file_path, type FROM violations")
    rows = c.fetchall()
    conn.close()
    return rows

def delete_violation(plate, time):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM violations WHERE plate = ? AND time = ?", (plate, time))
    conn.commit()
    conn.close()
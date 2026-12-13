import sqlite3
from datetime import datetime, date

DB_NAME = "hospital.db"

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def initialize_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                specialty TEXT NOT NULL,
                available_days TEXT NOT NULL,
                time_slots TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_name TEXT NOT NULL,
                patient_email TEXT NOT NULL,
                doctor_id INTEGER NOT NULL,
                appointment_date TEXT NOT NULL,
                appointment_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'BOOKED',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (doctor_id) REFERENCES doctors(id),
                UNIQUE (doctor_id, appointment_date, appointment_time)
            )
        """)

        count = conn.execute("SELECT COUNT(*) FROM doctors").fetchone()[0]
        if count == 0:
            doctors = [
                ("Dr. Rajesh Kumar", "Cardiology", "Monday,Tuesday,Wednesday,Thursday,Friday", "10:00,11:00,15:00"),
                ("Dr. Ananya Sharma", "General Medicine", "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday", "09:00,10:00,12:00,16:00"),
                ("Dr. Priya Reddy", "Pediatrics", "Monday,Tuesday,Wednesday,Thursday,Friday,Saturday", "09:30,11:30,14:00,16:00"),
            ]
            conn.executemany(
                "INSERT INTO doctors (name, specialty, available_days, time_slots) VALUES (?, ?, ?, ?)",
                doctors
            )

def list_doctors(specialty=None):
    with get_connection() as conn:
        if specialty:
            rows = conn.execute(
                "SELECT * FROM doctors WHERE LOWER(specialty) LIKE ?",
                (f"%{specialty.lower()}%",)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM doctors").fetchall()
        return [dict(row) for row in rows]

def find_available_slots(specialty, appointment_date):
    try:
        parsed = datetime.strptime(appointment_date, "%Y-%m-%d").date()
    except ValueError:
        return [], "Please provide the date in YYYY-MM-DD format."

    if parsed < date.today():
        return [], "That date is in the past. Please choose a future date."

    weekday = parsed.strftime("%A")
    doctors = list_doctors(specialty)
    results = []

    with get_connection() as conn:
        for doctor in doctors:
            days = [d.strip() for d in doctor["available_days"].split(",")]
            if weekday not in days:
                continue
            slots = [s.strip() for s in doctor["time_slots"].split(",")]
            for slot in slots:
                booked = conn.execute(
                    """SELECT 1 FROM appointments
                       WHERE doctor_id = ? AND appointment_date = ?
                       AND appointment_time = ? AND status = 'BOOKED'""",
                    (doctor["id"], appointment_date, slot)
                ).fetchone()
                if not booked:
                    results.append({
                        "doctor_id": doctor["id"],
                        "doctor_name": doctor["name"],
                        "specialty": doctor["specialty"],
                        "date": appointment_date,
                        "time": slot
                    })
    return results, None

def create_appointment(patient_name, patient_email, doctor_id, appointment_date, appointment_time):
    with get_connection() as conn:
        try:
            cursor = conn.execute(
                """INSERT INTO appointments
                   (patient_name, patient_email, doctor_id, appointment_date, appointment_time)
                   VALUES (?, ?, ?, ?, ?)""",
                (patient_name, patient_email, doctor_id, appointment_date, appointment_time)
            )
            return cursor.lastrowid, None
        except sqlite3.IntegrityError:
            return None, "Sorry, this slot was just booked. Please choose another available time."

def get_doctor(doctor_id):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM doctors WHERE id = ?", (doctor_id,)).fetchone()
        return dict(row) if row else None

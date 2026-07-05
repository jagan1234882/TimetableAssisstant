"""
database.py
Creates the SQLite database + schema and seeds it with sample data.
Run:  python database.py
"""

import sqlite3
import hashlib
from datetime import datetime

DB_NAME = "timetable.db"


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


SCHEMA = """
-- ===================== DEPARTMENTS =====================
CREATE TABLE IF NOT EXISTS department (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

-- ===================== FACULTY =====================
CREATE TABLE IF NOT EXISTS faculty (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    department TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE
);

-- ===================== STUDENT =====================
CREATE TABLE IF NOT EXISTS student (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    roll_no TEXT NOT NULL UNIQUE,
    year INTEGER NOT NULL,
    dept TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE
);

-- ===================== SUBJECTS =====================
CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    department TEXT NOT NULL
);

-- ===================== CLASSROOMS =====================
CREATE TABLE IF NOT EXISTS classroom (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    capacity INTEGER,
    department TEXT
);

-- ===================== TIMETABLE =====================
CREATE TABLE IF NOT EXISTS classroomtimetable (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,               -- Monday..Saturday
    period_no INTEGER NOT NULL,      -- 1,2,3...
    start_time TEXT NOT NULL,        -- "09:00"
    end_time TEXT NOT NULL,          -- "10:00"
    subject_id INTEGER NOT NULL,
    faculty_id INTEGER NOT NULL,
    classroom_id INTEGER NOT NULL,
    department TEXT NOT NULL,
    year INTEGER NOT NULL,
    section TEXT DEFAULT 'A',
    FOREIGN KEY (subject_id) REFERENCES subjects(id),
    FOREIGN KEY (faculty_id) REFERENCES faculty(id),
    FOREIGN KEY (classroom_id) REFERENCES classroom(id)
);

-- ===================== USERS (single login portal) =====================
-- role: 'admin' | 'faculty' | 'student'
-- ref_id links to faculty.id or student.id (NULL for admin)
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin','faculty','student')),
    ref_id INTEGER,
    UNIQUE(email, role)
);
"""


def init_db():
    conn = get_db()
    conn.executescript(SCHEMA)
    conn.commit()

    cur = conn.cursor()

    # ---- seed departments ----
    depts = ["CSE", "ECE", "MECH"]
    for d in depts:
        cur.execute("INSERT OR IGNORE INTO department (name) VALUES (?)", (d,))

    # ---- seed faculty ----
    faculty = [
        ("Dr. Anita Rao", "CSE", "anita.rao@college.edu"),
        ("Prof. Kiran Kumar", "CSE", "kiran.kumar@college.edu"),
        ("Dr. Meera Nair", "ECE", "meera.nair@college.edu"),
    ]
    for f in faculty:
        cur.execute(
            "INSERT OR IGNORE INTO faculty (name, department, email) VALUES (?, ?, ?)", f
        )

    # ---- seed students ----
    students = [
        ("Ravi Shankar", "CSE21001", 2, "CSE", "ravi.shankar@college.edu"),
        ("Divya Sri", "CSE21002", 2, "CSE", "divya.sri@college.edu"),
    ]
    for s in students:
        cur.execute(
            "INSERT OR IGNORE INTO student (name, roll_no, year, dept, email) VALUES (?,?,?,?,?)",
            s,
        )

    # ---- seed subjects ----
    subjects = [
        ("Data Structures", "CS201", "CSE"),
        ("Operating Systems", "CS202", "CSE"),
        ("Database Systems", "CS203", "CSE"),
        ("Digital Electronics", "EC201", "ECE"),
    ]
    for s in subjects:
        cur.execute(
            "INSERT OR IGNORE INTO subjects (name, code, department) VALUES (?,?,?)", s
        )

    # ---- seed classrooms ----
    rooms = [
        ("Room 101", 60, "CSE"),
        ("Room 102", 60, "CSE"),
        ("Lab 1", 30, "CSE"),
    ]
    for r in rooms:
        cur.execute(
            "INSERT OR IGNORE INTO classroom (name, capacity, department) VALUES (?,?,?)", r
        )

    conn.commit()

    # ---- seed timetable (only if empty) ----
    cur.execute("SELECT COUNT(*) c FROM classroomtimetable")
    if cur.fetchone()["c"] == 0:
        sample = [
            # day, period, start, end, subject_code, faculty_email, room, dept, year
            ("Monday", 1, "09:00", "10:00", "CS201", "anita.rao@college.edu", "Room 101", "CSE", 2),
            ("Monday", 2, "10:00", "11:00", "CS202", "kiran.kumar@college.edu", "Room 102", "CSE", 2),
            ("Monday", 3, "11:15", "12:15", "CS203", "anita.rao@college.edu", "Room 101", "CSE", 2),
            ("Tuesday", 1, "09:00", "10:00", "CS202", "kiran.kumar@college.edu", "Room 101", "CSE", 2),
            ("Tuesday", 2, "10:00", "11:00", "CS201", "anita.rao@college.edu", "Lab 1", "CSE", 2),
            ("Wednesday", 1, "09:00", "10:00", "CS203", "anita.rao@college.edu", "Room 102", "CSE", 2),
            ("Thursday", 1, "09:00", "10:00", "CS201", "anita.rao@college.edu", "Room 101", "CSE", 2),
            ("Friday", 2, "10:00", "11:00", "CS202", "kiran.kumar@college.edu", "Room 101", "CSE", 2),
        ]
        for day, period, st, et, subj_code, fac_email, room, dept, year in sample:
            subj_id = cur.execute(
                "SELECT id FROM subjects WHERE code=?", (subj_code,)
            ).fetchone()["id"]
            fac_id = cur.execute(
                "SELECT id FROM faculty WHERE email=?", (fac_email,)
            ).fetchone()["id"]
            room_id = cur.execute(
                "SELECT id FROM classroom WHERE name=?", (room,)
            ).fetchone()["id"]
            cur.execute(
                """INSERT INTO classroomtimetable
                (day, period_no, start_time, end_time, subject_id, faculty_id, classroom_id, department, year)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (day, period, st, et, subj_id, fac_id, room_id, dept, year),
            )
        conn.commit()

    # ---- seed users (single portal, pick role at login) ----
    users = [
        ("admin@college.edu", "admin123", "admin", None),
        ("anita.rao@college.edu", "faculty123", "faculty", None),   # ref_id resolved below
        ("ravi.shankar@college.edu", "student123", "student", None),
    ]
    for email, pwd, role, _ in users:
        ref_id = None
        if role == "faculty":
            row = cur.execute("SELECT id FROM faculty WHERE email=?", (email,)).fetchone()
            ref_id = row["id"] if row else None
        elif role == "student":
            row = cur.execute("SELECT id FROM student WHERE email=?", (email,)).fetchone()
            ref_id = row["id"] if row else None
        cur.execute(
            "INSERT OR IGNORE INTO users (email, password_hash, role, ref_id) VALUES (?,?,?,?)",
            (email, hash_password(pwd), role, ref_id),
        )

    conn.commit()
    conn.close()
    print("Database initialised:", DB_NAME)


if __name__ == "__main__":
    init_db()

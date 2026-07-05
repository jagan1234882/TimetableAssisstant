"""
app.py - Timetable Assistant backend (Flask)

Run:
    pip install -r requirements.txt
    python database.py      # first time only, creates + seeds the DB
    python app.py
Then open http://127.0.0.1:5000
"""

import csv
import io
import re
import secrets
from datetime import datetime, timedelta

from flask import Flask, request, jsonify, session, send_from_directory
from database import get_db, hash_password, init_db

app = Flask(__name__, static_folder="static", static_url_path="")
app.secret_key = secrets.token_hex(16)

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def row_to_dict(row):
    return {k: row[k] for k in row.keys()} if row else None


def require_login():
    return "user" in session


def require_role(*roles):
    return require_login() and session["user"]["role"] in roles


def timetable_row_full(cur, row):
    """Expand a classroomtimetable row with subject/faculty/classroom names."""
    subj = cur.execute("SELECT * FROM subjects WHERE id=?", (row["subject_id"],)).fetchone()
    fac = cur.execute("SELECT * FROM faculty WHERE id=?", (row["faculty_id"],)).fetchone()
    room = cur.execute("SELECT * FROM classroom WHERE id=?", (row["classroom_id"],)).fetchone()
    return {
        "id": row["id"],
        "day": row["day"],
        "period_no": row["period_no"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "subject": subj["name"] if subj else None,
        "subject_code": subj["code"] if subj else None,
        "faculty": fac["name"] if fac else None,
        "faculty_email": fac["email"] if fac else None,
        "classroom": room["name"] if room else None,
        "department": row["department"],
        "year": row["year"],
        "section": row["section"],
    }


# ---------------------------------------------------------------------------
# Static frontend
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


# ---------------------------------------------------------------------------
# AUTH  (single portal - email + password + role)
# ---------------------------------------------------------------------------

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(force=True)
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    role = data.get("role", "")

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE email=? AND role=?", (email, role)
    ).fetchone()

    if not user or user["password_hash"] != hash_password(password):
        conn.close()
        return jsonify({"error": "Invalid email, password or role"}), 401

    name = "Administrator"
    dept = None
    if role == "faculty":
        f = conn.execute("SELECT * FROM faculty WHERE id=?", (user["ref_id"],)).fetchone()
        name, dept = f["name"], f["department"]
    elif role == "student":
        s = conn.execute("SELECT * FROM student WHERE id=?", (user["ref_id"],)).fetchone()
        name, dept = s["name"], s["dept"]

    session["user"] = {
        "email": email,
        "role": role,
        "ref_id": user["ref_id"],
        "name": name,
        "department": dept,
    }
    conn.close()
    return jsonify({"message": "Login successful", "user": session["user"]})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.pop("user", None)
    return jsonify({"message": "Logged out"})


@app.route("/api/me")
def me():
    if not require_login():
        return jsonify({"error": "Not logged in"}), 401
    return jsonify(session["user"])


# ---------------------------------------------------------------------------
# TIMETABLE VIEW APIS  (student / faculty / admin)
# ---------------------------------------------------------------------------

def _scope_filter(cur, base_query, params):
    """Restrict query to the logged-in user's dept/year (students) or
    faculty id (faculty). Admin sees everything unless filters passed."""
    user = session.get("user")
    if not user:
        return base_query, params
    if user["role"] == "student":
        s = cur.execute("SELECT * FROM student WHERE id=?", (user["ref_id"],)).fetchone()
        base_query += " AND t.department=? AND t.year=?"
        params += [s["dept"], s["year"]]
    elif user["role"] == "faculty":
        base_query += " AND t.faculty_id=?"
        params += [user["ref_id"]]
    return base_query, params


@app.route("/api/timetable/today")
def today_timetable():
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    day = DAYS[datetime.now().weekday()] if datetime.now().weekday() < 6 else "Monday"
    conn = get_db()
    cur = conn.cursor()
    q = "SELECT t.* FROM classroomtimetable t WHERE t.day=?"
    params = [day]
    q, params = _scope_filter(cur, q, params)
    rows = cur.execute(q + " ORDER BY t.period_no", params).fetchall()
    result = [timetable_row_full(cur, r) for r in rows]
    conn.close()
    return jsonify({"day": day, "classes": result})


@app.route("/api/timetable/week")
def week_timetable():
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    conn = get_db()
    cur = conn.cursor()
    q = "SELECT t.* FROM classroomtimetable t WHERE 1=1"
    params = []
    q, params = _scope_filter(cur, q, params)
    rows = cur.execute(q + " ORDER BY t.day, t.period_no", params).fetchall()
    week = {d: [] for d in DAYS}
    for r in rows:
        week[r["day"]].append(timetable_row_full(cur, r))
    conn.close()
    return jsonify(week)


@app.route("/api/timetable/next-class")
def next_class():
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    now = datetime.now()
    day = DAYS[now.weekday()] if now.weekday() < 6 else "Monday"
    current_time = now.strftime("%H:%M")

    conn = get_db()
    cur = conn.cursor()
    q = "SELECT t.* FROM classroomtimetable t WHERE t.day=? AND t.start_time>?"
    params = [day, current_time]
    q, params = _scope_filter(cur, q, params)
    row = cur.execute(q + " ORDER BY t.start_time LIMIT 1", params).fetchall()
    conn.close()
    if not row:
        return jsonify({"message": "No more classes today"})
    return jsonify(timetable_row_full(get_db().cursor(), row[0]))


@app.route("/api/timetable/upcoming")
def upcoming_classes():
    """Remaining classes for today from current time onward."""
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    now = datetime.now()
    day = DAYS[now.weekday()] if now.weekday() < 6 else "Monday"
    current_time = now.strftime("%H:%M")

    conn = get_db()
    cur = conn.cursor()
    q = "SELECT t.* FROM classroomtimetable t WHERE t.day=? AND t.start_time>=?"
    params = [day, current_time]
    q, params = _scope_filter(cur, q, params)
    rows = cur.execute(q + " ORDER BY t.start_time", params).fetchall()
    result = [timetable_row_full(cur, r) for r in rows]
    conn.close()
    return jsonify({"day": day, "upcoming": result})


@app.route("/api/free-periods")
def free_periods():
    """Find free periods for a classroom or a faculty on a given day."""
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    day = request.args.get("day", DAYS[datetime.now().weekday() % 6])
    classroom = request.args.get("classroom")
    faculty = request.args.get("faculty")

    conn = get_db()
    cur = conn.cursor()

    all_slots = cur.execute(
        "SELECT DISTINCT period_no, start_time, end_time FROM classroomtimetable ORDER BY period_no"
    ).fetchall()

    busy_query = "SELECT period_no FROM classroomtimetable WHERE day=?"
    params = [day]
    if classroom:
        room = cur.execute("SELECT id FROM classroom WHERE name LIKE ?", (f"%{classroom}%",)).fetchone()
        if room:
            busy_query += " AND classroom_id=?"
            params.append(room["id"])
    if faculty:
        fac = cur.execute("SELECT id FROM faculty WHERE name LIKE ?", (f"%{faculty}%",)).fetchone()
        if fac:
            busy_query += " AND faculty_id=?"
            params.append(fac["id"])

    busy_periods = {r["period_no"] for r in cur.execute(busy_query, params).fetchall()}
    free = [dict(s) for s in all_slots if s["period_no"] not in busy_periods]
    conn.close()
    return jsonify({"day": day, "free_periods": free})


# ---------------------------------------------------------------------------
# SEARCH  (subject / faculty / classroom)
# ---------------------------------------------------------------------------

@app.route("/api/search")
def search():
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    search_type = request.args.get("type", "subject")  # subject | faculty | classroom
    query = request.args.get("query", "").strip()

    conn = get_db()
    cur = conn.cursor()

    q = "SELECT t.* FROM classroomtimetable t "
    params = []
    if search_type == "subject":
        q += "JOIN subjects s ON t.subject_id=s.id WHERE (s.name LIKE ? OR s.code LIKE ?)"
        params = [f"%{query}%", f"%{query}%"]
    elif search_type == "faculty":
        q += "JOIN faculty f ON t.faculty_id=f.id WHERE f.name LIKE ?"
        params = [f"%{query}%"]
    elif search_type == "classroom":
        q += "JOIN classroom c ON t.classroom_id=c.id WHERE c.name LIKE ?"
        params = [f"%{query}%"]
    else:
        conn.close()
        return jsonify({"error": "invalid search type"}), 400

    rows = cur.execute(q + " ORDER BY t.day, t.period_no", params).fetchall()
    result = [timetable_row_full(cur, r) for r in rows]
    conn.close()
    return jsonify({"type": search_type, "query": query, "results": result})


# ---------------------------------------------------------------------------
# ADMIN: CRUD for timetable, faculty, classroom, department, CSV upload
# ---------------------------------------------------------------------------

@app.route("/api/admin/timetable", methods=["POST"])
def admin_add_timetable():
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    d = request.get_json(force=True)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO classroomtimetable
        (day, period_no, start_time, end_time, subject_id, faculty_id, classroom_id, department, year, section)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (d["day"], d["period_no"], d["start_time"], d["end_time"], d["subject_id"],
         d["faculty_id"], d["classroom_id"], d["department"], d["year"], d.get("section", "A")),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return jsonify({"message": "Timetable entry added", "id": new_id})


@app.route("/api/admin/timetable/<int:tid>", methods=["PUT"])
def admin_edit_timetable(tid):
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    d = request.get_json(force=True)
    conn = get_db()
    cur = conn.cursor()
    fields = ["day", "period_no", "start_time", "end_time", "subject_id",
              "faculty_id", "classroom_id", "department", "year", "section"]
    updates = [f"{f}=?" for f in fields if f in d]
    values = [d[f] for f in fields if f in d]
    if not updates:
        return jsonify({"error": "No fields to update"}), 400
    values.append(tid)
    cur.execute(f"UPDATE classroomtimetable SET {', '.join(updates)} WHERE id=?", values)
    conn.commit()
    conn.close()
    return jsonify({"message": "Timetable entry updated"})


@app.route("/api/admin/timetable/<int:tid>", methods=["DELETE"])
def admin_delete_timetable(tid):
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    conn = get_db()
    conn.execute("DELETE FROM classroomtimetable WHERE id=?", (tid,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Timetable entry deleted"})


@app.route("/api/admin/timetable/upload-csv", methods=["POST"])
def admin_upload_csv():
    """
    CSV columns expected:
    day,period_no,start_time,end_time,subject_code,faculty_email,classroom,department,year,section
    """
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    stream = io.StringIO(file.stream.read().decode("utf-8"))
    reader = csv.DictReader(stream)

    conn = get_db()
    cur = conn.cursor()
    inserted, errors = 0, []

    for i, row in enumerate(reader, start=2):
        try:
            subj = cur.execute("SELECT id FROM subjects WHERE code=?", (row["subject_code"],)).fetchone()
            fac = cur.execute("SELECT id FROM faculty WHERE email=?", (row["faculty_email"],)).fetchone()
            room = cur.execute("SELECT id FROM classroom WHERE name=?", (row["classroom"],)).fetchone()
            if not (subj and fac and room):
                errors.append(f"Row {i}: subject/faculty/classroom not found")
                continue
            cur.execute(
                """INSERT INTO classroomtimetable
                (day, period_no, start_time, end_time, subject_id, faculty_id, classroom_id, department, year, section)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (row["day"], int(row["period_no"]), row["start_time"], row["end_time"],
                 subj["id"], fac["id"], room["id"], row["department"], int(row["year"]),
                 row.get("section", "A")),
            )
            inserted += 1
        except Exception as e:
            errors.append(f"Row {i}: {e}")

    conn.commit()
    conn.close()
    return jsonify({"inserted": inserted, "errors": errors})


@app.route("/api/admin/faculty", methods=["GET", "POST"])
def admin_faculty():
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    conn = get_db()
    cur = conn.cursor()
    if request.method == "GET":
        rows = cur.execute("SELECT * FROM faculty").fetchall()
        conn.close()
        return jsonify([row_to_dict(r) for r in rows])
    d = request.get_json(force=True)
    cur.execute("INSERT INTO faculty (name, department, email) VALUES (?,?,?)",
                (d["name"], d["department"], d["email"]))
    cur.execute("INSERT OR IGNORE INTO users (email, password_hash, role, ref_id) VALUES (?,?,?,?)",
                (d["email"], hash_password(d.get("password", "faculty123")), "faculty", cur.lastrowid))
    conn.commit()
    conn.close()
    return jsonify({"message": "Faculty added"})


@app.route("/api/admin/faculty/<int:fid>", methods=["PUT", "DELETE"])
def admin_faculty_edit(fid):
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    conn = get_db()
    cur = conn.cursor()
    if request.method == "DELETE":
        cur.execute("DELETE FROM faculty WHERE id=?", (fid,))
    else:
        d = request.get_json(force=True)
        cur.execute("UPDATE faculty SET name=?, department=?, email=? WHERE id=?",
                    (d["name"], d["department"], d["email"], fid))
    conn.commit()
    conn.close()
    return jsonify({"message": "Faculty updated"})


@app.route("/api/admin/classroom", methods=["GET", "POST"])
def admin_classroom():
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    conn = get_db()
    cur = conn.cursor()
    if request.method == "GET":
        rows = cur.execute("SELECT * FROM classroom").fetchall()
        conn.close()
        return jsonify([row_to_dict(r) for r in rows])
    d = request.get_json(force=True)
    cur.execute("INSERT INTO classroom (name, capacity, department) VALUES (?,?,?)",
                (d["name"], d.get("capacity"), d.get("department")))
    conn.commit()
    conn.close()
    return jsonify({"message": "Classroom added"})


@app.route("/api/admin/department", methods=["GET", "POST"])
def admin_department():
    if not require_role("admin"):
        return jsonify({"error": "Admin only"}), 403
    conn = get_db()
    cur = conn.cursor()
    if request.method == "GET":
        rows = cur.execute("SELECT * FROM department").fetchall()
        conn.close()
        return jsonify([row_to_dict(r) for r in rows])
    d = request.get_json(force=True)
    cur.execute("INSERT OR IGNORE INTO department (name) VALUES (?)", (d["name"],))
    conn.commit()
    conn.close()
    return jsonify({"message": "Department added"})


@app.route("/api/subjects")
def list_subjects():
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    conn = get_db()
    rows = conn.execute("SELECT * FROM subjects").fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])


# ---------------------------------------------------------------------------
# AI CHATBOT  (rule-based NLP over the timetable database)
# ---------------------------------------------------------------------------

def parse_day(text):
    text = text.lower()
    if "today" in text:
        return DAYS[datetime.now().weekday()] if datetime.now().weekday() < 6 else "Monday"
    if "tomorrow" in text:
        idx = (datetime.now().weekday() + 1) % 7
        return DAYS[idx] if idx < 6 else "Monday"
    for d in DAYS:
        if d.lower() in text:
            return d
    return None


def chatbot_answer(question, user):
    text = question.lower().strip()
    conn = get_db()
    cur = conn.cursor()

    # scope base for student/faculty
    scope_q = ""
    scope_params = []
    if user["role"] == "student":
        s = cur.execute("SELECT * FROM student WHERE id=?", (user["ref_id"],)).fetchone()
        scope_q = " AND t.department=? AND t.year=?"
        scope_params = [s["dept"], s["year"]]
    elif user["role"] == "faculty":
        scope_q = " AND t.faculty_id=?"
        scope_params = [user["ref_id"]]

    # ---------- intent: next class ----------
    if re.search(r"\bnext class\b|\bwhat.*next\b", text):
        now = datetime.now()
        day = DAYS[now.weekday()] if now.weekday() < 6 else "Monday"
        cur_time = now.strftime("%H:%M")
        q = "SELECT t.* FROM classroomtimetable t WHERE t.day=? AND t.start_time>?" + scope_q
        row = cur.execute(q + " ORDER BY t.start_time LIMIT 1", [day, cur_time] + scope_params).fetchone()
        conn.close()
        if not row:
            return "You have no more classes today. Enjoy the rest of your day!"
        info = timetable_row_full(get_db().cursor(), row)
        return (f"Your next class is {info['subject']} with {info['faculty']} "
                f"in {info['classroom']} at {info['start_time']}.")

    # ---------- intent: free period ----------
    if "free" in text and ("period" in text or "slot" in text or "time" in text):
        day = parse_day(text) or (DAYS[datetime.now().weekday()] if datetime.now().weekday() < 6 else "Monday")
        room_match = re.search(r"room\s*\w+|lab\s*\d+", text)
        fac_match = None
        for f in cur.execute("SELECT name FROM faculty").fetchall():
            if f["name"].split()[-1].lower() in text:
                fac_match = f["name"]
                break

        all_slots = cur.execute(
            "SELECT DISTINCT period_no, start_time FROM classroomtimetable ORDER BY period_no"
        ).fetchall()
        busy_q = "SELECT period_no FROM classroomtimetable WHERE day=?"
        params = [day]
        if room_match:
            busy_q += " AND classroom_id=(SELECT id FROM classroom WHERE name LIKE ?)"
            params.append(f"%{room_match.group()}%")
        if fac_match:
            busy_q += " AND faculty_id=(SELECT id FROM faculty WHERE name=?)"
            params.append(fac_match)
        busy = {r["period_no"] for r in cur.execute(busy_q, params).fetchall()}
        free = [s["period_no"] for s in all_slots if s["period_no"] not in busy]
        conn.close()
        if not free:
            return f"There are no free periods on {day}."
        return f"Free periods on {day}: Period(s) {', '.join(map(str, free))}."

    # ---------- intent: where is class / classroom of subject ----------
    subj_row = None
    for s in cur.execute("SELECT * FROM subjects").fetchall():
        if s["name"].lower() in text or s["code"].lower() in text:
            subj_row = s
            break
    if subj_row and ("where" in text or "room" in text or "classroom" in text or "class" in text):
        day = parse_day(text)
        q = "SELECT t.* FROM classroomtimetable t WHERE t.subject_id=?" + scope_q
        params = [subj_row["id"]] + scope_params
        if day:
            q += " AND t.day=?"
            params.append(day)
        rows = cur.execute(q + " ORDER BY t.day, t.period_no", params).fetchall()
        conn.close()
        if not rows:
            return f"I couldn't find any scheduled classes for {subj_row['name']}."
        lines = []
        for r in rows:
            info = timetable_row_full(get_db().cursor(), r)
            lines.append(f"{info['day']} {info['start_time']}-{info['end_time']}: "
                          f"{info['subject']} in {info['classroom']} with {info['faculty']}")
        return "Here's what I found:\n" + "\n".join(lines)

    # ---------- intent: faculty schedule ----------
    fac_row = None
    for f in cur.execute("SELECT * FROM faculty").fetchall():
        if f["name"].lower() in text or f["name"].split()[-1].lower() in text:
            fac_row = f
            break
    if fac_row:
        day = parse_day(text)
        q = "SELECT t.* FROM classroomtimetable t WHERE t.faculty_id=?"
        params = [fac_row["id"]]
        if day:
            q += " AND t.day=?"
            params.append(day)
        rows = cur.execute(q + " ORDER BY t.day, t.period_no", params).fetchall()
        conn.close()
        if not rows:
            return f"{fac_row['name']} has no classes scheduled{' on ' + day if day else ''}."
        lines = []
        for r in rows:
            info = timetable_row_full(get_db().cursor(), r)
            lines.append(f"{info['day']} {info['start_time']}-{info['end_time']}: "
                          f"{info['subject']} in {info['classroom']}")
        return f"{fac_row['name']}'s schedule:\n" + "\n".join(lines)

    # ---------- intent: today's / weekly timetable ----------
    if "today" in text and ("class" in text or "schedule" in text or "timetable" in text):
        day = DAYS[datetime.now().weekday()] if datetime.now().weekday() < 6 else "Monday"
        q = "SELECT t.* FROM classroomtimetable t WHERE t.day=?" + scope_q
        rows = cur.execute(q + " ORDER BY t.period_no", [day] + scope_params).fetchall()
        conn.close()
        if not rows:
            return f"You have no classes on {day}."
        lines = [f"{timetable_row_full(get_db().cursor(), r)['start_time']} - "
                 f"{timetable_row_full(get_db().cursor(), r)['subject']}" for r in rows]
        return f"Today's ({day}) classes:\n" + "\n".join(lines)

    if "week" in text and ("class" in text or "schedule" in text or "timetable" in text):
        q = "SELECT t.* FROM classroomtimetable t WHERE 1=1" + scope_q
        rows = cur.execute(q + " ORDER BY t.day, t.period_no", scope_params).fetchall()
        conn.close()
        if not rows:
            return "No classes found for this week."
        lines = []
        for r in rows:
            info = timetable_row_full(get_db().cursor(), r)
            lines.append(f"{info['day']} {info['start_time']}: {info['subject']} ({info['classroom']})")
        return "Weekly timetable:\n" + "\n".join(lines)

    conn.close()
    return ("I can help with things like: 'what's my next class', 'free periods today', "
            "'where is Data Structures class', 'Dr. Anita Rao schedule', "
            "'today's classes' or 'weekly timetable'. Try asking one of these!")


@app.route("/api/chatbot/ask", methods=["POST"])
def chatbot_ask():
    if not require_login():
        return jsonify({"error": "Login required"}), 401
    data = request.get_json(force=True)
    question = data.get("question", "")
    answer = chatbot_answer(question, session["user"])
    return jsonify({"question": question, "answer": answer})


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    try:
        get_db().execute("SELECT 1 FROM users LIMIT 1")
    except Exception:
        init_db()
    import os
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)))

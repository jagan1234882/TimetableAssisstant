# Periodly — AI Timetable Assistant

A full-stack college timetable assistant: single-portal login (student / faculty / admin),
daily & weekly timetable views, subject/faculty/classroom search, free-period finder,
admin timetable management (incl. CSV upload), and a rule-based **AI chatbot** that answers
questions like *"what's my next class"* or *"free periods today"* straight from the database.

## Stack
- **Backend:** Python + Flask + SQLite (`app.py`, `database.py`)
- **Frontend:** HTML + CSS + vanilla JavaScript (`static/`)

## Setup
```bash
pip install -r requirements.txt
python database.py     # creates timetable.db and seeds sample data (run once)
python app.py           # starts the server on http://127.0.0.1:5000
```
Open **http://127.0.0.1:5000** in your browser.

## Demo logins
| Role     | Email                        | Password    |
|----------|-------------------------------|-------------|
| Student  | ravi.shankar@college.edu      | student123  |
| Faculty  | anita.rao@college.edu         | faculty123  |
| Admin    | admin@college.edu             | admin123    |

Sample data covers Monday–Friday, so if you test on a weekend the "today" views
will correctly show no classes — try the weekly view or add entries as admin.

## Database schema
- `department(id, name)`
- `faculty(id, name, department, email)`
- `student(id, name, roll_no, year, dept, email)`
- `subjects(id, name, code, department)`
- `classroom(id, name, capacity, department)`
- `classroomtimetable(id, day, period_no, start_time, end_time, subject_id, faculty_id, classroom_id, department, year, section)`
- `users(id, email, password_hash, role, ref_id)` — single login portal; `role` is chosen at
  login and `ref_id` links to `faculty.id` or `student.id` (NULL for admin).

## CSV upload format (admin)
```
day,period_no,start_time,end_time,subject_code,faculty_email,classroom,department,year,section
```
See `sample_timetable.csv` for a working example.

## Notes / next steps
- Passwords are hashed with SHA-256 for this demo; swap in `bcrypt`/`werkzeug.security`
  and add rate limiting before deploying for real use.
- The chatbot is intent/keyword based (no external API key needed). To upgrade it to a
  true LLM, swap `chatbot_answer()` in `app.py` for a call to the Claude/OpenAI API,
  passing it the matched timetable rows as context so it stays grounded in real data.
- Add proper session expiry / CSRF protection for production.

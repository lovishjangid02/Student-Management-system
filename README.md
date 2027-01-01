# EduPortal - Student Management System

A full-featured **Student Management System** with role-based authentication (Admin and Student portals), a Flask REST API backend deployed on Vercel, a persistent **Supabase Postgres** database, and an interactive Python CLI (`student_management_system.py`).

---

## Features

- **Role-Based Authentication & Security**:
  - **Server-Side Sessions**: Flask sessions using `HttpOnly`, `SameSite=Lax` cookies (`Secure` automatically enabled on HTTPS / Vercel).
  - **Password Hashing**: Passwords are hashed using `werkzeug.security` (`generate_password_hash` / `check_password_hash`) and stored in Supabase Postgres.
  - **Row Level Security (RLS)**: Enabled on all Supabase tables with no public policies; only the server uses `SUPABASE_SECRET_KEY`.
  - **CSRF Protection**: State-changing API requests (`POST`, `PUT`, `DELETE`) require a valid session `X-CSRF-Token` header.
  - **Brute-Force Lockout**: 5 consecutive failed login attempts lock login for that account for 5 minutes.
  - **Protected Files & Pages**: Source files (`app.py`, `db_store.py`, `student_management_system.py`), SQL migrations, configs, and tests return `404` over HTTP; admin pages redirect non-admin users server-side.
- **Admin Portal**:
  - **Dashboard**: Live metrics (`Total Students`, `Overall Attendance`, `Branches Active`, `Grades Logged`) and 4 Chart.js analytics charts.
  - **Students Directory**: Search, branch filtering, adding, editing, and deleting students (deleting a student cascades to attendance, results, and their login account).
  - **Attendance Tracker**: Daily subject-wise attendance with bulk "Mark All" controls.
  - **Gradebook & Results**: Subject marks entry (`0-100`) with automatic letter grades (`O`, `A+`, `A`, `B+`, `B`, `C`, `F`).
  - **Accounts & Approvals (`accounts.html`)**: Review pending student registrations (showing stored vs. submitted details side-by-side when a roll number already exists), approve/reject registrations, reset student passwords, and remove accounts.
  - **Profile Settings (`profile.html`)**: Manage administrator profile info, change the admin password, and reset data.
- **Student Self-Service Portal (`student.html` & `register.html`)**:
  - **Self-Registration**: Students register with roll number, name, branch, 10-digit phone number, and password; accounts remain `"pending"` until approved by an admin.
  - **Student Dashboard**: Students log in with their roll number and password to view only their own profile, attendance percentage/logs, and marks/grades, and can change their password.
- **Interactive Python CLI (`student_management_system.py`)**:
  - Connects to the same Supabase Postgres database via `db_store.py`.

---

## Setup & Deployment

### 1. Requirements
- Python 3.11+ (Python 3.14 supported)
- Dependencies (`requirements.txt`): `Flask`, `Werkzeug`, `httpx`, `python-dotenv` (plus `pytest` for tests)

```bash
pip install -r requirements.txt
```

### 2. Supabase Database Setup
1. Create a Supabase project.
2. Open the **SQL Editor** in Supabase and run [`sql/001_init.sql`](sql/001_init.sql).
3. In **Project Settings → API**, copy:
   - **Project URL** (`SUPABASE_URL`)
   - **Secret key** (`SUPABASE_SECRET_KEY`, `sb_secret_...` or service role key — server-side only, never expose publicly)

### 3. Required Environment Variables
All 5 environment variables are required at startup (missing any fails with an explicit error):

- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY`
- `SECRET_KEY` (long random string for signing Flask session cookies)
- `ADMIN_ID` (admin login email; used only if no admin exists yet)
- `ADMIN_PASSWORD` (initial admin password; used only if no admin exists yet)

### 4. Local Run

```powershell
$env:SUPABASE_URL = "https://your-project.supabase.co"
$env:SUPABASE_SECRET_KEY = "sb_secret_..."
$env:SECRET_KEY = "your-long-random-secret-key"
$env:ADMIN_ID = "admin@example.com"
$env:ADMIN_PASSWORD = "YourStrongPassword"
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

### 5. Resetting the Admin Password

With `SUPABASE_URL` and `SUPABASE_SECRET_KEY` set in the environment:

```bash
python app.py --reset-admin
```
Or via the CLI: `python student_management_system.py --reset-admin` (or menu option `7`).

### 6. Vercel Deployment
- `vercel.json` routes all requests through `app.py` via `@vercel/python`, and `requirements.txt` installs Python dependencies.
- Set all 5 environment variables (`SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SECRET_KEY`, `ADMIN_ID`, `ADMIN_PASSWORD`) in **Vercel Project → Settings → Environment Variables** before deploying.

---

## Running Tests

Tests run against an isolated in-memory mock Supabase transport (never touching production data):

```bash
python -m pytest -v tests/test_security.py
```

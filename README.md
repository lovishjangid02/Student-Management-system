# EduPortal - Student Management System

A full-featured **Student Management System** with role-based authentication (Admin and Student portals), a Flask REST API backend, a persistent JSON database (`data/database.json`), and an interactive Python CLI (`student_management_system.py`).

---

## Features

- **Role-Based Authentication & Security**:
  - **Server-Side Sessions**: Flask sessions using `HttpOnly`, `SameSite=Lax` cookies with a persistent secret key in `data/secret.key`.
  - **Password Hashing**: Passwords are hashed using `werkzeug.security` (`generate_password_hash` / `check_password_hash`) and stored in `data/accounts.json`.
  - **CSRF Protection**: State-changing API requests (`POST`, `PUT`, `DELETE`) require a valid session `X-CSRF-Token` header.
  - **Brute-Force Lockout**: 5 consecutive failed login attempts lock login for that account for 5 minutes.
  - **Protected Files & Pages**: `data/`, `.py` source files, and internal files cannot be downloaded over HTTP; admin pages redirect non-admin users server-side.
- **Admin Portal**:
  - **Dashboard**: Live metrics for total students, branches, grades, and attendance percentage.
  - **Students Directory**: Search, branch filtering, adding, editing, and deleting students (deleting a student also removes their login account).
  - **Attendance Tracker**: Daily subject-wise attendance with bulk "Mark All" controls.
  - **Gradebook & Results**: Subject marks entry (`0-100`) with automatic letter grades (`O`, `A+`, `A`, `B+`, `B`, `C`, `F`).
  - **Accounts & Approvals (`accounts.html`)**: Review pending student registrations (showing stored vs. submitted details side-by-side when a roll number already exists), approve/reject registrations, reset student passwords, and remove accounts.
  - **Profile Settings (`profile.html`)**: Manage administrator profile info, change the admin password on the server, and reset data.
- **Student Self-Service Portal (`student.html` & `register.html`)**:
  - **Self-Registration**: Students register with roll number, name, branch, 10-digit phone number, and password; accounts remain `"pending"` until approved by an admin.
  - **Student Dashboard**: Students log in with their roll number and password to view only their own profile, attendance percentage/logs, and marks/grades, and can change their password.
- **Interactive Python CLI (`student_management_system.py`)**:
  - Shares `data/database.json` and `data/accounts.json` with the web portal.
  - Deleting a student via CLI also removes their login/pending account.

---

## Quick Start

### 1. Requirements
- Python 3.8+ (Python 3.14+ supported)
- Dependencies: `Flask` (and `pytest` for running tests)

```bash
pip install flask pytest
```

### 2. First-Run Admin Setup & Starting the Server

On first run, `app.py` creates `data/secret.key` and `data/accounts.json`. You can provide initial admin credentials via environment variables:

```bash
# PowerShell example
$env:ADMIN_ID = "admin"
$env:ADMIN_PASSWORD = "YourStrongPassword"
python app.py
```

If `ADMIN_PASSWORD` is not set on first run, a random password is generated and printed once to the console.

Open the portal in your browser at:
```
http://127.0.0.1:5000
```

### 3. Resetting the Admin Password

If you forget the admin password or want to rotate it from the command line:

```bash
python app.py --reset-admin
```
Or interactively via `python student_management_system.py --reset-admin` (or option `7` in the CLI menu).

### 4. Running the Python CLI

```bash
python student_management_system.py
```

---

## Project Structure

```
Student-Management-System/
├── app.py                        # Flask backend, auth, RBAC, CSRF & static allowlist
├── student_management_system.py  # Python CLI database & account manager
├── data/
│   ├── database.json             # Students, attendance, results & admin profile
│   ├── accounts.json             # Hashed credentials, pending registrations & lockouts (gitignored)
│   └── secret.key                # Flask session signing key (gitignored)
├── js/
│   ├── api.js                    # Fetch API client with session cookies & CSRF token
│   ├── script.js                 # Session routing guard, login tabs & registration
│   ├── validation.js             # Form input validation helpers
│   ├── dashboard.js              # Admin dashboard metrics & recent students
│   ├── students.js               # Student CRUD controller
│   ├── attendance.js             # Daily attendance sheet controller
│   ├── results.js                # Gradebook & marks controller
│   ├── accounts.js               # Pending approvals & student account management
│   ├── profile.js                # Admin profile, password change & reset controls
│   └── student-portal.js         # Student self-service view & password change
├── css/
│   ├── style.css                 # Global theme & component styles
│   └── dashboard.css             # Dashboard layout & table styles
├── tests/
│   └── test_security.py          # Security, RBAC, CSRF, lockout & account tests
├── index.html                    # Landing page
├── login.html                    # Admin / Student login portal
├── register.html                 # Student self-registration page
├── student.html                  # Student portal page
├── dashboard.html                # Admin dashboard
├── students.html                 # Admin students directory
├── add-student.html              # Admin add student page
├── edit-student.html             # Admin edit student page
├── attendance.html               # Admin attendance sheet
├── results.html                  # Admin gradebook
├── accounts.html                 # Admin accounts & pending approvals
├── profile.html                  # Admin profile & password settings
└── README.md
```

---

## Running Tests

```bash
python -m pytest -v tests/test_security.py
```

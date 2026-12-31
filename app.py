"""
EduPortal - Student Management System Backend
Flask-based REST API and static server with role-based authentication,
session cookies, CSRF protection, rate-limited login, and JSON persistence.
"""

import argparse
import getpass
import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, jsonify, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_DIR = os.path.join(BASE_DIR, "data")

# Lock for safe concurrent reads/writes to JSON files
db_lock = threading.Lock()
accounts_lock = threading.Lock()

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 5 * 60  # 5 minutes

DEFAULT_DB = {
    "students": [
        {"roll": 101, "name": "Aarav Sharma", "branch": "Computer Science", "phone": 9876543210},
        {"roll": 102, "name": "Diya Patel", "branch": "Information Technology", "phone": 9812345678},
        {"roll": 103, "name": "Rohan Das", "branch": "Electronics", "phone": 9001122334},
        {"roll": 104, "name": "Ananya Iyer", "branch": "Mechanical Engineering", "phone": 9112233445},
    ],
    "attendance": {
        "2026-07-14": {
            "Data Structures & Algorithms": {
                "101": "present",
                "102": "present",
                "103": "absent",
                "104": "present",
            },
            "Operating Systems": {
                "101": "present",
                "102": "present",
                "103": "present",
                "104": "absent",
            },
        },
        "2026-07-13": {
            "Data Structures & Algorithms": {
                "101": "present",
                "102": "absent",
                "103": "present",
                "104": "present",
            }
        },
    },
    "results": {
        "Data Structures & Algorithms": {"101": 95, "102": 74, "103": 92, "104": 62},
        "Operating Systems": {"101": 88, "102": 81, "103": 75, "104": 68},
    },
    "adminProfile": {
        "name": "Administrator",
        "role": "Academic Administrator",
        "department": "Computer Science & Engineering",
        "email": "",
        "joinDate": "October 17, 2026",
    },
}

# Explicit allowlists for static files and HTML pages
PUBLIC_PAGES = {"index.html", "login.html", "register.html"}
ADMIN_PAGES = {
    "dashboard.html",
    "students.html",
    "add-student.html",
    "edit-student.html",
    "attendance.html",
    "results.html",
    "profile.html",
    "accounts.html",
}
STUDENT_PAGES = {"student.html"}
ALLOWED_CSS = {"style.css", "dashboard.css"}
ALLOWED_JS = {
    "api.js",
    "script.js",
    "validation.js",
    "dashboard.js",
    "students.js",
    "attendance.js",
    "results.js",
    "profile.js",
    "accounts.js",
    "student-portal.js",
}


def _atomic_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_file = path + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(temp_file, path)


def _utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def _calculate_letter_grade(marks):
    if marks >= 90:
        return "O"
    if marks >= 80:
        return "A+"
    if marks >= 70:
        return "A"
    if marks >= 60:
        return "B+"
    if marks >= 50:
        return "B"
    if marks >= 40:
        return "C"
    return "F"


def load_or_create_secret_key(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    secret_file = os.path.join(data_dir, "secret.key")
    if os.path.exists(secret_file):
        with open(secret_file, "r", encoding="utf-8") as f:
            key = f.read().strip()
        if key:
            return key

    key = secrets.token_hex(32)
    temp_file = secret_file + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        f.write(key)
    os.replace(temp_file, secret_file)
    try:
        os.chmod(secret_file, 0o600)
    except OSError:
        pass
    return key


def _default_accounts_structure(admin_id, password_hash):
    return {
        "admin": {
            "id": admin_id,
            "password_hash": password_hash,
            "updated_at": _utc_now_iso(),
        },
        "students": {},
        "pending": {},
        "login_attempts": {},
    }


def ensure_admin_account(data_dir):
    """Creates data/accounts.json with initial admin on first run."""
    os.makedirs(data_dir, exist_ok=True)
    accounts_file = os.path.join(data_dir, "accounts.json")
    with accounts_lock:
        if os.path.exists(accounts_file):
            with open(accounts_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("admin"), dict) and data["admin"].get("password_hash"):
                return

        admin_id = os.environ.get("ADMIN_ID", "admin").strip().lower() or "admin"
        env_password = os.environ.get("ADMIN_PASSWORD", "")
        generated = False
        if env_password:
            raw_password = env_password
        else:
            raw_password = secrets.token_urlsafe(12)
            generated = True

        accounts = _default_accounts_structure(admin_id, generate_password_hash(raw_password))
        _atomic_write_json(accounts_file, accounts)

        if generated:
            print("\n" + "!" * 60)
            print("  EduPortal First-Run Admin Account Created")
            print(f"  Admin ID : {admin_id}")
            print(f"  Password : {raw_password}")
            print("  Save this password now — it will not be printed again.")
            print("!" * 60 + "\n")


def reset_admin_password(data_dir, new_password, new_admin_id=None):
    """Resets the admin password (and optionally admin ID) in data/accounts.json."""
    if not new_password or len(new_password) < 6:
        raise ValueError("Admin password must be at least 6 characters long.")

    os.makedirs(data_dir, exist_ok=True)
    accounts_file = os.path.join(data_dir, "accounts.json")
    with accounts_lock:
        if os.path.exists(accounts_file):
            with open(accounts_file, "r", encoding="utf-8") as f:
                accounts = json.load(f)
        else:
            accounts = _default_accounts_structure(new_admin_id or "admin", "")

        admin_obj = accounts.setdefault("admin", {})
        if new_admin_id:
            admin_obj["id"] = new_admin_id.strip().lower()
        elif not admin_obj.get("id"):
            admin_obj["id"] = os.environ.get("ADMIN_ID", "admin").strip().lower() or "admin"
        admin_obj["password_hash"] = generate_password_hash(new_password)
        admin_obj["updated_at"] = _utc_now_iso()

        # Clear any admin lockouts
        attempts = accounts.setdefault("login_attempts", {})
        for k in list(attempts.keys()):
            if k.startswith("admin:"):
                del attempts[k]

        _atomic_write_json(accounts_file, accounts)
        return admin_obj["id"]


def create_app(data_dir=None):
    resolved_data_dir = os.path.abspath(data_dir or os.environ.get("EDUPORTAL_DATA_DIR") or DEFAULT_DATA_DIR)
    os.makedirs(resolved_data_dir, exist_ok=True)

    flask_app = Flask(__name__, static_folder=None)
    flask_app.config["DATA_DIR"] = resolved_data_dir
    flask_app.config["DB_FILE"] = os.path.join(resolved_data_dir, "database.json")
    flask_app.config["ACCOUNTS_FILE"] = os.path.join(resolved_data_dir, "accounts.json")
    flask_app.config["SECRET_KEY"] = load_or_create_secret_key(resolved_data_dir)
    flask_app.config["SESSION_COOKIE_HTTPONLY"] = True
    flask_app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    flask_app.config["SESSION_COOKIE_NAME"] = "eduportal_session"

    ensure_admin_account(resolved_data_dir)

    def db_file():
        return flask_app.config["DB_FILE"]

    def accounts_file():
        return flask_app.config["ACCOUNTS_FILE"]

    def load_db():
        path = db_file()
        with db_lock:
            if not os.path.exists(path):
                _atomic_write_json(path, DEFAULT_DB)
                return json.loads(json.dumps(DEFAULT_DB))
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for key in ["students", "attendance", "results", "adminProfile"]:
                    if key not in data:
                        data[key] = json.loads(json.dumps(DEFAULT_DB[key]))
                return data
            except Exception as exc:
                print(f"Error reading {path}: {exc}")
                return json.loads(json.dumps(DEFAULT_DB))

    def save_db(data):
        with db_lock:
            _atomic_write_json(db_file(), data)

    def load_accounts():
        path = accounts_file()
        with accounts_lock:
            if not os.path.exists(path):
                ensure_admin_account(flask_app.config["DATA_DIR"])
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            data.setdefault("admin", {})
            data.setdefault("students", {})
            data.setdefault("pending", {})
            data.setdefault("login_attempts", {})
            return data

    def save_accounts(data):
        with accounts_lock:
            _atomic_write_json(accounts_file(), data)

    def get_or_create_csrf_token():
        token = session.get("csrf_token")
        if not token:
            token = secrets.token_hex(32)
            session["csrf_token"] = token
        return token

    def validate_csrf():
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        expected = session.get("csrf_token")
        provided = request.headers.get("X-CSRF-Token", "")
        if not expected or not provided:
            return False
        return secrets.compare_digest(str(expected), str(provided))

    @flask_app.before_request
    def enforce_csrf_for_api():
        if request.path.startswith("/api/") and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not validate_csrf():
                return jsonify({"success": False, "message": "Invalid or missing CSRF token"}), 403

    @flask_app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def admin_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            role = session.get("role")
            if not role:
                return jsonify({"success": False, "message": "Authentication required"}), 401
            if role != "admin":
                return jsonify({"success": False, "message": "Administrator access required"}), 403
            return fn(*args, **kwargs)

        return wrapper

    def student_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            role = session.get("role")
            if not role:
                return jsonify({"success": False, "message": "Authentication required"}), 401
            if role != "student" or session.get("roll") is None:
                return jsonify({"success": False, "message": "Student access required"}), 403
            return fn(*args, **kwargs)

        return wrapper

    # -------------------------------------------------------------
    # AUTHENTICATION & REGISTRATION ENDPOINTS
    # -------------------------------------------------------------

    @flask_app.route("/api/health", methods=["GET"])
    def health_check():
        return jsonify({"status": "ok", "message": "EduPortal backend server is active", "version": "2.0.0"})

    @flask_app.route("/api/auth/me", methods=["GET"])
    def auth_me():
        csrf_token = get_or_create_csrf_token()
        role = session.get("role")
        if role == "admin":
            db = load_db()
            profile = db.get("adminProfile", {})
            return jsonify({
                "authenticated": True,
                "role": "admin",
                "user": {
                    "id": session.get("user_id"),
                    "name": profile.get("name", "Administrator"),
                    "roleTitle": profile.get("role", "Academic Administrator"),
                    "email": profile.get("email", ""),
                },
                "csrfToken": csrf_token,
            })
        if role == "student":
            roll = session.get("roll")
            db = load_db()
            student = next((s for s in db.get("students", []) if s.get("roll") == roll), None)
            return jsonify({
                "authenticated": True,
                "role": "student",
                "user": {
                    "roll": roll,
                    "name": student.get("name") if student else f"Roll {roll}",
                    "branch": student.get("branch", "") if student else "",
                },
                "csrfToken": csrf_token,
            })
        return jsonify({
            "authenticated": False,
            "role": None,
            "user": None,
            "csrfToken": csrf_token,
        })

    @flask_app.route("/api/auth/login", methods=["POST"])
    def auth_login():
        data = request.get_json(force=True, silent=True) or {}
        role = str(data.get("role", "admin")).strip().lower()
        identifier = str(data.get("identifier", "")).strip()
        password = str(data.get("password", ""))

        if role not in ("admin", "student"):
            return jsonify({"success": False, "message": "Invalid login role"}), 400
        if not identifier or not password:
            return jsonify({"success": False, "message": "Credentials are required"}), 400

        if role == "student":
            if not identifier.isdigit() or int(identifier) <= 0:
                return jsonify({"success": False, "message": "Enter a valid numeric roll number"}), 400
            attempt_key = f"student:{int(identifier)}"
        else:
            attempt_key = f"admin:{identifier.lower()}"

        accounts = load_accounts()
        attempts_map = accounts.setdefault("login_attempts", {})
        attempt_info = attempts_map.get(attempt_key, {"failures": 0, "locked_until": None})
        now = time.time()

        locked_until = attempt_info.get("locked_until")
        if locked_until and now < locked_until:
            remaining = int(locked_until - now) + 1
            mins = (remaining + 59) // 60
            return jsonify({
                "success": False,
                "message": f"Account temporarily locked due to too many failed attempts. Try again in {mins} minute(s).",
                "lockedUntil": locked_until,
            }), 429

        # Clear expired lock before checking
        if locked_until and now >= locked_until:
            attempt_info = {"failures": 0, "locked_until": None}

        def record_failure():
            failures = int(attempt_info.get("failures", 0)) + 1
            new_info = {"failures": failures, "locked_until": None}
            if failures >= MAX_LOGIN_ATTEMPTS:
                new_info["locked_until"] = now + LOCKOUT_SECONDS
            attempts_map[attempt_key] = new_info
            save_accounts(accounts)
            if new_info["locked_until"]:
                return jsonify({
                    "success": False,
                    "message": "Too many failed login attempts. Login locked for 5 minutes.",
                    "lockedUntil": new_info["locked_until"],
                }), 429
            remaining_tries = MAX_LOGIN_ATTEMPTS - failures
            return jsonify({
                "success": False,
                "message": f"Invalid credentials. {remaining_tries} attempt(s) remaining before 5-minute lockout.",
            }), 401

        if role == "admin":
            admin_acc = accounts.get("admin", {})
            canonical_admin_id = str(admin_acc.get("id", "")).strip().lower()
            if identifier.lower() != canonical_admin_id or not check_password_hash(admin_acc.get("password_hash", ""), password):
                return record_failure()

            # Success
            attempts_map.pop(attempt_key, None)
            save_accounts(accounts)
            session.clear()
            session["role"] = "admin"
            session["user_id"] = admin_acc.get("id")
            csrf_token = secrets.token_hex(32)
            session["csrf_token"] = csrf_token
            return jsonify({
                "success": True,
                "role": "admin",
                "redirect": "./dashboard.html",
                "csrfToken": csrf_token,
            })

        # Student login
        roll_str = str(int(identifier))
        pending_acc = accounts.get("pending", {}).get(roll_str)
        active_acc = accounts.get("students", {}).get(roll_str)

        if active_acc:
            if not check_password_hash(active_acc.get("password_hash", ""), password):
                return record_failure()

            attempts_map.pop(attempt_key, None)
            save_accounts(accounts)
            session.clear()
            session["role"] = "student"
            session["roll"] = int(roll_str)
            csrf_token = secrets.token_hex(32)
            session["csrf_token"] = csrf_token
            return jsonify({
                "success": True,
                "role": "student",
                "redirect": "./student.html",
                "csrfToken": csrf_token,
            })

        if pending_acc:
            if not check_password_hash(pending_acc.get("password_hash", ""), password):
                return record_failure()
            return jsonify({
                "success": False,
                "message": "Your registration is pending administrator approval.",
            }), 403

        return record_failure()

    @flask_app.route("/api/auth/logout", methods=["POST"])
    def auth_logout():
        session.clear()
        new_csrf = secrets.token_hex(32)
        session["csrf_token"] = new_csrf
        return jsonify({"success": True, "csrfToken": new_csrf})

    @flask_app.route("/api/auth/register", methods=["POST"])
    def auth_register():
        data = request.get_json(force=True, silent=True) or {}
        roll_val = data.get("roll")
        name = str(data.get("name", "")).strip()
        branch = str(data.get("branch", "")).strip()
        phone_val = str(data.get("phone", "")).strip()
        password = str(data.get("password", ""))

        try:
            roll = int(roll_val)
            if roll <= 0:
                raise ValueError()
        except (TypeError, ValueError):
            return jsonify({"success": False, "message": "Roll number must be a positive integer"}), 400

        if not name:
            return jsonify({"success": False, "message": "Student name cannot be empty"}), 400
        if not branch:
            return jsonify({"success": False, "message": "Branch cannot be empty"}), 400
        if not phone_val.isdigit() or len(phone_val) != 10:
            return jsonify({"success": False, "message": "Phone number must be exactly 10 digits"}), 400
        if len(password) < 6:
            return jsonify({"success": False, "message": "Password must be at least 6 characters"}), 400

        roll_str = str(roll)
        accounts = load_accounts()

        if roll_str in accounts.get("students", {}):
            return jsonify({
                "success": False,
                "message": f"An active account already exists for Roll No. {roll}.",
            }), 409

        if roll_str in accounts.get("pending", {}):
            return jsonify({
                "success": False,
                "message": f"A registration request for Roll No. {roll} is already pending approval.",
            }), 409

        accounts["pending"][roll_str] = {
            "roll": roll,
            "name": name,
            "branch": branch,
            "phone": int(phone_val),
            "password_hash": generate_password_hash(password),
            "status": "pending",
            "submitted_at": _utc_now_iso(),
        }
        save_accounts(accounts)

        return jsonify({
            "success": True,
            "message": "Registration submitted! Your account will stay pending until an administrator approves it.",
        }), 201

    @flask_app.route("/api/auth/change-password", methods=["POST"])
    @admin_required
    def admin_change_password():
        data = request.get_json(force=True, silent=True) or {}
        current_password = str(data.get("currentPassword", ""))
        new_password = str(data.get("newPassword", ""))

        if not current_password or not new_password:
            return jsonify({"success": False, "message": "Current and new passwords are required"}), 400
        if len(new_password) < 6:
            return jsonify({"success": False, "message": "New password must be at least 6 characters"}), 400

        accounts = load_accounts()
        admin_acc = accounts.get("admin", {})
        if not check_password_hash(admin_acc.get("password_hash", ""), current_password):
            return jsonify({"success": False, "message": "Incorrect current password"}), 400

        admin_acc["password_hash"] = generate_password_hash(new_password)
        admin_acc["updated_at"] = _utc_now_iso()
        accounts["admin"] = admin_acc
        save_accounts(accounts)

        return jsonify({"success": True, "message": "Password updated successfully"})

    # -------------------------------------------------------------
    # STUDENT SELF-SERVICE ENDPOINTS (Session Roll Only)
    # -------------------------------------------------------------

    @flask_app.route("/api/student/me", methods=["GET"])
    @student_required
    def get_my_student_data():
        roll = session.get("roll")
        roll_str = str(roll)
        db = load_db()

        student = next((s for s in db.get("students", []) if s.get("roll") == roll), None)
        if not student:
            return jsonify({"success": False, "message": "Student record not found"}), 404

        # Filter attendance strictly for this student's roll number
        attendance_records = []
        subject_totals = {}
        total_classes = 0
        present_count = 0
        absent_count = 0
        late_count = 0

        attendance = db.get("attendance", {})
        if isinstance(attendance, dict):
            for date_str, subjects_dict in attendance.items():
                if not isinstance(subjects_dict, dict):
                    continue
                for subject, logs in subjects_dict.items():
                    status = None
                    subj_name = subject
                    if isinstance(logs, dict) and roll_str in logs:
                        status = logs[roll_str]
                    elif subject == roll_str and isinstance(logs, str):
                        status = logs
                        subj_name = "General"

                    if status in ("present", "absent", "late"):
                        total_classes += 1
                        if status == "present":
                            present_count += 1
                        elif status == "absent":
                            absent_count += 1
                        elif status == "late":
                            late_count += 1

                        attendance_records.append({
                            "date": date_str,
                            "subject": subj_name,
                            "status": status,
                        })
                        stat_entry = subject_totals.setdefault(
                            subj_name, {"subject": subj_name, "total": 0, "present": 0, "absent": 0, "late": 0}
                        )
                        stat_entry["total"] += 1
                        stat_entry[status] += 1

        attendance_records.sort(key=lambda item: item["date"], reverse=True)
        subject_attendance = []
        for entry in sorted(subject_totals.values(), key=lambda x: x["subject"]):
            pct = round((entry["present"] / entry["total"]) * 100) if entry["total"] > 0 else 0
            entry["percentage"] = pct
            subject_attendance.append(entry)

        overall_pct = round((present_count / total_classes) * 100) if total_classes > 0 else 0

        # Filter results strictly for this student's roll number
        student_results = []
        results = db.get("results", {})
        if isinstance(results, dict):
            for subject, marks_dict in results.items():
                if isinstance(marks_dict, dict) and roll_str in marks_dict:
                    marks_val = marks_dict[roll_str]
                    if isinstance(marks_val, (int, float)):
                        student_results.append({
                            "subject": subject,
                            "marks": marks_val,
                            "grade": _calculate_letter_grade(marks_val),
                        })
        elif isinstance(results, list):
            for item in results:
                if item.get("roll") == roll:
                    marks_val = item.get("marks", 0)
                    student_results.append({
                        "subject": item.get("subject", "Unknown"),
                        "marks": marks_val,
                        "grade": item.get("grade") or _calculate_letter_grade(marks_val),
                    })

        student_results.sort(key=lambda x: x["subject"])
        avg_marks = (
            round(sum(r["marks"] for r in student_results) / len(student_results), 1)
            if student_results
            else None
        )

        return jsonify({
            "success": True,
            "student": student,
            "attendanceSummary": {
                "total": total_classes,
                "present": present_count,
                "absent": absent_count,
                "late": late_count,
                "percentage": overall_pct,
            },
            "subjectAttendance": subject_attendance,
            "attendanceRecords": attendance_records,
            "results": student_results,
            "resultsSummary": {
                "subjectsCount": len(student_results),
                "average": avg_marks,
            },
        })

    @flask_app.route("/api/student/password", methods=["POST"])
    @student_required
    def student_change_password():
        roll_str = str(session.get("roll"))
        data = request.get_json(force=True, silent=True) or {}
        current_password = str(data.get("currentPassword", ""))
        new_password = str(data.get("newPassword", ""))

        if not current_password or not new_password:
            return jsonify({"success": False, "message": "Current and new passwords are required"}), 400
        if len(new_password) < 6:
            return jsonify({"success": False, "message": "New password must be at least 6 characters"}), 400

        accounts = load_accounts()
        student_acc = accounts.get("students", {}).get(roll_str)
        if not student_acc:
            return jsonify({"success": False, "message": "Account not found"}), 404

        if not check_password_hash(student_acc.get("password_hash", ""), current_password):
            return jsonify({"success": False, "message": "Incorrect current password"}), 400

        student_acc["password_hash"] = generate_password_hash(new_password)
        student_acc["updated_at"] = _utc_now_iso()
        accounts["students"][roll_str] = student_acc
        save_accounts(accounts)

        return jsonify({"success": True, "message": "Password updated successfully"})

    # -------------------------------------------------------------
    # ADMIN ACCOUNTS MANAGEMENT ENDPOINTS
    # -------------------------------------------------------------

    @flask_app.route("/api/admin/accounts", methods=["GET"])
    @admin_required
    def admin_list_accounts():
        db = load_db()
        accounts = load_accounts()

        students_by_roll = {str(s.get("roll")): s for s in db.get("students", [])}

        pending_list = []
        for roll_str, p in accounts.get("pending", {}).items():
            existing = students_by_roll.get(roll_str)
            pending_list.append({
                "roll": p.get("roll"),
                "submitted": {
                    "roll": p.get("roll"),
                    "name": p.get("name"),
                    "branch": p.get("branch"),
                    "phone": p.get("phone"),
                },
                "existingStudent": existing,
                "hasConflict": existing is not None,
                "submittedAt": p.get("submitted_at", ""),
            })
        pending_list.sort(key=lambda item: item["roll"])

        active_list = []
        for roll_str, acc in accounts.get("students", {}).items():
            rec = students_by_roll.get(roll_str)
            active_list.append({
                "roll": acc.get("roll"),
                "status": acc.get("status", "active"),
                "createdAt": acc.get("created_at", ""),
                "name": rec.get("name") if rec else "(No record in database)",
                "branch": rec.get("branch") if rec else "—",
                "phone": rec.get("phone") if rec else "—",
            })
        active_list.sort(key=lambda item: item["roll"])

        return jsonify({
            "success": True,
            "pending": pending_list,
            "accounts": active_list,
        })

    @flask_app.route("/api/admin/accounts/pending/<int:roll>/approve", methods=["POST"])
    @admin_required
    def admin_approve_pending(roll):
        data = request.get_json(force=True, silent=True) or {}
        mode = str(data.get("mode", "keep_existing")).strip()
        roll_str = str(roll)

        accounts = load_accounts()
        pending_acc = accounts.get("pending", {}).get(roll_str)
        if not pending_acc:
            return jsonify({"success": False, "message": f"No pending registration found for Roll No. {roll}"}), 404

        db = load_db()
        students = db.get("students", [])
        existing_idx = next((idx for idx, s in enumerate(students) if s.get("roll") == roll), None)

        if existing_idx is None:
            students.append({
                "roll": roll,
                "name": pending_acc.get("name"),
                "branch": pending_acc.get("branch"),
                "phone": pending_acc.get("phone"),
            })
            db["students"] = students
            save_db(db)
        elif mode == "overwrite":
            students[existing_idx] = {
                "roll": roll,
                "name": pending_acc.get("name"),
                "branch": pending_acc.get("branch"),
                "phone": pending_acc.get("phone"),
            }
            db["students"] = students
            save_db(db)

        accounts["students"][roll_str] = {
            "roll": roll,
            "password_hash": pending_acc["password_hash"],
            "status": "active",
            "created_at": _utc_now_iso(),
        }
        del accounts["pending"][roll_str]
        save_accounts(accounts)

        return jsonify({"success": True, "message": f"Student account for Roll No. {roll} approved."})

    @flask_app.route("/api/admin/accounts/pending/<int:roll>/reject", methods=["POST"])
    @admin_required
    def admin_reject_pending(roll):
        roll_str = str(roll)
        accounts = load_accounts()
        if roll_str not in accounts.get("pending", {}):
            return jsonify({"success": False, "message": f"No pending registration found for Roll No. {roll}"}), 404

        del accounts["pending"][roll_str]
        save_accounts(accounts)
        return jsonify({"success": True, "message": f"Registration for Roll No. {roll} rejected."})

    @flask_app.route("/api/admin/accounts/<int:roll>/reset-password", methods=["POST"])
    @admin_required
    def admin_reset_student_password(roll):
        data = request.get_json(force=True, silent=True) or {}
        new_password = str(data.get("newPassword", ""))
        if len(new_password) < 6:
            return jsonify({"success": False, "message": "New password must be at least 6 characters"}), 400

        roll_str = str(roll)
        accounts = load_accounts()
        student_acc = accounts.get("students", {}).get(roll_str)
        if not student_acc:
            return jsonify({"success": False, "message": f"No active account found for Roll No. {roll}"}), 404

        student_acc["password_hash"] = generate_password_hash(new_password)
        student_acc["updated_at"] = _utc_now_iso()
        accounts["students"][roll_str] = student_acc
        accounts.get("login_attempts", {}).pop(f"student:{roll}", None)
        save_accounts(accounts)

        return jsonify({"success": True, "message": f"Password reset for Roll No. {roll}."})

    @flask_app.route("/api/admin/accounts/<int:roll>", methods=["DELETE"])
    @admin_required
    def admin_delete_account(roll):
        roll_str = str(roll)
        accounts = load_accounts()
        existed = False
        if roll_str in accounts.get("students", {}):
            del accounts["students"][roll_str]
            existed = True
        if roll_str in accounts.get("pending", {}):
            del accounts["pending"][roll_str]
            existed = True
        accounts.get("login_attempts", {}).pop(f"student:{roll}", None)

        if not existed:
            return jsonify({"success": False, "message": f"Account for Roll No. {roll} not found"}), 404

        save_accounts(accounts)
        return jsonify({"success": True, "message": f"Account for Roll No. {roll} removed."})

    # -------------------------------------------------------------
    # ADMIN DATA REST API ENDPOINTS
    # -------------------------------------------------------------

    @flask_app.route("/api/database", methods=["GET"])
    @admin_required
    def get_full_database():
        return jsonify(load_db())

    @flask_app.route("/api/students", methods=["GET"])
    @admin_required
    def get_students():
        db = load_db()
        students = db.get("students", [])

        search = request.args.get("search", "").strip().lower()
        branch = request.args.get("branch", "").strip().lower()

        filtered = students
        if search:
            filtered = [
                s for s in filtered
                if search in str(s.get("roll", "")).lower() or search in s.get("name", "").lower()
            ]
        if branch and branch != "all":
            filtered = [s for s in filtered if s.get("branch", "").strip().lower() == branch]

        return jsonify({"success": True, "count": len(filtered), "students": filtered})

    @flask_app.route("/api/students/<int:roll>", methods=["GET"])
    @admin_required
    def get_student_by_roll(roll):
        db = load_db()
        for s in db.get("students", []):
            if s.get("roll") == roll:
                return jsonify({"success": True, "student": s})
        return jsonify({"success": False, "message": f"Student with Roll No. {roll} not found"}), 404

    @flask_app.route("/api/students", methods=["POST"])
    @admin_required
    def add_student():
        data = request.get_json(force=True, silent=True) or {}
        name = str(data.get("name", "")).strip()
        branch = str(data.get("branch", "")).strip()
        roll_val = data.get("roll")
        phone_val = data.get("phone")

        if not name:
            return jsonify({"success": False, "message": "Student name cannot be empty"}), 400
        if not branch:
            return jsonify({"success": False, "message": "Branch cannot be empty"}), 400

        try:
            roll = int(roll_val)
            if roll <= 0:
                raise ValueError()
        except (TypeError, ValueError):
            return jsonify({"success": False, "message": "Roll number must be a positive integer"}), 400

        try:
            phone_str = str(phone_val).strip()
            if not phone_str.isdigit() or len(phone_str) != 10:
                raise ValueError()
            phone = int(phone_str)
        except (TypeError, ValueError):
            return jsonify({"success": False, "message": "Phone number must be exactly 10 digits"}), 400

        db = load_db()
        students = db.get("students", [])

        if any(s.get("roll") == roll for s in students):
            return jsonify({"success": False, "message": f"Roll number {roll} already exists"}), 409

        new_student = {
            "roll": roll,
            "name": name,
            "branch": branch,
            "phone": phone,
        }

        students.append(new_student)
        db["students"] = students
        save_db(db)

        return jsonify({"success": True, "message": "Student registered successfully", "student": new_student}), 201

    @flask_app.route("/api/students/<int:roll>", methods=["PUT"])
    @admin_required
    def update_student(roll):
        data = request.get_json(force=True, silent=True) or {}
        name = str(data.get("name", "")).strip()
        branch = str(data.get("branch", "")).strip()
        phone_val = data.get("phone")

        if not name:
            return jsonify({"success": False, "message": "Student name cannot be empty"}), 400
        if not branch:
            return jsonify({"success": False, "message": "Branch cannot be empty"}), 400

        try:
            phone_str = str(phone_val).strip()
            if not phone_str.isdigit() or len(phone_str) != 10:
                raise ValueError()
            phone = int(phone_str)
        except (TypeError, ValueError):
            return jsonify({"success": False, "message": "Phone number must be exactly 10 digits"}), 400

        db = load_db()
        students = db.get("students", [])

        student_index = next((idx for idx, s in enumerate(students) if s.get("roll") == roll), None)
        if student_index is None:
            return jsonify({"success": False, "message": f"Student with Roll No. {roll} not found"}), 404

        students[student_index]["name"] = name
        students[student_index]["branch"] = branch
        students[student_index]["phone"] = phone

        db["students"] = students
        save_db(db)

        return jsonify({"success": True, "message": "Student updated successfully", "student": students[student_index]})

    @flask_app.route("/api/students/<int:roll>", methods=["DELETE"])
    @admin_required
    def delete_student(roll):
        db = load_db()
        students = db.get("students", [])

        original_len = len(students)
        students = [s for s in students if s.get("roll") != roll]

        if len(students) == original_len:
            return jsonify({"success": False, "message": f"Student with Roll No. {roll} not found"}), 404

        db["students"] = students

        # Cascade deletion to results
        results = db.get("results", {})
        if isinstance(results, dict):
            for subject, marks_dict in results.items():
                if isinstance(marks_dict, dict) and str(roll) in marks_dict:
                    del marks_dict[str(roll)]
        elif isinstance(results, list):
            db["results"] = [r for r in results if r.get("roll") != roll]

        # Cascade deletion to attendance
        attendance = db.get("attendance", {})
        if isinstance(attendance, dict):
            for date_str, subjects_dict in attendance.items():
                if isinstance(subjects_dict, dict):
                    for subj_or_roll, content in list(subjects_dict.items()):
                        if isinstance(content, dict) and str(roll) in content:
                            del content[str(roll)]
                        elif subj_or_roll == str(roll):
                            del subjects_dict[subj_or_roll]

        save_db(db)

        # Cascade deletion to student login/pending account
        roll_str = str(roll)
        accounts = load_accounts()
        changed = False
        if roll_str in accounts.get("students", {}):
            del accounts["students"][roll_str]
            changed = True
        if roll_str in accounts.get("pending", {}):
            del accounts["pending"][roll_str]
            changed = True
        if f"student:{roll}" in accounts.get("login_attempts", {}):
            del accounts["login_attempts"][f"student:{roll}"]
            changed = True
        if changed:
            save_accounts(accounts)

        return jsonify({"success": True, "message": f"Student with Roll No. {roll} deleted successfully"})

    @flask_app.route("/api/attendance", methods=["GET"])
    @admin_required
    def get_attendance():
        db = load_db()
        return jsonify({"success": True, "attendance": db.get("attendance", {})})

    @flask_app.route("/api/attendance", methods=["POST"])
    @admin_required
    def save_attendance():
        data = request.get_json(force=True, silent=True) or {}
        date_str = data.get("date")
        subject = data.get("subject")
        records = data.get("records")

        if not date_str or not subject or not isinstance(records, dict):
            return jsonify({"success": False, "message": "Invalid attendance payload"}), 400

        for roll_key, status in records.items():
            if status not in ("present", "absent", "late"):
                return jsonify({"success": False, "message": "Invalid attendance status value"}), 400

        db = load_db()
        attendance = db.get("attendance", {})
        if date_str not in attendance or not isinstance(attendance[date_str], dict):
            attendance[date_str] = {}

        attendance[date_str][subject] = records
        db["attendance"] = attendance
        save_db(db)

        return jsonify({"success": True, "message": f"Attendance saved for {subject} on {date_str}"})

    @flask_app.route("/api/results", methods=["GET"])
    @admin_required
    def get_results():
        db = load_db()
        return jsonify({"success": True, "results": db.get("results", {})})

    @flask_app.route("/api/results", methods=["POST"])
    @admin_required
    def save_results():
        data = request.get_json(force=True, silent=True) or {}
        subject = data.get("subject")
        records = data.get("records")

        if not subject or not isinstance(records, dict):
            return jsonify({"success": False, "message": "Invalid results payload"}), 400

        sanitized_records = {}
        for roll_key, mark in records.items():
            try:
                m = int(mark)
                if m < 0 or m > 100:
                    raise ValueError()
                sanitized_records[str(roll_key)] = m
            except (TypeError, ValueError):
                return jsonify({"success": False, "message": "Marks must be integers between 0 and 100"}), 400

        db = load_db()
        results = db.get("results", {})
        if not isinstance(results, dict):
            results = {}

        results[subject] = sanitized_records
        db["results"] = results
        save_db(db)

        return jsonify({"success": True, "message": f"Results saved for {subject}"})

    @flask_app.route("/api/stats", methods=["GET"])
    @admin_required
    def get_stats():
        db = load_db()
        students = db.get("students", [])
        attendance = db.get("attendance", {})
        results = db.get("results", {})

        total_students = len(students)
        unique_branches = len({s.get("branch", "").strip().lower() for s in students if s.get("branch")})

        total_grades = 0
        if isinstance(results, dict):
            for subject, marks_dict in results.items():
                if isinstance(marks_dict, dict):
                    total_grades += len(marks_dict)
        elif isinstance(results, list):
            total_grades = len(results)

        total_attendance_days = 0
        present_count = 0
        if isinstance(attendance, dict):
            for date_str, daily_logs in attendance.items():
                if isinstance(daily_logs, dict):
                    for key, val in daily_logs.items():
                        if isinstance(val, dict):
                            for roll_str, status in val.items():
                                total_attendance_days += 1
                                if status == "present":
                                    present_count += 1
                        elif val == "present":
                            total_attendance_days += 1
                            present_count += 1
                        else:
                            total_attendance_days += 1

        attendance_rate = (
            round((present_count / total_attendance_days) * 100) if total_attendance_days > 0 else 0
        )

        recent_students = students[-5:] if len(students) >= 5 else students

        return jsonify({
            "success": True,
            "totalStudents": total_students,
            "totalBranches": unique_branches,
            "totalGrades": total_grades,
            "attendanceRate": attendance_rate,
            "recentStudents": recent_students,
        })

    @flask_app.route("/api/profile", methods=["GET"])
    @admin_required
    def get_profile():
        db = load_db()
        accounts = load_accounts()
        profile = dict(db.get("adminProfile", {}))
        profile["adminId"] = accounts.get("admin", {}).get("id", "admin")
        return jsonify({"success": True, "profile": profile})

    @flask_app.route("/api/profile", methods=["POST"])
    @admin_required
    def save_profile():
        data = request.get_json(force=True, silent=True) or {}
        db = load_db()
        profile = db.get("adminProfile", {})
        for field in ("name", "role", "department", "email", "joinDate"):
            if field in data:
                profile[field] = str(data[field]).strip()
        db["adminProfile"] = profile
        save_db(db)
        return jsonify({"success": True, "message": "Profile updated successfully", "profile": profile})

    @flask_app.route("/api/reset", methods=["POST"])
    @admin_required
    def reset_database():
        data = request.get_json(force=True, silent=True) or {}
        reset_type = data.get("type", "factory_reset")

        db = load_db()
        if reset_type == "clear_students":
            db["students"] = []
            db["attendance"] = {}
            db["results"] = {}
        else:
            db = json.loads(json.dumps(DEFAULT_DB))

        save_db(db)

        accounts = load_accounts()
        accounts["students"] = {}
        accounts["pending"] = {}
        for k in list(accounts.get("login_attempts", {}).keys()):
            if k.startswith("student:"):
                del accounts["login_attempts"][k]
        save_accounts(accounts)

        return jsonify({"success": True, "message": "Database reset completed"})

    # -------------------------------------------------------------
    # RESTRICTED STATIC FILE & ROLE-GUARDED PAGE SERVING
    # -------------------------------------------------------------

    def _serve_page(page_name):
        role = session.get("role")
        if page_name in ADMIN_PAGES:
            if not role:
                return redirect("/login.html")
            if role != "admin":
                return redirect("/student.html")
        elif page_name in STUDENT_PAGES:
            if not role:
                return redirect("/login.html")
            if role != "student":
                return redirect("/dashboard.html")
        elif page_name in ("login.html", "register.html"):
            if role == "admin":
                return redirect("/dashboard.html")
            if role == "student":
                return redirect("/student.html")

        return send_from_directory(BASE_DIR, page_name)

    @flask_app.route("/")
    def index():
        return _serve_page("index.html")

    @flask_app.route("/<path:path>")
    def serve_static(path):
        clean_path = path.strip("/")
        if not clean_path:
            return _serve_page("index.html")

        # Allowlist CSS files
        if clean_path.startswith("css/"):
            filename = clean_path[4:]
            if "/" not in filename and filename in ALLOWED_CSS:
                return send_from_directory(os.path.join(BASE_DIR, "css"), filename)
            return jsonify({"success": False, "message": "Not found"}), 404

        # Allowlist JS files
        if clean_path.startswith("js/"):
            filename = clean_path[3:]
            if "/" not in filename and filename in ALLOWED_JS:
                return send_from_directory(os.path.join(BASE_DIR, "js"), filename)
            return jsonify({"success": False, "message": "Not found"}), 404

        # Only top-level allowlisted HTML pages
        if "/" not in clean_path:
            candidate = clean_path if clean_path.endswith(".html") else f"{clean_path}.html"
            if candidate in PUBLIC_PAGES or candidate in ADMIN_PAGES or candidate in STUDENT_PAGES:
                return _serve_page(candidate)

        return jsonify({"success": False, "message": "Forbidden or not found"}), 404

    return flask_app


app = create_app()


def _cli_reset_admin(args):
    data_dir = os.path.abspath(args.data_dir or os.environ.get("EDUPORTAL_DATA_DIR") or DEFAULT_DATA_DIR)
    new_password = args.password or os.environ.get("ADMIN_PASSWORD", "")
    if not new_password:
        pw1 = getpass.getpass("Enter new admin password (min 6 chars): ")
        pw2 = getpass.getpass("Confirm new admin password: ")
        if pw1 != pw2:
            print("Error: Passwords do not match.")
            raise SystemExit(1)
        new_password = pw1
    try:
        admin_id = reset_admin_password(data_dir, new_password, new_admin_id=args.admin_id)
        print(f"SUCCESS: Password updated for admin '{admin_id}'.")
    except ValueError as exc:
        print(f"Error: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EduPortal Server & Admin CLI")
    parser.add_argument("--reset-admin", action="store_true", help="Reset the administrator password")
    parser.add_argument("--admin-id", type=str, default=None, help="Optionally update admin ID during reset")
    parser.add_argument("--password", type=str, default=None, help="New admin password (for --reset-admin)")
    parser.add_argument("--data-dir", type=str, default=None, help="Custom data directory")
    cli_args = parser.parse_args()

    if cli_args.reset_admin:
        _cli_reset_admin(cli_args)
    else:
        print("\n" + "=" * 60)
        print("   EduPortal - Student Management System Server Running")
        print("=" * 60)
        print(f" Database JSON: {app.config['DB_FILE']}")
        print(" Web Portal:    http://127.0.0.1:5000")
        print(" API Base:      http://127.0.0.1:5000/api")
        print("=" * 60 + "\n")
        app.run(host="127.0.0.1", port=5000, debug=False)

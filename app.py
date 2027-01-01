"""
EduPortal - Student Management System Backend
Flask-based REST API and static server backed by Supabase Postgres,
with role-based authentication, session cookies, CSRF protection,
and login rate limiting.
"""

import argparse
import getpass
import os
import secrets
import time
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, request, send_from_directory, session
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from db_store import (
    REQUIRED_APP_ENV_VARS,
    REQUIRED_DB_ENV_VARS,
    SupabaseStore,
    SupabaseStoreError,
    validate_required_env,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if os.environ.get("EDUPORTAL_SKIP_DOTENV") != "1":
    load_dotenv(os.path.join(BASE_DIR, ".env"))

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 5 * 60  # 5 minutes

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


def create_app(store=None):
    validate_required_env(REQUIRED_APP_ENV_VARS)

    resolved_store = store or SupabaseStore()
    resolved_store.ensure_admin_exists(
        os.environ.get("ADMIN_ID", ""),
        os.environ.get("ADMIN_PASSWORD", ""),
    )

    flask_app = Flask(__name__, static_folder=None)
    flask_app.wsgi_app = ProxyFix(flask_app.wsgi_app, x_proto=1, x_host=1)
    flask_app.config["SECRET_KEY"] = os.environ["SECRET_KEY"].strip()
    flask_app.config["SESSION_COOKIE_HTTPONLY"] = True
    flask_app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    flask_app.config["SESSION_COOKIE_SECURE"] = bool(
        os.environ.get("VERCEL") or os.environ.get("SESSION_COOKIE_SECURE") == "1"
    )
    flask_app.config["SESSION_COOKIE_NAME"] = "eduportal_session"
    flask_app.config["STORE"] = resolved_store

    def get_store():
        return flask_app.config["STORE"]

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

    @flask_app.errorhandler(SupabaseStoreError)
    def handle_store_error(err):
        status = err.status_code if err.status_code >= 500 else 500
        return jsonify({"success": False, "message": "Server error"}), status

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
        return jsonify({"status": "ok", "message": "EduPortal backend server is active", "version": "3.0.0"})

    @flask_app.route("/api/auth/me", methods=["GET"])
    def auth_me():
        csrf_token = get_or_create_csrf_token()
        role = session.get("role")
        db = get_store()

        if role == "admin":
            profile = db.get_profile()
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
            student = db.get_student(roll)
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

        db = get_store()
        attempt_info = db.get_login_attempt(attempt_key)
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

        if locked_until and now >= locked_until:
            attempt_info = {"failures": 0, "locked_until": None}

        def record_failure():
            failures = int(attempt_info.get("failures", 0)) + 1
            new_locked_until = (now + LOCKOUT_SECONDS) if failures >= MAX_LOGIN_ATTEMPTS else None
            db.set_login_attempt(attempt_key, failures, new_locked_until)
            if new_locked_until:
                return jsonify({
                    "success": False,
                    "message": "Too many failed login attempts. Login locked for 5 minutes.",
                    "lockedUntil": new_locked_until,
                }), 429
            remaining_tries = MAX_LOGIN_ATTEMPTS - failures
            return jsonify({
                "success": False,
                "message": f"Invalid credentials. {remaining_tries} attempt(s) remaining before 5-minute lockout.",
            }), 401

        if role == "admin":
            admin_acc = db.get_admin_account() or {}
            canonical_admin_id = str(admin_acc.get("id", "")).strip().lower()
            if (
                not canonical_admin_id
                or identifier.lower() != canonical_admin_id
                or not check_password_hash(admin_acc.get("password_hash", ""), password)
            ):
                return record_failure()

            db.clear_login_attempt(attempt_key)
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
        roll_int = int(identifier)
        active_acc = db.get_student_account(roll_int)
        pending_acc = db.get_pending_registration(roll_int)

        if active_acc:
            if not check_password_hash(active_acc.get("password_hash", ""), password):
                return record_failure()

            db.clear_login_attempt(attempt_key)
            session.clear()
            session["role"] = "student"
            session["roll"] = roll_int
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

        db = get_store()
        if db.get_student_account(roll):
            return jsonify({
                "success": False,
                "message": f"An active account already exists for Roll No. {roll}.",
            }), 409

        if db.get_pending_registration(roll):
            return jsonify({
                "success": False,
                "message": f"A registration request for Roll No. {roll} is already pending approval.",
            }), 409

        db.create_pending_registration(
            roll=roll,
            name=name,
            branch=branch,
            phone=int(phone_val),
            password_hash=generate_password_hash(password),
        )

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

        db = get_store()
        admin_acc = db.get_admin_account() or {}
        if not check_password_hash(admin_acc.get("password_hash", ""), current_password):
            return jsonify({"success": False, "message": "Incorrect current password"}), 400

        db.reset_admin_password(new_password)
        return jsonify({"success": True, "message": "Password updated successfully"})

    # -------------------------------------------------------------
    # STUDENT SELF-SERVICE ENDPOINTS (Session Roll Only)
    # -------------------------------------------------------------

    @flask_app.route("/api/student/me", methods=["GET"])
    @student_required
    def get_my_student_data():
        roll = int(session.get("roll"))
        db = get_store()

        student = db.get_student(roll)
        if not student:
            return jsonify({"success": False, "message": "Student record not found"}), 404

        att_rows = db.get_student_attendance_rows(roll)
        attendance_records = []
        subject_totals = {}
        total_classes = 0
        present_count = 0
        absent_count = 0
        late_count = 0

        for row in att_rows:
            date_str = str(row["att_date"])[:10]
            subj_name = row["subject"]
            status = row["status"]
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

        res_rows = db.get_student_results_rows(roll)
        student_results = []
        for row in res_rows:
            marks_val = int(row["marks"])
            student_results.append({
                "subject": row["subject"],
                "marks": marks_val,
                "grade": _calculate_letter_grade(marks_val),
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
        roll = int(session.get("roll"))
        data = request.get_json(force=True, silent=True) or {}
        current_password = str(data.get("currentPassword", ""))
        new_password = str(data.get("newPassword", ""))

        if not current_password or not new_password:
            return jsonify({"success": False, "message": "Current and new passwords are required"}), 400
        if len(new_password) < 6:
            return jsonify({"success": False, "message": "New password must be at least 6 characters"}), 400

        db = get_store()
        student_acc = db.get_student_account(roll)
        if not student_acc:
            return jsonify({"success": False, "message": "Account not found"}), 404

        if not check_password_hash(student_acc.get("password_hash", ""), current_password):
            return jsonify({"success": False, "message": "Incorrect current password"}), 400

        db.upsert_student_account(
            roll,
            generate_password_hash(new_password),
            created_at=student_acc.get("created_at"),
        )
        return jsonify({"success": True, "message": "Password updated successfully"})

    # -------------------------------------------------------------
    # ADMIN ACCOUNTS MANAGEMENT ENDPOINTS
    # -------------------------------------------------------------

    @flask_app.route("/api/admin/accounts", methods=["GET"])
    @admin_required
    def admin_list_accounts():
        db = get_store()
        students = db.list_students()
        students_by_roll = {int(s["roll"]): s for s in students}

        pending_list = []
        for p in db.list_pending_registrations():
            roll_int = int(p["roll"])
            existing = students_by_roll.get(roll_int)
            pending_list.append({
                "roll": roll_int,
                "submitted": {
                    "roll": roll_int,
                    "name": p["name"],
                    "branch": p["branch"],
                    "phone": p["phone"],
                },
                "existingStudent": existing,
                "hasConflict": existing is not None,
                "submittedAt": p.get("submitted_at", ""),
            })

        active_list = []
        for acc in db.list_student_accounts():
            roll_int = int(acc["roll"])
            rec = students_by_roll.get(roll_int)
            active_list.append({
                "roll": roll_int,
                "status": acc.get("status", "active"),
                "createdAt": acc.get("created_at", ""),
                "name": rec.get("name") if rec else "(No record in database)",
                "branch": rec.get("branch") if rec else "—",
                "phone": rec.get("phone") if rec else "—",
            })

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

        db = get_store()
        pending_acc = db.get_pending_registration(roll)
        if not pending_acc:
            return jsonify({"success": False, "message": f"No pending registration found for Roll No. {roll}"}), 404

        existing = db.get_student(roll)
        if existing is None:
            db.add_student(roll, pending_acc["name"], pending_acc["branch"], pending_acc["phone"])
        elif mode == "overwrite":
            db.update_student(roll, pending_acc["name"], pending_acc["branch"], pending_acc["phone"])

        db.upsert_student_account(roll, pending_acc["password_hash"])
        db.delete_pending_registration(roll)

        return jsonify({"success": True, "message": f"Student account for Roll No. {roll} approved."})

    @flask_app.route("/api/admin/accounts/pending/<int:roll>/reject", methods=["POST"])
    @admin_required
    def admin_reject_pending(roll):
        db = get_store()
        if not db.delete_pending_registration(roll):
            return jsonify({"success": False, "message": f"No pending registration found for Roll No. {roll}"}), 404
        return jsonify({"success": True, "message": f"Registration for Roll No. {roll} rejected."})

    @flask_app.route("/api/admin/accounts/<int:roll>/reset-password", methods=["POST"])
    @admin_required
    def admin_reset_student_password(roll):
        data = request.get_json(force=True, silent=True) or {}
        new_password = str(data.get("newPassword", ""))
        if len(new_password) < 6:
            return jsonify({"success": False, "message": "New password must be at least 6 characters"}), 400

        db = get_store()
        student_acc = db.get_student_account(roll)
        if not student_acc:
            return jsonify({"success": False, "message": f"No active account found for Roll No. {roll}"}), 404

        db.upsert_student_account(
            roll,
            generate_password_hash(new_password),
            created_at=student_acc.get("created_at"),
        )
        db.clear_login_attempt(f"student:{roll}")

        return jsonify({"success": True, "message": f"Password reset for Roll No. {roll}."})

    @flask_app.route("/api/admin/accounts/<int:roll>", methods=["DELETE"])
    @admin_required
    def admin_delete_account(roll):
        db = get_store()
        if not db.delete_student_account_only(roll):
            return jsonify({"success": False, "message": f"Account for Roll No. {roll} not found"}), 404
        return jsonify({"success": True, "message": f"Account for Roll No. {roll} removed."})

    # -------------------------------------------------------------
    # ADMIN DATA REST API ENDPOINTS
    # -------------------------------------------------------------

    @flask_app.route("/api/database", methods=["GET"])
    @admin_required
    def get_full_database():
        db = get_store()
        return jsonify({
            "students": db.list_students(),
            "attendance": db.get_attendance_map(),
            "results": db.get_results_map(),
            "adminProfile": db.get_profile(),
        })

    @flask_app.route("/api/students", methods=["GET"])
    @admin_required
    def get_students():
        search = request.args.get("search", "").strip()
        branch = request.args.get("branch", "").strip()
        filtered = get_store().list_students(search=search, branch=branch)
        return jsonify({"success": True, "count": len(filtered), "students": filtered})

    @flask_app.route("/api/students/<int:roll>", methods=["GET"])
    @admin_required
    def get_student_by_roll(roll):
        student = get_store().get_student(roll)
        if student:
            return jsonify({"success": True, "student": student})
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

        db = get_store()
        if db.get_student(roll):
            return jsonify({"success": False, "message": f"Roll number {roll} already exists"}), 409

        new_student = db.add_student(roll, name, branch, phone)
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

        updated = get_store().update_student(roll, name, branch, phone)
        if not updated:
            return jsonify({"success": False, "message": f"Student with Roll No. {roll} not found"}), 404

        return jsonify({"success": True, "message": "Student updated successfully", "student": updated})

    @flask_app.route("/api/students/<int:roll>", methods=["DELETE"])
    @admin_required
    def delete_student(roll):
        deleted, _ = get_store().delete_student(roll)
        if not deleted:
            return jsonify({"success": False, "message": f"Student with Roll No. {roll} not found"}), 404
        return jsonify({"success": True, "message": f"Student with Roll No. {roll} deleted successfully"})

    @flask_app.route("/api/attendance", methods=["GET"])
    @admin_required
    def get_attendance():
        return jsonify({"success": True, "attendance": get_store().get_attendance_map()})

    @flask_app.route("/api/attendance", methods=["POST"])
    @admin_required
    def save_attendance():
        data = request.get_json(force=True, silent=True) or {}
        date_str = data.get("date")
        subject = data.get("subject")
        records = data.get("records")

        if not date_str or not subject or not isinstance(records, dict):
            return jsonify({"success": False, "message": "Invalid attendance payload"}), 400

        for _, status in records.items():
            if status not in ("present", "absent", "late"):
                return jsonify({"success": False, "message": "Invalid attendance status value"}), 400

        get_store().save_attendance(str(date_str), str(subject), records)
        return jsonify({"success": True, "message": f"Attendance saved for {subject} on {date_str}"})

    @flask_app.route("/api/results", methods=["GET"])
    @admin_required
    def get_results():
        return jsonify({"success": True, "results": get_store().get_results_map()})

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

        get_store().save_results(str(subject), sanitized_records)
        return jsonify({"success": True, "message": f"Results saved for {subject}"})

    @flask_app.route("/api/stats", methods=["GET"])
    @admin_required
    def get_stats():
        db = get_store()
        students = db.list_students()
        attendance = db.get_attendance_map()
        results = db.get_results_map()

        total_students = len(students)
        unique_branches = len({s.get("branch", "").strip().lower() for s in students if s.get("branch")})

        total_grades = sum(len(marks_dict) for marks_dict in results.values() if isinstance(marks_dict, dict))

        total_attendance_days = 0
        present_count = 0
        for daily_logs in attendance.values():
            if not isinstance(daily_logs, dict):
                continue
            for val in daily_logs.values():
                if isinstance(val, dict):
                    for status in val.values():
                        total_attendance_days += 1
                        if status == "present":
                            present_count += 1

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
        db = get_store()
        profile = db.get_profile()
        admin_acc = db.get_admin_account() or {}
        profile["adminId"] = admin_acc.get("id", "")
        return jsonify({"success": True, "profile": profile})

    @flask_app.route("/api/profile", methods=["POST"])
    @admin_required
    def save_profile():
        data = request.get_json(force=True, silent=True) or {}
        profile = get_store().save_profile(data)
        return jsonify({"success": True, "message": "Profile updated successfully", "profile": profile})

    @flask_app.route("/api/reset", methods=["POST"])
    @admin_required
    def reset_database():
        data = request.get_json(force=True, silent=True) or {}
        reset_type = data.get("type", "factory_reset")
        get_store().reset_database(reset_type=reset_type)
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

        if clean_path.startswith("css/"):
            filename = clean_path[4:]
            if "/" not in filename and filename in ALLOWED_CSS:
                return send_from_directory(os.path.join(BASE_DIR, "css"), filename)
            return jsonify({"success": False, "message": "Not found"}), 404

        if clean_path.startswith("js/"):
            filename = clean_path[3:]
            if "/" not in filename and filename in ALLOWED_JS:
                return send_from_directory(os.path.join(BASE_DIR, "js"), filename)
            return jsonify({"success": False, "message": "Not found"}), 404

        if "/" not in clean_path:
            candidate = clean_path if clean_path.endswith(".html") else f"{clean_path}.html"
            if candidate in PUBLIC_PAGES or candidate in ADMIN_PAGES or candidate in STUDENT_PAGES:
                return _serve_page(candidate)

        return jsonify({"success": False, "message": "Forbidden or not found"}), 404

    return flask_app


app = None if os.environ.get("EDUPORTAL_SKIP_MODULE_APP") == "1" else create_app()


def _cli_reset_admin(args):
    validate_required_env(REQUIRED_DB_ENV_VARS)
    store = SupabaseStore()
    new_password = args.password or os.environ.get("ADMIN_PASSWORD", "")
    if not new_password:
        pw1 = getpass.getpass("Enter new admin password (min 6 chars): ")
        pw2 = getpass.getpass("Confirm new admin password: ")
        if pw1 != pw2:
            print("Error: Passwords do not match.")
            raise SystemExit(1)
        new_password = pw1
    try:
        admin_id = store.reset_admin_password(new_password, new_admin_id=args.admin_id)
        print(f"SUCCESS: Password updated for admin '{admin_id}'.")
    except ValueError as exc:
        print(f"Error: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EduPortal Server & Admin CLI")
    parser.add_argument("--reset-admin", action="store_true", help="Reset the administrator password")
    parser.add_argument("--admin-id", type=str, default=None, help="Optionally update admin ID during reset")
    parser.add_argument("--password", type=str, default=None, help="New admin password (for --reset-admin)")
    cli_args = parser.parse_args()

    if cli_args.reset_admin:
        _cli_reset_admin(cli_args)
    else:
        if app is None:
            app = create_app()
        print("\n" + "=" * 60)
        print("   EduPortal - Student Management System Server Running")
        print("=" * 60)
        print(" Database:      Supabase Postgres")
        print(" Web Portal:    http://127.0.0.1:5000")
        print(" API Base:      http://127.0.0.1:5000/api")
        print("=" * 60 + "\n")
        app.run(host="127.0.0.1", port=5000, debug=False)

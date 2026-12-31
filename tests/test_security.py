import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import create_app, reset_admin_password  # noqa: E402
from student_management_system import delete_student_by_roll  # noqa: E402


def _get_csrf(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 200
    data = res.get_json()
    return data["csrfToken"], data


def _login(client, role, identifier, password):
    csrf, _ = _get_csrf(client)
    return client.post(
        "/api/auth/login",
        json={"role": role, "identifier": identifier, "password": password},
        headers={"X-CSRF-Token": csrf},
    )


@pytest.fixture
def work_dir():
    base = Path(PROJECT_ROOT) / "tests" / ".tmp"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"run_{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def isolated_app(work_dir, monkeypatch):
    monkeypatch.setenv("ADMIN_ID", "testadmin")
    monkeypatch.setenv("ADMIN_PASSWORD", "AdminPass123!")
    data_dir = work_dir / "data"
    flask_app = create_app(data_dir=str(data_dir))
    flask_app.config["TESTING"] = True
    return flask_app, data_dir


def test_first_run_files_and_hashing(work_dir, monkeypatch, capsys):
    monkeypatch.setenv("ADMIN_ID", "rootadmin")
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    data_dir = work_dir / "fresh_data"

    create_app(data_dir=str(data_dir))
    captured = capsys.readouterr()

    assert "rootadmin" in captured.out
    assert "Password :" in captured.out

    accounts_path = data_dir / "accounts.json"
    secret_path = data_dir / "secret.key"
    assert accounts_path.exists()
    assert secret_path.exists()

    accounts = json.loads(accounts_path.read_text(encoding="utf-8"))
    assert accounts["admin"]["id"] == "rootadmin"
    assert accounts["admin"]["password_hash"].startswith(("scrypt:", "pbkdf2:"))


def test_logged_out_cannot_read_any_data_or_admin_pages(isolated_app):
    flask_app, _ = isolated_app
    client = flask_app.test_client()

    protected_gets = [
        "/api/database",
        "/api/students",
        "/api/students/101",
        "/api/attendance",
        "/api/results",
        "/api/stats",
        "/api/profile",
        "/api/admin/accounts",
        "/api/student/me",
    ]
    for endpoint in protected_gets:
        res = client.get(endpoint)
        assert res.status_code == 401, f"Expected 401 for {endpoint}, got {res.status_code}"

    for page in [
        "/dashboard.html",
        "/students.html",
        "/add-student.html",
        "/edit-student.html",
        "/attendance.html",
        "/results.html",
        "/profile.html",
        "/accounts.html",
        "/student.html",
    ]:
        res = client.get(page, follow_redirects=False)
        assert res.status_code == 302, f"Expected redirect for {page}"
        assert "/login.html" in res.headers["Location"]


def test_data_and_source_files_cannot_be_downloaded(isolated_app):
    flask_app, _ = isolated_app
    client = flask_app.test_client()

    forbidden_paths = [
        "/data/database.json",
        "/data/accounts.json",
        "/data/secret.key",
        "/app.py",
        "/student_management_system.py",
        "/README.md",
        "/.gitignore",
        "/tests/test_security.py",
    ]
    for path in forbidden_paths:
        res = client.get(path)
        assert res.status_code in (403, 404), f"Path {path} was downloadable ({res.status_code})"


def test_cookie_flags_csrf_and_no_wildcard_cors(isolated_app):
    flask_app, _ = isolated_app
    client = flask_app.test_client()

    assert flask_app.debug is False

    # Without CSRF token, POST is rejected
    res = client.post("/api/auth/login", json={"role": "admin", "identifier": "testadmin", "password": "AdminPass123!"})
    assert res.status_code == 403

    # With CSRF token, login succeeds and sets HttpOnly, SameSite=Lax cookie without wildcard CORS
    res = _login(client, "admin", "testadmin", "AdminPass123!")
    assert res.status_code == 200
    assert res.headers.get("Access-Control-Allow-Origin") is None

    cookies = res.headers.getlist("Set-Cookie")
    assert any("HttpOnly" in c and "SameSite=Lax" in c for c in cookies)


def test_login_lockout_after_5_wrong_attempts(isolated_app):
    flask_app, data_dir = isolated_app
    client = flask_app.test_client()

    for _ in range(4):
        res = _login(client, "admin", "testadmin", "WrongPassword")
        assert res.status_code == 401

    # 5th wrong attempt triggers 5-minute lockout
    res = _login(client, "admin", "testadmin", "WrongPassword")
    assert res.status_code == 429

    # Even the correct password is blocked while locked
    res = _login(client, "admin", "testadmin", "AdminPass123!")
    assert res.status_code == 429

    # Reset admin password clears lockout
    reset_admin_password(str(data_dir), "NewAdminPass123!")
    res = _login(client, "admin", "testadmin", "NewAdminPass123!")
    assert res.status_code == 200


def test_pending_account_cannot_login_and_conflict_approval(isolated_app):
    flask_app, _ = isolated_app
    student_client = flask_app.test_client()
    admin_client = flask_app.test_client()

    # Register for an existing roll number (101 exists in DEFAULT_DB)
    csrf_stu, _ = _get_csrf(student_client)
    res = student_client.post(
        "/api/auth/register",
        json={
            "roll": 101,
            "name": "Fake Aarav",
            "branch": "Civil Engineering",
            "phone": "9999988888",
            "password": "StudentPass123!",
        },
        headers={"X-CSRF-Token": csrf_stu},
    )
    assert res.status_code == 201

    # Pending account cannot log in even with right password
    res = _login(student_client, "student", "101", "StudentPass123!")
    assert res.status_code == 403
    assert student_client.get("/api/student/me").status_code == 401

    # Admin inspects accounts and sees stored vs submitted side-by-side conflict
    res = _login(admin_client, "admin", "testadmin", "AdminPass123!")
    assert res.status_code == 200
    csrf_admin, _ = _get_csrf(admin_client)

    acc_res = admin_client.get("/api/admin/accounts")
    assert acc_res.status_code == 200
    acc_data = acc_res.get_json()
    assert len(acc_data["pending"]) == 1
    pending_101 = acc_data["pending"][0]
    assert pending_101["hasConflict"] is True
    assert pending_101["existingStudent"]["name"] == "Aarav Sharma"
    assert pending_101["submitted"]["name"] == "Fake Aarav"

    # Admin approves while keeping stored record
    res = admin_client.post(
        "/api/admin/accounts/pending/101/approve",
        json={"mode": "keep_existing"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert res.status_code == 200

    # Student can now log in and sees stored record
    res = _login(student_client, "student", "101", "StudentPass123!")
    assert res.status_code == 200


def test_new_student_approval_rejection_and_admin_account_controls(isolated_app):
    flask_app, _ = isolated_app
    admin_client = flask_app.test_client()
    assert _login(admin_client, "admin", "testadmin", "AdminPass123!").status_code == 200
    csrf_admin, _ = _get_csrf(admin_client)

    # Register new roll 301 and 302
    for roll in (301, 302):
        c = flask_app.test_client()
        csrf, _ = _get_csrf(c)
        assert c.post(
            "/api/auth/register",
            json={
                "roll": roll,
                "name": f"New Student {roll}",
                "branch": "Computer Science",
                "phone": "9876543210",
                "password": "InitPass123!",
            },
            headers={"X-CSRF-Token": csrf},
        ).status_code == 201

    # Approve 301 -> creates record in database.json
    assert admin_client.post(
        "/api/admin/accounts/pending/301/approve",
        json={},
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200
    stu_res = admin_client.get("/api/students/301")
    assert stu_res.status_code == 200
    assert stu_res.get_json()["student"]["name"] == "New Student 301"

    # Reject 302 -> cannot log in and not created in database.json
    assert admin_client.post(
        "/api/admin/accounts/pending/302/reject",
        json={},
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200
    assert admin_client.get("/api/students/302").status_code == 404

    # Admin resets 301's password
    assert admin_client.post(
        "/api/admin/accounts/301/reset-password",
        json={"newPassword": "ResetPass999!"},
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200

    c301 = flask_app.test_client()
    assert _login(c301, "student", "301", "ResetPass999!").status_code == 200

    # Admin removes 301's account (academic record remains, login fails)
    assert admin_client.delete(
        "/api/admin/accounts/301",
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200
    assert _login(c301, "student", "301", "ResetPass999!").status_code == 401
    assert admin_client.get("/api/students/301").status_code == 200

    # Admin changes own password
    assert admin_client.post(
        "/api/auth/change-password",
        json={"currentPassword": "AdminPass123!", "newPassword": "UpdatedAdmin456!"},
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200
    admin_client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_admin})
    assert _login(admin_client, "admin", "testadmin", "UpdatedAdmin456!").status_code == 200


def test_student_cannot_call_admin_apis_or_see_other_students(isolated_app):
    flask_app, _ = isolated_app
    admin_client = flask_app.test_client()
    student_client = flask_app.test_client()

    # Register & approve Roll 101
    csrf_stu, _ = _get_csrf(student_client)
    assert student_client.post(
        "/api/auth/register",
        json={
            "roll": 101,
            "name": "Aarav Sharma",
            "branch": "Computer Science",
            "phone": "9876543210",
            "password": "StudentPass123!",
        },
        headers={"X-CSRF-Token": csrf_stu},
    ).status_code == 201

    assert _login(admin_client, "admin", "testadmin", "AdminPass123!").status_code == 200
    csrf_admin, _ = _get_csrf(admin_client)
    assert admin_client.post(
        "/api/admin/accounts/pending/101/approve",
        json={"mode": "keep_existing"},
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200

    # Log in as student 101
    assert _login(student_client, "student", "101", "StudentPass123!").status_code == 200
    csrf_stu, _ = _get_csrf(student_client)

    # Admin APIs return 403 for student
    for endpoint in [
        "/api/database",
        "/api/students",
        "/api/students/102",
        "/api/attendance",
        "/api/results",
        "/api/stats",
        "/api/profile",
        "/api/admin/accounts",
    ]:
        assert student_client.get(endpoint).status_code == 403

    assert student_client.post(
        "/api/students",
        json={"roll": 999, "name": "Hack", "branch": "CS", "phone": "1234567890"},
        headers={"X-CSRF-Token": csrf_stu},
    ).status_code == 403

    assert student_client.delete("/api/students/102", headers={"X-CSRF-Token": csrf_stu}).status_code == 403

    # Admin HTML pages redirect student to /student.html
    res = student_client.get("/dashboard.html", follow_redirects=False)
    assert res.status_code == 302
    assert "/student.html" in res.headers["Location"]

    # /api/student/me ignores any roll parameter and returns only roll 101
    me_res = student_client.get("/api/student/me?roll=102")
    assert me_res.status_code == 200
    me_data = me_res.get_json()
    assert me_data["student"]["roll"] == 101
    assert me_data["student"]["name"] == "Aarav Sharma"
    assert len(me_data["results"]) == 2
    assert me_data["attendanceSummary"]["total"] == 3
    assert me_data["attendanceSummary"]["percentage"] == 100

    # Student can change own password
    pw_res = student_client.post(
        "/api/student/password",
        json={"currentPassword": "StudentPass123!", "newPassword": "UpdatedPass456!"},
        headers={"X-CSRF-Token": csrf_stu},
    )
    assert pw_res.status_code == 200

    student_client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_stu})
    assert _login(student_client, "student", "101", "UpdatedPass456!").status_code == 200


def test_delete_student_cascades_to_account_web_and_cli(isolated_app):
    flask_app, data_dir = isolated_app
    admin_client = flask_app.test_client()
    stu_client = flask_app.test_client()

    # Register & approve two new students (201 and 202)
    for roll in (201, 202):
        c = flask_app.test_client()
        csrf, _ = _get_csrf(c)
        assert c.post(
            "/api/auth/register",
            json={
                "roll": roll,
                "name": f"Student {roll}",
                "branch": "CS",
                "phone": "9876543210",
                "password": "PassWord123!",
            },
            headers={"X-CSRF-Token": csrf},
        ).status_code == 201

    assert _login(admin_client, "admin", "testadmin", "AdminPass123!").status_code == 200
    csrf_admin, _ = _get_csrf(admin_client)
    for roll in (201, 202):
        assert admin_client.post(
            f"/api/admin/accounts/pending/{roll}/approve",
            json={},
            headers={"X-CSRF-Token": csrf_admin},
        ).status_code == 200

    # Web delete removes student 201 and account 201
    assert admin_client.delete("/api/students/201", headers={"X-CSRF-Token": csrf_admin}).status_code == 200
    assert _login(stu_client, "student", "201", "PassWord123!").status_code == 401

    # CLI delete removes student 202 and account 202
    target, removed = delete_student_by_roll(
        202,
        db_file=str(data_dir / "database.json"),
        accounts_file=str(data_dir / "accounts.json"),
    )
    assert target is not None and target["roll"] == 202
    assert removed is True
    assert _login(stu_client, "student", "202", "PassWord123!").status_code == 401


def test_admin_email_login_ignores_case_and_whitespace(work_dir, monkeypatch):
    monkeypatch.setenv("ADMIN_ID", "AdminUser@Example.COM")
    monkeypatch.setenv("ADMIN_PASSWORD", "SecretPass123!")
    data_dir = work_dir / "email_admin_data"
    flask_app = create_app(data_dir=str(data_dir))
    flask_app.config["TESTING"] = True
    client = flask_app.test_client()

    assert _login(client, "admin", "  adminuser@example.com  ", "SecretPass123!").status_code == 200
    assert _login(client, "admin", "ADMINUSER@EXAMPLE.COM", "SecretPass123!").status_code == 200
    assert _login(client, "admin", "admin@gmail.com", "SecretPass123!").status_code == 401
    assert _login(client, "admin", "adminuser@example.com", "WrongPass").status_code == 401

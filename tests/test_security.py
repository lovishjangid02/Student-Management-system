import json
import os
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

os.environ["EDUPORTAL_SKIP_MODULE_APP"] = "1"
os.environ["EDUPORTAL_SKIP_DOTENV"] = "1"

from app import create_app  # noqa: E402
from db_store import REQUIRED_APP_ENV_VARS, SupabaseStore  # noqa: E402
from student_management_system import delete_student_by_roll  # noqa: E402


class InMemorySupabaseTransport:
    """Isolated in-memory PostgREST simulator so tests never touch production Supabase."""

    def __init__(self):
        self.tables = {
            "students": [],
            "attendance": [],
            "results": [],
            "admin_profile": [],
            "admin_accounts": [],
            "student_accounts": [],
            "pending_registrations": [],
            "login_attempts": [],
        }
        self._seq = {"attendance": 1, "results": 1}

    def _match(self, row, filters):
        for col, expr in filters.items():
            val = row.get(col)
            if expr.startswith("eq."):
                target = expr[3:]
                if isinstance(val, bool):
                    if str(val).lower() != target.lower():
                        return False
                elif isinstance(val, int):
                    if str(val) != target:
                        return False
                else:
                    if str(val or "") != target:
                        return False
            elif expr.startswith("gt."):
                if val is None or float(val) <= float(expr[3:]):
                    return False
            elif expr.startswith("like."):
                pattern = expr[5:].replace("*", ".*").replace("%", ".*")
                if not re.fullmatch(pattern, str(val or "")):
                    return False
        return True

    def _conflict_keys(self, table, on_conflict):
        if on_conflict:
            return [k.strip() for k in on_conflict.split(",")]
        defaults = {
            "students": ["roll"],
            "admin_profile": ["id"],
            "admin_accounts": ["id"],
            "student_accounts": ["roll"],
            "pending_registrations": ["roll"],
            "login_attempts": ["attempt_key"],
        }
        return defaults.get(table, [])

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("apikey") != "sb_secret_test_key":
            return httpx.Response(401, json={"message": "Unauthorized"})

        parsed = urlparse(str(request.url))
        table = parsed.path.rstrip("/").split("/")[-1]
        if table not in self.tables:
            return httpx.Response(404, json={"message": f"Unknown table {table}"})

        raw_qs = parse_qs(parsed.query)
        params = {k: v[-1] for k, v in raw_qs.items()}
        filters = {k: v for k, v in params.items() if k not in ("select", "order", "limit", "on_conflict")}
        rows = self.tables[table]

        if request.method == "GET":
            matched = [dict(r) for r in rows if self._match(r, filters)]
            order = params.get("order")
            if order:
                col, _, direction = order.partition(".")
                matched.sort(key=lambda r: (r.get(col) is None, r.get(col)), reverse=(direction == "desc"))
            limit = params.get("limit")
            if limit:
                matched = matched[: int(limit)]
            return httpx.Response(200, json=matched)

        if request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            items = body if isinstance(body, list) else [body]
            prefer = request.headers.get("Prefer", "")
            upsert = "merge-duplicates" in prefer
            conflict_cols = self._conflict_keys(table, params.get("on_conflict"))
            out = []
            for item in items:
                rec = dict(item)
                if table in self._seq and "id" not in rec:
                    rec["id"] = self._seq[table]
                    self._seq[table] += 1

                existing_idx = None
                if conflict_cols:
                    for idx, existing in enumerate(rows):
                        if all(existing.get(c) == rec.get(c) for c in conflict_cols):
                            existing_idx = idx
                            break

                if existing_idx is not None:
                    if not upsert:
                        return httpx.Response(409, json={"message": "Duplicate key"})
                    rows[existing_idx].update(rec)
                    out.append(dict(rows[existing_idx]))
                else:
                    rows.append(rec)
                    out.append(dict(rec))
            return httpx.Response(201, json=out)

        if request.method == "PATCH":
            patch_data = json.loads(request.content.decode("utf-8"))
            updated = []
            for row in rows:
                if self._match(row, filters):
                    row.update(patch_data)
                    updated.append(dict(row))
            return httpx.Response(200, json=updated)

        if request.method == "DELETE":
            kept = []
            deleted = []
            for row in rows:
                if self._match(row, filters):
                    deleted.append(dict(row))
                else:
                    kept.append(row)
            self.tables[table] = kept

            # Simulate ON DELETE CASCADE from students -> attendance, results
            if table == "students" and deleted:
                deleted_rolls = {d["roll"] for d in deleted}
                self.tables["attendance"] = [r for r in self.tables["attendance"] if r["roll"] not in deleted_rolls]
                self.tables["results"] = [r for r in self.tables["results"] if r["roll"] not in deleted_rolls]

            return httpx.Response(200, json=deleted)

        return httpx.Response(405, json={"message": "Method not allowed"})


def make_mock_store(backend=None):
    db_backend = backend or InMemorySupabaseTransport()
    client = httpx.Client(transport=httpx.MockTransport(db_backend.handle))
    store = SupabaseStore(
        supabase_url="https://mock.supabase.co",
        secret_key="sb_secret_test_key",
        http_client=client,
    )
    return store, db_backend


def _set_required_env(monkeypatch, admin_id="testadmin@example.com", admin_pw="AdminPass123!"):
    monkeypatch.setenv("SUPABASE_URL", "https://mock.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test_key")
    monkeypatch.setenv("SECRET_KEY", "test-only-flask-secret-key-0123456789")
    monkeypatch.setenv("ADMIN_ID", admin_id)
    monkeypatch.setenv("ADMIN_PASSWORD", admin_pw)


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
def isolated_app(monkeypatch):
    _set_required_env(monkeypatch)
    store, backend = make_mock_store()
    # Seed default student 101 & 102 with attendance and results for student isolation tests
    flask_app = create_app(store=store)
    flask_app.config["TESTING"] = True
    store.add_student(101, "Aarav Sharma", "Computer Science", 9876543210)
    store.add_student(102, "Diya Patel", "Information Technology", 9812345678)
    store.save_attendance("2026-07-14", "Data Structures & Algorithms", {"101": "present", "102": "absent"})
    store.save_attendance("2026-07-14", "Operating Systems", {"101": "present", "102": "present"})
    store.save_results("Data Structures & Algorithms", {"101": 95, "102": 74})
    store.save_results("Operating Systems", {"101": 88, "102": 81})
    return flask_app, store, backend


@pytest.mark.parametrize("missing_var", REQUIRED_APP_ENV_VARS)
def test_missing_required_env_var_fails_explicitly(monkeypatch, missing_var):
    _set_required_env(monkeypatch)
    monkeypatch.delenv(missing_var, raising=False)
    store, _ = make_mock_store()

    with pytest.raises(RuntimeError) as exc:
        create_app(store=store)
    assert missing_var in str(exc.value)


def test_admin_created_once_hashed_and_not_overwritten_on_restart(monkeypatch):
    _set_required_env(monkeypatch, admin_id="PrimaryAdmin@Example.COM", admin_pw="FirstPass123!")
    store, backend = make_mock_store()
    app1 = create_app(store=store)

    assert len(backend.tables["admin_accounts"]) == 1
    admin_row = backend.tables["admin_accounts"][0]
    assert admin_row["id"] == "primaryadmin@example.com"
    assert admin_row["password_hash"].startswith(("scrypt:", "pbkdf2:"))
    assert "FirstPass123!" not in admin_row["password_hash"]

    # Restarting with different env creds must NOT create a second admin or overwrite existing one
    _set_required_env(monkeypatch, admin_id="other@example.com", admin_pw="OtherPass999!")
    store2, _ = make_mock_store(backend=backend)
    app2 = create_app(store=store2)
    assert len(backend.tables["admin_accounts"]) == 1

    c = app2.test_client()
    assert _login(c, "admin", "primaryadmin@example.com", "FirstPass123!").status_code == 200
    assert _login(c, "admin", "other@example.com", "OtherPass999!").status_code == 401


def test_vercel_config_sql_rls_and_no_local_json_db():
    assert not os.path.exists(os.path.join(PROJECT_ROOT, "data", "database.json"))

    vercel_cfg = json.loads(open(os.path.join(PROJECT_ROOT, "vercel.json"), encoding="utf-8").read())
    assert vercel_cfg["builds"][0]["src"] == "app.py"
    assert vercel_cfg["builds"][0]["use"] == "@vercel/python"
    assert vercel_cfg["routes"][0]["dest"] == "app.py"

    reqs = open(os.path.join(PROJECT_ROOT, "requirements.txt"), encoding="utf-8").read()
    assert "Flask" in reqs and "Werkzeug" in reqs and "httpx" in reqs

    sql_text = open(os.path.join(PROJECT_ROOT, "sql", "001_init.sql"), encoding="utf-8").read()
    for tbl in (
        "students",
        "attendance",
        "results",
        "admin_profile",
        "admin_accounts",
        "student_accounts",
        "pending_registrations",
        "login_attempts",
    ):
        assert f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;" in sql_text
    assert "CREATE POLICY" not in sql_text.upper()


def test_logged_out_cannot_read_any_data_or_admin_pages(isolated_app):
    flask_app, _, _ = isolated_app
    client = flask_app.test_client()

    assert client.get("/api/health").status_code == 200

    for endpoint in [
        "/api/database",
        "/api/students",
        "/api/students/101",
        "/api/attendance",
        "/api/results",
        "/api/stats",
        "/api/profile",
        "/api/admin/accounts",
        "/api/student/me",
    ]:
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
        assert res.status_code == 302
        assert "/login.html" in res.headers["Location"]


def test_source_data_and_config_files_cannot_be_downloaded(isolated_app):
    flask_app, _, _ = isolated_app
    client = flask_app.test_client()

    for path in [
        "/app.py",
        "/db_store.py",
        "/student_management_system.py",
        "/data/database.json",
        "/data/accounts.json",
        "/data/secret.key",
        "/sql/001_init.sql",
        "/requirements.txt",
        "/vercel.json",
        "/README.md",
        "/.gitignore",
        "/tests/test_security.py",
    ]:
        res = client.get(path)
        assert res.status_code in (403, 404), f"Path {path} was downloadable ({res.status_code})"


def test_cookie_flags_csrf_and_no_wildcard_cors(isolated_app, monkeypatch):
    flask_app, _, _ = isolated_app
    client = flask_app.test_client()
    assert flask_app.debug is False

    res = client.post(
        "/api/auth/login",
        json={"role": "admin", "identifier": "testadmin@example.com", "password": "AdminPass123!"},
    )
    assert res.status_code == 403

    res = _login(client, "admin", "testadmin@example.com", "AdminPass123!")
    assert res.status_code == 200
    assert res.headers.get("Access-Control-Allow-Origin") is None
    cookies = res.headers.getlist("Set-Cookie")
    assert any("HttpOnly" in c and "SameSite=Lax" in c for c in cookies)

    monkeypatch.setenv("VERCEL", "1")
    store2, _ = make_mock_store()
    vercel_app = create_app(store=store2)
    assert vercel_app.config["SESSION_COOKIE_SECURE"] is True


def test_login_lockout_and_admin_reset(isolated_app):
    flask_app, store, _ = isolated_app
    client = flask_app.test_client()

    for _ in range(4):
        assert _login(client, "admin", "testadmin@example.com", "WrongPassword").status_code == 401

    assert _login(client, "admin", "testadmin@example.com", "WrongPassword").status_code == 429
    assert _login(client, "admin", "testadmin@example.com", "AdminPass123!").status_code == 429

    store.reset_admin_password("NewAdminPass123!")
    assert _login(client, "admin", "  TESTADMIN@example.com ", "NewAdminPass123!").status_code == 200


def test_registration_approval_student_login_and_persistence_across_restart(isolated_app, monkeypatch):
    flask_app, _, backend = isolated_app
    student_client = flask_app.test_client()
    admin_client = flask_app.test_client()

    # Student 205 registers
    csrf_stu, _ = _get_csrf(student_client)
    res = student_client.post(
        "/api/auth/register",
        json={
            "roll": 205,
            "name": "Priya Verma",
            "branch": "Computer Science",
            "phone": "9876501234",
            "password": "StudentPass123!",
        },
        headers={"X-CSRF-Token": csrf_stu},
    )
    assert res.status_code == 201

    # Pending account cannot log in
    assert _login(student_client, "student", "205", "StudentPass123!").status_code == 403
    assert student_client.get("/api/student/me").status_code == 401

    # Admin logs in and approves 205
    assert _login(admin_client, "admin", "testadmin@example.com", "AdminPass123!").status_code == 200
    csrf_admin, _ = _get_csrf(admin_client)
    assert admin_client.post(
        "/api/admin/accounts/pending/205/approve",
        json={},
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200

    # Simulate serverless cold start / server restart with a brand new Flask app pointing to the same Postgres backend
    _set_required_env(monkeypatch)
    restarted_store, _ = make_mock_store(backend=backend)
    restarted_app = create_app(store=restarted_store)
    restarted_app.config["TESTING"] = True

    fresh_stu_client = restarted_app.test_client()
    assert _login(fresh_stu_client, "student", "205", "StudentPass123!").status_code == 200
    me_res = fresh_stu_client.get("/api/student/me")
    assert me_res.status_code == 200
    assert me_res.get_json()["student"]["name"] == "Priya Verma"

    fresh_admin_client = restarted_app.test_client()
    assert _login(fresh_admin_client, "admin", "testadmin@example.com", "AdminPass123!").status_code == 200
    assert fresh_admin_client.get("/api/students/205").status_code == 200


def test_student_isolation_and_cascade_deletion(isolated_app):
    flask_app, store, _ = isolated_app
    admin_client = flask_app.test_client()
    stu_client = flask_app.test_client()

    # Register & approve Roll 101
    csrf_stu, _ = _get_csrf(stu_client)
    assert stu_client.post(
        "/api/auth/register",
        json={
            "roll": 101,
            "name": "Fake Name",
            "branch": "Civil",
            "phone": "9999988888",
            "password": "StudentPass123!",
        },
        headers={"X-CSRF-Token": csrf_stu},
    ).status_code == 201

    assert _login(admin_client, "admin", "testadmin@example.com", "AdminPass123!").status_code == 200
    csrf_admin, _ = _get_csrf(admin_client)
    acc_data = admin_client.get("/api/admin/accounts").get_json()
    assert acc_data["pending"][0]["hasConflict"] is True
    assert acc_data["pending"][0]["existingStudent"]["name"] == "Aarav Sharma"

    assert admin_client.post(
        "/api/admin/accounts/pending/101/approve",
        json={"mode": "keep_existing"},
        headers={"X-CSRF-Token": csrf_admin},
    ).status_code == 200

    assert _login(stu_client, "student", "101", "StudentPass123!").status_code == 200
    for ep in ["/api/database", "/api/students", "/api/students/102", "/api/attendance", "/api/results", "/api/stats", "/api/admin/accounts"]:
        assert stu_client.get(ep).status_code == 403

    me = stu_client.get("/api/student/me?roll=102").get_json()
    assert me["student"]["roll"] == 101
    assert me["student"]["name"] == "Aarav Sharma"
    assert len(me["results"]) == 2

    # Web delete cascades to student 101 account & attendance/results
    assert admin_client.delete("/api/students/101", headers={"X-CSRF-Token": csrf_admin}).status_code == 200
    assert _login(stu_client, "student", "101", "StudentPass123!").status_code == 401

    # CLI delete cascades on 102
    deleted, _ = delete_student_by_roll(102, store=store)
    assert deleted is not None and deleted["roll"] == 102


def test_login_frontend_error_handling_messages():
    js_script = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');

function makeClassList() {
    const set = new Set();
    return {
        add: (...c) => c.forEach(x => set.add(x)),
        remove: (...c) => c.forEach(x => set.delete(x)),
        contains: (c) => set.has(c),
        toggle: (c, f) => f ? set.add(c) : set.delete(c)
    };
}

function makeEl(id, extra = {}) {
    return Object.assign({
        id,
        value: '',
        textContent: '',
        innerHTML: '',
        style: { display: 'none' },
        disabled: false,
        classList: makeClassList(),
        listeners: {},
        attrs: {},
        addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); },
        setAttribute(k, v) { this.attrs[k] = v; },
        getAttribute(k) { return this.attrs[k] || null; },
        removeAttribute(k) { delete this.attrs[k]; },
        hasAttribute(k) { return k in this.attrs; },
        querySelectorAll() { return []; },
        querySelector() { return null; }
    }, extra);
}

async function runScenario(fetchImpl) {
    const elements = {
        'login-form': makeEl('login-form'),
        'login-role': makeEl('login-role', { value: 'admin' }),
        'identifier-label': makeEl('identifier-label'),
        'identifier': makeEl('identifier', { value: 'user@example.com' }),
        'identifier-feedback': makeEl('identifier-feedback'),
        'password': makeEl('password', { value: 'secret123' }),
        'login-subtitle': makeEl('login-subtitle'),
        'login-alert': makeEl('login-alert'),
        'alert-text': makeEl('alert-text'),
        'login-submit-btn': makeEl('login-submit-btn')
    };
    const domListeners = {};
    const ctx = {
        window: {
            location: { protocol: 'http:', origin: 'http://127.0.0.1:5000', pathname: '/login.html', href: '' },
            addEventListener: () => {},
            dispatchEvent: () => {},
            CustomEvent: function(n, o) { this.name = n; this.detail = o; },
            matchMedia: () => ({ matches: false })
        },
        document: {
            documentElement: { setAttribute: () => {}, getAttribute: () => 'light' },
            body: { classList: makeClassList() },
            getElementById: (id) => elements[id] || null,
            querySelectorAll: () => [],
            querySelector: () => null,
            addEventListener: (ev, fn) => { (domListeners[ev] ||= []).push(fn); }
        },
        localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
        fetch: fetchImpl,
        URLSearchParams,
        URL,
        console: { log: () => {}, warn: () => {}, error: () => {} },
        requestAnimationFrame: () => {},
        setTimeout
    };
    ctx.window.document = ctx.document;
    vm.createContext(ctx);
    for (const f of ['validation.js', 'api.js', 'script.js']) {
        vm.runInContext(fs.readFileSync(path.join(process.cwd(), 'js', f), 'utf8'), ctx);
    }
    for (const fn of (domListeners['DOMContentLoaded'] || [])) {
        await fn();
    }
    for (const fn of (elements['login-form'].listeners['submit'] || [])) {
        await fn({ preventDefault: () => {} });
    }
    return {
        alertVisible: elements['login-alert'].style.display,
        alertText: elements['alert-text'].textContent,
        idInvalid: elements['identifier'].classList.contains('is-invalid'),
        pwInvalid: elements['password'].classList.contains('is-invalid')
    };
}

function assertTrue(cond, msg) {
    if (!cond) throw new Error(msg);
}

(async () => {
    // Case 1: Backend returns 401 Invalid credentials -> shows message, NO is-invalid field errors
    const r1 = await runScenario(async (url) => {
        if (url.endsWith('/api/auth/me')) return { ok: true, status: 200, json: async () => ({ authenticated: false, csrfToken: 'tok' }) };
        return { ok: false, status: 401, json: async () => ({ success: false, message: 'Invalid credentials. 4 attempt(s) remaining before 5-minute lockout.' }) };
    });
    assertTrue(r1.alertVisible === 'flex', 'alert should be visible');
    assertTrue(r1.alertText.includes('Invalid credentials'), 'expected 401 message');
    assertTrue(!r1.idInvalid && !r1.pwInvalid, 'must not mark inputs is-invalid on failed login');

    // Case 2: Server unreachable (network error) -> says "Server error"
    const r2 = await runScenario(async () => { throw new Error('ECONNREFUSED'); });
    assertTrue(r2.alertText === 'Server error', 'unreachable server must show Server error, got ' + r2.alertText);

    // Case 3: Server returns 404 HTML page (like static Vercel before fix) -> says "Server error"
    const r3 = await runScenario(async () => ({ ok: false, status: 404, json: async () => { throw new SyntaxError('Unexpected token <'); } }));
    assertTrue(r3.alertText === 'Server error', '404 HTML must show Server error, got ' + r3.alertText);

    // Case 4: Server returns 500 JSON or unexpected response -> says "Server error"
    const r4 = await runScenario(async (url) => {
        if (url.endsWith('/api/auth/me')) return { ok: true, status: 200, json: async () => ({ authenticated: false, csrfToken: 'tok' }) };
        return { ok: false, status: 500, json: async () => ({ success: false, message: 'Internal failure' }) };
    });
    assertTrue(r4.alertText === 'Server error', '500 response must show Server error, got ' + r4.alertText);

    console.log('LOGIN_JS_OK');
})();
"""
    proc = subprocess.run(
        ["node", "-e", js_script],
        cwd=PROJECT_ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "LOGIN_JS_OK" in proc.stdout

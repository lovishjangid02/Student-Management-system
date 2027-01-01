"""
EduPortal - Supabase Postgres Data Store (db_store.py)
Server-side data access layer using Supabase PostgREST with SUPABASE_SECRET_KEY.
"""

from datetime import datetime, timezone
import os
import httpx
from werkzeug.security import generate_password_hash

REQUIRED_APP_ENV_VARS = (
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
    "SECRET_KEY",
    "ADMIN_ID",
    "ADMIN_PASSWORD",
)

REQUIRED_DB_ENV_VARS = (
    "SUPABASE_URL",
    "SUPABASE_SECRET_KEY",
)

DEFAULT_ADMIN_PROFILE = {
    "id": 1,
    "name": "Administrator",
    "role": "Academic Administrator",
    "department": "Computer Science & Engineering",
    "email": "",
    "join_date": "October 17, 2026",
}

DEFAULT_STUDENTS = [
    {"roll": 101, "name": "Aarav Sharma", "branch": "Computer Science", "phone": 9876543210},
    {"roll": 102, "name": "Diya Patel", "branch": "Information Technology", "phone": 9812345678},
    {"roll": 103, "name": "Rohan Das", "branch": "Electronics", "phone": 9001122334},
    {"roll": 104, "name": "Ananya Iyer", "branch": "Mechanical Engineering", "phone": 9112233445},
]

DEFAULT_ATTENDANCE = {
    "2026-07-14": {
        "Data Structures & Algorithms": {"101": "present", "102": "present", "103": "absent", "104": "present"},
        "Operating Systems": {"101": "present", "102": "present", "103": "present", "104": "absent"},
    },
    "2026-07-13": {
        "Data Structures & Algorithms": {"101": "present", "102": "absent", "103": "present", "104": "present"},
    },
}

DEFAULT_RESULTS = {
    "Data Structures & Algorithms": {"101": 95, "102": 74, "103": 92, "104": 62},
    "Operating Systems": {"101": 88, "102": 81, "103": 75, "104": 68},
}


class SupabaseStoreError(RuntimeError):
    """Raised when a Supabase PostgREST call fails."""

    def __init__(self, message, status_code=500):
        super().__init__(message)
        self.status_code = status_code


def validate_required_env(names=REQUIRED_APP_ENV_VARS):
    """Ensure all required environment variables are present and non-empty."""
    missing = [name for name in names if not os.environ.get(name, "").strip()]
    if missing:
        raise RuntimeError(f"Missing required environment variable(s): {', '.join(missing)}")


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


class SupabaseStore:
    """Server-side repository backed by Supabase Postgres via PostgREST."""

    def __init__(self, supabase_url=None, secret_key=None, http_client=None):
        url = (supabase_url or os.environ.get("SUPABASE_URL", "")).strip().rstrip("/")
        key = (secret_key or os.environ.get("SUPABASE_SECRET_KEY", "")).strip()
        if not url or not key:
            raise RuntimeError("Missing required environment variable(s): SUPABASE_URL, SUPABASE_SECRET_KEY")

        self.rest_url = f"{url}/rest/v1"
        self._secret_key = key
        self._owns_client = http_client is None
        self.client = http_client or httpx.Client(timeout=15.0)

    def _headers(self, prefer=None):
        headers = {
            "apikey": self._secret_key,
            "Authorization": f"Bearer {self._secret_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _request(self, method, table, params=None, json_body=None, prefer=None):
        url = f"{self.rest_url}/{table}"
        try:
            resp = self.client.request(
                method,
                url,
                params=params,
                json=json_body,
                headers=self._headers(prefer=prefer),
            )
        except httpx.HTTPError as exc:
            raise SupabaseStoreError(f"Database connection error: {type(exc).__name__}", status_code=503) from exc

        if resp.status_code >= 400:
            detail = ""
            try:
                err_json = resp.json()
                if isinstance(err_json, dict):
                    detail = err_json.get("message") or err_json.get("error") or ""
            except Exception:
                detail = ""
            msg = f"Database request failed ({resp.status_code})" + (f": {detail}" if detail else "")
            raise SupabaseStoreError(msg, status_code=resp.status_code)

        if not resp.content:
            return []
        try:
            return resp.json()
        except Exception:
            return []

    def select(self, table, params=None):
        return self._request("GET", table, params=params)

    def insert(self, table, payload, upsert=False, on_conflict=None):
        prefer = "return=representation"
        params = None
        if upsert:
            prefer = "resolution=merge-duplicates,return=representation"
            if on_conflict:
                params = {"on_conflict": on_conflict}
        return self._request("POST", table, params=params, json_body=payload, prefer=prefer)

    def update(self, table, params, payload):
        return self._request("PATCH", table, params=params, json_body=payload, prefer="return=representation")

    def delete(self, table, params):
        return self._request("DELETE", table, params=params, prefer="return=representation")

    # ---------------------------------------------------------
    # ADMIN ACCOUNTS & AUTH
    # ---------------------------------------------------------

    def ensure_admin_exists(self, admin_id, admin_password):
        normalized_id = (admin_id or "").strip().lower()
        if not normalized_id or not admin_password:
            raise RuntimeError("Missing required environment variable(s): ADMIN_ID, ADMIN_PASSWORD")

        existing = self.select("admin_accounts", {"select": "id", "limit": "1"})
        if not existing:
            self.insert(
                "admin_accounts",
                {
                    "id": normalized_id,
                    "password_hash": generate_password_hash(admin_password),
                    "updated_at": utc_now_iso(),
                },
            )

        profile_rows = self.select("admin_profile", {"id": "eq.1", "limit": "1"})
        if not profile_rows:
            self.insert("admin_profile", dict(DEFAULT_ADMIN_PROFILE), upsert=True, on_conflict="id")

    def get_admin_account(self):
        rows = self.select("admin_accounts", {"select": "*", "limit": "1"})
        return rows[0] if rows else None

    def reset_admin_password(self, new_password, new_admin_id=None):
        if not new_password or len(new_password) < 6:
            raise ValueError("Admin password must be at least 6 characters long.")

        existing = self.get_admin_account()
        pw_hash = generate_password_hash(new_password)
        now = utc_now_iso()

        if existing:
            old_id = existing["id"]
            target_id = new_admin_id.strip().lower() if new_admin_id else old_id
            self.update(
                "admin_accounts",
                {"id": f"eq.{old_id}"},
                {"id": target_id, "password_hash": pw_hash, "updated_at": now},
            )
        else:
            fallback_id = (new_admin_id or os.environ.get("ADMIN_ID", "")).strip().lower()
            if not fallback_id:
                raise RuntimeError("Missing required environment variable(s): ADMIN_ID")
            target_id = fallback_id
            self.insert(
                "admin_accounts",
                {"id": target_id, "password_hash": pw_hash, "updated_at": now},
            )

        # Clear any admin lockouts
        self.delete("login_attempts", {"attempt_key": "like.admin:*"})
        return target_id

    # ---------------------------------------------------------
    # LOGIN ATTEMPTS / LOCKOUT
    # ---------------------------------------------------------

    def get_login_attempt(self, attempt_key):
        rows = self.select("login_attempts", {"attempt_key": f"eq.{attempt_key}", "limit": "1"})
        if not rows:
            return {"failures": 0, "locked_until": None}
        return rows[0]

    def set_login_attempt(self, attempt_key, failures, locked_until):
        self.insert(
            "login_attempts",
            {"attempt_key": attempt_key, "failures": int(failures), "locked_until": locked_until},
            upsert=True,
            on_conflict="attempt_key",
        )

    def clear_login_attempt(self, attempt_key):
        self.delete("login_attempts", {"attempt_key": f"eq.{attempt_key}"})

    # ---------------------------------------------------------
    # STUDENTS CRUD
    # ---------------------------------------------------------

    def list_students(self, search="", branch=""):
        rows = self.select("students", {"select": "roll,name,branch,phone", "order": "roll.asc"})
        q = (search or "").strip().lower()
        b = (branch or "").strip().lower()
        if q:
            rows = [s for s in rows if q in str(s.get("roll", "")).lower() or q in str(s.get("name", "")).lower()]
        if b and b != "all":
            rows = [s for s in rows if str(s.get("branch", "")).strip().lower() == b]
        return rows

    def get_student(self, roll):
        rows = self.select("students", {"select": "roll,name,branch,phone", "roll": f"eq.{int(roll)}", "limit": "1"})
        return rows[0] if rows else None

    def add_student(self, roll, name, branch, phone):
        created = self.insert(
            "students",
            {"roll": int(roll), "name": name, "branch": branch, "phone": int(phone)},
        )
        row = created[0] if created else {"roll": int(roll), "name": name, "branch": branch, "phone": int(phone)}
        return {"roll": row["roll"], "name": row["name"], "branch": row["branch"], "phone": row["phone"]}

    def update_student(self, roll, name, branch, phone):
        updated = self.update(
            "students",
            {"roll": f"eq.{int(roll)}"},
            {"name": name, "branch": branch, "phone": int(phone)},
        )
        if not updated:
            return None
        row = updated[0]
        return {"roll": row["roll"], "name": row["name"], "branch": row["branch"], "phone": row["phone"]}

    def delete_student(self, roll):
        roll_int = int(roll)
        deleted = self.delete("students", {"roll": f"eq.{roll_int}"})
        if not deleted:
            return None, False

        acc_deleted = self.delete("student_accounts", {"roll": f"eq.{roll_int}"})
        pend_deleted = self.delete("pending_registrations", {"roll": f"eq.{roll_int}"})
        self.clear_login_attempt(f"student:{roll_int}")
        return deleted[0], bool(acc_deleted or pend_deleted)

    # ---------------------------------------------------------
    # ATTENDANCE & RESULTS
    # ---------------------------------------------------------

    def get_attendance_map(self):
        rows = self.select("attendance", {"select": "att_date,subject,roll,status", "order": "att_date.asc"})
        attendance = {}
        for row in rows:
            date_str = str(row["att_date"])[:10]
            subj = row["subject"]
            roll_str = str(row["roll"])
            attendance.setdefault(date_str, {}).setdefault(subj, {})[roll_str] = row["status"]
        return attendance

    def get_student_attendance_rows(self, roll):
        return self.select(
            "attendance",
            {"select": "att_date,subject,status", "roll": f"eq.{int(roll)}", "order": "att_date.desc"},
        )

    def save_attendance(self, date_str, subject, records):
        self.delete("attendance", {"att_date": f"eq.{date_str}", "subject": f"eq.{subject}"})
        payload = [
            {"att_date": date_str, "subject": subject, "roll": int(roll_key), "status": status}
            for roll_key, status in records.items()
        ]
        if payload:
            self.insert("attendance", payload, upsert=True, on_conflict="att_date,subject,roll")

    def get_results_map(self):
        rows = self.select("results", {"select": "subject,roll,marks", "order": "subject.asc"})
        results = {}
        for row in rows:
            results.setdefault(row["subject"], {})[str(row["roll"])] = int(row["marks"])
        return results

    def get_student_results_rows(self, roll):
        return self.select(
            "results",
            {"select": "subject,marks", "roll": f"eq.{int(roll)}", "order": "subject.asc"},
        )

    def save_results(self, subject, records):
        self.delete("results", {"subject": f"eq.{subject}"})
        payload = [
            {"subject": subject, "roll": int(roll_key), "marks": int(marks)}
            for roll_key, marks in records.items()
        ]
        if payload:
            self.insert("results", payload, upsert=True, on_conflict="subject,roll")

    # ---------------------------------------------------------
    # PROFILE
    # ---------------------------------------------------------

    def get_profile(self):
        rows = self.select("admin_profile", {"id": "eq.1", "limit": "1"})
        row = rows[0] if rows else dict(DEFAULT_ADMIN_PROFILE)
        return {
            "name": row.get("name", "Administrator"),
            "role": row.get("role", "Academic Administrator"),
            "department": row.get("department", "Computer Science & Engineering"),
            "email": row.get("email", ""),
            "joinDate": row.get("join_date", ""),
        }

    def save_profile(self, data):
        current = self.get_profile()
        merged = {
            "id": 1,
            "name": str(data.get("name", current["name"])).strip(),
            "role": str(data.get("role", current["role"])).strip(),
            "department": str(data.get("department", current["department"])).strip(),
            "email": str(data.get("email", current["email"])).strip(),
            "join_date": str(data.get("joinDate", current["joinDate"])).strip(),
        }
        self.insert("admin_profile", merged, upsert=True, on_conflict="id")
        return {
            "name": merged["name"],
            "role": merged["role"],
            "department": merged["department"],
            "email": merged["email"],
            "joinDate": merged["join_date"],
        }

    # ---------------------------------------------------------
    # PENDING REGISTRATIONS & STUDENT ACCOUNTS
    # ---------------------------------------------------------

    def list_pending_registrations(self):
        return self.select("pending_registrations", {"select": "*", "order": "roll.asc"})

    def get_pending_registration(self, roll):
        rows = self.select("pending_registrations", {"roll": f"eq.{int(roll)}", "limit": "1"})
        return rows[0] if rows else None

    def create_pending_registration(self, roll, name, branch, phone, password_hash):
        self.insert(
            "pending_registrations",
            {
                "roll": int(roll),
                "name": name,
                "branch": branch,
                "phone": int(phone),
                "password_hash": password_hash,
                "status": "pending",
                "submitted_at": utc_now_iso(),
            },
        )

    def delete_pending_registration(self, roll):
        deleted = self.delete("pending_registrations", {"roll": f"eq.{int(roll)}"})
        return bool(deleted)

    def list_student_accounts(self):
        return self.select("student_accounts", {"select": "*", "order": "roll.asc"})

    def get_student_account(self, roll):
        rows = self.select("student_accounts", {"roll": f"eq.{int(roll)}", "limit": "1"})
        return rows[0] if rows else None

    def upsert_student_account(self, roll, password_hash, created_at=None):
        now = utc_now_iso()
        payload = {
            "roll": int(roll),
            "password_hash": password_hash,
            "status": "active",
            "created_at": created_at or now,
            "updated_at": now,
        }
        self.insert("student_accounts", payload, upsert=True, on_conflict="roll")

    def delete_student_account_only(self, roll):
        roll_int = int(roll)
        d1 = self.delete("student_accounts", {"roll": f"eq.{roll_int}"})
        d2 = self.delete("pending_registrations", {"roll": f"eq.{roll_int}"})
        self.clear_login_attempt(f"student:{roll_int}")
        return bool(d1 or d2)

    # ---------------------------------------------------------
    # RESET
    # ---------------------------------------------------------

    def reset_database(self, reset_type="factory_reset"):
        self.delete("attendance", {"id": "gt.0"})
        self.delete("results", {"id": "gt.0"})
        self.delete("students", {"roll": "gt.0"})
        self.delete("student_accounts", {"roll": "gt.0"})
        self.delete("pending_registrations", {"roll": "gt.0"})
        self.delete("login_attempts", {"attempt_key": "like.student:*"})

        if reset_type != "clear_students":
            self.insert("students", list(DEFAULT_STUDENTS))
            att_rows = []
            for date_str, subjects in DEFAULT_ATTENDANCE.items():
                for subj, rolls in subjects.items():
                    for roll_str, status in rolls.items():
                        att_rows.append({"att_date": date_str, "subject": subj, "roll": int(roll_str), "status": status})
            if att_rows:
                self.insert("attendance", att_rows)

            res_rows = []
            for subj, rolls in DEFAULT_RESULTS.items():
                for roll_str, marks in rolls.items():
                    res_rows.append({"subject": subj, "roll": int(roll_str), "marks": int(marks)})
            if res_rows:
                self.insert("results", res_rows)

            self.insert("admin_profile", dict(DEFAULT_ADMIN_PROFILE), upsert=True, on_conflict="id")

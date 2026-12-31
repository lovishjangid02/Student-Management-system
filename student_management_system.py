"""
EduPortal - Student Management System (Python CLI & Database Manager)
Connects directly with data/database.json and data/accounts.json for persistent
records and interoperability with the Web Portal.
"""

import argparse
import getpass
import json
import os
import sys
import webbrowser
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash

# Locate the database file path relative to this script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(SCRIPT_DIR) == "Student-Management-System":
    PROJECT_DIR = SCRIPT_DIR
else:
    PROJECT_DIR = os.path.join(SCRIPT_DIR, "Student-Management-System")

DATA_DIR = os.path.join(PROJECT_DIR, "data")
DB_FILE = os.path.join(DATA_DIR, "database.json")
ACCOUNTS_FILE = os.path.join(DATA_DIR, "accounts.json")
APP_PY = os.path.join(PROJECT_DIR, "app.py")

DEFAULT_DB = {
    "students": [
        {"roll": 101, "name": "Aarav Sharma", "branch": "Computer Science", "phone": 9876543210},
        {"roll": 102, "name": "Diya Patel", "branch": "Information Technology", "phone": 9812345678},
        {"roll": 103, "name": "Rohan Das", "branch": "Electronics", "phone": 9001122334},
        {"roll": 104, "name": "Ananya Iyer", "branch": "Mechanical Engineering", "phone": 9112233445},
    ],
    "attendance": {},
    "results": {},
    "adminProfile": {
        "name": "Administrator",
        "role": "Academic Administrator",
        "department": "Computer Science & Engineering",
        "email": "",
    },
}


def _atomic_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp_file = path + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(temp_file, path)


def load_database(db_file=DB_FILE):
    """Loads student records and database from the JSON file."""
    if not os.path.exists(db_file):
        save_database(DEFAULT_DB, db_file=db_file)
        return json.loads(json.dumps(DEFAULT_DB))

    try:
        with open(db_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "students" not in data:
                data["students"] = []
            return data
    except Exception as e:
        print(f"Notice: Error reading database file ({e}). Starting with default structure.")
        return json.loads(json.dumps(DEFAULT_DB))


def save_database(data, db_file=DB_FILE):
    """Saves the database to the JSON file safely."""
    try:
        _atomic_write_json(db_file, data)
    except Exception as e:
        print(f"Error saving to {db_file}: {e}")


def remove_student_account(roll, accounts_file=ACCOUNTS_FILE):
    """Removes a student's active/pending account and lockout entry from accounts.json."""
    if not os.path.exists(accounts_file):
        return False
    try:
        with open(accounts_file, "r", encoding="utf-8") as f:
            accounts = json.load(f)
    except Exception as e:
        print(f"Notice: Could not read {accounts_file}: {e}")
        return False

    roll_str = str(roll)
    changed = False
    if isinstance(accounts.get("students"), dict) and roll_str in accounts["students"]:
        del accounts["students"][roll_str]
        changed = True
    if isinstance(accounts.get("pending"), dict) and roll_str in accounts["pending"]:
        del accounts["pending"][roll_str]
        changed = True
    if isinstance(accounts.get("login_attempts"), dict) and f"student:{roll}" in accounts["login_attempts"]:
        del accounts["login_attempts"][f"student:{roll}"]
        changed = True

    if changed:
        _atomic_write_json(accounts_file, accounts)
    return changed


def delete_student_by_roll(roll, db_file=DB_FILE, accounts_file=ACCOUNTS_FILE):
    """Deletes a student from database.json (with attendance/results cascade) and accounts.json."""
    db = load_database(db_file=db_file)
    students = db.get("students", [])
    target = next((s for s in students if s.get("roll") == roll), None)
    if not target:
        return None, False

    db["students"] = [s for s in students if s.get("roll") != roll]

    results = db.get("results", {})
    if isinstance(results, dict):
        for subject, marks_dict in results.items():
            if isinstance(marks_dict, dict) and str(roll) in marks_dict:
                del marks_dict[str(roll)]
    elif isinstance(results, list):
        db["results"] = [r for r in results if r.get("roll") != roll]

    attendance = db.get("attendance", {})
    if isinstance(attendance, dict):
        for date_str, daily in attendance.items():
            if isinstance(daily, dict):
                for subj, logs in list(daily.items()):
                    if isinstance(logs, dict) and str(roll) in logs:
                        del logs[str(roll)]
                    elif subj == str(roll):
                        del daily[subj]

    save_database(db, db_file=db_file)
    account_removed = remove_student_account(roll, accounts_file=accounts_file)
    return target, account_removed


def reset_admin_password_cli(accounts_file=ACCOUNTS_FILE, new_password=None, new_admin_id=None):
    """Resets the administrator password in accounts.json."""
    if new_password is None:
        pw1 = getpass.getpass("Enter new admin password (min 6 chars): ")
        pw2 = getpass.getpass("Confirm new admin password: ")
        if pw1 != pw2:
            print("Passwords do not match.")
            return False
        new_password = pw1

    if len(new_password) < 6:
        print("Password must be at least 6 characters long.")
        return False

    if os.path.exists(accounts_file):
        with open(accounts_file, "r", encoding="utf-8") as f:
            accounts = json.load(f)
    else:
        accounts = {"admin": {}, "students": {}, "pending": {}, "login_attempts": {}}

    admin_obj = accounts.setdefault("admin", {})
    if new_admin_id:
        admin_obj["id"] = new_admin_id.strip()
    elif not admin_obj.get("id"):
        admin_obj["id"] = os.environ.get("ADMIN_ID", "admin").strip() or "admin"

    admin_obj["password_hash"] = generate_password_hash(new_password)
    admin_obj["updated_at"] = datetime.now(timezone.utc).isoformat()

    attempts = accounts.setdefault("login_attempts", {})
    for key in list(attempts.keys()):
        if key.startswith("admin:"):
            del attempts[key]

    _atomic_write_json(accounts_file, accounts)
    print(f"SUCCESS: Password updated for admin '{admin_obj['id']}'.")
    return True


def intro():
    print("\n" + "=" * 50)
    print("      EDU PORTAL - STUDENT MANAGEMENT SYSTEM")
    print("=" * 50)
    print("1. Add Student")
    print("2. View All Students")
    print("3. Search Student")
    print("4. Update Student")
    print("5. Delete Student")
    print("6. Launch Web Portal (Browser & Backend)")
    print("7. Reset Admin Password")
    print("8. Exit")
    print("=" * 50)


def add_student():
    print("\n" + "-" * 20 + " Add New Student " + "-" * 20)
    db = load_database()
    students = db.get("students", [])

    while True:
        roll_input = input("Enter Roll No (or 'c' to cancel): ").strip()
        if roll_input.lower() == "c":
            print("Operation cancelled.")
            return

        if not roll_input.isdigit() or int(roll_input) <= 0:
            print("Invalid roll number! Must be a positive integer.")
            continue

        roll = int(roll_input)
        if any(s.get("roll") == roll for s in students):
            print(f"Roll number {roll} already exists in database! Please enter a unique roll number.")
            continue

        break

    while True:
        name = input("Enter Student Name: ").strip()
        if not name:
            print("Name cannot be blank. Please enter a valid name.")
            continue
        break

    while True:
        branch = input("Enter Branch/Course: ").strip()
        if not branch:
            print("Branch cannot be blank. Please enter a valid branch.")
            continue
        break

    while True:
        phone_input = input("Enter Phone Number (10 digits): ").strip()
        if not phone_input.isdigit() or len(phone_input) != 10:
            print("Invalid phone number! Please enter exactly 10 digits.")
            continue
        phone = int(phone_input)
        break

    student = {
        "roll": roll,
        "name": name,
        "branch": branch,
        "phone": phone,
    }

    students.append(student)
    db["students"] = students
    save_database(db)
    print(f"\nSUCCESS: Student '{name}' (Roll No: {roll}) saved successfully to database.json!")


def view_students():
    print("\n" + "=" * 70)
    print("                       REGISTERED STUDENTS LIST")
    print("=" * 70)
    db = load_database()
    students = db.get("students", [])

    if not students:
        print("No student records found in database!")
        print("=" * 70)
        return

    print(f"{'Roll No':<10} | {'Name':<24} | {'Branch':<20} | {'Phone':<12}")
    print("-" * 75)
    for s in students:
        roll_str = str(s.get("roll", ""))
        name_str = str(s.get("name", ""))
        branch_str = str(s.get("branch", ""))
        phone_str = str(s.get("phone", ""))
        print(f"{roll_str:<10} | {name_str:<24} | {branch_str:<20} | {phone_str:<12}")

    print("-" * 75)
    print(f"Total Students: {len(students)}")
    print("=" * 70)


def search_student():
    print("\n" + "-" * 20 + " Search Student " + "-" * 20)
    db = load_database()
    students = db.get("students", [])

    query = input("Enter Roll No or Student Name to search: ").strip()
    if not query:
        print("Search query cannot be empty.")
        return

    matches = []
    for s in students:
        if str(s.get("roll", "")) == query or query.lower() in s.get("name", "").lower():
            matches.append(s)

    if not matches:
        print(f"No student found matching '{query}'.")
        return

    print(f"\nFound {len(matches)} matching student(s):")
    print("-" * 60)
    for s in matches:
        print(f"Roll No : {s.get('roll')}")
        print(f"Name    : {s.get('name')}")
        print(f"Branch  : {s.get('branch')}")
        print(f"Phone   : {s.get('phone')}")
        print("-" * 60)


def update_student():
    print("\n" + "-" * 20 + " Update Student Details " + "-" * 20)
    db = load_database()
    students = db.get("students", [])

    roll_input = input("Enter Roll No of student to update: ").strip()
    if not roll_input.isdigit():
        print("Invalid roll number input.")
        return

    roll = int(roll_input)
    student = next((s for s in students if s.get("roll") == roll), None)

    if not student:
        print(f"Student with Roll No {roll} not found in database.")
        return

    print(f"\nCurrent details for Roll No {roll}:")
    print(f"1. Name   : {student.get('name')}")
    print(f"2. Branch : {student.get('branch')}")
    print(f"3. Phone  : {student.get('phone')}")
    print("(Press Enter to keep current value)\n")

    new_name = input(f"Enter new Name [{student.get('name')}]: ").strip()
    new_branch = input(f"Enter new Branch [{student.get('branch')}]: ").strip()
    new_phone = input(f"Enter new Phone [{student.get('phone')}]: ").strip()

    if new_name:
        student["name"] = new_name
    if new_branch:
        student["branch"] = new_branch
    if new_phone:
        if new_phone.isdigit() and len(new_phone) == 10:
            student["phone"] = int(new_phone)
        else:
            print("Invalid phone format entered (must be 10 digits). Phone number remained unchanged.")

    db["students"] = students
    save_database(db)
    print(f"SUCCESS: Student details for Roll No {roll} updated in database.json!")


def delete_student():
    print("\n" + "-" * 20 + " Delete Student " + "-" * 20)
    db = load_database()
    students = db.get("students", [])

    roll_input = input("Enter Roll No to Delete: ").strip()
    if not roll_input.isdigit():
        print("Invalid input! Please enter a numeric roll number.")
        return

    roll = int(roll_input)
    target = next((s for s in students if s.get("roll") == roll), None)

    if not target:
        print(f"Student with Roll No {roll} not found!")
        return

    confirm = input(f"Are you sure you want to delete '{target.get('name')}' (Roll: {roll})? (y/N): ").strip().lower()
    if confirm != "y":
        print("Deletion cancelled.")
        return

    _, account_removed = delete_student_by_roll(roll)
    msg = f"SUCCESS: Student with Roll No {roll} was deleted"
    if account_removed:
        msg += " along with their portal account"
    print(msg + "!")


def launch_web_portal():
    print("\n" + "=" * 60)
    print("Launching Web Portal & Backend Server...")
    print("Opening http://127.0.0.1:5000 in your web browser...")
    print("=" * 60)
    try:
        webbrowser.open("http://127.0.0.1:5000")
        if os.path.exists(APP_PY):
            os.system(f'"{sys.executable}" "{APP_PY}"')
        else:
            print(f"Backend app script not found at {APP_PY}")
    except Exception as e:
        print(f"Could not automatically launch server: {e}")
        print("You can manually run: python app.py")


def main():
    parser = argparse.ArgumentParser(description="EduPortal Python CLI")
    parser.add_argument("--reset-admin", action="store_true", help="Reset the administrator password")
    args = parser.parse_args()

    if args.reset_admin:
        ok = reset_admin_password_cli()
        raise SystemExit(0 if ok else 1)

    print("\nWelcome to EduPortal Student Management System!")
    print(f"Connected to JSON Database: {DB_FILE}")

    while True:
        intro()
        choice_input = input("Enter Your Choice (1 - 8): ").strip()

        if not choice_input.isdigit():
            print("Please enter a valid menu number (1 to 8).")
            continue

        choice = int(choice_input)

        if choice == 1:
            add_student()
        elif choice == 2:
            view_students()
        elif choice == 3:
            search_student()
        elif choice == 4:
            update_student()
        elif choice == 5:
            delete_student()
        elif choice == 6:
            launch_web_portal()
        elif choice == 7:
            reset_admin_password_cli()
        elif choice == 8:
            print("\nThank you for using EduPortal Student Management System. Goodbye!\n")
            break
        else:
            print("Invalid choice! Please select 1 to 8.")


if __name__ == "__main__":
    main()

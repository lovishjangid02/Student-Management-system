"""
EduPortal - Student Management System (Python CLI & Database Manager)
Connects directly to Supabase Postgres via db_store.py for persistent records
and interoperability with the Web Portal.
"""

import argparse
import getpass
import os
import sys
import webbrowser

from dotenv import load_dotenv

from db_store import REQUIRED_DB_ENV_VARS, SupabaseStore, validate_required_env

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(SCRIPT_DIR) == "Student-Management-System":
    PROJECT_DIR = SCRIPT_DIR
else:
    PROJECT_DIR = os.path.join(SCRIPT_DIR, "Student-Management-System")

if os.environ.get("EDUPORTAL_SKIP_DOTENV") != "1":
    load_dotenv(os.path.join(PROJECT_DIR, ".env"))

APP_PY = os.path.join(PROJECT_DIR, "app.py")


def get_store():
    validate_required_env(REQUIRED_DB_ENV_VARS)
    return SupabaseStore()


def delete_student_by_roll(roll, store=None):
    """Deletes a student from Supabase (cascades attendance/results) and student accounts."""
    db = store or get_store()
    return db.delete_student(roll)


def reset_admin_password_cli(new_password=None, new_admin_id=None, store=None):
    """Resets the administrator password in Supabase Postgres."""
    db = store or get_store()
    if new_password is None:
        pw1 = getpass.getpass("Enter new admin password (min 6 chars): ")
        pw2 = getpass.getpass("Confirm new admin password: ")
        if pw1 != pw2:
            print("Passwords do not match.")
            return False
        new_password = pw1

    try:
        admin_id = db.reset_admin_password(new_password, new_admin_id=new_admin_id)
        print(f"SUCCESS: Password updated for admin '{admin_id}'.")
        return True
    except ValueError as exc:
        print(f"Error: {exc}")
        return False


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


def add_student(store):
    print("\n" + "-" * 20 + " Add New Student " + "-" * 20)

    while True:
        roll_input = input("Enter Roll No (or 'c' to cancel): ").strip()
        if roll_input.lower() == "c":
            print("Operation cancelled.")
            return

        if not roll_input.isdigit() or int(roll_input) <= 0:
            print("Invalid roll number! Must be a positive integer.")
            continue

        roll = int(roll_input)
        if store.get_student(roll):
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

    store.add_student(roll, name, branch, phone)
    print(f"\nSUCCESS: Student '{name}' (Roll No: {roll}) saved to Supabase Postgres!")


def view_students(store):
    print("\n" + "=" * 70)
    print("                       REGISTERED STUDENTS LIST")
    print("=" * 70)
    students = store.list_students()

    if not students:
        print("No student records found in database!")
        print("=" * 70)
        return

    print(f"{'Roll No':<10} | {'Name':<24} | {'Branch':<20} | {'Phone':<12}")
    print("-" * 75)
    for s in students:
        print(f"{str(s.get('roll', '')):<10} | {str(s.get('name', '')):<24} | {str(s.get('branch', '')):<20} | {str(s.get('phone', '')):<12}")

    print("-" * 75)
    print(f"Total Students: {len(students)}")
    print("=" * 70)


def search_student(store):
    print("\n" + "-" * 20 + " Search Student " + "-" * 20)
    query = input("Enter Roll No or Student Name to search: ").strip()
    if not query:
        print("Search query cannot be empty.")
        return

    matches = store.list_students(search=query)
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


def update_student(store):
    print("\n" + "-" * 20 + " Update Student Details " + "-" * 20)
    roll_input = input("Enter Roll No of student to update: ").strip()
    if not roll_input.isdigit():
        print("Invalid roll number input.")
        return

    roll = int(roll_input)
    student = store.get_student(roll)
    if not student:
        print(f"Student with Roll No {roll} not found in database.")
        return

    print(f"\nCurrent details for Roll No {roll}:")
    print(f"1. Name   : {student.get('name')}")
    print(f"2. Branch : {student.get('branch')}")
    print(f"3. Phone  : {student.get('phone')}")
    print("(Press Enter to keep current value)\n")

    new_name = input(f"Enter new Name [{student.get('name')}]: ").strip() or student["name"]
    new_branch = input(f"Enter new Branch [{student.get('branch')}]: ").strip() or student["branch"]
    new_phone_str = input(f"Enter new Phone [{student.get('phone')}]: ").strip()

    phone = int(student["phone"])
    if new_phone_str:
        if new_phone_str.isdigit() and len(new_phone_str) == 10:
            phone = int(new_phone_str)
        else:
            print("Invalid phone format entered (must be 10 digits). Phone number remained unchanged.")

    store.update_student(roll, new_name, new_branch, phone)
    print(f"SUCCESS: Student details for Roll No {roll} updated in Supabase Postgres!")


def delete_student(store):
    print("\n" + "-" * 20 + " Delete Student " + "-" * 20)
    roll_input = input("Enter Roll No to Delete: ").strip()
    if not roll_input.isdigit():
        print("Invalid input! Please enter a numeric roll number.")
        return

    roll = int(roll_input)
    target = store.get_student(roll)
    if not target:
        print(f"Student with Roll No {roll} not found!")
        return

    confirm = input(f"Are you sure you want to delete '{target.get('name')}' (Roll: {roll})? (y/N): ").strip().lower()
    if confirm != "y":
        print("Deletion cancelled.")
        return

    _, account_removed = delete_student_by_roll(roll, store=store)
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
    parser.add_argument("--admin-id", type=str, default=None, help="Optionally update admin ID during reset")
    parser.add_argument("--password", type=str, default=None, help="New admin password (for --reset-admin)")
    args = parser.parse_args()

    try:
        store = get_store()
    except RuntimeError as exc:
        print(f"Configuration error: {exc}")
        raise SystemExit(1)

    if args.reset_admin:
        ok = reset_admin_password_cli(new_password=args.password, new_admin_id=args.admin_id, store=store)
        raise SystemExit(0 if ok else 1)

    print("\nWelcome to EduPortal Student Management System!")
    print("Connected to Supabase Postgres.")

    while True:
        intro()
        choice_input = input("Enter Your Choice (1 - 8): ").strip()

        if not choice_input.isdigit():
            print("Please enter a valid menu number (1 to 8).")
            continue

        choice = int(choice_input)

        if choice == 1:
            add_student(store)
        elif choice == 2:
            view_students(store)
        elif choice == 3:
            search_student(store)
        elif choice == 4:
            update_student(store)
        elif choice == 5:
            delete_student(store)
        elif choice == 6:
            launch_web_portal()
        elif choice == 7:
            reset_admin_password_cli(store=store)
        elif choice == 8:
            print("\nThank you for using EduPortal Student Management System. Goodbye!\n")
            break
        else:
            print("Invalid choice! Please select 1 to 8.")


if __name__ == "__main__":
    main()

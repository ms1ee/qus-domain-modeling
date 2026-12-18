"""User management menu (administrator) and the shared registration flow."""

from services.auth_service import auth_service
from services.import_export_service import import_export_service
from services.user_service import user_service
from ui.console import (
    Menu,
    MenuItem,
    ask,
    ask_password,
    confirm,
    print_table,
    print_title,
    report_result,
    require_admin,
)
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
    ("Contact", "Contact"), ("Created", "Created"),
]


def _user_row(user):
    return {
        "StudentId": user.student_id,
        "Name": user.name,
        "Role": user.role_name,
        "Contact": user.tel or "",
        "Created": user.create_time or "",
    }


def register_flow():
    """Register a new regular user (used by guests and administrators)."""
    print_title("User registration")
    student_id = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    name = ask("Name (Chinese/English, max 20)", validator.validate_name)
    password = ask_password("Password (6-32 characters)", validator.validate_password)
    confirm_pw = ask_password("Confirm password", validator.validate_password)
    if password != confirm_pw:
        print("Error: the passwords do not match.")
        return None
    tel = ask("Contact phone/e-mail (optional)", validator.validate_tel, required=False)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report_result(ok, message)
    return None


def list_users_flow():
    if not require_admin():
        return None
    print_title("All users")
    print_table([_user_row(u) for u in user_service.get_all_users()], USER_COLUMNS)
    return None


def view_user_flow():
    if not require_admin():
        return None
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return None
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")
    return None


def update_user_flow():
    if not require_admin():
        return None
    print_title("Update user information")
    student_id = ask("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        print("User not found.")
        return None
    print("Leave a field blank to keep its current value.")
    name = ask("New name", validator.validate_name, required=False)
    password = ask_password("New password (6-32 characters)", validator.validate_password, required=False)
    tel = ask("New contact", validator.validate_tel, required=False)
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    report_result(ok, message)
    return None


def delete_user_flow():
    if not require_admin():
        return None
    print_title("Delete a user")
    student_id = ask("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return None
    if not confirm(f"Delete user '{user.name}' ({user.student_id})? Their history will be removed."):
        print("Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(user.student_id)
    report_result(ok, message)
    return None


def change_role_flow():
    if not require_admin():
        return None
    print_title("Change user role")
    student_id = ask("Student ID", validator.validate_student_id)
    role = ask("New role: 1 = administrator, 0 = regular user", lambda v: (v in ("0", "1"), "Enter 1 or 0."))
    ok, message = user_service.set_user_role(student_id, role == "1")
    report_result(ok, message)
    return None


def import_users_flow():
    if not require_admin():
        return None
    print_title("Import users (JSON or CSV; passwords are plaintext in the file)")
    path = ask("Path to the file")
    ok, message = import_export_service.import_users(path)
    report_result(ok, message)
    return None


def export_users_flow():
    if not require_admin():
        return None
    print_title("Export users to CSV (passwords excluded)")
    path = ask("Output file path (blank for default)", required=False)
    ok, message = import_export_service.export_users_csv(path or None)
    report_result(ok, message)
    return None


def build_user_admin_menu() -> Menu:
    return Menu(
        "USER MANAGEMENT",
        [
            MenuItem("List all users", list_users_flow, shortcut="ls"),
            MenuItem("View user details", view_user_flow, shortcut="vw"),
            MenuItem("Update user information", update_user_flow, shortcut="up"),
            MenuItem("Delete a user", delete_user_flow, shortcut="dl"),
            MenuItem("Change user role (permissions)", change_role_flow, shortcut="rl"),
            MenuItem("Register a new user", register_flow, shortcut="rg"),
            MenuItem("Import users (JSON/CSV)", import_users_flow, shortcut="im"),
            MenuItem("Export users (CSV)", export_users_flow, shortcut="ex"),
        ],
    )

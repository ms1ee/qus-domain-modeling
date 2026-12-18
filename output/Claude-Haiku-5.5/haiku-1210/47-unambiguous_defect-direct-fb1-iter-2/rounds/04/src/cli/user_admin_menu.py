"""User management (administrator): listing, registration, editing, roles and deletion."""
from cli.circulation_menu import show_user_circulation
from cli.console import (
    Menu,
    MenuItem,
    ask,
    confirm,
    error,
    info,
    print_table,
    report,
    require_admin,
    section,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("role", "Role"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]


def register_user_flow():
    """Register a regular user account (used by administrators and by the main menu)."""
    section("Register a new user (type /back to cancel)")
    student_id = ask("Student ID (4-10 letters/digits)", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is not None:
        error(f"Student ID '{student_id}' is already registered.")
        return
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask("Password (6-20 characters)", validator.validate_password, secret=True)
    confirm_password = ask("Confirm password", secret=True)
    if password != confirm_password:
        error("Passwords do not match.")
        return
    tel = ask("Contact (phone or email)", validator.validate_tel, optional=True)
    report(*user_service.register_user(student_id, name, password, tel))


def _list_users():
    users = []
    for user in user_service.get_all_users():
        row = dict(user)
        row["role"] = "Administrator" if int(user["IsAdmin"] or 0) == 1 else "User"
        users.append(row)
    section(f"Registered users: {len(users)}")
    print_table(users, USER_COLUMNS)


def _view_user():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        error("User not found.")
        return
    section(f"User details: {student_id}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {'Administrator' if int(user['IsAdmin'] or 0) == 1 else 'Regular user'}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    show_user_circulation(student_id)


def _update_user():
    student_id = ask("Student ID to update", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        error("User not found.")
        return
    info("Press Enter to keep the current value.")
    name = ask("New name", validator.validate_name, optional=True)
    tel = ask("New contact", validator.validate_tel, optional=True)
    password = ask("New password", validator.validate_password, optional=True, secret=True)
    report(*user_service.update_user(student_id, name=name, tel=tel, password=password))


def _change_role():
    student_id = ask("Student ID", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        error("User not found.")
        return
    value = ask("New role: 1 = administrator, 0 = regular user",
                lambda v: (v in ("0", "1"), "Enter 0 or 1."))
    report(*user_service.set_user_role(student_id, value == "1"))


def _delete_user():
    student_id = ask("Student ID to delete", validator.validate_student_id)
    if user_service.get_user_by_id(student_id) is None:
        error("User not found.")
        return
    if confirm(f"Delete user {student_id} and all of their circulation records."):
        report(*user_service.delete_user(student_id))
    else:
        info("Deletion cancelled.")


def run_user_admin_menu():
    if not require_admin():
        return
    Menu(
        "USER MANAGEMENT",
        [
            MenuItem("1", "l", "List all users", _list_users),
            MenuItem("2", "r", "Register a new user", register_user_flow),
            MenuItem("3", "v", "View user details and circulation", _view_user),
            MenuItem("4", "u", "Update user information", _update_user),
            MenuItem("5", "p", "Change user role (permission)", _change_role),
            MenuItem("6", "d", "Delete a user", _delete_user),
        ],
    ).run()
    if auth_service.is_logged_in():
        info("Returned from user management.")

"""User management menu (administrator): CRUD on accounts and privilege settings."""
from cli.menu_utils import confirm, ensure_logged_in, print_header, print_rows, read_valid, run_menu
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [
    ("StudentId", "Student ID", 12), ("Name", "Name", 16), ("role", "Role", 14),
    ("tel", "Contact", 20), ("CreateTime", "Created", 19),
]


def _validate_flag(value):
    return (value in ("0", "1"), "Enter 1 for Administrator or 0 for Regular user.")


def _list_users():
    if not ensure_logged_in(admin=True):
        return
    rows = []
    for user in user_service.get_all_users():
        row = user.to_dict()
        row["role"] = user.role_name
        rows.append(row)
    print_rows(rows, USER_COLUMNS)


def _view_user():
    if not ensure_logged_in(admin=True):
        return
    sid = read_valid("Student ID (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    print_header("USER DETAILS")
    print(f"  Student ID : {user.student_id}\n  Name       : {user.name}")
    print(f"  Role       : {user.role_name}\n  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}\n  Updated    : {user.update_time or '-'}")


def _create_user():
    if not ensure_logged_in(admin=True):
        return
    sid = read_valid("Student ID: ", validator.validate_student_id)
    if sid is None:
        return
    name = read_valid("Name: ", validator.validate_name)
    if name is None:
        return
    password = read_valid("Password (6-32 characters): ", validator.validate_password, secret=True)
    if password is None:
        return
    tel = read_valid("Contact (optional, Enter to skip): ", validator.validate_contact, optional=True)
    if tel is None:
        return
    flag = read_valid("Role (1=Administrator, 0=Regular user): ", _validate_flag)
    if flag is None:
        return
    ok, msg = user_service.create_user(sid, name, password, tel or None, is_admin=flag == "1")
    print(f"  {msg}")


def _update_user():
    if not ensure_logged_in(admin=True):
        return
    sid = read_valid("Student ID to update (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    print("  Press Enter to keep the current value.")
    name = read_valid(f"New name [{user.name}]: ", validator.validate_name, optional=True)
    if name is None:
        return
    tel = read_valid(f"New contact [{user.tel or '-'}]: ", validator.validate_contact, optional=True)
    if tel is None:
        return
    password = read_valid("New password (Enter to keep): ", validator.validate_password,
                          optional=True, secret=True)
    if password is None:
        return
    if not (name or tel or password):
        print("  No changes were made.")
        return
    ok, msg = user_service.update_user(sid, name=name or None, tel=tel or None, password=password or None)
    print(f"  {msg}")


def _change_role():
    if not ensure_logged_in(admin=True):
        return
    sid = read_valid("Student ID (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return
    if sid == auth_service.current_user.student_id:
        print("  You cannot change your own privilege level.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    print(f"  Current role: {user.role_name}")
    flag = read_valid("New role (1=Administrator, 0=Regular user): ", _validate_flag)
    if flag is None:
        return
    ok, msg = user_service.set_user_role(sid, flag == "1")
    print(f"  {msg}")


def _delete_user():
    if not ensure_logged_in(admin=True):
        return
    sid = read_valid("Student ID to delete (0 to cancel): ", validator.validate_student_id)
    if sid is None:
        return
    if sid == auth_service.current_user.student_id:
        print("  You cannot delete your own account while logged in.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  User not found.")
        return
    if not confirm(f"Delete user {sid} ({user.name})? Their circulation records will be removed."):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print(f"  {msg}")


def run_user_management():
    if not ensure_logged_in(admin=True):
        return
    options = [
        ("1", "List all users", _list_users),
        ("2", "View user details", _view_user),
        ("3", "Create user account", _create_user),
        ("4", "Update user information / password", _update_user),
        ("5", "Change user privilege level", _change_role),
        ("6", "Delete user account (with confirmation)", _delete_user),
    ]
    run_menu("USER MANAGEMENT", options, back_label="Back to admin menu", help_topic="input")

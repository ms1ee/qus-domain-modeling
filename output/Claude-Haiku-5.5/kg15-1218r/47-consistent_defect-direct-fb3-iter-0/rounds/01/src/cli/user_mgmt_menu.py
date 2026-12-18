"""User management (administrator) and the shared registration form."""
from cli.console import (
    ask_field,
    confirm,
    print_section,
    print_table,
    print_title,
    read_input,
    read_secret,
    run_menu,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator

USER_TABLE_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

USER_MGMT_OPTIONS = [
    ("1", "li", "List all users"),
    ("2", "ad", "Add a new user"),
    ("3", "vi", "View user details"),
    ("4", "up", "Update user information"),
    ("5", "pw", "Reset user password"),
    ("6", "pe", "Change user permission (admin flag)"),
    ("7", "de", "Delete a user"),
]


def registration_form(allow_admin_grant=False):
    """Interactive registration. Used by guests (main menu) and administrators."""
    print_title("USER REGISTRATION")
    sid = ask_field("Student ID (letters/digits, 1-20)", validator.validate_student_id)
    name = ask_field("Name (1-20 characters)", validator.validate_name)
    password = ask_field("Password (6-32 characters)", validator.validate_password, secret=True)
    repeated = read_secret("Confirm password: ")
    if password != repeated:
        print("  Passwords do not match. Registration cancelled.")
        return
    tel = ask_field("Contact phone/e-mail (optional)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(f"  {message}")
    if ok and allow_admin_grant and confirm("Grant administrator privileges to this user?"):
        _ok, message = user_service.set_permission(sid, True)
        print(f"  {message}")


def _require_admin():
    if not auth_service.require_admin():
        print("  Permission denied: administrator access is required.")
        return False
    return True


def _list_users():
    print_section("All users")
    print_table(user_service.get_all_users(), USER_TABLE_COLUMNS)


def _view_user():
    sid = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print(f"  User '{sid}' was not found.")
        return
    for key in USER_TABLE_COLUMNS + ["UpdateTime"]:
        print(f"  {key:<12}: {'' if user.get(key) is None else user.get(key)}")


def _update_user():
    sid = ask_field("Student ID to update", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print(f"  User '{sid}' was not found.")
        return
    print("  [1] Change name   [2] Change contact   [0] Cancel")
    choice = read_input("Select: ")
    if choice == "1":
        name = ask_field("New name", validator.validate_name)
        ok, message = user_service.update_user(sid, name=name)
    elif choice == "2":
        tel = ask_field("New contact (empty to clear)", validator.validate_tel, optional=True)
        ok, message = user_service.update_user(sid, tel=tel)
    else:
        print("  Update cancelled.")
        return
    print(f"  {message}")


def _reset_password():
    sid = ask_field("Student ID", validator.validate_student_id)
    password = ask_field("New password (6-32 characters)", validator.validate_password, secret=True)
    repeated = read_secret("Confirm new password: ")
    if password != repeated:
        print("  Passwords do not match. Reset cancelled.")
        return
    ok, message = user_service.reset_password(sid, password)
    print(f"  {message}")


def _change_permission():
    sid = ask_field("Student ID", validator.validate_student_id)
    if confirm(f"Grant administrator privileges to '{sid}'? (No = regular user)"):
        ok, message = user_service.set_permission(sid, True)
    else:
        ok, message = user_service.set_permission(sid, False)
    print(f"  {message}")


def _delete_user():
    sid = ask_field("Student ID to delete", validator.validate_student_id)
    if user_service.get_user_by_id(sid) is None:
        print(f"  User '{sid}' was not found.")
        return
    if not confirm(f"Delete user '{sid}' and their circulation history? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    acting = auth_service.current_user["StudentId"] if auth_service.current_user else None
    ok, message = user_service.delete_user(sid, acting_id=acting)
    print(f"  {message}")


def run_user_management_menu():
    if not _require_admin():
        return
    handlers = {
        "1": _list_users,
        "2": lambda: registration_form(allow_admin_grant=True),
        "3": _view_user,
        "4": _update_user,
        "5": _reset_password,
        "6": _change_permission,
        "7": _delete_user,
    }
    run_menu("USER MANAGEMENT", USER_MGMT_OPTIONS, handlers)

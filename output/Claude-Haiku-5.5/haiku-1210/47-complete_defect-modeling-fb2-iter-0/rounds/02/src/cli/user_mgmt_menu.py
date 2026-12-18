"""User management menu (administrator) and the shared registration form."""

from cli.console import (
    Menu,
    MenuItem,
    confirm_action,
    print_result,
    print_table,
    print_title,
    prompt_password,
    prompt_text,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def prompt_registration() -> tuple[bool, str]:
    """Collect the registration fields and create the account."""
    student_id = prompt_text("Student ID (letters/digits, max 20)",
                             validator_fn=validator.validate_student_id, max_length=20)
    name = prompt_text("Name (Chinese or English, 1-20 characters)",
                       validator_fn=validator.validate_name, max_length=20)
    password = prompt_password("Password")
    confirm = prompt_password("Confirm password")
    if password != confirm:
        return False, "Passwords do not match."
    tel = prompt_text("Contact phone or email (optional)", required=False,
                      validator_fn=validator.validate_tel, max_length=30)
    return user_service.register_user(student_id, name, password, tel or None)


def _require_admin() -> bool:
    if auth_service.require_admin():
        return True
    print("  Access denied: administrator privileges are required.")
    return False


def _register_user() -> None:
    if not _require_admin():
        return
    print_title("Register New User")
    ok, message = prompt_registration()
    print_result(ok, message)


def _list_users() -> None:
    if not _require_admin():
        return
    print_title("All Users")
    users = user_service.get_all_users()
    rows = [[u.student_id, u.name, u.role_name, u.tel, u.create_time] for u in users]
    print_table(["Student ID", "Name", "Role", "Contact", "Created"], rows)
    print(f"  Total: {len(users)} user(s)")


def _view_user() -> None:
    if not _require_admin():
        return
    sid = prompt_text("Student ID", validator_fn=validator.validate_student_id, max_length=20)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")


def _update_user() -> None:
    if not _require_admin():
        return
    print_title("Update User Information")
    sid = prompt_text("Student ID", validator_fn=validator.validate_student_id, max_length=20)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print("  Leave a field blank to keep its current value.")
    name = prompt_text("New name", required=False, validator_fn=validator.validate_name, max_length=20)
    password = prompt_password("New password", required=False)
    tel = prompt_text("New contact", required=False, validator_fn=validator.validate_tel, max_length=30)
    ok, message = user_service.update_user(
        sid,
        name=name or None,
        password=password or None,
        tel=tel or None,
    )
    print_result(ok, message)


def _delete_user() -> None:
    if not _require_admin():
        return
    print_title("Delete User")
    sid = prompt_text("Student ID to delete", validator_fn=validator.validate_student_id, max_length=20)
    if auth_service.current_user and sid == auth_service.current_user.student_id:
        print_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    if not confirm_action(f"WARNING: Deleting user '{user.name}' ({user.student_id}) also removes their history."):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid)
    print_result(ok, message)


def _change_role() -> None:
    if not _require_admin():
        return
    print_title("Change User Permission Level")
    sid = prompt_text("Student ID", validator_fn=validator.validate_student_id, max_length=20)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Current role: {user.role_name}")
    choice = prompt_text(
        "New role (1 = Administrator, 0 = Regular User)",
        validator_fn=lambda v: (v in ("0", "1"), "Enter 0 or 1."),
        max_length=1,
    )
    ok, message = user_service.set_admin_role(sid, choice == "1")
    print_result(ok, message)


def run_user_management() -> None:
    if not _require_admin():
        return
    Menu(
        "User Management",
        [
            MenuItem("l", "List all users", _list_users),
            MenuItem("v", "View user details", _view_user),
            MenuItem("n", "Register a new user", _register_user),
            MenuItem("e", "Update user information", _update_user),
            MenuItem("x", "Delete a user", _delete_user),
            MenuItem("p", "Change user permission level", _change_role),
        ],
        back_label="Back to administrator menu",
    ).run()

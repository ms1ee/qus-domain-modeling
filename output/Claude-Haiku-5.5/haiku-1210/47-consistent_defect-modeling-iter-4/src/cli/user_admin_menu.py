"""Administrator user-management menu (CRUD on accounts and privilege levels)."""
from cli.common import (
    confirm,
    print_error,
    print_header,
    print_info,
    print_success,
    print_table,
    read_password_confirmed,
    read_valid,
    read_yes_no,
    run_menu,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("IsAdmin", "Admin"),
                ("tel", "Contact"), ("CreateTime", "Created")]


def _report(ok, message):
    if ok:
        print_success(message)
    else:
        print_error(message)


def _current_id():
    return auth_service.current_user.student_id if auth_service.current_user else None


def _ask_existing_user():
    student_id = read_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
    return user


def list_users_flow():
    users = user_service.get_all_users()
    print_table([user.to_dict() for user in users], USER_COLUMNS)
    print_info(f"Total users: {len(users)}")


def view_user_flow():
    user = _ask_existing_user()
    if user:
        print_table([user.to_dict()], USER_COLUMNS)


def add_user_flow():
    print_header("Add User")
    student_id = read_valid("Student ID (letters/digits, max 20): ", validator.validate_student_id)
    name = read_valid("Name: ", validator.validate_name)
    password = read_password_confirmed("Initial password (6-40 characters): ")
    tel = read_valid("Contact (optional): ", validator.validate_tel)
    is_admin = read_yes_no("Grant administrator privileges?")
    ok, message = user_service.create_user(student_id, name, password, tel or None, is_admin=1 if is_admin else 0)
    _report(ok, message)


def update_user_flow():
    user = _ask_existing_user()
    if user is None:
        return
    name = read_valid(f"Name [{user.name}]: ", validator.validate_name, default=user.name)
    tel = read_valid(f"Contact [{user.tel or ''}]: ", validator.validate_tel, default=user.tel or "")
    ok, message = user_service.update_user(user.student_id, name=name, tel=tel)
    _report(ok, message)


def privilege_flow():
    user = _ask_existing_user()
    if user is None:
        return
    if user.student_id == _current_id():
        print_error("You cannot change your own privilege level.")
        return
    target = "regular user" if user.is_administrator else "administrator"
    if not confirm(f"Change '{user.student_id}' to {target}?"):
        print_info("Change cancelled.")
        return
    ok, message = user_service.set_admin_flag(user.student_id, not user.is_administrator)
    _report(ok, message)


def reset_password_flow():
    user = _ask_existing_user()
    if user is None:
        return
    password = read_password_confirmed("New password: ")
    ok, message = user_service.change_password(user.student_id, password)
    _report(ok, message)


def delete_user_flow():
    user = _ask_existing_user()
    if user is None:
        return
    if user.student_id == _current_id():
        print_error("You cannot delete the account you are logged in with.")
        return
    if not confirm(f"Delete user '{user.student_id}' ({user.name})?"):
        print_info("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(user.student_id)
    _report(ok, message)


def run_user_management():
    items = [
        ("l", "List all users", list_users_flow),
        ("v", "View user details", view_user_flow),
        ("a", "Add a user", add_user_flow),
        ("u", "Update user information", update_user_flow),
        ("p", "Change privilege level", privilege_flow),
        ("r", "Reset user password", reset_password_flow),
        ("d", "Delete a user", delete_user_flow),
    ]
    run_menu("User Management", items, back_result=None, back_label="Back to administrator menu")

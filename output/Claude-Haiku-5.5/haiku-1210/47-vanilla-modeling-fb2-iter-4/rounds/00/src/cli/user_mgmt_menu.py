"""Administrator user management and shared registration form."""
from cli.menu import (
    Menu,
    MenuItem,
    ask_password,
    ask_text,
    collect_fields,
    confirm,
    pause,
    print_error,
    print_header,
    print_info,
    print_success,
    read_input,
    require_admin,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _ask_new_password():
    while True:
        password = ask_password("Password (6-32 characters)")
        if password.strip().lower() == "cancel":
            return None
        ok, msg = validator.validate_password(password)
        if not ok:
            print_error(msg)
            continue
        confirmation = ask_password("Confirm password")
        if confirmation != password:
            print_error("Passwords do not match. Please try again.")
            continue
        return password


def collect_registration(include_role=False):
    """Interactive registration form. Returns a dict or None if cancelled."""
    print_info("Type 'cancel' at any prompt to abort.")
    student_id = ask_text("Student ID (1-20 letters/digits)", validator.validate_student_id)
    if student_id is None:
        return None
    name = ask_text("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return None
    password = _ask_new_password()
    if password is None:
        return None
    tel = ask_text("Contact phone/email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    is_admin = 0
    if include_role:
        print("  [1] Regular user\n  [2] Administrator")
        choice = read_input("Select role: ").strip()
        if choice not in ("1", "2"):
            print_error("Invalid role selection.")
            return None
        is_admin = 1 if choice == "2" else 0
    return {
        "student_id": student_id,
        "name": name,
        "password": password,
        "tel": tel or None,
        "is_admin": is_admin,
    }


def _print_user(user):
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")


def add_user_flow():
    if not require_admin():
        return None
    print_header("REGISTER NEW USER")
    data = collect_registration(include_role=True)
    if data is None:
        print_info("Cancelled.")
        return None
    ok, msg = user_service.register_user(data["student_id"], data["name"], data["password"], data["tel"])
    if ok and data["is_admin"]:
        ok, msg = user_service.set_admin_flag(data["student_id"], True)
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    return None


def list_users_flow():
    if not require_admin():
        return None
    users = user_service.get_all_users()
    print_header(f"ALL USERS ({len(users)})")
    print(f"{'Student ID':<16}{'Name':<22}{'Role':<16}{'Contact':<26}")
    print("-" * 80)
    for u in users:
        print(f"{u.student_id:<16}{u.name[:20]:<22}{u.role_name:<16}{(u.tel or '-')[:24]:<26}")
    pause()
    return None


def view_user_flow():
    if not require_admin():
        return None
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return None
    print_header("USER DETAILS")
    _print_user(user)
    pause()
    return None


def edit_user_flow():
    if not require_admin():
        return None
    student_id = ask_text("Student ID to edit", validator.validate_student_id)
    if student_id is None:
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return None
    print_header("EDIT USER")
    _print_user(user)
    print_info("Leave a field blank to keep its current value.")
    fields = collect_fields([
        ("name", "New name", validator.validate_name, True),
        ("tel", "New contact", validator.validate_tel, True),
    ])
    if fields is None:
        return None
    password = ask_password("New password (blank to keep)")
    if password:
        ok, msg = validator.validate_password(password)
        if not ok:
            print_error(msg)
            return None
    ok, msg = user_service.update_user(
        student_id,
        name=fields["name"] or None,
        password=password or None,
        tel=fields["tel"] or None,
    )
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    return None


def change_privilege_flow():
    if not require_admin():
        return None
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    current = auth_service.current_user
    if current is not None and current.student_id == student_id:
        print_error("You cannot change your own privilege level.")
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return None
    print_info(f"Current role: {user.role_name}")
    print("  [1] Regular user\n  [2] Administrator")
    choice = read_input("Select new role: ").strip()
    if choice not in ("1", "2"):
        print_error("Invalid selection.")
        return None
    if not confirm(f"Change the privilege level of {student_id}?"):
        print_info("Cancelled.")
        return None
    ok, msg = user_service.set_admin_flag(student_id, choice == "2")
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    return None


def delete_user_flow():
    if not require_admin():
        return None
    student_id = ask_text("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        return None
    current = auth_service.current_user
    if current is not None and current.student_id == student_id:
        print_error("You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return None
    print_info(f"About to delete user '{user.name}' ({student_id}).")
    if not confirm("This permanently removes the account and its circulation history. Continue?"):
        print_info("Deletion cancelled.")
        return None
    ok, msg = user_service.delete_user(student_id)
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    return None


def run_user_management_menu():
    if not require_admin():
        return None
    menu = Menu("USER MANAGEMENT", [
        MenuItem("1", "a", "Register a new user", add_user_flow),
        MenuItem("2", "l", "List all users", list_users_flow),
        MenuItem("3", "v", "View user details", view_user_flow),
        MenuItem("4", "e", "Edit user information", edit_user_flow),
        MenuItem("5", "p", "Change privilege level", change_privilege_flow),
        MenuItem("6", "d", "Delete a user (with confirmation)", delete_user_flow),
    ])
    menu.run()
    return None

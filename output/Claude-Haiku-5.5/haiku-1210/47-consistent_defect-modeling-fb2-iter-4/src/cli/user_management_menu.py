"""User management (administrator) and the shared registration flow."""
from cli.console import (
    Cancelled,
    ask,
    ask_password,
    ask_valid,
    confirm,
    print_header,
    print_table,
    read_secret,
    run_menu,
    show_result,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def register_flow():
    """Interactive registration. Used from the main menu and by administrators."""
    try:
        sid = ask_valid("Student ID (1-20 letters/digits)", validator.validate_student_id)
        name = ask_valid("Name (1-20 characters)", validator.validate_name)
        password = ask_password("Password (6-40 characters)")
        repeat = read_secret("Confirm password")
        if repeat != password:
            show_result(False, "The passwords do not match. Registration cancelled.")
            return
        tel = ask_valid("Contact phone/e-mail (optional, Enter to skip)", validator.validate_tel, required=False)
    except Cancelled:
        print("  Registration cancelled.")
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    show_result(ok, msg)


def _list_users():
    users = user_service.get_all_users()
    print(f"  {len(users)} user(s) registered.")
    if users:
        print_table(
            ["Student ID", "Name", "Role", "Contact", "Created"],
            [[u.student_id, u.name, "admin" if u.is_administrator else "user",
              u.tel or "-", u.create_time or "-"] for u in users],
        )


def _find_user(prompt="Student ID"):
    sid = ask_valid(prompt, validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
    return user


def _view_user():
    user = _find_user()
    if user is None:
        return
    print_header(f"USER DETAILS - {user.student_id}")
    print(f"  Name      : {user.name}")
    print(f"  Role      : {'administrator' if user.is_administrator else 'regular user'}")
    print(f"  Contact   : {user.tel or '-'}")
    print(f"  Created   : {user.create_time or '-'}")
    print(f"  Updated   : {user.update_time or '-'}")


def _update_user():
    user = _find_user()
    if user is None:
        return
    print("  Press Enter to keep the current value.")
    name = ask_valid(f"Name [{user.name}]", validator.validate_name, required=False)
    password = read_secret("New password (Enter to keep)")
    if password:
        ok, msg = validator.validate_password(password)
        if not ok:
            show_result(False, msg)
            return
    tel = ask_valid(f"Contact [{user.tel or '-'}] ('-' clears)", validator.validate_tel, required=False)
    tel_arg = None
    if tel == "-":
        tel_arg = ""
    elif tel:
        tel_arg = tel
    if not name and not password and tel_arg is None:
        print("  No changes entered.")
        return
    ok, msg = user_service.update_user(
        user.student_id, name=name or None, password=password or None, tel=tel_arg
    )
    show_result(ok, msg)


def _change_role():
    user = _find_user()
    if user is None:
        return
    target = not user.is_administrator
    label = "administrator" if target else "regular user"
    if not confirm(f"Change {user.student_id} to {label}?"):
        print("  Role change cancelled.")
        return
    ok, msg = user_service.set_user_role(user.student_id, target)
    show_result(ok, msg)


def _delete_user():
    user = _find_user()
    if user is None:
        return
    if not confirm(f"Delete user {user.student_id} ({user.name})? This cannot be undone"):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(user.student_id)
    show_result(ok, msg)


def run_user_management():
    """Administrator user management menu."""
    if not auth_service.is_admin():
        print("  Access denied: administrator privileges are required.")
        return
    run_menu(
        "USER MANAGEMENT",
        [
            ("1", "List all users", _list_users),
            ("2", "Register a new user", register_flow),
            ("3", "View user details", _view_user),
            ("4", "Update user information", _update_user),
            ("5", "Change user role (admin / regular)", _change_role),
            ("6", "Delete user", _delete_user),
        ],
    )

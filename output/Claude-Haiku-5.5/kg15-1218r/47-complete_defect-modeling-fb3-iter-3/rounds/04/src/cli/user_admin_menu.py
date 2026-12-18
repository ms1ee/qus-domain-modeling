"""Administrator user management: CRUD on accounts and permission settings."""
from cli.common import (ask_new_password, ask_validated, confirm, ensure_admin, print_header,
                        print_table, read_input, run_menu)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _show_user(user):
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_name}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time}")
    print(f"  Updated    : {user.update_time}")


def _is_self(student_id):
    return auth_service.current_user is not None and \
        auth_service.current_user.student_id == student_id


def list_users_flow():
    print_header("All Users")
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel, u.create_time] for u in users])


def view_user_flow():
    sid = ask_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return
    _show_user(user)


def register_user_flow():
    print_header("Register a New User")
    sid = ask_validated("Student ID", validator.validate_student_id)
    name = ask_validated("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask_validated("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    is_admin = confirm("Grant administrator rights to this user?")
    ok, msg = user_service.create_user(sid, name, password, tel=tel, is_admin=1 if is_admin else 0)
    print(msg)


def _ask_update(label, current, check):
    shown = "" if current in (None, "") else current
    while True:
        value = read_input(f"{label} [{shown}] (Enter to keep, '-' to clear): ")
        if value == "":
            return None
        if value == "-":
            return ""
        ok, msg = check(value)
        if ok:
            return value
        print(f"  [!] {msg}")


def update_user_flow():
    print_header("Update User Information")
    sid = ask_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return
    _show_user(user)
    name = _ask_update("Name", user.name, validator.validate_name)
    tel = _ask_update("Contact", user.tel, validator.validate_tel)
    password = None
    if confirm("Reset this user's password?"):
        password = ask_new_password()
    if name is None and tel is None and password is None:
        print("  No changes were made.")
        return
    if name == "":
        print("  [!] Name cannot be cleared.")
        return
    ok, msg = user_service.update_user(sid, name=name, password=password, tel=tel)
    print(msg)


def change_role_flow():
    print_header("Change User Permission")
    sid = ask_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return
    if _is_self(sid):
        print("  [!] You cannot change your own permission while logged in.")
        return
    make_admin = not user.is_administrator
    action = "grant administrator rights to" if make_admin else "revoke administrator rights from"
    if not confirm(f"Do you want to {action} '{sid}'?"):
        print("  Change cancelled.")
        return
    ok, msg = user_service.set_user_role(sid, make_admin)
    print(msg)


def delete_user_flow():
    print_header("Delete a User")
    sid = ask_validated("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return
    if _is_self(sid):
        print("  [!] You cannot delete the account you are logged in with.")
        return
    _show_user(user)
    if not confirm(f"Permanently delete user '{sid}' and all of their circulation records?"):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print(msg)


def run_user_management():
    if not ensure_admin():
        return
    run_menu("User Management", [
        ("1", "l", "List all users", list_users_flow),
        ("2", "v", "View user details", view_user_flow),
        ("3", "a", "Register a new user", register_user_flow),
        ("4", "u", "Update user information / reset password", update_user_flow),
        ("5", "p", "Change user permission (role)", change_role_flow),
        ("6", "d", "Delete a user", delete_user_flow),
    ])

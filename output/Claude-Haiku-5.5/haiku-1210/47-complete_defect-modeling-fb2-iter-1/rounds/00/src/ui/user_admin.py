"""Administrator user management: list, view, add, update, change role and delete."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.console import Menu, ask, ask_secret, ask_update, confirm, pause, print_table, prompt, show_result
from utils.validators import validator


def _print_user(user):
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_admin else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time}")
    print(f"  Updated    : {user.update_time}")


def list_users_flow():
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, "Admin" if u.is_admin else "User", u.tel, u.create_time] for u in users],
    )
    pause()
    return None


def view_user_flow():
    sid = ask("Student ID to view", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
    else:
        _print_user(user)
        circulation = borrow_service.get_user_circulation(sid)
        print(f"  Current loans: {len(circulation['current'])}, reservations: {len(circulation['reservations'])}")
    pause()
    return None


def add_user_flow():
    print("\n----- Add user -----")
    sid = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if sid is None:
        return None
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return None
    password = ask_secret("Initial password")
    if password is None:
        return None
    ok, error = validator.validate_password(password)
    if not ok:
        show_result(False, error)
        pause()
        return None
    tel = ask("Contact (optional, Enter to skip)", validator.validate_tel)
    if tel is None:
        return None
    is_admin = confirm("Grant administrator privileges?")
    ok, message = user_service.create_user(sid, name, password, tel or None, is_admin)
    show_result(ok, message)
    pause()
    return None


def update_user_flow():
    sid = ask("Student ID to update", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        pause()
        return None
    _print_user(user)
    cancelled, name = ask_update("Name", user.name, validator.validate_name)
    if cancelled:
        return None
    cancelled, tel = ask_update("Contact", user.tel, validator.validate_tel)
    if cancelled:
        return None
    new_password = prompt("New password (Enter keeps current): ")
    if new_password.lower() == "/back":
        return None
    if new_password:
        ok, error = validator.validate_password(new_password)
        if not ok:
            show_result(False, error)
            pause()
            return None
    ok, message = user_service.update_user_info(
        sid,
        name=name,
        tel=tel,
        password=new_password or None,
    )
    show_result(ok, message)
    pause()
    return None


def change_role_flow():
    sid = ask("Student ID whose role to change", validator.validate_student_id)
    if sid is None:
        return None
    if auth_service.current_user and sid == auth_service.current_user.student_id:
        show_result(False, "You cannot change your own role.")
        pause()
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        pause()
        return None
    target = not user.is_admin
    action = "grant administrator privileges to" if target else "remove administrator privileges from"
    if not confirm(f"Do you want to {action} {user.name} ({sid})?"):
        print("  Role change cancelled.")
        pause()
        return None
    ok, message = user_service.set_admin_role(sid, target)
    show_result(ok, message)
    pause()
    return None


def delete_user_flow():
    sid = ask("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return None
    if auth_service.current_user and sid == auth_service.current_user.student_id:
        show_result(False, "You cannot delete the account you are logged in with.")
        pause()
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        pause()
        return None
    if not confirm(f"Permanently delete user {user.name} ({sid}) and their reservation/loan records?"):
        print("  Deletion cancelled.")
        pause()
        return None
    ok, message = user_service.delete_user(sid)
    show_result(ok, message)
    pause()
    return None


def build_user_admin_menu():
    menu = Menu("User Management")
    menu.add("1", "l", "List users", list_users_flow)
    menu.add("2", "v", "View user", view_user_flow)
    menu.add("3", "a", "Add user", add_user_flow)
    menu.add("4", "e", "Update user information", update_user_flow)
    menu.add("5", "r", "Change user role", change_role_flow)
    menu.add("6", "x", "Delete user", delete_user_flow)
    menu.add_back()
    return menu

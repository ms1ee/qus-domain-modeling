"""User account management menus (administrator)."""
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.console import (MenuItem, ask_field, ask_password, confirm, print_result, run_menu)
from ui.formatters import print_user_detail, print_user_table
from utils.validators import validator


def run_user_management():
    run_menu("USER MANAGEMENT", [
        MenuItem("1", "l", "List all users", list_users),
        MenuItem("2", "v", "View user details", view_user),
        MenuItem("3", "a", "Register a new user", register_new_user),
        MenuItem("4", "e", "Update user information", update_user_info),
        MenuItem("5", "x", "Delete user", delete_user_flow),
        MenuItem("6", "p", "Change user privilege level", change_privilege),
    ])


def list_users():
    print_user_table(user_service.get_all_users())


def view_user():
    sid = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, f"No user found with student ID '{sid}'.")
        return
    print_user_detail(user)
    print(f"  Active loans: {len(borrow_service.get_active_loans(sid))}")
    print(f"  Reservations: {len(borrow_service.get_reservations(sid))}")


def register_new_user():
    sid = ask_field("Student ID", validator.validate_student_id)
    name = ask_field("Name", validator.validate_name)
    pwd = ask_password("Password", confirm=True)
    tel = ask_field("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(sid, name, pwd, tel)
    print_result(ok, msg)


def update_user_info():
    sid = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, f"No user found with student ID '{sid}'.")
        return
    print_user_detail(user)
    print("  Press Enter to keep the current value.")
    name = ask_field("New name", validator.validate_name, optional=True)
    tel = ask_field("New contact", validator.validate_tel, optional=True)
    pwd = None
    if confirm("Change the password?"):
        pwd = ask_password("New password", confirm=True)
    if name is None and tel is None and pwd is None:
        print("  No changes were entered.")
        return
    ok, msg = user_service.update_user(sid, name=name, password=pwd, tel=tel)
    print_result(ok, msg)


def delete_user_flow():
    sid = ask_field("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, f"No user found with student ID '{sid}'.")
        return
    if not confirm(f"Delete user '{user.name}' ({sid}) and all of their history? This cannot be undone."):
        print("  Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print_result(ok, msg)


def change_privilege():
    sid = ask_field("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, f"No user found with student ID '{sid}'.")
        return
    print(f"  Current role: {user.role_name()}")
    value = ask_field("New role (1 = Administrator, 0 = Regular user)", validator.validate_admin_flag)
    if not confirm(f"Set {sid} to {'Administrator' if value == '1' else 'Regular User'}?"):
        print("  Change cancelled.")
        return
    ok, msg = user_service.set_admin_flag(sid, value == "1")
    print_result(ok, msg)

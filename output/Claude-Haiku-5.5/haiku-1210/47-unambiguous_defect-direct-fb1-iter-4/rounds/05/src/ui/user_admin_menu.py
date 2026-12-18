"""User management submenu for administrators."""

from services.auth_service import auth_service
from services.user_service import user_service
from ui.console import (Menu, MenuItem, ask, ask_secret, ask_validated, confirm,
                        pause, print_heading, print_table, role_label)
from ui.forms import ask_new_password, collect_user_details
from utils.validators import validator

USER_COLUMNS = ["StudentId", "Name", "Role", "tel", "CreateTime"]
USER_HEADERS = ["Student ID", "Name", "Role", "Contact", "Created"]


def _ask_existing_user():
    while True:
        student_id = ask_validated("Student ID", validator.validate_student_id)
        user = user_service.get_user_by_id(student_id)
        if user:
            return student_id, user
        print(f"  No user found with student ID '{student_id}'. Try again or type !cancel.")


def _list_users():
    users = [dict(u, Role=role_label(u["IsAdmin"])) for u in user_service.get_all_users()]
    print_table(users, USER_COLUMNS, USER_HEADERS)
    pause()


def _view_user():
    _student_id, user = _ask_existing_user()
    print_heading("USER DETAILS")
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {role_label(user['IsAdmin'])}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    pause()


def _register_user():
    details = collect_user_details()
    _success, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"])
    print(f"  {message}")
    pause()


def _update_user():
    student_id, user = _ask_existing_user()
    print(f"  Current name: {user['Name']} | contact: {user['tel'] or '-'}")
    print("  Leave a field blank to keep it. For contact, type '-' to clear it.")
    name = ask_validated("New name", validator.validate_name, allow_empty=True) or None
    raw_tel = ask("New contact", allow_empty=True)
    if raw_tel == "-":
        tel = ""
    elif raw_tel:
        valid, message = validator.validate_tel(raw_tel)
        if not valid:
            print(f"  Invalid input: {message}")
            pause()
            return
        tel = raw_tel
    else:
        tel = None
    password = None
    if confirm("Change the password for this user?"):
        password = ask_new_password()
    _success, message = user_service.update_user(student_id, name=name, tel=tel, password=password)
    print(f"  {message}")
    if student_id == auth_service.current_user["StudentId"]:
        auth_service.refresh_current_user()
    pause()


def _change_role():
    student_id, user = _ask_existing_user()
    print(f"  {user['Name']} is currently: {role_label(user['IsAdmin'])}")
    choice = ask_validated("New role: 1 = Administrator, 0 = Regular user",
                           lambda v: (v in ("0", "1"), "Enter 1 or 0."))
    if student_id == auth_service.current_user["StudentId"] and choice == "0":
        if not confirm("You are removing your own administrator rights. Continue?"):
            print("  Change cancelled.")
            pause()
            return
    _success, message = user_service.set_role(student_id, choice == "1")
    print(f"  {message}")
    if student_id == auth_service.current_user["StudentId"]:
        auth_service.refresh_current_user()
    pause()


def _delete_user():
    student_id, user = _ask_existing_user()
    if student_id == auth_service.current_user["StudentId"]:
        print("  You cannot delete the account you are logged in with.")
        pause()
        return
    print(f"  About to delete {user['Name']} ({student_id}), including all circulation history.")
    if not confirm("Permanently delete this user?"):
        print("  Deletion cancelled.")
        pause()
        return
    _success, message = user_service.delete_user(student_id)
    print(f"  {message}")
    pause()


def run_user_management():
    menu = Menu("USER MANAGEMENT", [
        MenuItem("List all users", _list_users, "l"),
        MenuItem("View user details", _view_user, "v"),
        MenuItem("Register new user", _register_user, "r"),
        MenuItem("Update user information", _update_user, "u"),
        MenuItem("Change user role (permission)", _change_role, "p"),
        MenuItem("Delete user", _delete_user, "d"),
    ])
    return menu.run()

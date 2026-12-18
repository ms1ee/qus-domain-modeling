"""User management for administrators, plus the public registration form."""
from cli.console import (
    Menu,
    MenuItem,
    ask,
    ask_keep,
    ask_password,
    confirm,
    pause,
    print_header,
    print_table,
    report_result,
)
from cli.help_menu import show_help_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

USER_TABLE_COLUMNS = [
    ("StudentId", "Student ID"),
    ("Name", "Name"),
    ("RoleText", "Role"),
    ("tel", "Contact"),
    ("CreateTime", "Created"),
]


def _with_role(rows):
    for row in rows:
        row["RoleText"] = "Administrator" if row.get("IsAdmin") == 1 else "Regular user"
    return rows


def register_user_interactive():
    print_header("New User Registration")
    student_id = ask("Student ID (4-15 letters/digits)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    while True:
        password = ask_password("Password (6-20 characters, no spaces)", validator.validate_password)
        confirmation = ask_password("Confirm password")
        if confirmation != password:
            print("Passwords do not match. Please try again.")
            continue
        break
    tel = ask("Contact phone or e-mail (optional)", validator.validate_tel, required=False)
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report_result(ok, message)
    pause()


def list_users_action():
    print_header("All Users")
    rows = _with_role(user_service.get_all_users())
    print(f"Total: {len(rows)} user(s).")
    print_table(rows, USER_TABLE_COLUMNS)
    pause()


def view_user_action():
    print_header("User Details")
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report_result(False, f"User {student_id} does not exist.")
        pause()
        return
    user = _with_role([user])[0]
    for key, title in (("StudentId", "Student ID"), ("Name", "Name"), ("RoleText", "Role"),
                       ("tel", "Contact"), ("CreateTime", "Created"), ("UpdateTime", "Updated")):
        print(f"  {title:<12}: {user.get(key) or '-'}")
    circulation = borrow_service.get_user_circulation(student_id)
    print(f"\n  Current loans: {len(circulation['borrowed'])}, reservations: {len(circulation['reserved'])}, "
          f"past returns: {len(circulation['history'])}")
    print_table(circulation["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("DueDate", "Due date"), ("Status", "Status")])
    pause()


def update_user_action():
    print_header("Update User Information")
    student_id = ask("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report_result(False, f"User {student_id} does not exist.")
        pause()
        return
    print("Press Enter to keep the current value.")
    name = ask_keep("Name", user["Name"], validator.validate_name)
    tel = ask_keep("Contact", user["tel"], validator.validate_tel)
    password = None
    if confirm("Change this user's password?"):
        password = ask_password("New password (6-20 characters)", validator.validate_password)
    if name is None and tel is None and password is None:
        print("No changes entered.")
        pause()
        return
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel,
                                           operator_id=auth_service.current_student_id())
    report_result(ok, message)
    pause()


def change_role_action():
    print_header("Change User Privilege Level")
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report_result(False, f"User {student_id} does not exist.")
        pause()
        return
    is_admin = user["IsAdmin"] == 1
    current = "Administrator" if is_admin else "Regular user"
    target = "Regular user" if is_admin else "Administrator"
    if not confirm(f"Change {student_id} from {current} to {target}?"):
        print("Role change cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(student_id, not is_admin,
                                             operator_id=auth_service.current_student_id())
    report_result(ok, message)
    pause()


def delete_user_action():
    print_header("Delete User")
    student_id = ask("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        report_result(False, f"User {student_id} does not exist.")
        pause()
        return
    print(f"  Name: {user['Name']}   Role: {'Administrator' if user['IsAdmin'] == 1 else 'Regular user'}")
    if not confirm(f"Are you sure you want to delete user {student_id}? Active loans will be returned to stock"):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id, operator_id=auth_service.current_student_id())
    report_result(ok, message)
    pause()


def run_user_management():
    menu = Menu(
        "USER MANAGEMENT",
        [
            MenuItem("1", "a", "Register a new user", register_user_interactive),
            MenuItem("2", "l", "List all users", list_users_action),
            MenuItem("3", "v", "View user details", view_user_action),
            MenuItem("4", "u", "Update user information", update_user_action),
            MenuItem("5", "r", "Change user privilege level", change_role_action),
            MenuItem("6", "d", "Delete a user", delete_user_action),
        ],
        back_label="Back to administrator menu",
        back_shortcut="b",
        help_callback=show_help_menu,
    )
    menu.run()

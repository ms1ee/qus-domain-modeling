"""Administrator user management: CRUD on accounts and privilege level settings."""
from cli.console import (
    MenuItem, ask_valid, ask_yes_no, pause, print_table, print_title, read_password,
    report, run_menu, show_error, show_info,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def _role(user):
    return "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular"


def prompt_new_user():
    """Collect details for a new account. Returns a dict; raises CancelOperation on /back."""
    sid = ask_valid("Student ID (letters and digits): ", validator.validate_student_id)
    name = ask_valid("Name: ", validator.validate_name)
    while True:
        password = read_password("Password: ")
        ok, message = validator.validate_password(password)
        if not ok:
            show_error(message)
            continue
        if read_password("Confirm password: ") != password:
            show_error("Passwords do not match. Please try again.")
            continue
        break
    tel = ask_valid("Contact (phone or email, optional): ", validator.validate_tel, optional=True)
    return {"student_id": sid, "name": name, "password": password, "tel": tel or None}


def list_users_action():
    rows = user_service.get_all_users()
    for row in rows:
        row["Role"] = _role(row)
    print_title("All Users")
    print_table(rows, [
        ("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
        ("tel", "Contact"), ("CreateTime", "Created"),
    ])
    pause()
    return None


def view_user_action():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_error("User not found.")
        return None
    print_title(f"User Details - {sid}")
    print(f"Student ID : {user['StudentId']}")
    print(f"Name       : {user['Name']}")
    print(f"Role       : {_role(user)}")
    print(f"Contact    : {user['tel'] or '-'}")
    print(f"Created    : {user['CreateTime']}")
    print(f"Updated    : {user['UpdateTime']}")
    records = borrow_service.get_user_records(sid)
    print(f"\nCurrently borrowed: {len(records['borrowing'])}  |  Reservations: {len(records['reservations'])}")
    pause()
    return None


def add_user_action():
    print_title("Register New User")
    show_info("Type /back at a prompt to cancel.")
    details = prompt_new_user()
    ok, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"]
    )
    report(ok, message)
    if ok and ask_yes_no("Grant administrator privileges to this user?"):
        ok2, message2 = user_service.set_privilege(details["student_id"], True)
        report(ok2, message2)
    return None


def update_user_action():
    sid = ask_valid("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_error("User not found.")
        return None
    show_info("Press Enter to keep the current value.")
    name = ask_valid(f"New name [{user['Name']}]: ", validator.validate_name, optional=True)
    tel = ask_valid("New contact (optional): ", validator.validate_tel, optional=True)
    password = read_password("New password (leave blank to keep): ")
    if password:
        ok, message = validator.validate_password(password)
        if not ok:
            show_error(message)
            return None
    ok, message = user_service.update_user(
        sid, name=name or None, tel=tel or None, password=password or None
    )
    report(ok, message)
    return None


def delete_user_action():
    sid = ask_valid("Student ID to delete: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_error("User not found.")
        return None
    if sid == auth_service.current_student_id():
        show_error("You cannot delete the account you are currently logged in with.")
        return None
    if not ask_yes_no(f"Delete user '{user['Name']}' ({sid})? Their circulation records will also be removed"):
        show_info("Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(sid)
    report(ok, message)
    return None


def change_privilege_action():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_error("User not found.")
        return None
    show_info(f"Current role of '{sid}': {_role(user)}")
    make_admin = ask_yes_no("Make this user an administrator? (y = administrator, n = regular user)")
    ok, message = user_service.set_privilege(sid, make_admin)
    report(ok, message)
    return None


def run_user_management():
    if not auth_service.is_admin():
        show_error("Administrator privileges required.")
        return None
    items = [
        MenuItem("List all users", "l", list_users_action),
        MenuItem("View user details", "v", view_user_action),
        MenuItem("Register a new user", "a", add_user_action),
        MenuItem("Update user information", "u", update_user_action),
        MenuItem("Delete user", "d", delete_user_action),
        MenuItem("Change privilege level", "p", change_privilege_action),
    ]
    run_menu("User Management", items, exit_label="Back to administrator menu")
    return None

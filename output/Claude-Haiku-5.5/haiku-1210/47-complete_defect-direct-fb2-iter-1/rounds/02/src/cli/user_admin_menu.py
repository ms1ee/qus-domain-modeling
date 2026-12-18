"""User management screens for administrators."""
from cli.console import (
    ask,
    ask_password,
    ask_update,
    confirm,
    guarded,
    print_header,
    print_result,
    print_section,
    print_table,
    read_input,
    require_admin,
    show_menu,
)
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

USER_LIST_COLUMNS = [
    ("StudentId", "Student ID", 14),
    ("Name", "Name", 16),
    ("Role", "Role", 14),
    ("tel", "Contact", 22),
    ("CreateTime", "Created", 20),
]

USER_MGMT_OPTIONS = [
    ("list", "l", "List all users"),
    ("add", "a", "Add a user account"),
    ("update", "u", "Update user information"),
    ("role", "r", "Change user privilege level"),
    ("delete", "d", "Delete a user"),
    ("view", "v", "View user details and loans"),
]


def _with_role(users):
    result = []
    for user in users:
        item = dict(user)
        item["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
        result.append(item)
    return result


def _print_user_detail(user):
    role = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {role}")
    print(f"  Contact    : {user.get('tel') or '-'}")
    print(f"  Created    : {user.get('CreateTime')}")


@guarded
def list_users_action():
    print_section("Registered users")
    print_table(_with_role(user_service.get_all_users()), USER_LIST_COLUMNS)


@guarded
def add_user_action():
    print_header("ADD A USER ACCOUNT")
    student_id = ask("Student ID (letters and digits, max 20)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask_password("Initial password", validator.validate_password)
    tel = ask("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel)
    print_result(ok, message)
    if ok and confirm("Grant administrator privileges to this account?"):
        ok2, msg2 = user_service.set_admin_role(student_id, True)
        print_result(ok2, msg2)


@guarded
def update_user_action():
    student_id = ask("Student ID to update", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  Error: user not found.")
        return
    _print_user_detail(user)
    print("  Press Enter to keep a value. Type '-' to clear the contact field.")
    name = ask_update("New name", validator.validate_name)
    password = ask_password("New password", validator.validate_password, optional=True)
    tel = ask_update("New contact", validator.validate_tel, allow_clear=True)
    ok, message = user_service.update_user(student_id, name=name, password=password, tel=tel)
    print_result(ok, message)


@guarded
def change_role_action():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  Error: user not found.")
        return
    _print_user_detail(user)
    value = ask("New role: 1 = administrator, 0 = regular user", validator.validate_role)
    make_admin = value == "1"
    if make_admin == (int(user.get("IsAdmin") or 0) == 1):
        print("  The user already has this role.")
        return
    if not confirm(f"Change the role of {user['StudentId']}?"):
        print("  Change cancelled.")
        return
    ok, message = user_service.set_admin_role(user["StudentId"], make_admin)
    print_result(ok, message)


@guarded
def delete_user_action():
    student_id = ask("Student ID to delete", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  Error: user not found.")
        return
    _print_user_detail(user)
    if not confirm(f"Permanently delete user {user['StudentId']} and their circulation history?"):
        print("  Deletion cancelled.")
        return
    ok, message = user_service.delete_user(user["StudentId"])
    print_result(ok, message)


@guarded
def view_user_action():
    student_id = ask("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("  Error: user not found.")
        return
    _print_user_detail(user)
    records = borrow_service.get_user_records(user["StudentId"])
    print(f"  Currently borrowed : {len(records['borrowing'])}")
    print(f"  Reservations       : {len(records['reservations'])}")
    print(f"  Returned (history) : {len(records['history'])}")
    for item in records["borrowing"]:
        flag = " (OVERDUE)" if item["Overdue"] else ""
        print(f"    - {item['BookId']} {item['BookName']} due {item['DueDate']}{flag}")


def run_user_management(back_label="Back to administrator menu"):
    if not require_admin():
        return
    actions = {
        "list": list_users_action,
        "add": add_user_action,
        "update": update_user_action,
        "role": change_role_action,
        "delete": delete_user_action,
        "view": view_user_action,
    }
    while True:
        choice = show_menu("USER MANAGEMENT", USER_MGMT_OPTIONS, back_label=back_label)
        if choice == "back":
            return
        action = actions.get(choice)
        if action is not None:
            action()

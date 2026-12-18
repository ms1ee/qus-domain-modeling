"""User account management screens (administrators only)."""
from services.user_service import user_service
from utils.validators import validator
from ui.console import (
    ask, ask_new_password, ask_password, ask_required, ask_validated, admin_only,
    confirm, pause, print_error, print_header, print_info, print_result, print_table,
)
from ui.menu import Menu, MenuOption


def _ask_keep(label, current, check, allow_clear=False):
    shown = current if current not in (None, "") else "-"
    while True:
        value = ask(f"{label} [{shown}]{' (- to clear)' if allow_clear else ''}: ")
        if value == "":
            return None
        if allow_clear and value == "-":
            return ""
        ok, message = check(value)
        if ok:
            return value
        print_error(message)


def _role_label(user):
    return "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"


@admin_only
def list_users_flow():
    print_header("ALL USER ACCOUNTS")
    users = [dict(user, Role=_role_label(user)) for user in user_service.get_all_users()]
    print_table(users, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                        ("tel", "Contact"), ("CreateTime", "Created")])
    pause()


@admin_only
def view_user_flow():
    print_header("USER DETAILS")
    sid = ask_required("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
    else:
        print(f"Student ID : {user['StudentId']}")
        print(f"Name       : {user['Name']}")
        print(f"Role       : {_role_label(user)}")
        print(f"Contact    : {user['tel'] or '-'}")
        print(f"Created    : {user['CreateTime']}")
        print(f"Updated    : {user['UpdateTime']}")
    pause()


@admin_only
def create_user_flow():
    print_header("CREATE USER ACCOUNT")
    sid = ask_required("Student ID (4-10 letters/digits): ", validator.validate_student_id)
    name = ask_required("Name (1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    contact = ask_required("Contact (phone or email): ", validator.validate_contact)
    is_admin = ask("Grant administrator privileges? (y/N): ").lower() in ("y", "yes")
    ok, message = user_service.create_user_by_admin(sid, name, password, contact, 1 if is_admin else 0)
    print_result(ok, message)
    pause()


@admin_only
def update_user_flow():
    print_header("UPDATE USER ACCOUNT")
    sid = ask_required("Student ID to update: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        pause()
        return
    name = _ask_keep("Name", user["Name"], validator.validate_name)
    password = None
    if ask("Change password? (y/N): ").lower() in ("y", "yes"):
        password = ask_new_password()
    tel = _ask_keep("Contact", user["tel"], validator.validate_contact, allow_clear=True)
    ok, message = user_service.update_user(sid, name, password, tel)
    print_result(ok, message)
    pause()


@admin_only
def delete_user_flow():
    print_header("DELETE USER ACCOUNT")
    sid = ask_required("Student ID to delete: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        pause()
        return
    if not confirm(f"Delete user {sid} ({user['Name']}) and their circulation history?"):
        print_info("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(sid)
    print_result(ok, message)
    pause()


@admin_only
def change_role_flow():
    print_header("CHANGE USER PRIVILEGE LEVEL")
    sid = ask_required("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        pause()
        return
    print(f"Current role: {_role_label(user)}")
    make_admin = ask("Make this user an administrator? (y = administrator, n = regular user): ").lower() in ("y", "yes")
    if not confirm(f"Change role of {sid} to {'Administrator' if make_admin else 'Regular user'}?"):
        print_info("Change cancelled.")
        pause()
        return
    ok, message = user_service.set_user_role(sid, make_admin)
    print_result(ok, message)
    pause()


def open_user_management():
    @admin_only
    def _open():
        Menu(
            "USER MANAGEMENT",
            [
                MenuOption("1", "l", "List all users", list_users_flow),
                MenuOption("2", "v", "View user details", view_user_flow),
                MenuOption("3", "c", "Create user account", create_user_flow),
                MenuOption("4", "u", "Update user information", update_user_flow),
                MenuOption("5", "d", "Delete user account", delete_user_flow),
                MenuOption("6", "r", "Change privilege level", change_role_flow),
            ],
        ).run()
    _open()

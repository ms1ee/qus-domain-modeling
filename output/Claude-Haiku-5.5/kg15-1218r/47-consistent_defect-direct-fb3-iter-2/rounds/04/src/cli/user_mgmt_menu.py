"""User management for administrators and the public registration flow."""

from cli.common import (
    ask,
    ask_password,
    choose,
    confirm,
    print_header,
    print_result,
    print_table,
    require_admin,
    safe_action,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import (
    validate_contact,
    validate_name,
    validate_password,
    validate_student_id,
)


@safe_action
def register_flow():
    print_header("USER REGISTRATION")
    sid = ask("Student ID (letters and digits, max 20)", validate_student_id)
    name = ask("Name", validate_name)
    password = ask_password("Password (6-40 characters)", validate_password)
    ask_password("Confirm password", lambda v: (v == password, "Passwords do not match."))
    tel = ask("Contact (phone or e-mail, optional)", validate_contact, optional=True)
    ok, msg = user_service.register_user(sid, name, password, tel)
    print_result(ok, msg)


def _is_self(sid):
    return sid == auth_service.current_user_id()


@safe_action
def list_users_flow():
    if not require_admin():
        return
    print_header("ALL USERS")
    users = user_service.get_all_users()
    for user in users:
        user["Role"] = "Admin" if int(user["IsAdmin"] or 0) == 1 else "User"
    print(f"  {len(users)} user(s) registered.")
    print_table(users, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                        ("tel", "Contact"), ("CreateTime", "Created")])


@safe_action
def update_user_flow():
    if not require_admin():
        return
    print_header("UPDATE USER")
    sid = ask("Student ID to update", validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    print(f"  Current name: {user['Name']} | contact: {user['tel'] or '-'}")
    print("  Press Enter to keep the current value.")
    name = ask("New name", validate_name, optional=True)
    password = ask_password("New password", validate_password, optional=True)
    tel = ask("New contact", validate_contact, optional=True)
    if name is None and password is None and tel is None:
        print_result(False, "No changes were entered.")
        return
    ok, msg = user_service.update_user(sid, name=name, password=password, tel=tel)
    print_result(ok, msg)


@safe_action
def permission_flow():
    if not require_admin():
        return
    print_header("CHANGE USER PERMISSION")
    sid = ask("Student ID", validate_student_id)
    if _is_self(sid):
        print_result(False, "You cannot change your own permission level.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    role = ask("New role ('admin' or 'user')", lambda v: (v.lower() in ("admin", "user"),
                                                        "Enter 'admin' or 'user'."))
    make_admin = role.lower() == "admin"
    if make_admin and not confirm(f"Grant administrator privileges to {sid}?"):
        print_result(False, "Permission change cancelled.")
        return
    ok, msg = user_service.set_permission(sid, make_admin)
    print_result(ok, msg)


@safe_action
def delete_user_flow():
    if not require_admin():
        return
    print_header("DELETE USER")
    sid = ask("Student ID to delete", validate_student_id)
    if _is_self(sid):
        print_result(False, "You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_result(False, "User not found.")
        return
    if not confirm(f"Delete user {sid} ({user['Name']})? Returned-loan history will also be removed"):
        print_result(False, "Deletion cancelled.")
        return
    ok, msg = user_service.delete_user(sid)
    print_result(ok, msg)


def user_management_menu():
    if not require_admin():
        return
    options = [
        ("l", "List all users"),
        ("r", "Register new user"),
        ("u", "Update user information"),
        ("p", "Change user permission"),
        ("d", "Delete user"),
    ]
    actions = [list_users_flow, register_flow, update_user_flow, permission_flow, delete_user_flow]
    while True:
        idx = choose("USER MANAGEMENT", options)
        if idx is None:
            return
        actions[idx]()

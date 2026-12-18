"""Administrator menu for user account management."""
from cli.menu_helpers import (Menu, confirm, print_table, prompt_new_password, prompt_valid,
                              read_input, read_password, require_permission)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _list_users():
    rows = []
    for user in user_service.get_all_users():
        rows.append({
            "StudentId": user["StudentId"],
            "Name": user["Name"],
            "Role": "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user",
            "tel": user.get("tel"),
            "CreateTime": user.get("CreateTime"),
        })
    print_table(rows, [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                       ("tel", "Contact"), ("CreateTime", "Created")])


def _add_user():
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    name = prompt_valid("Name", validator.validate_name)
    if name is None:
        return
    password = prompt_new_password()
    if password is None:
        return
    tel = prompt_valid("Contact (optional)", validator.validate_contact, allow_empty=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(sid, name, password, tel or None)
    print(msg)
    if ok and confirm("Grant administrator privilege to this user?"):
        _ok, flag_msg = user_service.set_admin_flag(sid, True, auth_service.current_student_id())
        print(flag_msg)


def _update_user():
    sid = prompt_valid("Student ID to update", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        print("User not found.")
        return
    print("Press Enter to keep the current value.")
    name = prompt_valid("New name", validator.validate_name, allow_empty=True)
    if name is None:
        return
    password = prompt_new_password(prompt_label="New password (Enter to keep)", allow_empty=True)
    if password is None:
        return
    tel = prompt_valid("New contact", validator.validate_contact, allow_empty=True)
    if tel is None:
        return
    _ok, msg = user_service.update_user(sid, name=name or None,
                                        password=password or None, tel=tel or None)
    print(msg)


def _delete_user():
    sid = prompt_valid("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        print("User not found.")
        return
    if not confirm(f"Delete user {sid}? This action cannot be undone."):
        print("Deletion cancelled.")
        return
    _ok, msg = user_service.delete_user(sid, auth_service.current_student_id())
    print(msg)


def _change_privilege():
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    raw = read_input("New role - enter 'admin' or 'user': ")
    if raw is None:
        return
    role = raw.strip().lower()
    if role not in ("admin", "user"):
        print("Role must be 'admin' or 'user'.")
        return
    if not confirm(f"Change the privilege of {sid} to '{role}'?"):
        print("Change cancelled.")
        return
    _ok, msg = user_service.set_admin_flag(sid, role == "admin", auth_service.current_student_id())
    print(msg)


def user_management_menu():
    if not require_permission("user_management"):
        return
    Menu("User Management", [
        ("List all users", "l", _list_users),
        ("Add a user", "a", _add_user),
        ("Update user information", "u", _update_user),
        ("Delete a user", "d", _delete_user),
        ("Change user privilege level", "p", _change_privilege),
    ]).run()

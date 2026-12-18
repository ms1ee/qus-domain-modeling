"""Administrator user management menu."""
from cli.console import (
    USER_COLUMNS,
    Menu,
    confirm,
    pause,
    print_header,
    print_key_value,
    print_table,
    prompt_update,
    prompt_valid,
    read_line,
    show_result,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _with_roles(rows):
    for row in rows:
        row["Role"] = "Administrator" if int(row.get("IsAdmin") or 0) == 1 else "Regular user"
    return rows


def handle_list_users():
    print_header("All users")
    print_table(_with_roles(user_service.get_all_users()), USER_COLUMNS)
    pause()
    return None


def handle_view_user():
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return None
    user = _with_roles([dict(user)])[0]
    print_header("User details")
    print_key_value([
        ("Student ID", user["StudentId"]),
        ("Name", user["Name"]),
        ("Role", user["Role"]),
        ("Contact", user["tel"] or "-"),
        ("Created", user["CreateTime"]),
        ("Last updated", user["UpdateTime"]),
    ])
    pause()
    return None


def handle_add_user():
    print_header("Register a new user")
    sid = prompt_valid("Student ID (4-20 letters/digits)", validator.validate_student_id)
    if sid is None:
        return None
    name = prompt_valid("Name", validator.validate_name)
    if name is None:
        return None
    password = prompt_valid("Password (6-20 characters)", validator.validate_password, hide=True)
    if read_line("Confirm password: ", hide=True) != password:
        show_result(False, "The passwords do not match.")
        return None
    tel = prompt_valid("Contact phone or email", validator.validate_tel, optional=True)
    if tel is None:
        return None
    is_admin = confirm("Grant administrator rights to this user?")
    ok, message = user_service.register_user(sid, name, password, tel or None, is_admin=1 if is_admin else 0)
    show_result(ok, message)
    return None


def handle_update_user():
    sid = prompt_valid("Student ID to update", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return None
    print("  Press Enter to keep the current value.")
    name = prompt_update("New name", validator.validate_name)
    tel = prompt_update("New contact", validator.validate_tel)
    password = prompt_update("New password", validator.validate_password, hide=True)
    if name is None and tel is None and password is None:
        show_result(False, "No changes were entered.")
        return None
    ok, message = user_service.update_user(sid, name=name, tel=tel, password=password)
    show_result(ok, message)
    return None


def handle_change_role():
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return None
    if sid == auth_service.current_user["StudentId"]:
        show_result(False, "You cannot change your own permission level.")
        return None
    currently_admin = int(user["IsAdmin"] or 0) == 1
    target = not currently_admin
    target_text = "Administrator" if target else "Regular user"
    print(f"  Current level of {sid}: {'Administrator' if currently_admin else 'Regular user'}")
    if not confirm(f"Change the permission level of {sid} to {target_text}?"):
        show_result(False, "Permission change cancelled.")
        return None
    ok, message = user_service.set_admin_role(sid, target)
    show_result(ok, message)
    return None


def handle_delete_user():
    sid = prompt_valid("Student ID to delete", validator.validate_student_id)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        show_result(False, "User not found.")
        return None
    if sid == auth_service.current_user["StudentId"]:
        show_result(False, "You cannot delete the account you are logged in with.")
        return None
    if not confirm(f"Permanently delete user {sid} ({user['Name']})? This cannot be undone."):
        show_result(False, "Deletion cancelled.")
        return None
    ok, message = user_service.delete_user(sid)
    show_result(ok, message)
    return None


def build_user_admin_menu():
    return Menu(
        "USER MANAGEMENT",
        [
            ("1", "l", "List all users", handle_list_users),
            ("2", "v", "View user details", handle_view_user),
            ("3", "n", "Register a new user", handle_add_user),
            ("4", "e", "Update user information", handle_update_user),
            ("5", "p", "Change permission level", handle_change_role),
            ("6", "d", "Delete user account", handle_delete_user),
        ],
        role="admin",
    )

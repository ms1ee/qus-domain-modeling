"""Administrator user management: CRUD on accounts and permission levels."""
from cli.console import (MenuItem, ask_password, ask_valid, confirm, ensure_admin, print_header,
                         print_table, read_line, run_menu, show_result)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _list_users():
    if not ensure_admin():
        return None
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.studentId, u.name, "Administrator" if u.is_admin else "Regular user",
                  u.tel or "", u.createTime or ""] for u in users])
    return None


def _view_user():
    if not ensure_admin():
        return None
    sid = ask_valid("Student ID (Enter to cancel): ", validator.validate_student_id, allow_cancel=True)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return None
    print(f"  Student ID : {user.studentId}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {'Administrator' if user.is_admin else 'Regular user'}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.createTime}")
    print(f"  Updated    : {user.updateTime}")
    return None


def _add_user():
    if not ensure_admin():
        return None
    sid = ask_valid("New student ID (Enter to cancel): ", validator.validate_student_id, allow_cancel=True)
    if sid is None:
        return None
    name = ask_valid("Name: ", validator.validate_name)
    password = ask_password("Initial password: ", "Confirm password: ")
    tel = ask_valid("Contact (optional): ", validator.validate_contact, optional=True)
    is_admin = read_line("Grant administrator role? (y/N): ").lower() in ("y", "yes")
    show_result(user_service.create_user(sid, name, password, tel or None, is_admin, operator=auth_service.current_user.studentId))
    return None


def _update_user():
    if not ensure_admin():
        return None
    sid = ask_valid("Student ID to update (Enter to cancel): ", validator.validate_student_id, allow_cancel=True)
    if sid is None:
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return None
    print("  Press Enter to keep the current value.")
    name = ask_valid(f"Name [{user.name}]: ", validator.validate_name, optional=True)
    password = read_line("New password (Enter to keep): ")
    tel = ask_valid(f"Contact [{user.tel or '-'}]: ", validator.validate_contact, optional=True)
    if password:
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  [!] {error}")
            return None
    show_result(user_service.update_user(
        sid,
        name=name or None,
        password=password or None,
        tel=tel or None,
    ))
    return None


def _delete_user():
    if not ensure_admin():
        return None
    sid = ask_valid("Student ID to delete (Enter to cancel): ", validator.validate_student_id, allow_cancel=True)
    if sid is None:
        return None
    if sid == auth_service.current_user.studentId:
        print("  [!] You cannot delete the account you are logged in with.")
        return None
    user = user_service.get_user_by_id(sid)
    if user is None:
        print("  [!] User not found.")
        return None
    if not confirm(f"Delete user '{user.name}' ({sid})?"):
        print("  Deletion cancelled.")
        return None
    show_result(user_service.delete_user(sid))
    return None


def _change_permission():
    if not ensure_admin():
        return None
    sid = ask_valid("Student ID (Enter to cancel): ", validator.validate_student_id, allow_cancel=True)
    if sid is None:
        return None
    if sid == auth_service.current_user.studentId:
        print("  [!] You cannot change your own permission level.")
        return None
    level = read_line("New level: [1] Administrator  [2] Regular user: ")
    if level not in ("1", "2"):
        print("  [!] Invalid choice.")
        return None
    if not confirm(f"Set {sid} to {'administrator' if level == '1' else 'regular user'}?"):
        print("  Change cancelled.")
        return None
    show_result(user_service.set_permission(sid, level == "1"))
    return None


def run_user_mgmt_menu() -> None:
    if not ensure_admin():
        return
    items = [
        MenuItem(("1", "l"), "List all users", _list_users),
        MenuItem(("2", "v"), "View user details", _view_user),
        MenuItem(("3", "a"), "Add a user", _add_user),
        MenuItem(("4", "u"), "Update user information", _update_user),
        MenuItem(("5", "d"), "Delete a user (confirmation required)", _delete_user),
        MenuItem(("6", "p"), "Change permission level", _change_permission),
    ]
    run_menu("Administrator Menu > User Management", items)

"""Administrator user management: list, view, register, edit, permissions and deletion."""
from cli.helpers import (
    confirm,
    print_error,
    print_header,
    print_info,
    print_table,
    read_input,
    read_password,
    read_valid,
    report,
    require_admin,
    run_menu,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

USER_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("Role", "Role"),
                ("tel", "Contact"), ("CreateTime", "Created")]


def _with_role(user):
    row = dict(user)
    row["Role"] = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    return row


def _is_self(student_id):
    current = auth_service.current_user
    return current is not None and current["StudentId"] == student_id


def list_users():
    require_admin()
    users = [_with_role(u) for u in user_service.get_all_users()]
    print_table(users, USER_COLUMNS)


def view_user():
    require_admin()
    sid = read_valid("Student ID: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    role = "Administrator" if int(user.get("IsAdmin") or 0) == 1 else "Regular user"
    print_header(f"User: {user['Name']}")
    print(f"  Student ID : {user['StudentId']}")
    print(f"  Name       : {user['Name']}")
    print(f"  Role       : {role}")
    print(f"  Contact    : {user['tel'] or '-'}")
    print(f"  Created    : {user['CreateTime']}")
    print(f"  Updated    : {user['UpdateTime']}")
    print(f"  Books on loan: {len(borrow_service.get_active_loans(sid))}")


def _read_new_password_optional():
    password = read_password("New password (blank to keep): ")
    if password == "":
        return None
    ok, error = validator.validate_password(password)
    if not ok:
        print_error(error)
        return "__invalid__"
    return password


def add_user():
    require_admin()
    print_header("Register a New User")
    sid = read_valid("Student ID: ", validator.validate_student_id)
    name = read_valid("Name: ", validator.validate_name)
    while True:
        password = read_password("Password: ")
        ok, error = validator.validate_password(password)
        if ok:
            break
        print_error(error)
    tel = read_valid("Contact (optional): ", validator.validate_tel, allow_empty=True)
    success, message = user_service.register_user(sid, name, password, tel or None)
    report(success, message)


def edit_user():
    require_admin()
    sid = read_valid("Student ID to edit: ", validator.validate_student_id)
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    name = read_input(f"New name [{user['Name']}]: ")
    password = _read_new_password_optional()
    if password == "__invalid__":
        return
    tel_text = read_input(f"New contact [{user['tel'] or '-'}] ('-' clears): ")
    if name and not validator.validate_name(name)[0]:
        print_error(validator.validate_name(name)[1])
        return
    tel = None
    if tel_text == "-":
        tel = ""
    elif tel_text:
        tel = tel_text
    success, message = user_service.update_user(
        sid, name=name or None, password=password, tel=tel
    )
    report(success, message)


def change_permission():
    require_admin()
    sid = read_valid("Student ID: ", validator.validate_student_id)
    if _is_self(sid):
        print_error("You cannot change your own permission level.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    currently_admin = int(user.get("IsAdmin") or 0) == 1
    target = "Regular user" if currently_admin else "Administrator"
    if not confirm(f"Change the role of '{sid}' to {target}?"):
        print_info("Change cancelled.")
        return
    success, message = user_service.set_permission(sid, not currently_admin)
    report(success, message)


def delete_user():
    require_admin()
    sid = read_valid("Student ID to delete: ", validator.validate_student_id)
    if _is_self(sid):
        print_error("You cannot delete the account you are logged in with.")
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print_info(f"You are about to delete user '{user['Name']}' ({sid}) and all related records.")
    if not confirm("Are you sure you want to delete this user?"):
        print_info("Deletion cancelled.")
        return
    success, message = user_service.delete_user(sid)
    report(success, message)


def run():
    run_menu(
        "User Management",
        [
            ("l", "List all users", list_users),
            ("v", "View user details", view_user),
            ("r", "Register a new user", add_user),
            ("e", "Edit user information", edit_user),
            ("p", "Change user permission", change_permission),
            ("d", "Delete a user", delete_user),
        ],
    )

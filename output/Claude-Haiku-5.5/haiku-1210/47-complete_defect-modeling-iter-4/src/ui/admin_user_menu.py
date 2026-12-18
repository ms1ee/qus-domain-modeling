"""Administrator user management menu."""
from services.auth_service import auth_service
from services.user_service import user_service
from ui.console import (
    ask_valid, confirm, ensure_admin, print_error, print_message, print_table, prompt_password,
)
from ui.forms import collect_registration
from ui.menu import Menu
from utils.validators import validator


def _operator_id():
    return auth_service.current_user.student_id if auth_service.current_user else None


def list_users():
    users = user_service.get_all_users()
    rows = [{"sid": u.student_id, "name": u.name, "tel": u.tel or "-",
             "role": "Administrator" if u.is_administrator else "Regular user",
             "created": u.create_time or "-"} for u in users]
    print(f"Total users: {len(users)}")
    print_table(rows, [("sid", "Student ID"), ("name", "Name"), ("tel", "Contact"),
                       ("role", "Role"), ("created", "Created")])


def create_user():
    data = collect_registration()
    if data is None:
        return
    ok, message = user_service.register_user(data["student_id"], data["name"],
                                             data["password"], data["tel"])
    print_message(ok, message)


def update_user():
    sid = ask_valid("Student ID of the user to update", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    print(f"Current: name={user.name}, contact={user.tel or '-'} (leave a field empty to keep it)")
    name = ask_valid("New name", validator.validate_name, allow_empty=True)
    if name is None:
        return
    tel = ask_valid("New contact", validator.validate_tel, allow_empty=True)
    if tel is None:
        return
    password = prompt_password("New password (empty to keep): ")
    if password and not validator.validate_password(password)[0]:
        print_error(validator.validate_password(password)[1])
        return
    ok, message = user_service.update_user(sid, name=name or None, password=password or None,
                                           tel=tel or None, operator_id=_operator_id())
    print_message(ok, message)


def delete_user():
    sid = ask_valid("Student ID of the user to delete", validator.validate_student_id)
    if sid is None:
        return
    if user_service.get_user_by_id(sid) is None:
        print_error("User not found.")
        return
    if not confirm(f"Permanently delete user {sid} and their circulation records?"):
        print("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(sid, operator_id=_operator_id())
    print_message(ok, message)


def set_role():
    sid = ask_valid("Student ID of the user", validator.validate_student_id)
    if sid is None:
        return
    user = user_service.get_user_by_id(sid)
    if user is None:
        print_error("User not found.")
        return
    current = "Administrator" if user.is_administrator else "Regular user"
    print(f"Current privilege level: {current}")
    grant = confirm("Grant administrator privileges? (answer y to grant, n to set as regular user)")
    if not confirm(f"Confirm setting {sid} to {'Administrator' if grant else 'Regular user'}?"):
        print("Change cancelled.")
        return
    ok, message = user_service.set_user_role(sid, grant, operator_id=_operator_id())
    print_message(ok, message)


def run_user_management():
    if not ensure_admin():
        return
    Menu("USER MANAGEMENT", [
        ("1", "l", "List all users", list_users),
        ("2", "c", "Create user", create_user),
        ("3", "u", "Update user information", update_user),
        ("4", "d", "Delete user", delete_user),
        ("5", "p", "Set user privilege level", set_role),
    ], back_label="Back", back_shortcut="x").run()

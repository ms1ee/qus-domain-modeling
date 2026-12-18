"""User management menu (administrator)."""

from services.auth_service import auth_service
from services.user_service import user_service
from ui.console import pause, print_header, print_table, prompt_confirm, prompt_text
from ui.menu import MenuItem, run_menu
from utils.validators import validator


def run_user_management():
    items = [
        MenuItem("List all users", _list_users, "l", admin_only=True),
        MenuItem("Add a user account", _add_user, "a", admin_only=True),
        MenuItem("Update user information", _update_user, "u", admin_only=True),
        MenuItem("Change user permission (role)", _change_role, "p", admin_only=True),
        MenuItem("Delete a user account", _delete_user, "d", admin_only=True),
    ]
    run_menu("USER MANAGEMENT", items, back_label="Back to previous menu")


def _list_users():
    users = user_service.get_all_users()
    print_header(f"ALL USERS ({len(users)})")
    rows = [
        [user.student_id, user.name, user.role_name(), user.tel or "-", user.create_time or "-"]
        for user in users
    ]
    print_table(["Student ID", "Name", "Role", "Contact", "Created"], rows)
    pause()


def _add_user():
    print_header("ADD A USER ACCOUNT")
    student_id = prompt_text("Student ID", validate=validator.validate_student_id, max_length=20)
    name = prompt_text("Name", validate=validator.validate_name, max_length=20)
    password = prompt_text("Initial password", validate=validator.validate_password, max_length=64)
    tel = prompt_text("Contact (phone or e-mail)", validate=validator.validate_tel, max_length=30)
    make_admin = prompt_confirm("Grant administrator rights to this account?")
    ok, message = user_service.register_user(student_id, name, password, tel)
    print(message)
    if ok and make_admin:
        _, role_message = user_service.set_user_role(student_id, True)
        print(role_message)


def _update_user():
    student_id = prompt_text("Student ID to update", validate=validator.validate_student_id, max_length=20)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    print(f"Current name: {user.name} | contact: {user.tel or '-'}")
    print("Leave a field empty to keep it unchanged.")
    name = prompt_text("New name", validate=validator.validate_name, allow_empty=True, max_length=20)
    tel_input = prompt_text("New contact (enter '-' to clear)", validate=None, allow_empty=True, max_length=30)
    if tel_input == "-":
        tel = ""
    elif tel_input:
        ok, error = validator.validate_tel(tel_input)
        if not ok:
            print(f"Error: {error}")
            return
        tel = tel_input
    else:
        tel = None
    password = prompt_text("New password", validate=validator.validate_password, allow_empty=True, max_length=64)
    ok, message = user_service.update_user(
        user.student_id,
        name=name or None,
        tel=tel,
        password=password or None,
    )
    print(message)


def _change_role():
    student_id = prompt_text("Student ID", validate=validator.validate_student_id, max_length=20)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    current = auth_service.current_user
    if current is not None and current.student_id == user.student_id:
        print("Error: you cannot change your own permission level.")
        return
    new_role = not user.is_admin
    target = "Administrator" if new_role else "Regular User"
    if not prompt_confirm(f"Change '{user.student_id}' from {user.role_name()} to {target}?"):
        print("Permission change cancelled.")
        return
    ok, message = user_service.set_user_role(user.student_id, new_role)
    print(message)


def _delete_user():
    student_id = prompt_text("Student ID to delete", validate=validator.validate_student_id, max_length=20)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print("User not found.")
        return
    current = auth_service.current_user
    if current is not None and current.student_id == user.student_id:
        print("Error: you cannot delete the account you are logged in with.")
        return
    if not prompt_confirm(f"Are you sure you want to delete user '{user.student_id}' ({user.name})?"):
        print("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(user.student_id)
    print(message)

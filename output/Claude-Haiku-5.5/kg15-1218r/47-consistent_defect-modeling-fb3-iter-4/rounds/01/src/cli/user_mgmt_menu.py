"""User management (administrator): CRUD, role changes and deletion."""
from cli.console import (MenuOption, admin_required, ask_confirm, ask_new_password, ask_password,
                         ask_valid, print_error, print_header, print_info, print_result, run_menu)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _print_user_table(users) -> None:
    if not users:
        print_info("No users found.")
        return
    print(f"{'Student ID':<16}{'Name':<22}{'Role':<16}{'Contact':<26}")
    print("-" * 80)
    for user in users:
        print(f"{user.student_id[:15]:<16}{user.name[:21]:<22}{user.role:<16}{(user.tel or '-')[:25]:<26}")


def _print_user_detail(user) -> None:
    print(f"  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")


@admin_required
def list_users() -> None:
    print_header("All Users")
    _print_user_table(user_service.get_all_users())


@admin_required
def view_user() -> None:
    print_header("User Details")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    _print_user_detail(user)
    status = "yes" if user_service.has_circulation_records(student_id) else "no"
    print(f"  Circulation records: {status}")


@admin_required
def create_user() -> None:
    print_header("Create a User")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return
    password = ask_new_password()
    if password is None:
        return
    tel = ask_valid("Contact (phone/email)", validator.validate_tel, optional=True)
    if tel is None:
        return
    is_admin = ask_confirm("Grant administrator privileges?")
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    if ok and is_admin:
        user_service.set_role(student_id, True)
        message += " Administrator privileges granted."
    print_result(ok, message)


@admin_required
def update_user() -> None:
    print_header("Update User Information")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    _print_user_detail(user)
    print_info("Press Enter to keep the current value.")
    name = ask_valid(f"New name [{user.name}]", validator.validate_name, optional=True)
    if name is None:
        return
    new_password = ask_password("New password (Enter to keep): ")
    if new_password and not validator.validate_password(new_password)[0]:
        print_error(validator.validate_password(new_password)[1])
        return
    tel = ask_valid(f"New contact [{user.tel or '-'}] (use '-' to clear)", validator.validate_tel, optional=True)
    if tel is None:
        return
    if tel == "-":
        tel_value = ""
    elif tel == "":
        tel_value = None
    else:
        tel_value = tel
    ok, message = user_service.update_user(
        student_id,
        name=name or None,
        password=new_password or None,
        tel=tel_value,
    )
    print_result(ok, message)


@admin_required
def change_role() -> None:
    print_header("Change User Permission")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    if auth_service.current_user and auth_service.current_user.student_id == student_id:
        print_error("You cannot change your own role.")
        return
    print_info(f"Current role: {user.role}")
    make_admin = ask_confirm("Make this user an Administrator? (answer 'yes' for admin, anything else for regular user)")
    ok, message = user_service.set_role(student_id, make_admin)
    print_result(ok, message)


@admin_required
def delete_user() -> None:
    print_header("Delete a User")
    student_id = ask_valid("Student ID to delete", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print_error("User not found.")
        return
    if auth_service.current_user and auth_service.current_user.student_id == student_id:
        print_error("You cannot delete the account you are logged in with.")
        return
    _print_user_detail(user)
    if not ask_confirm(f"Permanently delete user '{user.name}' ({student_id})?"):
        print_info("Deletion cancelled.")
        return
    ok, message = user_service.delete_user(student_id)
    print_result(ok, message)


def run_user_management_menu() -> None:
    options = [
        MenuOption("List all users", list_users, "l"),
        MenuOption("View user details", view_user, "v"),
        MenuOption("Create a user", create_user, "n"),
        MenuOption("Update user information", update_user, "u"),
        MenuOption("Change user permission (role)", change_role, "p"),
        MenuOption("Delete a user", delete_user, "d"),
    ]
    run_menu("User Management", options)

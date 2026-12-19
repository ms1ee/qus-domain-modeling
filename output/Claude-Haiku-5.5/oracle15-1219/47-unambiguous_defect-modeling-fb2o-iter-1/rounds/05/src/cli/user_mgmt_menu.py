"""Administrator user management and the registration form."""
from cli.console import (
    Menu, ask, ask_valid, banner, confirm, pause, print_table, read_password, show_result,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def register_flow():
    """Collect registration data and register a new regular user."""
    banner("USER REGISTRATION")
    print("Enter the four required details. Type /cancel at any prompt to abort.")
    student_id = ask_valid("Student ID (4-10 letters/digits): ", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    if name is None:
        return
    password = None
    while password is None:
        candidate = read_password("Password (6-32 characters): ")
        ok, error = validator.validate_password(candidate)
        if ok:
            password = candidate
        else:
            print(f"  Invalid input: {error}")
    tel = ask_valid("Contact (optional phone or email, Enter to skip): ",
                    validator.validate_tel)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, message)
    pause()


def list_users_flow():
    users = user_service.get_all_users()
    print_table(["Student ID", "Name", "Role", "Contact", "Created"],
                [[u.student_id, u.name, u.role_name, u.tel or "-", u.create_time or "-"]
                 for u in users])
    pause()


def update_user_flow():
    banner("UPDATE USER")
    student_id = ask_valid("Student ID to update: ", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, f"No user with student ID '{student_id}'.")
        pause()
        return
    print(f"Current: name={user.name}, contact={user.tel or '-'}, role={user.role_name}")
    name_raw = ask("New name (Enter keeps current): ")
    tel_raw = ask("New contact (Enter keeps, '-' clears): ")
    name = None if name_raw == "" else name_raw
    tel = None
    if tel_raw == "-":
        tel = ""
    elif tel_raw != "":
        tel = tel_raw
    if name is None and tel is None:
        print("No changes entered.")
        pause()
        return
    ok, message = user_service.update_user(student_id, name=name, tel=tel)
    show_result(ok, message)
    pause()


def change_role_flow():
    banner("CHANGE USER PERMISSION")
    student_id = ask_valid("Student ID: ", validator.validate_student_id)
    if student_id is None:
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, f"No user with student ID '{student_id}'.")
        pause()
        return
    print(f"Current role: {user.role_name}")
    make_admin = not user.is_admin
    action = "grant administrator privileges to" if make_admin else "revoke administrator privileges from"
    if not confirm(f"Do you want to {action} '{student_id}'?"):
        print("No change made.")
        pause()
        return
    ok, message = user_service.set_user_role(student_id, make_admin)
    show_result(ok, message)
    pause()


def delete_user_flow():
    banner("DELETE USER")
    student_id = ask_valid("Student ID to delete: ", validator.validate_student_id)
    if student_id is None:
        return
    current = auth_service.current_user
    if current and current.student_id == student_id:
        show_result(False, "You cannot delete the account you are logged in with.")
        pause()
        return
    user = user_service.get_user_by_id(student_id)
    if user is None:
        show_result(False, f"No user with student ID '{student_id}'.")
        pause()
        return
    if not confirm(f"Delete user '{user.name}' ({student_id}) and all of their records?"):
        print("Deletion cancelled.")
        pause()
        return
    ok, message = user_service.delete_user(student_id)
    show_result(ok, message)
    pause()


def user_management_menu():
    menu = Menu(
        "USER MANAGEMENT",
        [
            ("l", "List all users", list_users_flow),
            ("a", "Register a new user", register_flow),
            ("u", "Update user information", update_user_flow),
            ("r", "Change user permission (role)", change_role_flow),
            ("d", "Delete a user", delete_user_flow),
        ],
        help_topic="admin",
    )
    return menu.run()

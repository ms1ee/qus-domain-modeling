"""Administrator main menu and user management screens."""
from cli.circulation_menu import run_circulation_admin_menu
from cli.book_menu import run_book_menu
from cli.console import ask_password, ask_text, confirm, print_table
from cli.menu import Menu
from cli.stats_data_menu import run_data_menu, run_statistics_menu
from cli.user_forms import register_user_interactively
from cli.user_menu import run_user_menu
from services.auth_service import auth_service
from services.user_service import user_service
from utils.validators import validator


def _select_user():
    student_id = ask_text("Student ID", validator.validate_student_id)
    user = user_service.get_user_by_id(student_id)
    if user is None:
        print(f"  No user found with Student ID {student_id}.")
    return user


def list_users() -> None:
    users = user_service.get_all_users()
    print_table(
        ["Student ID", "Name", "Role", "Contact", "Created"],
        [[u.student_id, u.name, u.role_label, u.tel or "-", u.create_time or "-"] for u in users],
    )


def view_user() -> None:
    user = _select_user()
    if user is None:
        return
    print(f"\n  Student ID : {user.student_id}")
    print(f"  Name       : {user.name}")
    print(f"  Role       : {user.role_label}")
    print(f"  Contact    : {user.tel or '-'}")
    print(f"  Created    : {user.create_time or '-'}")
    print(f"  Updated    : {user.update_time or '-'}")


def update_user_flow() -> None:
    print("  Press Enter to keep the current value.")
    user = _select_user()
    if user is None:
        return
    name = ask_text("New name", validator.validate_name, optional=True)
    password = ask_password("New password", validator.validate_password, optional=True)
    tel = ask_text("New contact", validator.validate_tel, optional=True)
    _, message = user_service.update_user(
        user.student_id, name=name or None, password=password or None, tel=tel or None
    )
    print(f"  {message}")


def delete_user_flow() -> None:
    user = _select_user()
    if user is None:
        return
    if not confirm(f"Delete user {user.name} ({user.student_id})? Their records will be removed."):
        print("  Deletion cancelled.")
        return
    _, message = user_service.delete_user(user.student_id)
    print(f"  {message}")


def change_role_flow() -> None:
    user = _select_user()
    if user is None:
        return
    print(f"  Current role: {user.role_label}")

    def valid_flag(value: str) -> tuple[bool, str]:
        return (value in ("0", "1")), "Enter 0 (regular user) or 1 (administrator)."

    flag = ask_text("New role: 1 = administrator, 0 = regular user", valid_flag)
    _, message = user_service.set_user_role(user.student_id, flag == "1")
    print(f"  {message}")


def run_user_management_menu() -> None:
    Menu(
        "USER MANAGEMENT",
        [
            ("1", "a", "Register a new user", register_user_interactively),
            ("2", "l", "List all users", list_users),
            ("3", "v", "View user details", view_user),
            ("4", "u", "Update user information", update_user_flow),
            ("5", "d", "Delete a user", delete_user_flow),
            ("6", "r", "Change user privilege level", change_role_flow),
        ],
    ).run()


def run_admin_menu() -> None:
    admin = auth_service.current_user
    if admin is None or not admin.is_admin_user:
        print("  Administrator privileges are required.")
        return
    Menu(
        f"ADMINISTRATOR MENU - {admin.name}",
        [
            ("1", "u", "User management", run_user_management_menu),
            ("2", "b", "Book management", run_book_menu),
            ("3", "c", "Circulation management", run_circulation_admin_menu),
            ("4", "s", "System statistics", run_statistics_menu),
            ("5", "d", "Data import/export and backup", run_data_menu),
            ("6", "f", "Regular user functions", run_user_menu),
        ],
    ).run()

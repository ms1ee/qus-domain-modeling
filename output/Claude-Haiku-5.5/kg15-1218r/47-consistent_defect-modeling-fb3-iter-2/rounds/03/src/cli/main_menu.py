"""Top-level (pre-login) menu and the login flow."""

from cli.admin_menu import run_admin_menu
from cli.console import ExitApplication, Menu, MenuItem, ask_valid, print_section
from cli.help_menu import run_help_menu, show_system_info
from cli.user_menu import run_user_menu
from cli.views import register_user_flow
from services.auth_service import auth_service
from utils.validators import validator


def login_flow() -> None:
    print_section("User login")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    password = ask_valid("Password", validator.validate_password, strip=False)
    if password is None:
        return None
    ok, message = auth_service.login(sid, password)
    if not ok:
        print(f"  [FAILED] {message}")
        return None
    print(f"  [OK] {message}")
    if auth_service.is_admin():
        run_admin_menu()
    else:
        run_user_menu()
    auth_service.logout()
    print("  You have logged out.")
    return None


def exit_program() -> None:
    raise ExitApplication()


def build_main_menu() -> Menu:
    return Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("1", "l", "User login", login_flow),
            MenuItem("2", "r", "User registration", register_user_flow),
            MenuItem("3", "i", "System information", show_system_info),
            MenuItem("4", "h", "Help information", run_help_menu),
            MenuItem("0", "x", "Exit system", exit_program),
        ],
        back_label="Exit system",
    )

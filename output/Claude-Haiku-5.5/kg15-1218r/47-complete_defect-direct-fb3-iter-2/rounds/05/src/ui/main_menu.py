"""Main menu: login, registration, system information, help and exit."""

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.statistics_service import statistics_service
from ui import admin_menu, user_menu
from ui.console import Menu, MenuItem, ask, ask_password, pause, print_error, print_ok, print_section
from ui.views import register_flow
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_section("User login")
    student_id = ask("Student ID", check=validator.validate_student_id)
    if student_id is None:
        print("Login cancelled.")
        return
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_ok(message)
    try:
        if auth_service.is_admin():
            admin_menu.run_admin_menu()
        else:
            user_menu.run_user_menu()
    finally:
        auth_service.logout()
        print_ok("You have been logged out.")


def show_system_info():
    print_section("System information")
    print(f"  Application     : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode   : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file   : {db_manager.db_path}")
    status = "Connected" if db_manager.test_connection() else "NOT CONNECTED"
    print(f"  Connection      : {status}")
    print(f"  Log file        : {FILE_PATHS['log_file']}")
    print(f"  Chart directory : {FILE_PATHS['charts_dir']}")
    print(f"  Backup directory: {FILE_PATHS['backup_dir']}")
    summary = statistics_service.get_summary()
    print(f"  Books           : {summary['total_books']}")
    print(f"  Users           : {summary['total_users']}")
    print(f"  Active loans    : {summary['active_loans']}")
    print(f"  Reservations    : {summary['active_reservations']}")
    pause()


def exit_system():
    return "exit"


def build_main_menu():
    return Menu(
        f"{APP_NAME.upper()} - MAIN MENU",
        [
            MenuItem("l", "User login", login_flow),
            MenuItem("r", "User registration", register_flow),
            MenuItem("i", "System information", show_system_info),
            MenuItem("h", "Help information", lambda: _open_help()),
            MenuItem("x", "Exit system", exit_system),
        ],
        back_label="Exit system",
    )


def _open_help():
    from ui.help_menu import show_help_menu

    show_help_menu()


def run_main_menu():
    """Show the main menu until the user exits."""
    build_main_menu().run()

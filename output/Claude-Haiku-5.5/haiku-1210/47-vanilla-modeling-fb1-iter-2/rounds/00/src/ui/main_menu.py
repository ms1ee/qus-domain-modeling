"""Main menu: login, registration, system information, help and exit."""

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from ui.admin_menu import build_admin_menu
from ui.console import Menu, MenuItem, ask, ask_password, print_title, report_result
from ui.help import show_help
from ui.user_admin_menu import register_flow
from ui.user_menu import build_user_menu
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    """Authenticate and open the role-specific menu. Returns 'back' or 'exit'."""
    print_title("User login")
    student_id = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password", required=True)
    ok, message = auth_service.login(student_id, password)
    print(message)
    if not ok:
        return None
    if auth_service.is_admin():
        result = build_admin_menu().run()
    else:
        result = build_user_menu().run()
    auth_service.logout()
    print("You have been logged out.")
    return result


def system_info():
    """Display system information and database status."""
    print_title(f"{APP_NAME} information")
    print(f"Version           : {APP_VERSION}")
    print(f"Database mode     : {db_mode_manager.current_mode}")
    print(f"Database file     : {db_manager.db_path}")
    print(f"Database status   : {'connected' if db_manager.test_connection() else 'UNAVAILABLE'}")
    print(f"Registered users  : {user_service.count_users()}")
    print(f"Catalogued books  : {book_service.count_books()}")
    print(f"Log file          : {FILE_PATHS['log_file']}")
    print(f"Charts directory  : {FILE_PATHS['charts_dir']}")
    print(f"Backup directory  : {FILE_PATHS['backup_dir']}")
    return None


def build_main_menu() -> Menu:
    return Menu(
        f"{APP_NAME.upper()} - MAIN MENU",
        [
            MenuItem("User login", login_flow, shortcut="li"),
            MenuItem("User registration", register_flow, shortcut="rg"),
            MenuItem("System information", system_info, shortcut="si"),
            MenuItem("Help information", show_help, shortcut="hp"),
            MenuItem("Exit system", lambda: "exit", shortcut="ex"),
        ],
        is_root=True,
    )

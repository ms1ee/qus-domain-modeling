"""Top-level main menu: login, registration, system information and help."""
from cli import admin_menu, help_text, user_menu
from cli.console import MenuOption, ask, pause, print_header, run_menu, show_result
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    password = ask("Password", lambda v: (bool(v), "Password cannot be empty."), secret=True)
    if password is None:
        return
    ok, msg = auth_service.login(sid, password)
    show_result(ok, msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu.run_admin_menu()
        else:
            user_menu.run_user_menu()
    finally:
        auth_service.logout()
        print("You have logged out.")


def system_info():
    print_header("System Information")
    print(f"Application : {APP_NAME} v{APP_VERSION}")
    print(f"Database    : {db_mode_manager.mode} ({db_manager.db_path})")
    print(f"Connection  : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Books       : {book_service.count_books()}")
    print(f"Users       : {user_service.count_users()}")
    print(f"Log files   : {FILE_PATHS['operation_log']}")
    print(f"              {FILE_PATHS['system_log']}")
    print(f"Backups     : {FILE_PATHS['backup_dir']}")
    print(f"Charts      : {FILE_PATHS['chart_dir']}")
    pause()


def help_menu():
    run_menu(
        "Help",
        [
            MenuOption("Input format instructions", help_text.show_input_formats, "f"),
            MenuOption("Function descriptions", help_text.show_function_help, "d"),
            MenuOption("Shortcut keys and navigation", help_text.show_shortcut_help, "s"),
        ],
        back_label="Back",
        back_shortcut="b",
    )


def run_main_menu():
    run_menu(
        f"{APP_NAME} - Main Menu",
        [
            MenuOption("Login", login_flow, "l"),
            MenuOption("Register a new account", user_menu.register_flow, "r"),
            MenuOption("System information", system_info, "i"),
            MenuOption("Help", help_menu, "h"),
        ],
        back_label="Exit system",
        back_shortcut="q",
    )

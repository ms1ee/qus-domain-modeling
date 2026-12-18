"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, BACKUP_SETTINGS, FILE_PATHS
from cli import admin_menu, user_menu
from cli.console import (
    MAIN_HELP, ask, ask_secret, print_error, print_info, print_success,
    print_title, run_menu, show_help,
)
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_title("User Login")
    student_id = ask("Student ID (/back to cancel)", validator.validate_student_id)
    if student_id is None:
        return None
    password = ask_secret("Password (/back to cancel)")
    if password is None:
        return None
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return None
    print_success(message)
    try:
        if auth_service.is_admin():
            result = admin_menu.run()
        else:
            result = user_menu.run()
    finally:
        auth_service.logout()
    print_info("You have been logged out.")
    return "exit" if result == "exit" else None


def register_flow():
    print_title("New User Registration")
    student_id = ask("Student ID (1-20 letters or digits, /back to cancel)",
                     validator.validate_student_id)
    if student_id is None:
        return None
    name = ask("Name (1-20 characters, Chinese or English)", validator.validate_name)
    if name is None:
        return None
    password = ask_secret("Password (6-32 characters)", validator.validate_password)
    if password is None:
        return None
    confirmation = ask_secret("Confirm password", lambda v: (
        v == password, "Passwords do not match. Please try again."))
    if confirmation is None:
        return None
    tel = ask("Contact phone or email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    if ok:
        print_success(message)
    else:
        print_error(message)
    return None


def system_info():
    overview = stats_service.get_overview()
    print_title("System Information")
    print(f"  Application        : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode      : {db_mode_manager.mode}")
    print(f"  Database file      : {db_manager.db_path}")
    print(f"  Log file           : {FILE_PATHS['log_file']}")
    print(f"  Backup directory   : {FILE_PATHS['backup_dir']} "
          f"(auto backup every {BACKUP_SETTINGS['interval_seconds'] // 3600} h)")
    print(f"  Chart directory    : {FILE_PATHS['charts_dir']}")
    print(f"  Registered books   : {overview['books']}")
    print(f"  Registered users   : {overview['users']}")
    print(f"  Current loans      : {overview['loans']}")
    print(f"  Current reservations: {overview['reservations']}")
    print(f"  Backups available  : {len(backup_service.list_backups())}")
    return None


def help_info():
    show_help(MAIN_HELP)
    return None


MAIN_OPTIONS = [
    (("1", "l", "login"), "User login", login_flow),
    (("2", "r", "register"), "User registration", register_flow),
    (("3", "i", "info"), "System information", system_info),
    (("4", "help"), "Help information", help_info),
    (("0", "q", "exit"), "Exit system", lambda: "exit"),
]


def run_main_menu():
    """Run the main menu until the user exits."""
    run_menu(f"{APP_NAME.upper()} - MAIN MENU", MAIN_OPTIONS, back_label=None,
             help_text=MAIN_HELP)

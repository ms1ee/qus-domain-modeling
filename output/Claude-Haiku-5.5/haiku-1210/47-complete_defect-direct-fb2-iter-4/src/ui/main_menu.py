"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import (
    ExitApp,
    ask_new_password,
    ask_validated,
    pause,
    print_header,
    run_menu,
)
from ui.help_screens import show_help_menu
from ui.user_menu import run_user_menu
from utils.database import db_manager
from utils.validators import validator


def _login():
    print_header("USER LOGIN")
    student_id = ask_validated("Student ID: ", validator.validate_student_id)
    from ui.console import ask_password
    password = ask_password("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            run_admin_menu(back_label="Logout (return to main menu)")
        else:
            run_user_menu(back_label="Logout (return to main menu)")
    finally:
        auth_service.logout()


def _required_contact(value):
    if not str(value).strip():
        return False, "Contact cannot be empty."
    return validator.validate_tel(value)


def _register():
    print_header("USER REGISTRATION")
    print("  Please provide your student ID, name, password and contact details.")
    student_id = ask_validated("Student ID (letters/digits, max 20): ", validator.validate_student_id)
    name = ask_validated("Name (1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    contact = ask_validated("Contact (phone or e-mail): ", _required_contact)
    ok, message = user_service.register_user(student_id, name, password, contact or None)
    print(f"  {message}")
    pause()


def _system_info():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode : {db_mode_manager.current_mode or db_mode_manager.SQLITE}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Chart folder  : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    summary = stats_service.get_summary()
    print(f"  Book titles   : {summary['total_books']}")
    print(f"  Users         : {summary['total_users']}")
    pause()


def _exit_system():
    raise ExitApp()


def run_main_menu():
    items = [
        ("l", "User login", _login),
        ("r", "User registration", _register),
        ("i", "System information", _system_info),
        ("h", "Help information", show_help_menu),
        ("x", "Exit system", _exit_system),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system")

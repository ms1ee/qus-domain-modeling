"""Top-level main menu (level 1): login, registration, system information, help and exit."""
import getpass

from cli.admin_menu import run_admin_menu
from cli.console import MenuItem, ask_password, ask_valid, print_header, read_line, run_menu, show_result
from cli.help_menu import show_help_overview
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.backup_manager import backup_manager
from utils.database import db_manager, init_database
from utils.validators import validator


def _login():
    print_header("User Login")
    student_id = read_line("Student ID (Enter to cancel): ")
    if not student_id:
        return None
    ok, error = validator.validate_student_id(student_id)
    if not ok:
        print(f"  [!] {error}")
        return None
    password = getpass.getpass("Password: ")
    ok, message = auth_service.login(student_id, password)
    print(f"  [{'OK' if ok else '!'}] {message}")
    if not ok:
        return None
    try:
        if auth_service.current_user.is_admin:
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
    print("  You have been logged out.")
    return None


def _register():
    print_header("User Registration")
    student_id = ask_valid("Student ID (letters/digits, max 20; Enter to cancel): ",
                           validator.validate_student_id, allow_cancel=True)
    if student_id is None:
        return None
    name = ask_valid("Name (max 20 chars, Chinese or English): ", validator.validate_name)
    password = ask_password("Password: ", "Confirm password: ")
    tel = ask_valid("Contact phone/e-mail (optional): ", validator.validate_contact, optional=True)
    show_result(user_service.register_user(student_id, name, password, tel or None))
    return None


def show_system_info():
    print_header("System Information")
    print(f"  Database mode : {db_mode_manager.current_mode or db_mode_manager.SQLITE}")
    print(f"  Database file : {db_manager.db_path}")
    init_database(verbose=True)
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']} ({len(backup_manager.list_backups())} backup(s))")
    print("  Version       : 1.0.0")
    return None


def _exit():
    print("Thank you for using the Library Management System. Goodbye!")
    return True


def run_main_menu() -> None:
    items = [
        MenuItem(("1", "l"), "User login", _login),
        MenuItem(("2", "r"), "User registration", _register),
        MenuItem(("3", "i"), "System information", show_system_info),
        MenuItem(("4", "?"), "Help information", show_help_overview),
        MenuItem(("0", "q"), "Exit system", _exit),
    ]
    run_menu("Library Management System - Main Menu", items, root=True)

"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.user_service import user_service
from ui.actions import prompt_registration
from ui.admin_menu import run_admin_menu
from ui.console import (
    print_error,
    print_info,
    print_result,
    print_success,
    print_title,
    prompt_value,
    pause,
    read_password,
)
from ui.help_screen import show_help
from ui.menu import Menu, MenuItem
from ui.user_menu import run_user_menu
from utils.database import db_manager, get_table_structure
from utils.validators import validator
from config.settings import FILE_PATHS


def _login():
    student_id = prompt_value("Student ID: ", validator.validate_student_id)
    if student_id is None:
        return
    password = read_password("Password: ")
    if not password:
        print_error("Password cannot be empty.")
        return
    success, message = auth_service.login(student_id, password)
    if not success:
        print_error(message)
        return
    print_success(message)
    user = auth_service.current_user
    try:
        if user.is_administrator:
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def _register():
    info = prompt_registration()
    if info is None:
        return
    student_id, name, password, tel = info
    success, message = user_service.register_user(student_id, name, password, tel)
    print_result(success, message)


def _system_info():
    print_title("SYSTEM INFORMATION")
    print(f"Database mode    : {db_mode_manager.mode}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection status: {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Log directory    : {FILE_PATHS['log_dir']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Chart directory  : {FILE_PATHS['charts_dir']}")
    try:
        for table, columns in get_table_structure().items():
            print(f"\nTable '{table}':")
            for column in columns:
                print(f"  - {column['name']} ({column['type'] or 'UNKNOWN'})")
    except Exception as exc:
        print_error(f"Table structure unavailable: {exc}")
    pause()


def _help():
    show_help()


def build_main_menu():
    """Create the main menu object."""
    return Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("1", "User login", _login, "l"),
            MenuItem("2", "User registration", _register, "r"),
            MenuItem("3", "System information", _system_info, "i"),
            MenuItem("4", "Help information", _help),
        ],
        back_label="Exit system",
        back_keys=("0", "q"),
    )

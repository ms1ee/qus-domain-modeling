"""Main menu: login, registration, system information and help."""
from cli.admin_menu import run_admin_menu
from cli.common import ask_new_password, ask_validated, print_header, read_secret, run_menu
from cli.help_menu import show_help_menu
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LIBRARY_SETTINGS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_header("User Login")
    sid = ask_validated("Student ID", validator.validate_student_id)
    password = read_secret("Password: ")
    ok, msg = auth_service.login(sid, password)
    print(msg)
    if not ok:
        return
    try:
        if auth_service.current_user.is_administrator:
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()


def register_flow():
    print_header("User Registration")
    sid = ask_validated("Student ID", validator.validate_student_id)
    name = ask_validated("Name", validator.validate_name)
    password = ask_new_password()
    tel = ask_validated("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    ok, msg = user_service.register_user(sid, name, password, tel)
    print(msg)


def show_system_info():
    print_header("System Information")
    connected = db_manager.test_connection()
    overview = stats_service.get_overview()
    print(f"  Application version : {LIBRARY_SETTINGS['app_version']}")
    print(f"  Database mode       : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file       : {db_manager.db_path}")
    print(f"  Connection status   : {'OK' if connected else 'FAILED'}")
    print(f"  Registered users    : {overview['users']}")
    print(f"  Book titles         : {overview['books']}")
    print(f"  Active loans        : {overview['loans']}")
    print(f"  Reservations        : {overview['reservations']}")
    print(f"  Log file            : {FILE_PATHS['log_file']}")
    print(f"  Charts directory    : {FILE_PATHS['charts_dir']}")


def run_main_menu():
    """Show the main menu until the user exits."""
    run_menu("Library Management System - Main Menu", [
        ("1", "l", "User login", login_flow),
        ("2", "r", "User registration", register_flow),
        ("3", "i", "System information", show_system_info),
        ("4", "", "Help information", show_help_menu),
    ], top_level=True)

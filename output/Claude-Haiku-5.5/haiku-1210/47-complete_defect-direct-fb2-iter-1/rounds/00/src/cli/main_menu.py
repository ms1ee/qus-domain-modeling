"""Main menu: login, registration, system information, help and exit."""
from cli import admin_menu, help_menu, user_menu
from cli.console import (
    ask,
    ask_password,
    confirm,
    guarded,
    print_header,
    print_result,
    show_menu,
    pause,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

MAIN_OPTIONS = [
    ("login", "l", "Log in"),
    ("register", "r", "Register a new account"),
    ("sysinfo", "i", "System information"),
    ("help", "h", "Help information"),
    ("exit", "x", "Exit system"),
]


def run_main_menu():
    """Main loop of the program."""
    while True:
        choice = show_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", MAIN_OPTIONS, back_label="Exit")
        if choice == "login":
            login_flow()
        elif choice == "register":
            register_flow()
        elif choice == "sysinfo":
            show_system_info()
        elif choice == "help":
            help_menu.run_help_menu()
        elif choice in ("exit", "back"):
            if confirm("Are you sure you want to exit the system?"):
                print("Exiting the system...")
                return


@guarded
def login_flow():
    print_header("LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu.run_admin_menu()
        else:
            user_menu.run_user_menu(back_label="Logout")
    finally:
        auth_service.logout()
        print("You have been logged out.")


@guarded
def register_flow():
    print_header("REGISTER A NEW ACCOUNT")
    student_id = ask("Student ID (letters and digits, max 20)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    while True:
        password = ask_password("Password", validator.validate_password)
        confirm_password = ask_password("Confirm password")
        if password != confirm_password:
            print("  Error: the passwords do not match. Please try again.")
            continue
        break
    tel = ask("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(student_id, name, password, tel)
    print_result(ok, message)


@guarded
def show_system_info():
    print_header("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print(f"  Database mode     : {db_mode_manager.current_mode or 'UNAVAILABLE'}")
    print(f"  Database file     : {db_manager.db_path}")
    print(f"  Connection status : {'OK' if connected else 'FAILED'}")
    print(f"  Log file          : {FILE_PATHS['log_file']}")
    print(f"  Backup folder     : {FILE_PATHS['backup_dir']}")
    print(f"  Chart folder      : {FILE_PATHS['charts_dir']}")
    overview = stats_service.get_overview()
    print(f"  Books (titles)    : {overview['total_books']}")
    print(f"  Registered users  : {overview['total_users']}")
    pause()

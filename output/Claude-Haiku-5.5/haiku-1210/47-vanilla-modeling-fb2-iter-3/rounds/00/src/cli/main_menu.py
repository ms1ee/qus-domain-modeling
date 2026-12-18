"""Top-level menu: login, registration, system information, help and exit."""
from cli.admin_menu import AdminMenu
from cli.help_menu import run_help_menu
from cli.ui import (CancelInput, choose, print_error, print_header, print_info,
                    print_success, prompt_new_user_details, ask_password, ask_validated)
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

MAIN_OPTIONS = [
    ("l", "Login"),
    ("r", "Register new account"),
    ("s", "System information"),
    ("h", "Help"),
    ("x", "Exit system"),
]


def run_main_menu() -> None:
    while True:
        try:
            index = choose("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", MAIN_OPTIONS, allow_back=False)
            if index == 0:
                login_flow()
            elif index == 1:
                register_flow()
            elif index == 2:
                show_system_info()
            elif index == 3:
                run_help_menu()
            elif index == 4:
                return
        except CancelInput:
            print_info("Action cancelled.")


def login_flow() -> None:
    print_header("USER LOGIN")
    try:
        sid = ask_validated("Student ID", validator.validate_student_id)
        password = ask_password("Password")
    except CancelInput:
        print_info("Login cancelled.")
        return
    ok, message = auth_service.login(sid, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            AdminMenu().run()
        else:
            UserMenu().run()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def register_flow() -> None:
    print_header("USER REGISTRATION")
    try:
        sid, name, password, tel = prompt_new_user_details()
    except CancelInput:
        print_info("Registration cancelled.")
        return
    ok, message = user_service.register_user(sid, name, password, tel)
    if ok:
        print_success(message)
    else:
        print_error(message)


def show_system_info() -> None:
    print_header("SYSTEM INFORMATION")
    print(f"Database mode  : {db_mode_manager.current_mode or 'not selected'}")
    print(f"Database file  : {db_manager.db_path}")
    print(f"Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in db_manager.TABLES:
        print(f"Table {table:<10}: {db_manager.count_rows(table)} rows")
    print(f"Log file       : {FILE_PATHS['log_file']}")
    print(f"Chart folder   : {FILE_PATHS['chart_dir']}")
    print(f"Backup folder  : {FILE_PATHS['backup_dir']}")
    print(f"Logged in as   : {auth_service.current_student_id() or 'nobody'}")

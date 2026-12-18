"""Main menu: login, registration, system information and help."""
import platform

from cli.help_menu import run_help_menu
from cli.admin_menu import run_admin_menu
from cli.menu import (
    ExitProgram,
    Menu,
    MenuItem,
    ask_password,
    ask_text,
    pause,
    print_error,
    print_header,
    print_info,
    print_success,
)
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import collect_registration
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_header("USER LOGIN")
    print_info("Type 'cancel' at the Student ID prompt to return to the main menu.")
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    password = ask_password("Password")
    ok, msg = auth_service.login(student_id, password)
    if not ok:
        print_error(msg)
        pause()
        return None
    print_success(msg)
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
    return None


def registration_flow():
    print_header("USER REGISTRATION")
    data = collect_registration(include_role=False)
    if data is None:
        print_info("Registration cancelled.")
        pause()
        return None
    ok, msg = user_service.register_user(data["student_id"], data["name"], data["password"], data["tel"])
    if ok:
        print_success(msg)
    else:
        print_error(msg)
    pause()
    return None


def system_information():
    print_header("SYSTEM INFORMATION")
    print(f"Python version : {platform.python_version()}")
    print(f"Database mode  : {db_mode_manager.current_mode}")
    print(f"Database file  : {db_manager.db_path}")
    status = "CONNECTED" if db_manager.test_connection() else "NOT AVAILABLE"
    print(f"Connection     : {status}")
    print(f"Auto backup    : {'RUNNING' if backup_service.is_running() else 'STOPPED'}")
    for table, columns in db_manager.describe_tables().items():
        print(f"\nTable '{table}':")
        if not columns:
            print("  (table information unavailable)")
            continue
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"  - {col['name']:<14} {(col['type'] or ''):<14} {' '.join(flags)}")
    print(f"\nLog file       : {FILE_PATHS['log_file']}")
    print(f"Backup folder  : {FILE_PATHS['backup_dir']}")
    print(f"Chart folder   : {FILE_PATHS['chart_dir']}")
    pause()
    return None


def _exit_program():
    raise ExitProgram()


def run_main_menu():
    menu = Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("1", "l", "User login", login_flow),
            MenuItem("2", "r", "User registration", registration_flow),
            MenuItem("3", "i", "System information", system_information),
            MenuItem("4", "h", "Help information", run_help_menu),
            MenuItem("0", "q", "Exit system", _exit_program),
        ],
        allow_back=False,
    )
    menu.run()

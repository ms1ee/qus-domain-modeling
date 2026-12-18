"""Top-level menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import (ExitProgram, Menu, MenuItem, ask, ask_password, ask_valid,
                        print_section, print_title, show_help)
from ui.user_menu import run_user_session
from utils.database import DatabaseError, db_manager, describe_tables
from utils.validators import validator


def _require_nonempty(value):
    if value:
        return True, ""
    return False, "Password cannot be empty."


def login_flow():
    print_title("User Login")
    student_id = ask("Student ID: ")
    password = ask_password("Password", _require_nonempty)
    ok, message = auth_service.login(student_id, password)
    print(f"  {'[OK] ' if ok else '[!] '}{message}")
    if not ok:
        return None
    if auth_service.is_admin():
        run_admin_menu()
    else:
        run_user_session()
    if auth_service.is_logged_in():
        auth_service.logout()
    print("  You have been logged out.")
    return None


def register_flow():
    print_title("New User Registration")
    print("  Fill in the details below. Press Ctrl+C to cancel.")
    sid = ask_valid("Student ID (1-20 letters/digits)", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    password = ask_password("Password (6-32 characters)", validator.validate_password, confirm=True)
    tel = ask_valid("Contact phone or e-mail (optional)", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(f"  {'[OK] ' if ok else '[!] '}{message}")
    return None


def system_info():
    print_title("System Information")
    print(f"  Database mode   : {db_mode_manager.current_mode or 'unavailable'}")
    print(f"  Database file   : {db_manager.db_path}")
    print(f"  Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Backup directory: {FILE_PATHS['backup_dir']}")
    print(f"  Chart directory : {FILE_PATHS['chart_dir']}")
    print(f"  System log      : {FILE_PATHS['system_log']}")
    print(f"  Operation log   : {FILE_PATHS['operation_log']}")
    print(f"  Registered users: {user_service.count_users()}")
    print(f"  Backups stored  : {len(backup_service.list_backups())}")
    print_section("Table structure")
    try:
        for table, columns in describe_tables().items():
            print(f"  {table}:")
            for column in columns:
                flags = []
                if column.get("pk"):
                    flags.append("PRIMARY KEY")
                if column.get("notnull"):
                    flags.append("NOT NULL")
                print(f"     {column['name']:<14} {str(column['type']):<12} {' '.join(flags)}")
    except DatabaseError as exc:
        print(f"  [!] {exc}")
    return None


def _exit_system():
    raise ExitProgram()


def run_main_menu():
    menu = Menu(
        "Library Management System - Main Menu",
        [
            MenuItem("1", "login", "User login", login_flow),
            MenuItem("2", "register", "New user registration", register_flow),
            MenuItem("3", "info", "System information", system_info),
            MenuItem("4", "help", "Help", show_help),
            MenuItem("5", "exit", "Exit system", _exit_system),
        ],
        back_label=None,
    )
    menu.run()

"""Main menu: login, registration, system information, help and exit."""

import os

from config.database import DATABASE_CONFIG
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS, LIBRARY_RULES
from services.auth_service import auth_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import ask, prompt, run_menu, show_result, print_title
from ui.help import run_help_menu
from ui.user_menu import run_user_menu
from utils.backup import backup_manager
from utils.database import db_manager
from utils.logger import LOG_FILE
from utils.validators import validator


def login_flow():
    sid = ask("Student ID")
    password = ask("Password", secret=True)
    ok, message = auth_service.login(sid, password)
    show_result(ok, message)
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
    return None


def register_flow():
    print_title("New Account Registration")
    sid = ask("Student ID (letters/digits, 1-20)", validator.validate_student_id)
    name = ask("Name (1-20 characters)", validator.validate_name)
    password = ask("Password (6-32 characters)", validator.validate_password, secret=True)
    confirm_password = prompt("Confirm password", secret=True)
    if confirm_password != password:
        show_result(False, "The two passwords do not match. Registration cancelled.")
        return None
    tel = ask("Contact phone/e-mail (optional)", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    show_result(ok, message)
    return None


def show_system_info():
    print_title("System Information")
    print(f"  Application     : {APP_NAME} v{APP_VERSION}")
    print("  Database mode   : SQLite")
    print(f"  Database file   : {db_manager.db_path}")
    print(f"  Connection      : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file        : {LOG_FILE}")
    print(f"  Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']} "
          f"({len(backup_manager.list_backups())} backup(s))")
    print(f"  Borrow limits   : users {LIBRARY_RULES['max_borrow_user']}, "
          f"administrators {LIBRARY_RULES['max_borrow_admin']}")
    print(f"  Loan period     : {LIBRARY_RULES['loan_period_days']} days")
    print(f"  Log directory exists: {os.path.isdir(FILE_PATHS['log_dir'])}")
    print(f"  Config path     : {DATABASE_CONFIG['sqlite_path']}")
    return None


def run_main_menu():
    items = [
        ("1", "lg", "User login", login_flow),
        ("2", "rg", "Register a new account", register_flow),
        ("3", "in", "System information", show_system_info),
        ("4", "hp", "Help information", run_help_menu),
    ]
    run_menu(f"{APP_NAME} - Main Menu", items, root=True, exit_label="Exit")

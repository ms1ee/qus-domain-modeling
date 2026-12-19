"""Main menu: login, registration, system information, help and exit."""
import sys

from config.database_mode import db_mode_manager
from config.settings import (
    BACKUP_INTERVAL_HOURS,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    LOW_STOCK_THRESHOLD,
    MAX_BORROW_LIMIT,
)
from menus.admin_menu import run_admin_menu
from menus.base_menu import ask, ask_password, pause, print_header, print_result, run_menu
from menus.user_menu import run_user_menu
from services.auth_service import auth_service
from services.query_service import query_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_action():
    print_header("USER LOGIN")
    student_id = ask("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    password = ask_password("Password")
    success, message = auth_service.login(student_id, password)
    print_result(success, message)
    if not success:
        pause()
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu(include_logout=True)
    finally:
        auth_service.logout()
    print("\n  You have been logged out.")
    pause()


def register_action():
    print_header("USER REGISTRATION")
    student_id = ask("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if student_id is None:
        return
    name = ask("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return
    password = ask_password("Password", validator.validate_password)
    confirmation = ask_password("Confirm password")
    if password != confirmation:
        print_result(False, "The passwords do not match. Registration cancelled.")
        pause()
        return
    tel = ask("Contact phone/email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        return
    success, message = user_service.register_user(student_id, name, password, tel or None)
    print_result(success, message)
    pause()


def system_info_action():
    print_header("SYSTEM INFORMATION")
    connected = db_manager.test_connection()
    print(f"  Database mode        : {db_mode_manager.mode}")
    print(f"  Database file        : {db_manager.db_path}")
    print(f"  Connection status    : {'OK' if connected else 'FAILED'}")
    print(f"  Registered users     : {user_service.get_all_users().__len__()}")
    print(f"  Books in catalogue   : {len(query_service.search_books())}")
    print(f"  Log file             : {FILE_PATHS['log_file']}")
    print(f"  Charts directory     : {FILE_PATHS['charts_dir']}")
    print(f"  Backup directory     : {FILE_PATHS['backup_dir']}")
    print(f"  Loan period          : {LOAN_PERIOD_DAYS} days (limit {MAX_BORROW_LIMIT} books per user)")
    print(f"  Low-stock threshold  : fewer than {LOW_STOCK_THRESHOLD} copies")
    print(f"  Automatic backup     : every {BACKUP_INTERVAL_HOURS} hours")
    print(f"  Python version       : {sys.version.split()[0]}")
    pause()


def exit_action():
    return True


def run_main_menu():
    run_menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            ("l", "User login", login_action),
            ("r", "User registration", register_action),
            ("i", "System information", system_info_action),
            ("x", "Exit system", exit_action),
        ],
        back_label="Exit system",
    )

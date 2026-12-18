"""Main menu: login, registration, system information, help and exit."""
import os

from cli.admin_menu import show_admin_menu
from cli.console import MenuItem, ask_valid, print_error, print_info, print_success, print_table, print_title, run_menu
from cli.help_menu import show_help_menu
from cli.user_menu import show_user_menu
from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, FILE_PATHS, LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def login_flow():
    print_title("User Login")
    print_info("Type /cancel at any prompt to go back.")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    password = input("Password: ")
    ok, message = auth_service.login(sid, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            show_admin_menu()
        else:
            show_user_menu()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def register_flow():
    print_title("User Registration")
    print_info("Type /cancel at any prompt to go back. Password input is not stripped of spaces.")
    sid = ask_valid("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if sid is None:
        return
    name = ask_valid("Name (1-20 characters)", validator.validate_name)
    if name is None:
        return
    password = input("Password: ")
    ok, err = validator.validate_password(password)
    if not ok:
        print_error(err)
        return
    confirm_pw = input("Confirm password: ")
    if confirm_pw != password:
        print_error("The passwords do not match. Registration cancelled.")
        return
    tel = ask_valid("Contact (phone or e-mail, optional)", validator.validate_contact, required=False)
    if tel is None:
        return
    ok, message = user_service.register_user(sid, name, password, tel or None)
    if ok:
        print_success(message)
    else:
        print_error(message)


def show_system_info():
    print_title("System Information")
    print(f"  Version          : {APP_VERSION}")
    print(f"  Database mode    : {db_mode_manager.mode}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Registered users : {user_service.count_users()}")
    print(f"  Books in catalog : {book_service.count_books()}")
    print(f"  Loan rules       : {LOAN_PERIOD_DAYS} days, up to {MAX_BORROW_LIMIT} books per user")
    print(f"  Log file         : {os.path.join(FILE_PATHS['log_dir'], 'system.log')}")
    print(f"  Charts folder    : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder    : {FILE_PATHS['backup_dir']}")


def show_main_menu():
    items = [
        MenuItem("1", "l", "User login", login_flow),
        MenuItem("2", "r", "User registration", register_flow),
        MenuItem("3", "i", "System information", show_system_info),
        MenuItem("4", "?", "Help information", show_help_menu),
    ]
    run_menu("Library Management System - Main Menu", items, back_label="Exit system", allow_help=True)

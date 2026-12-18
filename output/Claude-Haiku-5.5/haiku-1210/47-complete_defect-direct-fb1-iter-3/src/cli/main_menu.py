"""Main menu: login, registration, system information, help and exit."""
import os

from cli import admin_menu, user_menu
from cli.helpers import (
    ExitProgram,
    print_error,
    print_header,
    print_info,
    print_success,
    read_input,
    read_password,
    read_valid,
    run_menu,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.query_service import query_service
from services.user_service import user_service
from utils.database import db_manager, describe_tables
from utils.validators import validator


def login():
    student_id = read_input("Student ID: ")
    password = read_password("Password: ")
    success, message = auth_service.login(student_id, password)
    if not success:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            admin_menu.run()
        else:
            user_menu.run()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def _read_new_password():
    while True:
        password = read_password("Choose a password: ")
        ok, error = validator.validate_password(password)
        if not ok:
            print_error(error)
            continue
        confirmation = read_password("Confirm password: ")
        if confirmation != password:
            print_error("Passwords do not match. Please try again.")
            continue
        return password


def register():
    print_header("User Registration")
    student_id = read_valid("Student ID (letters/digits): ", validator.validate_student_id)
    name = read_valid("Name: ", validator.validate_name)
    password = _read_new_password()
    tel = read_valid("Contact phone/e-mail (optional): ", validator.validate_tel, allow_empty=True)
    success, message = user_service.register_user(student_id, name, password, tel or None)
    if success:
        print_success(message)
    else:
        print_error(message)


def system_info():
    print_header("System Information")
    print(f"  Database mode  : {db_mode_manager.current_mode}")
    print(f"  Database file  : {db_manager.db_path}")
    print(f"  Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file       : {FILE_PATHS['log_file']}")
    print(f"  Charts folder  : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder  : {FILE_PATHS['backup_dir']}")
    print(f"  Loan period    : {LOAN_PERIOD_DAYS} days (borrow limit {MAX_BORROW_LIMIT} books)")
    counts = query_service.get_system_counts()
    print(f"  Books / users  : {counts['total_books']} / {counts['total_users']}")
    print(f"  Active loans   : {counts['active_loans']}")
    print(f"  Reservations   : {counts['reservations']} queued, {counts['ready_reservations']} ready")
    print("  Tables:")
    try:
        for table, columns in describe_tables().items():
            names = ", ".join(col["name"] for col in columns)
            print(f"    - {table}: {names}")
    except Exception:
        print_error("Table structure information is unavailable.")


def exit_system():
    print_info("Exiting the Library Management System...")
    raise ExitProgram()


def run():
    run_menu(
        "Library Management System - Main Menu",
        [
            ("l", "User login", login),
            ("r", "User registration", register),
            ("i", "System information", system_info),
            ("x", "Exit system", exit_system),
        ],
        allow_back=False,
    )

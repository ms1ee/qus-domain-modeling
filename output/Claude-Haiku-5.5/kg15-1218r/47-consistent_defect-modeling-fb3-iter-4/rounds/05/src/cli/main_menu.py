"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.console import (MenuOption, ask_new_password, ask_password, ask_valid, print_error,
                         print_header, print_info, print_result, print_success, run_menu)
from cli.help_info import show_help
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.statistics_service import statistics_service
from services.user_service import user_service
from utils.database import TABLE_NAMES, db_manager
from utils.validators import validator


def login_flow() -> None:
    print_header("User Login")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    password = ask_password("Password (hidden): ")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def register_flow() -> None:
    print_header("New User Registration")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        return
    password = ask_new_password()
    if password is None:
        return
    tel = ask_valid("Contact (phone/email)", validator.validate_tel, optional=True)
    if tel is None:
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    print_result(ok, message)


def system_info() -> None:
    print_header("System Information")
    print(f"  Database mode : {db_mode_manager.current_mode or 'not selected'}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    for table in TABLE_NAMES:
        try:
            print(f"  Table {table:<10}: {db_manager.get_row_count(table)} row(s)")
        except (ValueError, Exception):  # noqa: BLE001 - informational only
            print(f"  Table {table:<10}: unavailable")
    overview = statistics_service.get_overview()
    if overview:
        print(f"  Books / users : {overview['total_books']} / {overview['total_users']}")
    print("  Help          : use 'h' in any menu for input formats, functions and shortcuts")


def run_main_menu() -> None:
    options = [
        MenuOption("Login", login_flow, "l"),
        MenuOption("Register a new account", register_flow, "r"),
        MenuOption("System information", system_info, "i"),
        MenuOption("Help information", show_help, "p"),
    ]
    run_menu("Library Management System - Main Menu", options, back_label="Exit system")

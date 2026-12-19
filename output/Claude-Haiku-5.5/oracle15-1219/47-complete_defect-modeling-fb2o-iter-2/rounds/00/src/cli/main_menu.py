"""Main menu shown at startup: login, registration, system information, help and exit."""

from cli import help_text
from cli.admin_menu import build_admin_menu
from cli.console import (
    Menu,
    MenuItem,
    pause,
    print_error,
    print_info,
    print_success,
    print_title,
    prompt_password,
    prompt_validated,
)
from cli.forms import collect_user_details
from cli.user_menu import build_user_menu
from config.database_mode import db_mode_manager
from config.settings import BORROW_LIMIT, FILE_PATHS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DB_ERRORS, db_manager
from utils.validators import validator


def login_flow():
    print_title("User Login")
    student_id = prompt_validated("Student ID", validator.validate_student_id)
    if student_id is None:
        return None
    password = prompt_password("Password [/back to cancel]")
    if password is None:
        return None
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print_error(message)
        pause()
        return None
    print_success(message)
    menu = build_admin_menu() if auth_service.is_admin() else build_user_menu()
    try:
        signal = menu.run()
    finally:
        auth_service.logout()
    return "exit" if signal == "exit" else None


def register_flow():
    print_title("User Registration")
    print_info("Provide the requested details. Type /back at any prompt to cancel.")
    details = collect_user_details()
    if details is None:
        print_info("Registration cancelled.")
        pause()
        return None
    ok, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"]
    )
    if ok:
        print_success(message)
    else:
        print_error(message)
    pause()
    return None


def system_info_flow():
    print_title("System Information")
    print(f"Database mode : {db_mode_manager.current_mode or 'not selected'}")
    print(f"Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"Connection    : {'OK' if connected else 'FAILED'}")
    print(f"Log file      : {FILE_PATHS['log_file']}")
    print(f"Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"Loan rules    : up to {BORROW_LIMIT} books, {LOAN_PERIOD_DAYS}-day loan period")
    if connected:
        try:
            print(f"Registered users: {user_service.count_users()}")
            print(f"Books in catalogue: {book_service.count_books()}")
        except DB_ERRORS as exc:
            print_error(f"Could not read statistics: {exc}")
    pause()
    return None


def build_main_menu() -> Menu:
    items = [
        MenuItem("User login", login_flow, "l"),
        MenuItem("User registration", register_flow, "r"),
        MenuItem("System information", system_info_flow, "i"),
        MenuItem("Help information", help_text.show_help_menu),
        MenuItem("Exit system", lambda: "exit", "x"),
    ]
    return Menu(
        "Library Management System - Main Menu",
        items,
        help_func=help_text.show_help_menu,
        back_label="Exit system",
    )


def run_main_menu() -> None:
    print("Welcome to the Library Management System.")
    print("Default administrator: student ID 'admin', password 'admin123'.")
    build_main_menu().run()
    print_info("Thank you for using the Library Management System. Goodbye!")

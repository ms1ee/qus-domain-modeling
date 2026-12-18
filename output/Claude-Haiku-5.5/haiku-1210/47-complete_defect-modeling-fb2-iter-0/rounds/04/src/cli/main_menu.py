"""Main menu: login, registration, system information, help and exit."""

from cli.admin_menu import run_admin_menu
from cli.console import (
    ExitApplication,
    Menu,
    MenuItem,
    pause,
    print_result,
    print_title,
    prompt_password,
    prompt_text,
)
from cli.help_menu import show_help_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import prompt_registration
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.stats_service import stats_service
from utils.database import db_manager
from utils.validators import validator


def _login() -> None:
    print_title("User Login")
    student_id = prompt_text("Student ID", validator_fn=validator.validate_student_id, max_length=20)
    password = prompt_password("Password")
    ok, message = auth_service.login(student_id, password)
    print_result(ok, message)
    if not ok:
        pause()
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()


def _register() -> None:
    print_title("User Registration")
    ok, message = prompt_registration()
    print_result(ok, message)
    pause()


def _system_info() -> None:
    print_title("System Information")
    summary = stats_service.get_summary()
    connected = db_manager.test_connection()
    print(f"  Application     : Library Management System")
    print(f"  Database mode   : {db_mode_manager.current_mode or 'unknown'}")
    print(f"  Database file   : {db_manager.db_path}")
    print(f"  Connection      : {'OK' if connected else 'FAILED'}")
    print(f"  Log file        : {FILE_PATHS['log_file']}")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']}")
    print(f"  Chart folder    : {FILE_PATHS['charts_dir']}")
    print(f"  Loan period     : {LOAN_PERIOD_DAYS} days")
    print(f"  Borrow limit    : {MAX_BORROW_LIMIT} books per user")
    print(f"  Low stock rule  : fewer than {LOW_STOCK_THRESHOLD} copies")
    print(f"  Total books     : {summary.get('total_books', 0)}")
    print(f"  Total users     : {summary.get('total_users', 0)}")
    print(f"  Active loans    : {summary.get('active_loans', 0)}")
    print(f"  Reservations    : {summary.get('active_reservations', 0)}")
    pause()


def _exit() -> None:
    raise ExitApplication()


def run_main_menu() -> None:
    menu = Menu(
        "Library Management System - Main Menu",
        [
            MenuItem("l", "User login", _login),
            MenuItem("r", "User registration", _register),
            MenuItem("i", "System information", _system_info),
            MenuItem("g", "Help information", show_help_menu),
            MenuItem("x", "Exit system", _exit, exits=True),
        ],
        allow_back=False,
    )
    menu.run()

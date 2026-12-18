"""Main menu: login, registration, system information, and help."""
from cli.admin_menu import run_admin_menu
from cli.console import (
    MenuItem, ask_valid, pause, print_title, read_password, report, run_menu,
    show_error, show_info, show_success,
)
from cli.help_info import help_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import prompt_new_user
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import TABLE_NAMES, db_manager
from utils.validators import validator


def login_flow():
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    password = read_password("Password: ")
    ok, message = auth_service.login(sid, password)
    if not ok:
        show_error(message)
        return None
    show_success(message)
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu(nested=False)
    finally:
        if auth_service.is_logged_in():
            auth_service.logout()
    show_info("You have been logged out.")
    return None


def register_flow():
    print_title("New Account Registration")
    show_info("Type /back at a prompt to cancel.")
    details = prompt_new_user()
    ok, message = user_service.register_user(
        details["student_id"], details["name"], details["password"], details["tel"]
    )
    report(ok, message)
    return None


def system_info():
    print_title("System Information")
    print(f"Database mode       : {db_mode_manager.current_mode.upper()}")
    print(f"Database file       : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "FAILED"
    print(f"Connection status   : {status}")
    print(f"Registered users    : {user_service.count_users()}")
    print(f"Books in catalogue  : {book_service.count_books()}")
    print(f"Max books per user  : {MAX_BORROW_LIMIT}")
    print(f"Loan period (days)  : {LOAN_PERIOD_DAYS}")
    print(f"Log file            : {FILE_PATHS['log_file']}")
    print(f"Chart directory     : {FILE_PATHS['chart_dir']}")
    print(f"Backup directory    : {FILE_PATHS['backup_dir']}")
    print("\nTable structure:")
    for table in TABLE_NAMES:
        columns = db_manager.describe_table(table)
        print(f"  [{table}]")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    {col['name']:<14} {str(col['type']):<12} {' '.join(flags)}")
    pause()
    return None


def run_main_menu():
    items = [
        MenuItem("Login", "l", login_flow),
        MenuItem("Register new account", "n", register_flow),
        MenuItem("System information", "i", system_info),
        MenuItem("Help", "h", help_menu),
    ]
    run_menu("Library Management System - Main Menu", items, exit_label="Exit system")

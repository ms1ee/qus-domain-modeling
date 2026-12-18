"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.console import Menu, MenuItem, ask, ask_password, pause, print_header, report_result
from cli.help_menu import show_help_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import register_user_interactive
from config.database_mode import db_mode_manager
from config.settings import BORROW_LIMITS, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager
from utils.validators import validator


def show_database_status():
    """Report connection status and table structure at startup."""
    print(f"Database mode : {db_mode_manager.mode}")
    print(f"Database file : {db_manager.db_path}")
    if db_manager.test_connection():
        print("Connection    : OK")
    else:
        print("Connection    : FAILED - check the database path and file permissions.")
        return
    try:
        structure = db_manager.describe_tables()
        for table, columns in structure.items():
            column_text = ", ".join(
                f"{col['name']} {col['type'] or ''}{' (PK)' if col['pk'] else ''}".strip() for col in columns
            )
            print(f"Table '{table}': {column_text}")
            print(f"  records: {db_manager.record_count(table)}")
    except DB_ERRORS as exc:
        print(f"Could not read table structure: {exc}")


def system_info():
    print_header("System Information")
    show_database_status()
    print(f"Log file      : {FILE_PATHS['log_file']}")
    print(f"Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"Borrow limits : regular users {BORROW_LIMITS['user']}, administrators {BORROW_LIMITS['admin']}")
    print(f"Loan period   : {LOAN_PERIOD_DAYS} days")
    print(f"Low stock     : fewer than {LOW_STOCK_THRESHOLD} copies")
    pause()


def handle_login():
    print_header("User Login")
    student_id = ask("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    if not ok:
        report_result(False, message)
        pause()
        return
    print(f"\n{message}")
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("You have logged out.")


def run_main_menu():
    menu = Menu(
        "MAIN MENU - Library Management System",
        [
            MenuItem("1", "l", "User login", handle_login),
            MenuItem("2", "r", "User registration", register_user_interactive),
            MenuItem("3", "i", "System information", system_info),
            MenuItem("4", "h", "Help information", show_help_menu),
        ],
        back_label="Exit system",
        back_shortcut="q",
        help_callback=show_help_menu,
    )
    menu.run()

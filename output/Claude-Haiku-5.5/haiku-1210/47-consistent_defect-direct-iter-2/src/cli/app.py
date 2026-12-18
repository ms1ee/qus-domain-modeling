"""Top-level application: main menu, login, registration and system information."""
from cli.admin_menu import admin_menu
from cli.console import QuitProgram, ask_valid, print_header, read_secret, run_menu
from cli.help_info import show_help
from cli.user_menu import register_new_account, user_menu
from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.stats_service import stats_service
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.validators import validator

TABLES = ("user", "book", "user_book")


def report_startup_status():
    """Report database connection status and table structures. Returns True if healthy."""
    print_header("Database Startup Check")
    print(f"  Mode : {db_mode_manager.current_mode or 'unknown'}")
    print(f"  File : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("  Connection: FAILED - check the database path and folder permissions.")
        print("  The program will continue, but database features are unavailable.")
        return False
    print("  Connection: OK")
    healthy = True
    for table in TABLES:
        try:
            columns = db_manager.get_table_info(table)
        except DatabaseError:
            print(f"  Table '{table}': FAILED to access")
            healthy = False
            continue
        description = ", ".join(f"{col['name']} {col['type']}" for col in columns)
        print(f"  Table '{table}' ({len(columns)} columns): {description}")
    return healthy


def _login_flow():
    print_header("User Login")
    sid = ask_valid("Student ID: ", validator.validate_student_id)
    password = read_secret("Password: ")
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def _register_flow():
    register_new_account(allow_admin_choice=False)


def show_system_info():
    print_header("System Information")
    print(f"  Application     : Library Management System")
    print(f"  Database mode   : {db_mode_manager.current_mode or 'unknown'}")
    print(f"  Database file   : {db_manager.db_path}")
    print(f"  Connection test : {'OK' if db_manager.test_connection() else 'FAILED'}")
    summary = stats_service.get_summary()
    if summary:
        print(f"  Books / copies  : {summary['total_books']} / {summary['total_copies']}")
        print(f"  Users           : {summary['total_users']}")
        print(f"  Current loans   : {summary['active_loans']}")
        print(f"  Reservations    : {summary['active_reservations']}")
    print(f"  Backups stored  : {len(backup_service.list_backups())} file(s) in "
          f"{settings.FILE_PATHS['backup_dir']}")
    print(f"  Log directory   : {settings.FILE_PATHS['log_dir']}")
    print(f"  Logged-in user  : {auth_service.current_user['StudentId'] if auth_service.current_user else 'none'}")


def _exit_application():
    raise QuitProgram()


def run_application():
    """Run the interactive main menu until the user exits."""
    run_menu(
        "Library Management System - Main Menu",
        [
            ("1", "User login", _login_flow),
            ("2", "User registration", _register_flow),
            ("3", "System information", show_system_info),
            ("4", "Help information", lambda: show_help("all")),
            ("5", "Exit system", _exit_application),
        ],
        allow_back=False,
    )

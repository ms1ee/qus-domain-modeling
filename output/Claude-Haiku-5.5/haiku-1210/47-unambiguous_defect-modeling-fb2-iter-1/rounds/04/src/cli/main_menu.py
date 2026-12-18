"""Main menu, login flow and system information screen."""
from cli.admin_menu import run_admin_menu
from cli.console import ExitRequested, ask_password, ask_text, print_table
from cli.help_menu import run_help_menu
from cli.menu import Menu
from cli.user_forms import register_user_interactively
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.validators import validator


def show_database_status() -> None:
    print(f"  Database mode : {db_mode_manager.mode}")
    print(f"  Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"  Connection    : {'OK' if connected else 'FAILED'}")
    if not connected:
        print("  Check that the data directory exists and is writable.")
        return
    for table, columns in db_manager.describe_tables().items():
        try:
            count = db_manager.count_rows(table)
        except (DatabaseError_type(), ValueError):
            count = "unavailable"
        print(f"\n  Table '{table}' ({count} rows):")
        print_table(
            ["Column", "Type", "Not null", "Default", "Primary key"],
            [[c["name"], c["type"], c["notnull"], c["dflt_value"], c["pk"]] for c in columns],
        )


def DatabaseError_type():
    from utils.errors import DatabaseError
    return DatabaseError


def show_system_info() -> None:
    print("\n--- System information ---")
    print("  Library Management System, command-line edition")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    show_database_status()


def _login() -> None:
    student_id = ask_text("Student ID", validator.validate_student_id)
    password = ask_password("Password")
    ok, message = auth_service.login(student_id, password)
    print(f"  {message}")
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def _exit() -> None:
    raise ExitRequested()


def run_main_menu() -> None:
    Menu(
        "MAIN MENU - Library Management System",
        [
            ("1", "l", "Log in", _login),
            ("2", "r", "Register a new account", register_user_interactively),
            ("3", "i", "System information", show_system_info),
            ("4", "h", "Help", run_help_menu),
            ("5", "q", "Exit system", _exit),
        ],
        allow_back=False,
    ).run()

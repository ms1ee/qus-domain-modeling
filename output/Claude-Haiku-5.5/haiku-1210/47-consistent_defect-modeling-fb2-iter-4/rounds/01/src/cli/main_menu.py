"""Main menu shown at start-up: login, registration, system information, help, exit."""
from cli.admin_menu import run_admin_menu
from cli.book_menu import print_book_count_hint
from cli.console import (
    Cancelled,
    MainMenuRequested,
    ask,
    confirm,
    print_header,
    read_choice,
    read_secret,
    show_result,
)
from cli.help_info import show_help_menu
from cli.user_management_menu import register_flow
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager, get_table_info, TABLE_NAMES
from utils.logger import log_error


def _print_main_menu():
    print_header("LIBRARY MANAGEMENT SYSTEM - MAIN MENU")
    print("  [1] Login")
    print("  [2] Register a new account")
    print("  [3] System information")
    print("  [4] Help")
    print("  [0] Exit system")
    print("  Shortcuts: h = help, 0/q = exit")


def _login_flow():
    try:
        sid = ask("Student ID")
        password = read_secret("Password")
    except Cancelled:
        print("  Login cancelled.")
        return
    ok, msg = auth_service.login(sid, password)
    show_result(ok, msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    except MainMenuRequested:
        print("  Returning to the main menu.")
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def _system_information():
    print_header("SYSTEM INFORMATION")
    print(f"  Database mode    : {db_mode_manager.mode}")
    print(f"  Database file    : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "FAILED"
    print(f"  Connection test  : {status}")
    print(f"  Registered users : {len(user_service.get_all_users())}")
    print_book_count_hint()
    current = auth_service.current_user
    print(f"  Logged-in user   : {current.student_id if current else 'none'}")
    print(f"  Log directory    : {FILE_PATHS['log_dir']}")
    print(f"  Chart directory  : {FILE_PATHS['chart_dir']}")
    print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
    print("  Table structure:")
    for table in TABLE_NAMES:
        columns = get_table_info(table)
        names = ", ".join(column["name"] for column in columns) or "unavailable"
        print(f"    {table}: {names}")


def run_main_menu():
    """Main loop. Returns when the user exits the system."""
    while True:
        try:
            _print_main_menu()
            choice = read_choice()
            if choice == "1":
                _login_flow()
            elif choice == "2":
                register_flow()
            elif choice == "3":
                _system_information()
            elif choice in ("4", "h"):
                show_help_menu()
            elif choice in ("0", "q", "x"):
                if confirm("Exit the Library Management System?"):
                    print("  Goodbye!")
                    return
            else:
                print("  ! Invalid option. Enter 1-4 or 0 to exit.")
        except MainMenuRequested:
            print("  Returned to the main menu.")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:
            log_error("MAIN_MENU", repr(exc))
            print("  ! An unexpected error occurred. The system is still running.")

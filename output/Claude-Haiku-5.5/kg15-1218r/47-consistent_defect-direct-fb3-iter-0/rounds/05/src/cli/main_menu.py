"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.console import ExitRequested, ask_field, pause_screen, print_title, read_secret, run_menu
from cli.help_menu import show_help_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import registration_form
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.statistics_service import statistics_service
from utils.database import db_manager

MAIN_OPTIONS = [
    ("1", "l", "User login"),
    ("2", "r", "User registration"),
    ("3", "i", "System information"),
    ("4", "help", "Help information"),
    ("5", "x", "Exit system"),
]


def login_flow():
    print_title("USER LOGIN")
    sid = ask_field("Student ID")
    password = read_secret("Password: ")
    ok, message = auth_service.login(sid, password)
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


def system_information():
    print_title("SYSTEM INFORMATION")
    print(f"  Application      : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode    : {db_mode_manager.current_mode}")
    print(f"  Database file    : {db_manager.db_path}")
    print(f"  Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    summary = statistics_service.get_summary()
    print(f"  Books / users    : {summary['total_books']} / {summary['total_users']}")
    print(f"  Active loans     : {summary['active_loans']}")
    print(f"  Log directory    : {FILE_PATHS['log_dir']}")
    print(f"  Chart directory  : {FILE_PATHS['charts_dir']}")
    print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
    pause_screen()


def _exit_program():
    raise ExitRequested()


def run_main_menu():
    handlers = {
        "1": login_flow,
        "2": registration_form,
        "3": system_information,
        "4": show_help_menu,
        "5": _exit_program,
    }
    run_menu(f"{APP_NAME} - MAIN MENU", MAIN_OPTIONS, handlers, back_label="Exit system")

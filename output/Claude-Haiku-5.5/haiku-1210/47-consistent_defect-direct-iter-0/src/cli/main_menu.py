"""Main (entry) menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.common import MenuOption, ask, confirm, print_header, run_menu, show_result
from cli.help import show_help
from cli.user_menu import register_flow, run_user_menu
from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager


def login_flow():
    print_header("USER LOGIN")
    student_id = ask("Student ID")
    password = ask("Password", secret=True)
    ok, msg = auth_service.login(student_id, password)
    show_result(ok, msg)
    if not ok:
        return None
    if auth_service.is_admin():
        run_admin_menu()
    else:
        run_user_menu()
    if auth_service.is_logged_in():
        auth_service.logout()
    return None


def show_system_info():
    print_header("SYSTEM INFORMATION")
    print(f"Version          : {APP_VERSION}")
    print(f"Database mode    : {db_mode_manager.mode}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection       : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"Registered users : {user_service.count_users()}")
    print(f"Book titles      : {book_service.count_books()}")
    print(f"Backups stored   : {len(backup_service.list_backups())}")
    print(f"Log directory    : {FILE_PATHS['log_dir']}")
    print(f"Chart directory  : {FILE_PATHS['chart_dir']}")


def exit_flow():
    if confirm("Are you sure you want to exit the system?"):
        print("Exiting the system...")
        return "exit"
    return None


def run_main_menu():
    """Top-level menu loop. Returns when the user exits."""
    options = [
        MenuOption("1", "l", "User login", login_flow),
        MenuOption("2", "r", "User registration", register_flow),
        MenuOption("3", "i", "System information", show_system_info),
        MenuOption("4", "?", "Help information", show_help),
        MenuOption("5", "x", "Exit system", exit_flow),
    ]
    while True:
        result = run_menu("LIBRARY MANAGEMENT SYSTEM", options, top_level=True)
        if result == "exit":
            return

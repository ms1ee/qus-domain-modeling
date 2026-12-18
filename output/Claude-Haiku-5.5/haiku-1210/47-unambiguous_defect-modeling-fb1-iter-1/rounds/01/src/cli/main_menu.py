"""Main menu, login, registration, system information and help."""
from cli.admin_menu import run_admin_menu
from cli.console import (
    ask_valid,
    print_header,
    print_message,
    prompt,
    read_password,
    run_menu,
    show_shortcut_help,
)
from cli.user_menu import collect_new_user, run_user_menu
from config.database_mode import db_mode_manager
from config.settings import DEFAULT_ADMIN_ID, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.backup_manager import backup_manager
from utils.database import db_manager
from utils.validators import validator


def _login_flow():
    sid = prompt("Student ID")
    password = read_password("Password")
    ok, msg = auth_service.login(sid, password)
    print_message(ok, msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            from cli.admin_menu import run_admin_menu as _admin
            _admin()
        else:
            run_user_menu()
    finally:
        auth_service.logout()


def _register_flow():
    print_header("Register a new account")
    details = collect_new_user(ask_role=False)
    ok, msg = user_service.register_user(details["student_id"], details["name"],
                                         details["password"], details["tel"])
    print_message(ok, msg)


def show_system_info():
    print_header("System information")
    print(f"  Database mode  : {db_mode_manager.get_mode() or 'sqlite'}")
    print(f"  Database file  : {db_manager.db_path}")
    status = "OK" if db_manager.test_connection() else "FAILED"
    print(f"  Connection     : {status}")
    print("  Table structure:")
    print(db_manager.describe_schema())
    print(f"  Registered users: {user_service.count_users()}")
    print(f"  Books in catalogue: {book_service.count_books()}")
    print(f"  Backups available : {len(backup_manager.list_backups())}")
    print(f"  Log file       : {FILE_PATHS['log_file']}")
    print(f"  Chart folder   : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder  : {FILE_PATHS['backup_dir']}")
    if auth_service.is_logged_in():
        print(f"  Logged in as   : {auth_service.current_user['StudentId']}")


def _help_input_formats():
    print_header("Input format instructions")
    print("  Student ID : 4-10 letters or digits, no spaces or symbols")
    print("  Name       : 1-20 characters, Chinese or English")
    print("  Password   : 6-20 characters, no leading/trailing spaces (stored as MD5)")
    print("  Contact    : up to 30 characters, phone number or email")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended)")
    print("  Book title : 1-30 characters; author 1-20; category 1-10; publisher 1-30")
    print("  Dates      : YYYY-MM-DD, e.g. 2024-03-15 (must be a real calendar date)")
    print("  Quantities : whole numbers >= 0")
    print("  Forbidden  : < > ; \" ` and control characters")


def _help_functions():
    print_header("Function descriptions")
    print("  Regular users: borrow (max 3 books), return, reserve (queue when out of stock),")
    print("                 search books, view circulation records, book status.")
    print("  Administrators: user management, book management (add/update/delete with confirmation),")
    print("                 circulation management (loans, overdue, reservation queues),")
    print("                 statistics and PNG charts, import/export (JSON/CSV), backup and restore.")


def _help_shortcuts():
    show_shortcut_help()


def run_help_menu():
    options = [
        ("i", "Input format instructions", _help_input_formats),
        ("f", "Function descriptions", _help_functions),
        ("s", "Shortcut keys", _help_shortcuts),
    ]
    run_menu("Help Information", options)


def run_main_menu():
    options = [
        ("l", "Log in", _login_flow),
        ("r", "Register a new account", _register_flow),
        ("i", "System information", show_system_info),
        ("g", "Help information", run_help_menu),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - Main Menu", options, allow_back=False)

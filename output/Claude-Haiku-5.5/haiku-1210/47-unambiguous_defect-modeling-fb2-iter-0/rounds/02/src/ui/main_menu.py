"""Startup main menu, login, registration, system information and help."""
import sys

from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from ui import admin_menu, forms, user_menu
from ui.console import (
    ExitApplication,
    MenuExit,
    ask_valid,
    print_error,
    print_header,
    print_info,
    print_success,
    read_secret,
    run_menu,
    show_shortcut_help,
)
from utils.validators import validator


def login_flow() -> None:
    print_header("User Login")
    sid = ask_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return
    password = read_secret("Password [0 = cancel]: ")
    if password == "0":
        return
    ok, message = auth_service.login(sid, password)
    if not ok:
        print_error(message)
        return
    print_success(message)
    try:
        if auth_service.is_admin():
            admin_menu.run_admin_menu()
        else:
            user_menu.run_user_menu()
    except MenuExit:
        print_info("You have been logged out.")
    finally:
        auth_service.logout()


def exit_system() -> None:
    print_info("Exiting the system...")
    raise ExitApplication()


def system_info() -> None:
    print_header("System Information")
    print(f"  Application : {APP_NAME} v{APP_VERSION}")
    print(f"  Python      : {sys.version.split()[0]}")
    print(f"  Database    : {db_mode_manager.mode} ({db_manager.db_path})")
    status = "Connected" if db_manager.test_connection() else "NOT AVAILABLE"
    print(f"  DB status   : {status}")
    print(f"  Users       : {user_service.count_users()}")
    print(f"  Books       : {book_service.count_books()}")
    print(f"  Log file    : {FILE_PATHS['log_file']}")
    print(f"  Charts dir  : {FILE_PATHS['charts_dir']}")
    print(f"  Backup dir  : {FILE_PATHS['backup_dir']}")


def show_input_help() -> None:
    print_header("Input Format Instructions")
    print("  Student ID : 4-10 letters or digits, no symbols (e.g. 2024001).")
    print("  Name       : 1-20 characters; English or Chinese letters, spaces, . ' -")
    print("  Password   : 6-32 characters, no spaces; mixing letters and digits is recommended.")
    print("  Contact    : optional; phone number (e.g. +1 555-0100) or email address.")
    print("  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).")
    print("  Book title : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.")
    print("  Dates      : YYYY-MM-DD, a valid calendar date (e.g. 2023-09-01).")
    print("  Quantity   : a non-negative whole number.")
    print("  Enter 0 at any prompt to cancel the current operation.")


def show_function_help() -> None:
    print_header("Function Descriptions")
    print("  Regular users : borrow books (max 3), return books, reserve out-of-stock books,")
    print("                  cancel reservations, view circulation records and search books.")
    print("  Administrators: user management, book management (add/edit/delete/search),")
    print("                  circulation management, statistics and charts, data import/export,")
    print("                  backup and recovery, plus all regular user functions (max 10 loans).")
    print("  Loans last 30 days; overdue loans are flagged in the circulation lists.")
    print("  Books with fewer than 3 available copies are listed as low stock.")


def help_menu() -> None:
    run_menu("Help Information", [
        ("i", "Input format instructions", show_input_help),
        ("f", "Function descriptions", show_function_help),
        ("k", "Shortcut keys", show_shortcut_help),
    ], back_label="Back to main menu")


def run_main_menu() -> None:
    run_menu(f"{APP_NAME} v{APP_VERSION}", [
        ("l", "User login", login_flow),
        ("r", "New user registration", forms.register_form),
        ("i", "System information", system_info),
        ("f", "Help information", help_menu),
        ("x", "Exit system", exit_system),
    ], back_label="Exit system")

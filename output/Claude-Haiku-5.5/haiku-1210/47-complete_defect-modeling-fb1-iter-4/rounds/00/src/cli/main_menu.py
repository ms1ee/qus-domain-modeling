"""Startup main menu: login, registration, system information and help."""
import sqlite3

from cli.admin_menu import run_admin_menu
from cli.console import ask_password, ask_text, pause, print_error, print_info, print_success, report
from cli.menu import Menu, MenuItem
from cli.user_menu import register_user_flow, run_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS, LAOAN_PERIOD_DAYS if False else FILE_PATHS  # noqa: placeholder
from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.statistics_service import statistics_service
from utils.database import db_manager
from utils.validators import validator

MAIN_HELP = (
    "Main menu help:\n"
    "  - Log in with your student ID and password (administrators get the admin menu).\n"
    "  - Register creates a new regular user account.\n"
    "  - System information shows database status and table structure.\n"
    "  - Help shows input formats, function descriptions and shortcut keys.\n"
    "  - Enter 0 or q to exit the system."
)


def login_flow():
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    password = ask_password("Password", validate=False)
    ok, message = auth_service.login(student_id, password)
    if not ok:
        report(False, message)
        return
    print_success(message)
    try:
        if auth_service.current_user.is_admin_user:
            run_admin_menu()
        else:
            run_user_menu(back_label="Logout")
    finally:
        auth_service.logout()
        print_info("You have been logged out.")


def system_info_flow():
    print("\n--- System information ---")
    print(f"Database mode   : {db_mode_manager.mode}")
    print(f"Database file   : {db_manager.db_path}")
    print(f"Connection test : {'OK' if db_manager.test_connection() else 'FAILED'}")
    try:
        summary = statistics_service.get_summary()
        print(f"Books: {summary['total_books']}, users: {summary['total_users']}, "
              f"active loans: {summary['active_loans']}, reservations: {summary['active_reservations']}")
        print("Table structure:")
        for table, columns in db_manager.describe_tables().items():
            print(f"  Table '{table}':")
            for column in columns:
                flag = " PRIMARY KEY" if column["pk"] else ""
                print(f"    {column['name']:<14} {column['type'] or '-':<14}{flag}")
    except sqlite3.Error:
        print_error("Could not read database information. See logs/system.log.")
    print(f"Business rules  : loan limit {MAX_BORROW_LIMIT} books, loan period {LOAN_PERIOD_DAYS} days, "
          f"low-stock warning below {LOW_STOCK_THRESHOLD}")
    pause()


def show_format_help():
    print("\nInput format instructions:")
    print("  Student ID : letters and digits only, 1-20 characters.")
    print("  Name       : 1-20 characters; no special symbols such as < > { } [ ] | \\ ; \" ` $.")
    print("  Password   : 1-64 characters, not empty.")
    print("  Contact    : optional phone number (e.g. +1 555-1234) or email address, max 30 characters.")
    print("  Book ID    : letters, digits and hyphens (ISBN recommended), max 30 characters.")
    print("  Title      : 1-30 characters.  Author: 1-20 characters.")
    print("  Category   : optional, max 10 characters.  Publisher: optional, max 30 characters.")
    print("  Dates      : YYYY-MM-DD, e.g. 2024-05-31.")
    print("  Stock      : non-negative whole number.")
    print("  Search keyword: 1-30 characters.")
    pause()


def show_function_help():
    print("\nFunction descriptions:")
    print("  Regular users : borrow, return, reserve (queue when out of stock), cancel reservation,")
    print("                  search books, circulation history, book status.")
    print("  Administrators: user management, book management, circulation management,")
    print("                  system statistics with charts, data export/import, backup/restore,")
    print("                  plus all regular user functions.")
    print("  Limits        : max 5 active loans per user, 30-day loan period.")
    print("  Reservations  : first-come, first-served queue; the next student receives the")
    print("                  returned copy automatically.")
    pause()


def show_shortcut_help():
    print("\nShortcut keys:")
    print("  Type the number or the shortcut letter shown in brackets, then press Enter.")
    print("  0 or q : go back to the previous menu (or exit from the main menu).")
    print("  ?      : show help for the current menu.")
    print("  /back  : cancel the current input or operation.")
    print("  Ctrl+C : exit the program at any time.")
    pause()


def help_menu():
    Menu("Help", [
        MenuItem("1", "f", "Input format instructions", show_format_help),
        MenuItem("2", "d", "Function descriptions", show_function_help),
        MenuItem("3", "k", "Shortcut keys and navigation", show_shortcut_help),
    ], back_label="Back", help_text=MAIN_HELP).run()


def run_main_menu():
    Menu("LIBRARY MANAGEMENT SYSTEM - Main Menu", [
        MenuItem("1", "l", "Log in", login_flow),
        MenuItem("2", "r", "Register a new account", register_user_flow),
        MenuItem("3", "i", "System information", system_info_flow),
        MenuItem("4", "h", "Help", help_menu),
    ], back_label="Exit system", help_text=MAIN_HELP).run()

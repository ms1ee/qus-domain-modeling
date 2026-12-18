"""Main menu, login, registration, system information and help screens."""
from cli.admin_menu import build_admin_menu
from cli.console import (
    Menu,
    QuitProgram,
    pause,
    print_header,
    read_password,
    read_valid,
    read_valid_password,
    show_result,
)
from cli.user_menu import build_user_menu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.database import db_manager, get_table_structure
from utils.validators import validator


def login_flow():
    print_header("User Login")
    sid = read_valid("Student ID: ", validator.validate_student_id)
    password = read_password("Password: ")
    ok, message = auth_service.login(sid, password)
    show_result(ok, message)
    if not ok:
        pause()
        return None
    try:
        for book in borrow_service.get_ready_reservations(sid):
            print(f"  Notice: '{book['BookName']}' ({book['BookId']}) is now available for your reservation.")
        if auth_service.is_admin():
            build_admin_menu().run()
        else:
            build_user_menu().run()
    finally:
        if auth_service.is_logged_in():
            auth_service.logout()
    return None


def register_flow():
    print_header("Register a New Account")
    sid = read_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = read_valid("Name (1-20 characters): ", validator.validate_name)
    password = read_valid_password("Password (6-32 characters): ")
    confirmation = read_password("Confirm password: ")
    if confirmation != password:
        show_result(False, "Passwords do not match. Registration cancelled.")
        pause()
        return None
    tel = read_valid("Contact phone/email (optional): ", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel)
    show_result(ok, message)
    pause()
    return None


def system_info_flow():
    print_header("System Information")
    print(f"  Database mode : {db_mode_manager.current_mode}")
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file      : {FILE_PATHS['log_file']}")
    print(f"  Backup folder : {FILE_PATHS['backup_dir']}")
    print(f"  Charts folder : {FILE_PATHS['charts_dir']}\n")
    for table, columns in get_table_structure().items():
        count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
        total = count[0]["cnt"] if count else "unavailable"
        print(f"  Table `{table}` ({total} row(s)):")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            print(f"     - {column['name']} {column['type']} {' '.join(flags)}".rstrip())
    pause()
    return None


HELP_INPUT = """\
Student ID : 1-20 letters or digits (no spaces or special characters).
Password   : 6-32 characters.
Name       : 1-20 characters (Chinese or English letters, digits, spaces . - ').
Contact    : optional, up to 30 characters (phone number or e-mail).
Book ID    : 1-30 characters (letters, digits, '-' or '_'), must be unique.
Title      : 1-30 characters. Author: 1-20 characters. Category: optional, up to 10.
Publisher  : optional, up to 30 characters.
Date       : YYYY-MM-DD (for example 2024-03-15). Real calendar dates only.
Stock      : non-negative whole number.
Any prompt : type 'b' to go back to the previous menu."""

HELP_FUNCTIONS = """\
Regular users:
  Borrow a book      - borrow an available copy (max 5 books at a time, 30-day loan).
  Return a book      - return a book you have on loan; the reservation queue is notified.
  Reserve a book     - join the queue for a book that is currently out of stock.
  Query center       - search books, view book status and your circulation history.
Administrators (in addition to the above):
  User management    - list, view, register, edit, change permissions and delete users.
  Book management    - add, update, delete (no circulation records only), search books.
  Circulation        - active loans, overdue loans and reservation queues.
  Statistics         - summary, circulation ranking, low-stock list and PNG charts.
  Data management    - export users (CSV) and books (JSON), import JSON/CSV, backup/restore."""

HELP_SHORTCUTS = """\
Every menu option can be selected by its number or its shortcut key shown in brackets.
  b  - back to the previous menu
  h  - show general help
  q  - quit the system from any menu
Main menu: l = login, r = register, i = system information, p = help, x = exit.
Regular user menu: l = borrow, r = return, v = reserve, f = query, x = log out.
Administrator menu: u = users, k = books, c = circulation, t = statistics,
                    d = data, a = my account, x = log out."""

HELP_RULES = """\
Borrowing rules:
  - You must be logged in and can only use your own account.
  - A book with no available copies cannot be borrowed; reserve it instead.
  - You cannot borrow the same book twice at the same time.
  - Limits: regular users 5 books, administrators 10 books.
  - Loan period is 30 days; overdue loans are flagged in your history.
  - Reservations are served first-come, first-served by queue number.
  - Only books without circulation records can be deleted by administrators."""


def _show_text(title, text):
    print_header(title)
    print(text)
    pause()


def build_help_menu():
    return Menu("Help Information", [
        ("i", "Input format instructions", lambda: _show_text("Input Format Instructions", HELP_INPUT)),
        ("f", "Function descriptions", lambda: _show_text("Function Descriptions", HELP_FUNCTIONS)),
        ("k", "Shortcut keys", lambda: _show_text("Shortcut Keys", HELP_SHORTCUTS)),
        ("r", "Borrowing rules", lambda: _show_text("Borrowing Rules", HELP_RULES)),
    ])


def exit_flow():
    raise QuitProgram()


def build_main_menu():
    return Menu("Library Management System - Main Menu", [
        ("l", "Log in", login_flow),
        ("r", "Register a new account", register_flow),
        ("i", "System information", system_info_flow),
        ("p", "Help information", lambda: build_help_menu().run()),
        ("x", "Exit system", exit_flow),
    ], root=True)
</antml_placeholder>

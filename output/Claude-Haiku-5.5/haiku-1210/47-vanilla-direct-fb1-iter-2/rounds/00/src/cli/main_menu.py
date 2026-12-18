"""Top-level menu: login, registration, system information, help and exit."""
from cli import admin_menu, user_menu
from cli.console import (
    ask_text, pause, print_banner, prompt, run_menu, show_result,
)
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

GENERAL_HELP = """
General help
------------
1. Login        : enter your student ID and password. Administrators get the
                  administrator menu; regular users get the user menu.
2. Register     : create a regular user account (student ID, name, password, contact).
3. System info  : database status, table structure and file locations.
Input rules     : Student ID 1-20 letters/digits; password 6-32 characters;
                  dates YYYY-MM-DD; stock quantity is a non-negative integer.
Shortcuts       : option number or letter (l, r, i, h, q), 'b' to cancel an input.
"""

INPUT_HELP = """
Input format instructions
-------------------------
Student ID        : 1-20 characters, letters and digits only.
Name              : 1-20 characters; Chinese characters, letters, spaces, . ' -
Password          : 6-32 characters. Stored as an MD5 hash, never in plain text.
Contact           : optional, up to 30 characters (phone number or email).
Book ID           : 1-30 characters, letters, digits and hyphens (ISBN recommended).
Book title/author : 1-30 and 1-20 characters.
Category          : optional, up to 10 characters.  Publisher: optional, up to 30.
Publication date  : YYYY-MM-DD, must be a real calendar date.
Stock quantity    : non-negative integer.
Data files        : .json (list of records) or .csv (header row required).
"""

FUNCTION_HELP = """
Function descriptions
---------------------
Regular users    : borrow (max 5 books), return, reserve (queue when out of stock),
                   cancel reservation, search books, book status, personal history.
Administrators   : user management, book management (delete only books without
                   circulation records), circulation management, statistics with
                   charts, data import/export, backups and system log viewing.
Circulation rules: loan period 30 days; borrowing a book with no stock is refused;
                   returned copies are automatically given to the reservation queue.
"""

SHORTCUT_HELP = """
Shortcut keys
-------------
Main menu  : 1/l login, 2/r register, 3/i system info, 4/h help, 0/q exit
Any menu   : number or letter shown in brackets, h = help, b = back
Input fields: b = cancel the current action, Enter = skip optional field
Confirmation prompts accept y (yes) or n (no).
"""


def login_flow():
    print_banner("User Login")
    student_id = ask_text("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    password = ask_text("Password", secret=True)
    if password is None:
        return
    ok, msg = auth_service.login(student_id, password)
    if not ok:
        show_result(False, msg)
        return
    print(f"\n[SUCCESS] {msg}")
    try:
        if auth_service.is_admin():
            admin_menu.run_admin_menu()
        else:
            user_menu.run_user_menu()
    finally:
        if auth_service.is_logged_in():
            auth_service.logout()
    print("You have been logged out.")


def register_flow():
    print_banner("User Registration")
    student_id = ask_text("Student ID (letters/digits, max 20)", validator.validate_student_id)
    if student_id is None:
        return
    if user_service.get_user_by_id(student_id):
        show_result(False, "This student ID is already registered.")
        return
    name = ask_text("Name", validator.validate_name)
    if name is None:
        return
    password = ask_text("Password (6-32 characters)", validator.validate_password, secret=True)
    if password is None:
        return
    confirm_pw = ask_text("Confirm password", secret=True)
    if confirm_pw is None:
        return
    if confirm_pw != password:
        show_result(False, "The passwords do not match.")
        return
    tel = ask_text("Contact (phone/email, optional)", validator.validate_contact, optional=True)
    if tel is None:
        return
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, msg)


def system_info():
    print_banner("System Information")
    connected = db_manager.test_connection()
    print(f"Database mode    : {db_mode_manager.current_mode or 'unknown'}")
    print(f"Database file    : {db_manager.db_path}")
    print(f"Connection       : {'OK' if connected else 'FAILED'}")
    print(f"Log file         : {FILE_PATHS['log_file']}")
    print(f"Backup directory : {FILE_PATHS['backup_dir']}")
    print(f"Charts directory : {FILE_PATHS['charts_dir']}")
    print(f"Registered users : {user_service.count_users()}")
    print(f"Books in catalog : {book_service.count_books()}")
    print("\nTable structure:")
    for table, columns in db_manager.describe_tables().items():
        print(f"  {table}:")
        for column in columns:
            key = " PRIMARY KEY" if column.get("pk") else ""
            print(f"    - {column['name']} {column['type']}{key}")
    pause()


def help_menu():
    run_menu(
        "Help",
        [
            ("1", "Input format instructions", lambda: _show_help(INPUT_HELP)),
            ("2", "Function descriptions", lambda: _show_help(FUNCTION_HELP)),
            ("3", "Shortcut keys", lambda: _show_help(SHORTCUT_HELP)),
        ],
        help_text=GENERAL_HELP,
        back_label="Back to main menu",
    )


def _show_help(text):
    print(text)
    pause()


def run_main_menu():
    """Main loop of the application. Returns when the user exits."""
    while True:
        print_banner("Library Management System - Main Menu")
        print("  [1] Login")
        print("  [2] Register a new account")
        print("  [3] System information")
        print("  [4] Help")
        print("  [0] Exit system")
        print("  Shortcuts: l=login  r=register  i=info  h=help  q=quit")
        choice = prompt("\nSelect an option: ").lower()
        if choice in ("1", "l"):
            _guard(login_flow)
        elif choice in ("2", "r"):
            _guard(register_flow)
        elif choice in ("3", "i"):
            _guard(system_info)
        elif choice in ("4", "h"):
            _guard(help_menu)
        elif choice in ("0", "q"):
            print("\nGoodbye! Thank you for using the Library Management System.")
            return
        else:
            print("Invalid option. Please choose a number from the menu.")


def _guard(func):
    from cli.console import safe_call
    safe_call(func)

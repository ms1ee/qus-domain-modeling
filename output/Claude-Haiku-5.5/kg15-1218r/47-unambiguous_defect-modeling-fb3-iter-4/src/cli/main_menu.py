"""Main menu, login, registration, system information and help."""
import platform
import sys

from cli.admin_menu import run_admin_menu
from cli.console import pause, print_table, prompt_password, prompt_valid, read_line
from cli.menu import EXIT_APP, MenuOption, run_menu
from cli.user_menu import run_user_menu
from config import database_mode
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager, get_table_structure
from utils.validators import validator


def login_flow():
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    password = prompt_password("Password")
    if password is None:
        return None
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")
    return None


def register_flow():
    print("  Registration requires a student ID, name, password and optional contact.")
    sid = prompt_valid("Student ID", validator.validate_student_id)
    if sid is None:
        return None
    name = prompt_valid("Name", validator.validate_name)
    if name is None:
        return None
    password = prompt_password("Password (6-20 characters)")
    if password is None:
        return None
    ok, msg = validator.validate_password(password)
    if not ok:
        print(f"  Invalid input: {msg}")
        return None
    confirm_pwd = prompt_password("Confirm password")
    if confirm_pwd is None:
        return None
    if confirm_pwd != password:
        print("  Passwords do not match. Registration cancelled.")
        return None
    contact = read_line("Contact (phone/email, Enter to skip): ")
    if contact:
        ok, msg = validator.validate_tel(contact)
        if not ok:
            print(f"  Invalid input: {msg}")
            return None
    _, message = user_service.register_user(sid, name, password, contact or None)
    print(f"  {message}")
    pause()
    return None


def system_info_flow():
    print("\n  Library Management System - System information")
    print(f"  Python version      : {platform.python_version()} ({sys.platform})")
    print(f"  Database mode       : {db_mode_manager.current_mode}")
    print(f"  Database file       : {db_manager.db_path}")
    print(f"  Connection status   : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file            : {FILE_PATHS['log_dir']}/system.log")
    print(f"  Chart output        : {FILE_PATHS['charts_dir']}")
    print(f"  Backup directory    : {FILE_PATHS['backup_dir']}")
    structure = get_table_structure()
    for table, columns in structure.items():
        if columns is None:
            print(f"  Table '{table}': not accessible")
            continue
        print(f"  Table '{table}' columns:")
        print_table(["Column", "Type", "Primary key"],
                    [[c["name"], c.get("type") or "", "yes" if c.get("pk") else ""] for c in columns])
    pause()
    return None


def _help_input_format():
    print("""
  INPUT FORMAT INSTRUCTIONS
  - Student ID : 4-20 letters or digits, no spaces or symbols.
  - Name       : 1-20 characters (English or Chinese letters, spaces, . ' -).
  - Password   : 6-20 characters, no spaces.
  - Contact    : optional; phone number (digits, +, -, spaces) or an email address, max 30 chars.
  - Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  - Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.
  - Dates      : YYYY-MM-DD, must be a real calendar date (e.g. 2023-02-28).
  - Quantities : non-negative whole numbers.
  - Enter 0 at most prompts to cancel the current operation.
""")
    pause()


def _help_functions():
    print("""
  FUNCTION DESCRIPTIONS
  - Login / Register : sign in with student ID and password, or create a regular account.
  - Regular users    : search books (multi-condition), borrow, return, reserve (queue),
                       cancel a reservation, view personal history, check book status.
                       Borrowing limit: 5 books. Loan period: 30 days.
  - Administrators   : user management (add/update/delete/permissions), book management
                       (add/update/delete with confirmation, search), circulation management,
                       statistics and charts (PNG files in data/charts), data import/export
                       (users CSV, books JSON, JSON/CSV imports), backup and restore.
                       Borrowing limit: 10 books.
  - Default admin    : student ID 'admin001', password 'admin123' (change it after first login).
""")
    pause()


def _help_shortcuts():
    print("""
  SHORTCUT KEYS AND NAVIGATION
  - Each menu option has a number and a shortcut letter; either can be typed.
  - 0 returns to the previous menu (in the main menu, 0 exits the system).
  - Critical operations (deleting books or users, restoring backups) ask for y/N confirmation.
  - Main menu shortcuts: l = login, r = register, i = system info, h = help, q = exit.
""")
    pause()


def help_flow():
    options = [
        MenuOption("f", "Input format instructions", _help_input_format),
        MenuOption("d", "Function descriptions", _help_functions),
        MenuOption("k", "Shortcut key prompts", _help_shortcuts),
    ]
    run_menu("Help Information", options)
    return None


def run_main_menu():
    options = [
        MenuOption("l", "User login", login_flow),
        MenuOption("r", "User registration", register_flow),
        MenuOption("i", "System information", system_info_flow),
        MenuOption("h", "Help information", help_flow),
        MenuOption("q", "Exit system", lambda: EXIT_APP),
    ]
    return run_menu("Library Management System - Main Menu", options, root=True)

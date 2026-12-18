"""Main menu: login, registration, system information and help."""
from cli.admin_menu import build_admin_menu
from cli.console import (
    EXIT,
    Menu,
    pause,
    print_header,
    print_key_value,
    prompt_valid,
    read_line,
    show_result,
)
from cli.user_menu import build_user_menu
from config.settings import BACKUP_DIR, BORROW_LIMITS, CHARTS_DIR, FILE_PATHS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator

INPUT_HELP = """
Input format instructions:
  Student ID : 4-20 characters, letters and digits only (e.g. 2024001).
  Name       : 1-20 characters; Chinese or English letters, spaces, dots, ' and -.
  Password   : 6-20 characters. Passwords are hidden while typing.
  Contact    : optional; a phone number (digits, + - and spaces) or an email address.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Book title : 1-30 characters. Author: 1-20 characters.
  Category   : optional, up to 10 characters. Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (e.g. 2024-05-31). Must be a real calendar date.
  Stock      : a non-negative whole number.
  Type 'cancel' at most prompts to abort the current action.
"""

FUNCTION_HELP = """
Function descriptions:
  Login / Register : access your account or create a new student account.
  Regular users    : borrow and return books, reserve out-of-stock books, view your
                     loans and history, search books and check book status.
                     A regular user may hold up to 3 books at a time.
  Administrators   : manage users (create, view, update, change permission level,
                     delete), manage books (add, update, delete, search), handle
                     circulation (loans, overdue books, reservation queue, borrow and
                     return on behalf of a user), view statistics and charts, import and
                     export data (users as CSV, books as JSON, both formats importable),
                     and create or restore database backups.
                     Administrators may hold up to 10 books at a time.
  Loans are due after 30 days. Books with fewer than 3 copies are flagged as low stock.
  Reservations are queued first-come, first-served for books that are out of stock.
"""

SHORTCUT_HELP = """
Shortcut keys:
  Main menu  : l = login, r = register, i = system information, h = help, x = exit
  User menu  : b = borrow, r = return, v = reserve, h = my history, s = search, t = status
  Admin menu : u = users, k = books, c = circulation, i = statistics, d = data import/export,
               y = backup and recovery, m = regular user functions
  Every menu : type a number, a shortcut key, 0 or 'back' to return, '?' to list shortcuts
"""


def _show_text(text):
    print(text)
    pause()
    return None


def show_help():
    menu = Menu("HELP", [
        ("1", "i", "Input format instructions", lambda: _show_text(INPUT_HELP)),
        ("2", "f", "Function descriptions", lambda: _show_text(FUNCTION_HELP)),
        ("3", "k", "Shortcut keys", lambda: _show_text(SHORTCUT_HELP)),
    ])
    return menu.run()


def show_system_info():
    print_header("System information")
    connected = db_manager.test_connection()
    print_key_value([
        ("Database mode", "SQLite"),
        ("Database file", db_manager.db_path),
        ("Connection", "OK" if connected else "FAILED"),
        ("Log file", FILE_PATHS["log_file"]),
        ("Charts directory", CHARTS_DIR),
        ("Backup directory", BACKUP_DIR),
        ("Borrow limit (user)", BORROW_LIMITS["user"]),
        ("Borrow limit (admin)", BORROW_LIMITS["admin"]),
        ("Loan period", f"{LOAN_PERIOD_DAYS} days"),
    ])
    print_header("Current statistics")
    print_key_value(list(stats_service.overview().items()))
    pause()
    return None


def handle_register():
    print_header("New Student Registration")
    print("  Provide the four required items. Type 'cancel' at any prompt to abort.")
    sid = prompt_valid("Student ID (4-20 letters/digits)", validator.validate_student_id)
    if sid is None:
        return None
    if user_service.get_user_by_id(sid):
        show_result(False, "This student ID is already registered.")
        return None
    name = prompt_valid("Name", validator.validate_name)
    if name is None:
        return None
    password = prompt_valid("Password (6-20 characters)", validator.validate_password, hide=True)
    confirm_password = read_line("Confirm password: ", hide=True)
    if confirm_password != password:
        show_result(False, "The passwords do not match. Registration cancelled.")
        return None
    tel = prompt_valid("Contact phone or email", validator.validate_tel, optional=True)
    if tel is None:
        return None
    ok, message = user_service.register_user(sid, name, password, tel or None)
    show_result(ok, message)
    return None


def handle_login():
    print_header("User Login")
    sid = read_line("Student ID (leave empty to cancel): ").strip()
    if sid == "":
        return None
    password = read_line("Password: ", hide=True)
    ok, message = auth_service.login(sid, password)
    if not ok:
        show_result(False, message)
        return None
    print(f"  [OK] {message}")
    if auth_service.is_admin():
        result = build_admin_menu().run()
    else:
        result = build_user_menu().run()
    auth_service.logout()
    print("  You have been logged out.")
    return result


def build_main_menu():
    return Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            ("1", "l", "User login", handle_login),
            ("2", "r", "User registration", handle_register),
            ("3", "i", "System information", show_system_info),
            ("4", "h", "Help", show_help),
            ("0", "x", "Exit system", lambda: EXIT),
        ],
        back_text=None,
    )


def run_main_menu():
    """Run the main menu. Returns EXIT when the user chooses to exit."""
    return build_main_menu().run()

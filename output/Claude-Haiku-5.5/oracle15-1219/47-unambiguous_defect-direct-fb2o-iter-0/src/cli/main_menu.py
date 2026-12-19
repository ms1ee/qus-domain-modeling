"""Main menu: login, registration, system information and help."""
from cli.admin_menu import build_admin_menu
from cli.console import MENU_EXIT, Menu, ask, ask_new_password, ask_validated, print_table
from cli.user_menu import build_user_menu
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator
from cli.console import ask_password


def login_flow():
    """Authenticate and open the role-specific menu. The session ends when that menu is left."""
    sid = ask_validated("Student ID: ", validator.validate_student_id)
    password = ask_password("Password: ")
    ok, message = auth_service.login(sid, password)
    print(f"  {message}")
    if not ok:
        return None
    try:
        if auth_service.is_admin():
            build_admin_menu().run()
        else:
            build_user_menu("Regular User Menu", "Logout").run()
    finally:
        auth_service.logout()
        print("  You have been logged out.")
    return None


def register_flow():
    """Register a new regular user account."""
    print("\n-- New account registration --")
    sid = ask_validated("Student ID (4-20 letters/digits): ", validator.validate_student_id)
    name = ask_validated("Name (1-20 characters): ", validator.validate_name)
    password = ask_new_password()
    tel = ask_validated("Contact (phone or email, optional): ", validator.validate_tel, allow_empty=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(f"  {message}")
    return None


def show_system_info():
    """Display application, database and storage information."""
    print(f"\n{APP_NAME} v{APP_VERSION}")
    print(f"  Database mode   : {db_mode_manager.current_mode}")
    print(f"  Database file   : {db_manager.db_path}")
    status = "CONNECTED" if db_manager.test_connection() else "UNAVAILABLE"
    print(f"  Connection      : {status}")
    for table in ("user", "book", "user_book"):
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
        count = rows[0]["cnt"] if rows else "unknown"
        print(f"  Table {table:<10}: {count} rows")
    print(f"  Log file        : {FILE_PATHS['log_file']}")
    print(f"  Charts folder   : {FILE_PATHS['charts_dir']}")
    print(f"  Backup folder   : {FILE_PATHS['backup_dir']}")
    print(f"  Auto backup     : {'running' if backup_service.is_running() else 'stopped'}")
    return None


def show_input_help():
    print("""
Input format instructions:
  Student ID : 4-20 characters, letters and digits only (e.g. 2024001).
  Name       : 1-20 characters, Chinese or English letters, spaces, dot, hyphen.
  Password   : 6-20 characters, must not be blank.
  Contact    : optional; a phone number (e.g. +86 13800000000) or an email address.
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Pub. date  : optional, YYYY-MM-DD with a real calendar date (e.g. 2023-09-01).
  Stock      : whole number, zero or greater.
  Admin flag : 1 = administrator, 0 = regular user.
  File paths : .json or .csv files for import; default export locations are offered.
""")
    return None


def show_function_help():
    print("""
Function descriptions:
  Regular users : borrow a book (max 5 at a time), return a book, reserve an
                  out-of-stock book (queue number is shown), query your
                  borrowing history, search books and view book status.
  Administrators: manage user accounts (create, view, update, change role,
                  delete); manage books (add, update, delete with confirmation,
                  search, status); manage circulation (active loans, overdue
                  loans, reservation queues, borrow/return/reserve on behalf of
                  a user); view statistics and generate PNG charts; import and
                  export JSON/CSV data; create and restore backups.
  Loan period   : 30 days. Administrators may borrow up to 10 books.
  Low stock     : books with fewer than 3 copies are listed in statistics.
""")
    return None


def show_shortcut_help():
    print("""
Shortcut keys:
  Main menu      : l = login, r = register, i = system information, e = help, x = exit
  All menus      : enter a number or the shortcut letter shown in brackets
  0 or q         : return to the previous menu (or log out / exit at top level)
  h              : show the shortcut help for the current menu
  /cancel        : abort the current operation at any input prompt
""")
    return None


def build_help_menu():
    return Menu(
        "Help Information",
        [
            ("i", "Input format instructions", show_input_help),
            ("f", "Function descriptions", show_function_help),
            ("k", "Shortcut key prompts", show_shortcut_help),
        ],
        exit_label="Back",
    )


def build_main_menu():
    return Menu(
        f"{APP_NAME} - Main Menu",
        [
            ("l", "Login", login_flow),
            ("r", "Register new account", register_flow),
            ("i", "System information", show_system_info),
            ("e", "Help information", build_help_menu().run),
            ("x", "Exit system", lambda: MENU_EXIT),
        ],
        exit_label="Exit system",
    )


def run_main_menu():
    """Run the top-level menu loop."""
    build_main_menu().run()

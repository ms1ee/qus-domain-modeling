"""Top-level main menu: login, registration, system information and help."""
from cli.admin_menu import run_admin_menu
from cli.common import Menu, ask, ask_new_password, ask_valid, pause, print_header, report
from cli.user_menu import run_user_menu
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.validators import validator

HELP_TEXT = """
1. INPUT FORMAT INSTRUCTIONS
   Student ID : 1-20 letters or digits, no spaces or special characters.
   Password   : 6-32 characters.
   Name       : 1-20 characters; Chinese characters, letters, spaces, '.', ''' and '-'.
   Contact    : optional phone number or e-mail address (up to 30 characters).
   Book ID    : 1-30 letters, digits or hyphens (ISBN recommended), unique.
   Title      : 1-30 characters.  Author: 1-20 characters.  Category: up to 10 characters.
   Publisher  : up to 30 characters.
   Dates      : YYYY-MM-DD, must be a real calendar date.
   Stock      : a whole number, 0 or greater.

2. FUNCTION DESCRIPTIONS
   Regular users : borrow books (max 5 at a time), return books, reserve books that are
                   out of stock (queue), cancel reservations, search books, view own
                   circulation history and book status, change password.
   Administrators: everything above (up to 10 loans), plus user management (add, update,
                   delete, grant/revoke administrator rights), book management (add,
                   update, delete with confirmation, search), circulation management,
                   system statistics with charts, JSON/CSV import and export, backup,
                   restore and system logs.
   Loan period   : 30 days. Returned copies pass automatically to the next reader in
                   the reservation queue.

3. SHORTCUT KEYS
   Enter the item number or its shortcut letter in any menu.
   0 goes back (exit from the main menu); ? shows the shortcut help.
   At any input prompt, type /cancel to cancel the current operation.

4. DEFAULT ADMINISTRATOR
   On first start an administrator account is created: ID 'admin'. Change its password
   after the first login via the user menu.
"""


def login_flow():
    print_header("USER LOGIN")
    student_id = ask("Student ID").strip()
    if not student_id:
        report(False, "Student ID cannot be empty.")
        return
    from cli.common import ask_secret
    password = ask_secret("Password")
    ok, message = auth_service.login(student_id, password)
    report(ok, message)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu(exit_label="Logout")
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def register_flow():
    print_header("USER REGISTRATION")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        report(False, "Registration cancelled.")
        return
    name = ask_valid("Name", validator.validate_name)
    if name is None:
        report(False, "Registration cancelled.")
        return
    password = ask_new_password()
    tel = ask_valid("Contact phone/email (optional)", validator.validate_tel, optional=True)
    if tel is None:
        report(False, "Registration cancelled.")
        return
    ok, message = user_service.register_user(student_id, name, password, tel or None)
    report(ok, message)


def system_info_flow():
    print_header("SYSTEM INFORMATION")
    print(f"  Application  : {APP_NAME} v{APP_VERSION}")
    print(f"  Database mode: {db_mode_manager.select_database_mode()}")
    print(f"  Database file: {db_manager.db_path}")
    print(f"  Connection   : {'OK' if db_manager.test_connection() else 'FAILED'}")
    print(f"  Log file     : {FILE_PATHS['log_file']}")
    print(f"  Chart folder : {FILE_PATHS['chart_dir']}")
    print(f"  Backup folder: {FILE_PATHS['backup_dir']}")
    print("  Table structure:")
    try:
        for name, columns in db_manager.describe_tables().items():
            summary = ", ".join(f"{column['name']} {column['type']}" for column in columns) or "(missing)"
            print(f"    {name}: {summary}")
    except DatabaseError as exc:
        report(False, f"Could not read table structure: {exc}")
    pause()


def help_flow():
    print_header("HELP")
    print(HELP_TEXT)
    pause()


def run_main_menu():
    menu = Menu(
        f"{APP_NAME.upper()} - MAIN MENU",
        [
            ("1", "l", "User login", login_flow),
            ("2", "r", "User registration", register_flow),
            ("3", "i", "System information", system_info_flow),
            ("4", "h", "Help", help_flow),
        ],
        exit_label="Exit system",
    )
    menu.run()

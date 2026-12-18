"""Top-level menu: login, registration, system information and help."""
from config import settings
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.user_service import UserService
from ui.admin_menu import AdminMenu
from ui.console import (
    ask, ask_password, ExitRequested, print_error, print_info, print_success, print_table, print_title,
    show_result,
)
from ui.menu import Menu, MenuItem
from ui.user_menu import UserMenu
from utils.database import db_manager, DatabaseError
from utils.validators import validator

_user_service = UserService()

MAIN_HELP = (
    "Main menu\n"
    "  Login (l)              - sign in with your student ID and password.\n"
    "  Register (r)           - create a regular user account.\n"
    "  System information (i) - database status and table structure.\n"
    "  Help (h)               - input formats, function descriptions, shortcut keys.\n"
    "  Exit (x) or 0          - close the program.\n"
)

INPUT_HELP = """Input format instructions
  Student ID : 1-20 letters or digits only (no spaces or symbols).
  Name       : 1-20 characters; Chinese or English letters, spaces, '.', '-', apostrophe.
  Password   : required, up to 64 characters (stored as an MD5 hash).
  Contact    : optional; phone number (digits, + - ( ) spaces) or e-mail; up to 30 characters.
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (for example 2024-03-15).
  Stock      : non-negative whole number.
  At any prompt type 'b' to cancel.
"""

FUNCTION_HELP = f"""Function descriptions
  Regular users: borrow (up to {settings.BORROW_LIMIT} books at a time, {settings.LOAN_PERIOD_DAYS}-day loan period),
                 return, reserve an out-of-stock book (queue number), cancel a reservation,
                 view your records, search books and view book status.
  Administrators: user management (create, view, update, change role, delete), book management
                 (add, search, status, update, delete with confirmation), circulation management
                 (active loans, reservation queues, return on behalf of a user), system statistics
                 with PNG charts, data import/export (JSON/CSV), backups and restore.
  Books with fewer than {settings.LOW_STOCK_THRESHOLD} copies in stock are listed as insufficient stock.
"""

SHORTCUT_HELP = """Shortcut keys
  Everywhere : number to select, letter shortcut to select, 0 or b = back, ? = help.
  Main menu  : l login, r register, i system info, h help, x exit.
  User menu  : a borrow, t return, v reserve, c cancel reservation, m my records,
               s search books, d book status, o logout.
  Admin menu : m user management, k book management, c circulation, s statistics,
               e data & backup, f regular user functions, o logout.
  Book menu  : a add, s search, v status, u update, d delete.
  Data menu  : u export users (CSV), j export books (JSON), i import file, p backup now,
               l list backups, r restore backup.
"""


class MainMenu:
    """Entry menu. Returning from this menu ends the program."""

    def __init__(self):
        self.menu = Menu(
            "Library Management System - Main Menu",
            [
                MenuItem("Login", self.login, "l"),
                MenuItem("Register a new account", self.register, "r"),
                MenuItem("System information", self.system_info, "i"),
                MenuItem("Help", self.help_menu, "h"),
                MenuItem("Exit system", self.exit_system, "x"),
            ],
            help_text=MAIN_HELP,
            back_label="Exit",
        )

    def run(self):
        self.menu.run()

    def login(self):
        print_title("Login")
        sid = ask("Student ID (b to cancel): ")
        if sid.lower() == "b":
            return
        ok, error = validator.validate_student_id(sid)
        if not ok:
            print_error(error)
            return
        password = ask_password("Password: ")
        ok, message = auth_service.login(sid, password)
        if not ok:
            print_error(message)
            return
        print_success(message)
        try:
            if auth_service.current_user.is_admin:
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()

    def register(self):
        print_title("New Account Registration")
        sid = ask("Student ID: ")
        name = ask("Name: ")
        password = ask_password("Password: ")
        confirmation = ask_password("Confirm password: ")
        tel = ask("Contact (phone or e-mail, optional): ")
        if password != confirmation:
            print_error("The two passwords do not match.")
            return
        ok, message = _user_service.register_user(sid, name, password, tel or None)
        show_result(ok, message)

    def system_info(self):
        print_title("System Information")
        print_info("Application   : Library Management System (command line)")
        print_info(f"Database mode: {db_mode_manager.mode}")
        print_info(f"Database file: {db_manager.db_path}")
        connected = db_manager.test_connection()
        print_info(f"Connection   : {'OK' if connected else 'FAILED'}")
        if connected:
            try:
                for table, columns in db_manager.get_table_info().items():
                    print_info(f"\nTable `{table}`:")
                    print_table(
                        ["Column", "Type", "Not null", "Primary key"],
                        [[c["name"], c["type"], "yes" if c["notnull"] else "no", "yes" if c["pk"] else "no"]
                         for c in columns],
                    )
            except DatabaseError:
                print_error("Could not read the table structure.")
        print_info(f"Log file     : {settings.FILE_PATHS['log_file']}")
        print_info(f"Charts folder: {settings.FILE_PATHS['charts_dir']}")
        print_info(f"Backup folder: {settings.FILE_PATHS['backup_dir']}")

    def help_menu(self):
        Menu(
            "Help",
            [
                MenuItem("Input format instructions", lambda: print_info(INPUT_HELP), "f"),
                MenuItem("Function descriptions", lambda: print_info(FUNCTION_HELP), "d"),
                MenuItem("Shortcut key prompts", lambda: print_info(SHORTCUT_HELP), "k"),
            ],
            help_text="Choose a help topic. Enter 0 or b to return.",
        ).run()

    def exit_system(self):
        raise ExitRequested()

"""Main menu: login, registration, system information and help."""
from cli.admin_menu import AdminMenu
from cli.display import print_table
from cli.help_menu import HelpMenu
from cli.menu_utils import Menu, MenuItem, ask_valid, pause, print_result, print_title, prompt
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from config.settings import APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.validators import validator
import sys


class MainMenu:
    def __init__(self):
        self.menu = Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            MenuItem("1", "l", "User login", self.login),
            MenuItem("2", "r", "User registration", self.register),
            MenuItem("3", "i", "System information", self.system_info),
            MenuItem("4", "h", "Help information", HelpMenu().run),
            MenuItem("0", "x", "Exit system", None, back=True),
        ])

    def run(self):
        self.menu.run()

    def login(self):
        print_title("USER LOGIN")
        sid = ask_valid("Student ID", validator.validate_student_id)
        if sid is None:
            print("Cancelled.")
            pause()
            return
        password = prompt("Password: ")
        ok, msg = auth_service.login(sid, password)
        print_result(ok, msg)
        if not ok:
            pause()
            return
        try:
            if auth_service.is_admin():
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
            print("You have been logged out.")

    def register(self):
        print_title("USER REGISTRATION")
        sid = ask_valid("Student ID (letters/digits, max 20)", validator.validate_student_id)
        if sid is None:
            print("Cancelled.")
            pause()
            return
        name = ask_valid("Name", validator.validate_name)
        if name is None:
            print("Cancelled.")
            pause()
            return
        password = ask_valid("Password (6-40 characters)", validator.validate_password)
        if password is None:
            print("Cancelled.")
            pause()
            return
        repeat = prompt("Confirm password: ")
        if repeat != password:
            print_result(False, "Passwords do not match. Registration cancelled.")
            pause()
            return
        contact = ask_valid("Contact (phone/email)", validator.validate_contact, optional=True)
        if contact is None:
            print("Cancelled.")
            pause()
            return
        ok, msg = user_service.register_user(sid, name, password, tel=contact or None)
        print_result(ok, msg)
        pause()

    def system_info(self):
        print_title("SYSTEM INFORMATION")
        print(f"  Application version : {APP_VERSION}")
        print(f"  Database mode       : {db_mode_manager.mode or 'not selected'}")
        print(f"  Database file       : {db_manager.db_path}")
        print(f"  Connection status   : {'OK' if db_manager.test_connection() else 'FAILED'}")
        print(f"  Log directory       : {FILE_PATHS['log_dir']}")
        print(f"  Backup directory    : {FILE_PATHS['backup_dir']}")
        print(f"  Chart directory     : {FILE_PATHS['chart_dir']}")
        print(f"  Python version      : {sys.version.split()[0]}")
        try:
            counts = db_manager.execute_query(
                "SELECT (SELECT COUNT(*) FROM user) AS users, (SELECT COUNT(*) FROM book) AS books, "
                "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 1) AS loans")[0]
            print(f"  Users / books / active loans: {counts['users']} / {counts['books']} / {counts['loans']}")
            print("\nTable structure:")
            for table in ("user", "book", "user_book"):
                columns = db_manager.get_table_structure(table)
                print(f"  {table}: " + ", ".join(c["name"] for c in columns))
        except DatabaseError as exc:
            print_result(False, str(exc))
        pause()

"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import AdminMenu
from cli.console import (Menu, MenuItem, ask, ask_password, pause, print_error, print_header,
                         print_info, print_success, show_result)
from cli.help_info import HELP_TEXTS
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.validators import validator


class MainMenu:
    def __init__(self):
        self.menu = Menu(f"{APP_NAME} v{APP_VERSION} - Main Menu", [
            MenuItem("1", "l", "Login", self.login),
            MenuItem("2", "r", "Register a new account", self.register),
            MenuItem("3", "i", "System information", self.system_info),
            MenuItem("4", "h", "Help", self.help_menu),
            MenuItem("0", "q", "Exit system", self.exit_system),
        ])

    def run(self):
        self.menu.run()

    def login(self):
        sid = ask("Student ID", validator.validate_student_id)
        if sid is None:
            return None
        password = ask_password("Password", None)
        if password is None:
            return None
        ok, message = auth_service.login(sid, password)
        if not ok:
            print_error(message)
            return None
        print_success(message)
        if auth_service.is_admin():
            AdminMenu().run()
        else:
            UserMenu().run()
        return None

    def register(self):
        print_header("Register a New Account")
        sid = ask("Student ID (1-20 letters/digits)", validator.validate_student_id)
        if sid is None:
            return None
        name = ask("Name", validator.validate_name)
        if name is None:
            return None
        password = ask_password("Password (6-32 characters)", validator.validate_password)
        if password is None:
            return None
        confirm_pwd = ask_password("Confirm password", lambda v: (v == password, "Passwords do not match."))
        if confirm_pwd is None:
            return None
        tel = ask("Contact phone/email (optional)", validator.validate_tel, optional=True)
        if tel is None:
            return None
        show_result(user_service.register_user(sid, name, password, tel or None))
        return None

    def system_info(self):
        print_header("System Information")
        print(f"Application : {APP_NAME} v{APP_VERSION}")
        print(f"Database    : {db_mode_manager.current_mode or 'unknown'} ({db_manager.db_path})")
        print(f"Connection  : {'CONNECTED' if db_manager.test_connection() else 'UNAVAILABLE'}")
        try:
            print(f"Registered users : {user_service.count_users()}")
            from services.book_service import book_service
            print(f"Books in catalogue: {book_service.count_books()}")
        except DatabaseError:
            print_info("Statistics are temporarily unavailable.")
        print(f"Log file    : {FILE_PATHS['log_file']}")
        print(f"Backup dir  : {FILE_PATHS['backup_dir']}")
        print(f"Charts dir  : {FILE_PATHS['charts_dir']}")
        return None

    def help_menu(self):
        help_items = [
            MenuItem("1", "i", "Input format instructions", lambda: print(HELP_TEXTS["input"])),
            MenuItem("2", "f", "Function descriptions", lambda: print(HELP_TEXTS["functions"])),
            MenuItem("3", "s", "Shortcut keys", lambda: print(HELP_TEXTS["shortcuts"])),
            MenuItem("4", "r", "Circulation rules", lambda: print(HELP_TEXTS["rules"])),
            MenuItem("0", "q", "Back to main menu", None),
        ]
        Menu("Help", help_items).run()
        return None

    def exit_system(self):
        print_success("Thank you for using the Library Management System. Goodbye!")
        return True

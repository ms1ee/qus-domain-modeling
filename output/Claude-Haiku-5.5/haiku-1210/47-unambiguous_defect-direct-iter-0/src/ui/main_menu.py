"""Main menu: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator
from ui.admin_menu import AdminMenu
from ui.console import (
    ask, ask_password, ask_required, ask_new_password, ExitProgram,
    pause, print_error, print_header, print_info, print_ok,
)
from ui.help import show_input_help, show_function_help, show_shortcut_help
from ui.menu import Menu, MenuOption
from ui.user_menu import UserMenu


class MainMenu:
    """Top-level menu shown at startup."""

    def __init__(self):
        self.menu = Menu(
            "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
            [
                MenuOption("1", "l", "Log in", self.login),
                MenuOption("2", "r", "Register new account", self.register),
                MenuOption("3", "i", "System information", self.system_info),
                MenuOption("4", "h", "Help", self.help_menu),
                MenuOption("0", "x", "Exit system", self.exit_system),
            ],
            allow_back=False,
        )

    def run(self):
        self.menu.run()

    def exit_system(self):
        raise ExitProgram()

    def login(self):
        print_header("LOG IN")
        student_id = ask("Student ID: ")
        password = ask_password("Password: ")
        ok, message = auth_service.login(student_id, password)
        if not ok:
            print_error(message)
            pause()
            return
        print_ok(message)
        try:
            if auth_service.is_admin():
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
            print_info("You have been logged out.")

    def register(self):
        print_header("REGISTER NEW ACCOUNT")
        student_id = ask_required("Student ID (4-10 letters/digits): ", validator.validate_student_id)
        name = ask_required("Name (1-20 characters): ", validator.validate_name)
        password = ask_new_password()
        contact = ask_required("Contact (phone or email): ", validator.validate_contact)
        ok, message = user_service.register_user(student_id, name, password, contact)
        if ok:
            print_ok(message)
        else:
            print_error(message)
        pause()

    def system_info(self):
        print_header("SYSTEM INFORMATION")
        print(f"Database mode  : {db_mode_manager.current_mode}")
        print(f"Database file  : {db_manager.db_path}")
        connected = db_manager.test_connection()
        print(f"Connection     : {'OK' if connected else 'FAILED'}")
        for table in ("user", "book", "user_book"):
            if not db_manager.table_exists(table):
                print_error(f"Table '{table}' is missing.")
                continue
            columns = db_manager.describe_table(table)
            print(f"\nTable '{table}' ({len(columns)} columns):")
            for column in columns:
                flags = []
                if column.get("pk"):
                    flags.append("PRIMARY KEY")
                if column.get("notnull"):
                    flags.append("NOT NULL")
                print(f"  {column['name']:<14} {str(column.get('type') or ''):<14} {' '.join(flags)}")
        print(f"\nLog file       : {FILE_PATHS['log_file']}")
        print(f"Backup folder  : {FILE_PATHS['backup_dir']}")
        print(f"Chart folder   : {FILE_PATHS['chart_dir']}")
        pause()

    def help_menu(self):
        Menu(
            "HELP",
            [
                MenuOption("1", "f", "Input format instructions", self._show_input_help),
                MenuOption("2", "u", "Function descriptions", self._show_function_help),
                MenuOption("3", "k", "Shortcut key prompts", self._show_shortcut_help),
            ],
        ).run()

    @staticmethod
    def _show_input_help():
        show_input_help()

    @staticmethod
    def _show_function_help():
        show_function_help()

    @staticmethod
    def _show_shortcut_help():
        show_shortcut_help()

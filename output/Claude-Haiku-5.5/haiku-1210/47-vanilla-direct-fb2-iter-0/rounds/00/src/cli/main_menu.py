"""Main menu: login, registration, system information, help and exit."""
import platform
import sys

from cli.admin_menu import AdminMenu
from cli.console import (
    ask_password, ask_text, print_error, print_info, print_section, print_success, print_title,
)
from cli.help_text import show_function_help, show_input_formats, show_shortcut_help
from cli.menu import Menu, MenuItem
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.user_service import user_service
from utils.database import db_manager, describe_tables
from utils.validators import validator


class HelpMenu:
    def __init__(self):
        self.menu = Menu("HELP INFORMATION", [
            MenuItem(1, "f", "Input format instructions", show_input_formats),
            MenuItem(2, "n", "Function descriptions", show_function_help),
            MenuItem(3, "k", "Shortcut keys and navigation", show_shortcut_help),
        ], help_topic="general")

    def run(self):
        return self.menu.run()


class MainMenu:
    def __init__(self):
        self.menu = Menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", [
            MenuItem(1, "l", "User login", self.login),
            MenuItem(2, "r", "User registration", self.register),
            MenuItem(3, "i", "System information", self.system_info),
            MenuItem(4, "h", "Help information", HelpMenu().run),
            MenuItem(5, "x", "Exit system", self.exit_system),
        ], back_label="Exit system", help_topic="main")

    def run(self):
        self.menu.run()

    @staticmethod
    def _validate_unique_student_id(raw):
        ok, error = validator.validate_student_id(raw)
        if not ok:
            return ok, error
        if user_service.get_user_by_id(raw) is not None:
            return False, "This student ID is already registered."
        return True, ""

    def login(self):
        print_title("USER LOGIN")
        student_id = ask_text("Student ID", validator.validate_student_id)
        password = ask_password("Password")
        ok, message = auth_service.login(student_id, password)
        if not ok:
            print_error(message)
            return
        print_success(message)
        try:
            if auth_service.is_admin():
                AdminMenu().run()
            else:
                UserMenu(back_label="Back to main menu").run()
        finally:
            if auth_service.is_logged_in():
                auth_service.logout()

    def register(self):
        print_title("USER REGISTRATION")
        student_id = ask_text("Student ID (1-20 letters or digits)", self._validate_unique_student_id)
        name = ask_text("Name (1-20 characters)", validator.validate_name)
        password = ask_password("Password (6-32 characters)", validator.validate_password, confirm=True)
        tel = ask_text("Contact (optional: phone or e-mail)", validator.validate_contact, optional=True)
        ok, message = user_service.register_user(student_id, name, password, tel)
        if ok:
            print_success(message)
        else:
            print_error(message)

    def system_info(self):
        print_title("SYSTEM INFORMATION")
        print_section("Runtime")
        print_info(f"  Python version : {sys.version.split()[0]}")
        print_info(f"  Platform       : {platform.system()} {platform.release()}")
        print_info(f"  Database mode  : {db_mode_manager.mode}")
        print_info(f"  Database file  : {db_manager.db_path}")
        status = "OK" if db_manager.test_connection() else "FAILED"
        print_info(f"  Connection     : {status}")
        print_info(f"  Log file       : {FILE_PATHS['log_file']}")
        print_info(f"  Chart folder   : {FILE_PATHS['charts_dir']}")
        print_info(f"  Backup folder  : {FILE_PATHS['backup_dir']} "
                   f"({len(backup_service.list_backups())} backup(s))")
        print_section("Tables")
        print_info(describe_tables())

    @staticmethod
    def exit_system():
        print_info("Exiting the system...")
        return True

"""Main menu shown at startup: login, registration, system information, help, exit."""
import sys

from cli.admin_menu import AdminMenu
from cli.console import (
    ask_field,
    ask_new_password,
    ask_secret_field,
    pause,
    print_error,
    print_header,
    print_info,
    print_success,
    report,
)
from cli.help_menu import show_help
from cli.menu import Menu, MenuItem
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from config.settings import APP_NAME, APP_VERSION, FILE_PATHS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


class MainMenu:
    def __init__(self):
        self.menu = Menu(
            f"{APP_NAME} v{APP_VERSION} - MAIN MENU",
            [
                MenuItem("1", "l", "User login", self.login),
                MenuItem("2", "r", "User registration", self.register),
                MenuItem("3", "i", "System information", self.system_info),
                MenuItem("4", "h", "Help", show_help),
            ],
            exit_label="Exit system",
            exit_shortcut="q",
        )

    def run(self):
        self.menu.run()

    def login(self):
        print_header("User Login")
        print_info("Type /back at the student ID prompt to return to the main menu.")
        sid = ask_field("Student ID", validator.validate_student_id)
        if sid is None:
            return
        password = ask_secret_field("Password", lambda value: (bool(value), "Password cannot be empty."))
        if password is None:
            return
        ok, message = auth_service.login(sid, password)
        if not ok:
            print_error(message)
            pause()
            return
        print_success(message)
        try:
            if auth_service.current_user.is_admin:
                AdminMenu().run()
            else:
                UserMenu().run()
        finally:
            auth_service.logout()
            print_info("You have been logged out.")

    def register(self):
        print_header("User Registration")
        print_info("Enter the requested information. Type /back at any prompt to cancel.")
        sid = ask_field("Student ID (letters/digits, 1-30)", validator.validate_student_id)
        if sid is None:
            return
        name = ask_field("Name (1-20 characters)", validator.validate_name)
        if name is None:
            return
        password = ask_new_password()
        if password is None:
            return
        tel = ask_field("Contact phone or email (optional)", validator.validate_tel, optional=True)
        if tel is None:
            return
        ok, message = user_service.register_user(sid, name, password, tel or None)
        report(ok, message)
        pause()

    def system_info(self):
        print_header("System Information")
        print(f"  Application      : {APP_NAME} v{APP_VERSION}")
        print(f"  Python           : {sys.version.split()[0]}")
        print(f"  Database mode    : {db_mode_manager.current_mode}")
        print(f"  Database file    : {db_manager.db_path}")
        status = "OK" if db_manager.test_connection() else "FAILED"
        print(f"  Connection       : {status}")
        print(f"  Backup folder    : {FILE_PATHS['backup_dir']}")
        print(f"  Chart folder     : {FILE_PATHS['chart_dir']}")
        print(f"  Operation log    : {FILE_PATHS['operation_log']}")
        print(f"  System log       : {FILE_PATHS['system_log']}")
        summary = stats_service.get_summary()
        if summary:
            print(f"  Registered users : {summary['total_users']}")
            print(f"  Book titles      : {summary['total_titles']}")
            print(f"  Current loans    : {summary['current_loans']}")
        pause()

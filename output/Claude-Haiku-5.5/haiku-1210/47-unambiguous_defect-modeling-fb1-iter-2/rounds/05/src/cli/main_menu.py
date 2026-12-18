"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import AdminMenu
from cli.console import ExitRequested, ask, pause, print_header, read_secret
from cli.help_info import (
    show_function_help,
    show_input_format_help,
    show_shortcut_help,
)
from cli.menu import Menu, MenuItem
from cli.user_menu import UserMenu
from config.database_mode import db_mode_manager
from config.settings import (
    ADMIN_BORROW_LIMIT,
    AUTO_BACKUP_INTERVAL_SECONDS,
    FILE_PATHS,
    LOAN_PERIOD_DAYS,
    USER_BORROW_LIMIT,
)
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import db_manager
from utils.validators import validator


def _require_password(value: str):
    return (value != "", "Password cannot be empty.")


class HelpMenu:
    def __init__(self) -> None:
        self.menu = Menu("HELP INFORMATION", [
            MenuItem("1", "Input format instructions", show_input_format_help),
            MenuItem("2", "Function descriptions", show_function_help),
            MenuItem("3", "Shortcut keys", show_shortcut_help),
        ], help_topic="main", back_label="Back")

    def run(self) -> None:
        self.menu.run()


class MainMenu:
    def __init__(self) -> None:
        self.menu = Menu(
            "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
            [
                MenuItem("1", "User login", self._login, "l"),
                MenuItem("2", "User registration", self._register, "r"),
                MenuItem("3", "System information", self._system_info, "i"),
                MenuItem("4", "Help information", lambda: HelpMenu().run()),
                MenuItem("5", "Exit system", self._exit, "x"),
            ],
            help_topic="main",
            back_label="Exit",
        )

    def run(self) -> None:
        self.menu.run()

    def _login(self) -> None:
        print_header("USER LOGIN")
        student_id = ask("Student ID", validator.validate_student_id)
        if student_id is None:
            print("Login cancelled.")
            return
        password = ask("Password", _require_password, secret=True)
        if password is None:
            print("Login cancelled.")
            return
        ok, message = auth_service.login(student_id, password)
        print(message)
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

    def _register(self) -> None:
        print_header("USER REGISTRATION")
        student_id = ask("Student ID (4-10 letters or digits)", validator.validate_student_id)
        if student_id is None:
            print("Registration cancelled.")
            return
        name = ask("Name (1-20 characters)", validator.validate_name)
        if name is None:
            print("Registration cancelled.")
            return
        password = ask("Password (6-20 characters)", validator.validate_password, secret=True)
        if password is None:
            print("Registration cancelled.")
            return
        repeat = read_secret("Confirm password: ").strip()
        if repeat != password:
            print("Passwords do not match. Registration cancelled.")
            return
        tel = ask("Contact (phone or email)", validator.validate_tel, optional=True)
        if tel is None:
            print("Registration cancelled.")
            return
        ok, message = user_service.register_user(student_id, name, password, tel or None)
        print(("SUCCESS: " if ok else "FAILED: ") + message)
        pause()

    def _system_info(self) -> None:
        print_header("SYSTEM INFORMATION")
        print(f"Database mode  : {db_mode_manager.current_mode}")
        print(f"Database file  : {db_manager.db_path}")
        print(f"Connection     : {'OK' if db_manager.test_connection() else 'FAILED'}")
        print(f"Log file       : {FILE_PATHS['log_file']}")
        print(f"Charts folder  : {FILE_PATHS['charts_dir']}")
        print(f"Backup folder  : {FILE_PATHS['backup_dir']}")
        print(f"Auto backup    : every {AUTO_BACKUP_INTERVAL_SECONDS // 3600} hour(s)")
        print(f"Borrow limits  : users {USER_BORROW_LIMIT}, administrators {ADMIN_BORROW_LIMIT}")
        print(f"Loan period    : {LOAN_PERIOD_DAYS} days")
        pause()

    def _exit(self) -> None:
        raise ExitRequested()

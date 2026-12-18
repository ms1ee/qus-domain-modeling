"""Main menu shown at startup: login, registration, system information, help and exit."""
from config.database_mode import db_mode_manager
from services.auth_service import auth_service
from services.backup_service import backup_service
from services.stats_service import stats_service
from services.user_service import user_service
from ui.admin_menu import run_admin_menu
from ui.console import (
    ask_valid, print_error, print_header, print_message, pause, prompt_password,
)
from ui.forms import collect_registration
from ui.help_menu import show_help_menu
from ui.menu import Menu
from ui.user_menu import run_user_menu
from utils.database import db_manager
from utils.validators import validator


class MainMenu:
    """Top-level menu of the program."""

    def __init__(self):
        self.menu = Menu(
            "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
            [
                ("1", "l", "User login", self.login),
                ("2", "r", "User registration", self.register),
                ("3", "i", "System information", self.system_info),
                ("4", "h", "Help information", show_help_menu),
            ],
            back_label="Exit system",
            back_shortcut="x",
        )

    def run(self):
        self.menu.run()

    def login(self):
        sid = ask_valid("Student ID", validator.validate_student_id)
        if sid is None:
            return
        password = prompt_password("Password: ")
        ok, message = auth_service.login(sid, password)
        print_message(ok, message)
        if not ok:
            return
        try:
            if auth_service.is_admin():
                run_admin_menu()
            else:
                run_user_menu(back_label="Logout")
        finally:
            auth_service.logout()
            print_message(True, "You have logged out.")

    def register(self):
        print_header("USER REGISTRATION")
        data = collect_registration()
        if data is None:
            print("Registration cancelled.")
            return
        ok, message = user_service.register_user(data["student_id"], data["name"],
                                                 data["password"], data["tel"])
        print_message(ok, message)

    def system_info(self):
        summary = stats_service.get_summary()
        print_header("SYSTEM INFORMATION")
        print("Application          : Library Management System")
        print(f"Database mode        : {db_mode_manager.mode}")
        print(f"Database file        : {db_manager.db_path}")
        print(f"Connection status    : {'OK' if db_manager.test_connection() else 'FAILED'}")
        print(f"Total books          : {summary['total_books']}")
        print(f"Total users          : {summary['total_users']}")
        print(f"Current loans        : {summary['active_loans']}")
        print(f"Current reservations : {summary['active_reservations']}")
        print(f"Automatic backup     : {'running' if backup_service.is_auto_backup_running() else 'stopped'}")
        pause()

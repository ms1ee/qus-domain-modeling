"""Main menu shown at startup: login, registration, system information, help and exit."""

from cli import console
from cli.admin_menu import AdminMenu
from cli.help_text import run_help_menu
from cli.user_menu import UserMenu
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.stats_service import stats_service
from services.user_service import user_service
from utils.database import describe_database_status
from utils.validators import validator


class MainMenu:
    def run(self):
        console.run_menu(
            "Library Management System - Main Menu",
            [
                ("1", "Login"),
                ("2", "Register a new account"),
                ("3", "System information"),
                ("4", "Help"),
                ("5", "Exit system"),
            ],
            {
                "1": self.login,
                "2": self.register,
                "3": self.system_info,
                "4": run_help_menu,
                "5": self.exit_system,
            },
            allow_back=False,
            help_callback=run_help_menu,
        )

    def exit_system(self):
        raise console.ExitProgram()

    def login(self):
        console.print_title("Login")
        sid = console.ask_validated("Student ID", validator.validate_student_id)
        password = console.ask_password("Password")
        ok, message = auth_service.login(sid, password)
        console.print_message(ok, message)
        if not ok:
            return
        user = auth_service.current_user
        try:
            if user.is_admin == 1:
                AdminMenu(user).run()
            else:
                UserMenu(user).run()
        finally:
            auth_service.logout()
            print("  You have been logged out.")

    def register(self):
        console.print_title("Register a New Account")
        print("  Enter !cancel at any prompt to abort.")
        sid = console.ask_validated("Student ID (letters and digits, max 20)", validator.validate_student_id)
        name = console.ask_validated("Name (max 20 characters)", validator.validate_name)
        password = console.ask_password("Password (6-40 characters)", validator.validate_password)
        confirm_password = console.ask_password("Confirm password")
        if confirm_password != password:
            console.print_message(False, "The passwords do not match. Registration cancelled.")
            return
        tel = console.ask_validated("Contact phone or email (optional)", validator.validate_tel, required=False)
        ok, message = user_service.register_user(sid, name, password, tel)
        console.print_message(ok, message)

    def system_info(self):
        ok, lines = describe_database_status()
        console.print_title("System Information")
        for line in lines:
            print(f"  {line}")
        summary = stats_service.get_summary()
        print(f"  Books            : {summary['total_books']} titles, {summary['total_copies']} copies")
        print(f"  Users            : {summary['total_users']}")
        print(f"  Active loans     : {summary['active_loans']} (overdue: {summary['overdue_loans']})")
        print(f"  Reservations     : {summary['reservations']}")
        print(f"  Operation log    : {FILE_PATHS['operation_log']}")
        print(f"  System log       : {FILE_PATHS['system_log']}")
        print(f"  Backup directory : {FILE_PATHS['backup_dir']}")
        if not ok:
            print("  WARNING: the database connection failed.")
        console.pause()
